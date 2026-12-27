"""Broker-first lookup with compare-first fallback. No live broker is used."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
sys.path.insert(0, APP)
import brokerlookup as BL
import main
from ihlib import log as ihlog

OWN = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY', 'tasks_url': 'http://own-host:1', 'tasks_token': 'OWNTASKS',
       'discord_bot_token': 'OWNDISCORD'}
EMPTY = dict(OWN, tasks_token='', discord_bot_token='')


class Fake:
    def __init__(self, tasks=None, discord=None, url='http://hub:9', boom=False):
        self.values = {'ih_tasks_api_token': tasks, 'discord_bot_token': discord}
        self.url, self.boom, self.asked = url, boom, []

    def get_secret(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return self.values.get(name)

    def find_addon(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return {'url': self.url} if self.url else None


def run(opts, client):
    lines = []
    link = BL.Lookup(lines.append, client=client)
    return link.apply(dict(opts)), lines, link


def picked(o):
    return o['tasks_token'], o['tasks_url'], o['discord_bot_token']


class TestBrokerLookup(unittest.TestCase):
    def test_match_uses_broker(self):
        out, lines, _ = run(OWN, Fake('OWNTASKS', 'OWNDISCORD'))
        self.assertEqual(picked(out), ('OWNTASKS', 'http://hub:9', 'OWNDISCORD'))
        self.assertEqual(lines, ['tasks token: broker', 'tasks address: broker', 'discord token: broker'])

    def test_empty_options_use_broker(self):
        out, _lines, _ = run(EMPTY, Fake('NEWTASKS', 'NEWDISCORD'))
        self.assertEqual(picked(out), ('NEWTASKS', 'http://hub:9', 'NEWDISCORD'))

    def test_differs_keeps_options_and_address(self):
        fake = Fake('NEWTASKS', 'NEWDISCORD')
        out, lines, _ = run(OWN, fake)
        self.assertEqual(picked(out), ('OWNTASKS', 'http://own-host:1', 'OWNDISCORD'))
        self.assertEqual(lines, ['tasks token: differs', 'tasks address: option', 'discord token: differs'])
        self.assertNotIn('ih_tasks', fake.asked)

    def test_each_token_is_decided_alone(self):
        out, _lines, _ = run(OWN, Fake('OWNTASKS', 'NEWDISCORD'))
        self.assertEqual(picked(out), ('OWNTASKS', 'http://hub:9', 'OWNDISCORD'))

    def test_broker_unset(self):
        for missing in ('broker_url', 'broker_key'):
            fake = Fake('NEWTASKS', 'NEWDISCORD')
            out, _lines, _ = run(dict(OWN, **{missing: ''}), fake)
            self.assertEqual(picked(out), ('OWNTASKS', 'http://own-host:1', 'OWNDISCORD'))
            self.assertEqual(fake.asked, [])

    def test_broker_off_no_answer_or_raising(self):
        for fake in (Fake(url=None), Fake(boom=True)):
            out, _lines, _ = run(OWN, fake)
            self.assertEqual(picked(out), ('OWNTASKS', 'http://own-host:1', 'OWNDISCORD'))

    def test_bad_address_is_ignored(self):
        out, _lines, _ = run(OWN, Fake('OWNTASKS', url='file:///x'))
        self.assertEqual(out['tasks_url'], 'http://own-host:1')

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake('OWNTASKS', 'OWNDISCORD'), Fake('BROKERVALUE', 'BROKERVALUE'), Fake(boom=True)):
            _out, lines, link = run(OWN, fake)
            count = len(lines)
            link.apply(dict(OWN))
            self.assertEqual(len(lines), count)
            for line in lines:
                self.assertRegex(line, r'^(tasks token|tasks address|discord token): (broker|option|differs)$')

    def test_broker_values_and_key_are_scrubbed_from_logs(self):
        out, _lines, _ = run(EMPTY, Fake('NEWTASKS', 'NEWDISCORD'))
        secrets = ihlog.secret_values(out)
        for value in ('NEWTASKS', 'NEWDISCORD', 'MODKEY'):
            self.assertIn(value, secrets)

    def test_real_client_with_nothing_listening(self):
        out, _lines, _ = run(dict(OWN, broker_url='http://127.0.0.1:9'), None)
        self.assertEqual(picked(out), ('OWNTASKS', 'http://own-host:1', 'OWNDISCORD'))

    def test_add_on_options_go_through_the_lookup(self):
        with tempfile.TemporaryDirectory() as data:
            with open(os.path.join(data, 'options.json'), 'w') as f:
                json.dump(EMPTY, f)
            with mock.patch.object(BL._broker, 'Broker', lambda *a, **k: Fake('NEWTASKS', 'NEWDISCORD')), mock.patch('builtins.print'):
                d, _kv, _wd, get_opts = main.make(data)
                self.assertEqual(picked(get_opts()), ('NEWTASKS', 'http://hub:9', 'NEWDISCORD'))
                if hasattr(d, 'close'):
                    d.close()

    def test_manifest_declares_the_secrets(self):
        with open(os.path.join(APP, 'manifest.json')) as f:
            m = json.load(f)
        self.assertEqual(m['name'], BL.MODULE)
        self.assertEqual(m['declares_secrets'], [BL.TASKS_SECRET, BL.DISCORD_SECRET])


if __name__ == '__main__':
    unittest.main()

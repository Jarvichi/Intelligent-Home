"""Broker-first lookup with compare-first fallback. No live broker is used."""
import json
import os
import sys
import unittest

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
sys.path.insert(0, APP)
import brokerlookup as BL

OWN = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY', 'api_token': 'APITOKEN',
       'ai_layer_url': 'http://own-host:1', 'discord_bot_token': 'OWNTOKEN'}
EMPTY = dict(OWN, discord_bot_token='')


class Fake:
    def __init__(self, token=None, url='http://hub:9', boom=False):
        self.token, self.url, self.boom, self.asked = token, url, boom, []

    def get_secret(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return self.token

    def find_addon(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return {'url': self.url} if self.url else None


def run(opts, client):
    lines = []
    out = dict(opts)
    link = BL.Lookup(out, lines.append, client=client)
    return out, link.refresh(), lines, link


class TestBrokerLookup(unittest.TestCase):
    def check(self, out, src, source, token, url):
        self.assertEqual(src['discord_bot_token'], source)
        self.assertEqual(out['discord_bot_token'], token)
        self.assertEqual(out['ai_layer_url'], url)
        self.assertEqual(out['api_token'], 'APITOKEN')

    def test_match_uses_broker(self):
        fake = Fake('OWNTOKEN')
        out, src, _lines, _ = run(OWN, fake)
        self.check(out, src, 'broker', 'OWNTOKEN', 'http://hub:9')
        self.assertEqual(fake.asked, ['discord_bot_token', 'ih_ai_layer'])

    def test_empty_option_uses_broker(self):
        out, src, _lines, _ = run(EMPTY, Fake('NEWTOKEN'))
        self.check(out, src, 'broker', 'NEWTOKEN', 'http://hub:9')

    def test_differs_keeps_option_token(self):
        out, src, lines, _ = run(OWN, Fake('NEWTOKEN'))
        self.check(out, src, 'differs', 'OWNTOKEN', 'http://hub:9')
        self.assertIn('discord token: differs', lines)

    def test_broker_unset(self):
        for missing in ('broker_url', 'broker_key'):
            fake = Fake('NEWTOKEN')
            out, src, _lines, _ = run(dict(OWN, **{missing: ''}), fake)
            self.check(out, src, 'option', 'OWNTOKEN', 'http://own-host:1')
            self.assertEqual(fake.asked, [])

    def test_broker_off_no_answer_or_raising(self):
        for fake in (Fake(None, url=None), Fake(boom=True)):
            out, src, _lines, _ = run(OWN, fake)
            self.check(out, src, 'option', 'OWNTOKEN', 'http://own-host:1')

    def test_bad_address_is_ignored(self):
        out, src, _lines, _ = run(OWN, Fake('OWNTOKEN', url='file:///x'))
        self.assertEqual((out['ai_layer_url'], src['ai_layer_url']), ('http://own-host:1', 'option'))

    def test_fallback_restores_options(self):
        fake = Fake('NEWTOKEN')
        out, _src, _lines, link = run(EMPTY, fake)
        fake.token = fake.url = None
        link.refresh()
        self.assertEqual((out['discord_bot_token'], out['ai_layer_url']), ('', 'http://own-host:1'))

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake('OWNTOKEN'), Fake('BROKERVALUE'), Fake(boom=True)):
            _out, _src, lines, link = run(OWN, fake)
            count = len(lines)
            link.refresh()
            self.assertEqual(len(lines), count)
            for line in lines:
                self.assertRegex(line, r'^(discord token|AI layer address): (broker|option|differs)$')

    def test_real_client_with_nothing_listening(self):
        out = dict(OWN, broker_url='http://127.0.0.1:9')
        src = BL.Lookup(out, lambda line: None).refresh()
        self.assertEqual(src, {'discord_bot_token': 'option', 'ai_layer_url': 'option'})
        self.assertEqual(out['discord_bot_token'], 'OWNTOKEN')

    def test_manifest_declares_the_secret(self):
        with open(os.path.join(APP, 'manifest.json')) as f:
            m = json.load(f)
        self.assertEqual(m['name'], BL.MODULE)
        self.assertIn(BL.SECRET_NAME, m['declares_secrets'])


if __name__ == '__main__':
    unittest.main()

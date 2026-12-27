"""Broker-first lookup with compare-first fallback. No live broker is used."""
import datetime as dt
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import brokerlookup as BL
import main

OWN = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY',
       'assistant_url': 'http://own-host:1', 'assistant_token': 'OWNTOKEN'}
EMPTY = dict(OWN, assistant_token='')


class Fake:
    def __init__(self, token=None, url='http://hub:9', boom=False):
        self.token, self.url, self.boom, self.asked = token, url, boom, []

    def get_secret(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return self.token

    def find_addon(self, name):
        return {'url': self.url} if self.url else None


def run(opts, client):
    lines = []
    out = dict(opts)
    link = BL.Lookup(out, lines.append, client=client)
    return out, link.refresh(), lines, link


class TestBrokerLookup(unittest.TestCase):
    def check(self, out, src, source, token, url):
        self.assertEqual(src['assistant_token'], source)
        self.assertEqual(out['assistant_token'], token)
        self.assertEqual(out['assistant_url'], url)

    def test_match_uses_broker(self):
        fake = Fake('OWNTOKEN')
        out, src, _lines, _ = run(OWN, fake)
        self.check(out, src, 'broker', 'OWNTOKEN', 'http://hub:9')
        self.assertEqual(fake.asked, ['ih_assistant_token'])

    def test_empty_option_uses_broker(self):
        out, src, _lines, _ = run(EMPTY, Fake('NEWTOKEN'))
        self.check(out, src, 'broker', 'NEWTOKEN', 'http://hub:9')

    def test_differs_keeps_option_and_address(self):
        out, src, lines, _ = run(OWN, Fake('NEWTOKEN'))
        self.check(out, src, 'differs', 'OWNTOKEN', 'http://own-host:1')
        self.assertIn('assistant token: differs', lines)

    def test_broker_unset(self):
        fake = Fake('NEWTOKEN')
        out, src, _lines, _ = run(dict(OWN, broker_url='', broker_key=''), fake)
        self.check(out, src, 'option', 'OWNTOKEN', 'http://own-host:1')
        self.assertEqual(fake.asked, [])

    def test_broker_off_no_answer_or_raising(self):
        for fake in (Fake(None), Fake(boom=True)):
            out, src, _lines, _ = run(OWN, fake)
            self.check(out, src, 'option', 'OWNTOKEN', 'http://own-host:1')

    def test_no_address_answer_keeps_option_address(self):
        out, src, _lines, _ = run(OWN, Fake('OWNTOKEN', url=None))
        self.check(out, src, 'broker', 'OWNTOKEN', 'http://own-host:1')

    def test_fallback_restores_options(self):
        fake = Fake('NEWTOKEN')
        out, _src, _lines, link = run(EMPTY, fake)
        fake.token = None
        link.refresh()
        self.assertEqual((out['assistant_token'], out['assistant_url']), ('', 'http://own-host:1'))

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake('OWNTOKEN'), Fake('BROKERVALUE'), Fake(boom=True)):
            _out, _src, lines, link = run(OWN, fake)
            count = len(lines)
            link.refresh()
            self.assertEqual(len(lines), count)
            for line in lines:
                self.assertRegex(line, r'^assistant (token|address): (broker|option|differs)$')

    def test_real_client_with_nothing_listening(self):
        out = dict(OWN, broker_url='http://127.0.0.1:9')
        src = BL.Lookup(out, lambda line: None).refresh()
        self.assertEqual(src, {'assistant_token': 'option', 'assistant_url': 'option'})


class TestReminderPass(unittest.TestCase):
    def test_wanted(self):
        base = {'reminders_enabled': True}
        self.assertFalse(main.reminders_wanted(base))
        self.assertTrue(main.reminders_wanted(dict(base, assistant_url='u', assistant_token='t')))
        self.assertTrue(main.reminders_wanted(dict(base, broker_url='u', broker_key='k')))
        self.assertFalse(main.reminders_wanted(dict(OWN, reminders_enabled=False)))

    def test_nothing_recorded_without_a_token(self):
        opts = dict(EMPTY)
        link = BL.Lookup(opts, lambda line: None, client=Fake(None))
        with mock.patch.object(main.store, 'open_store') as open_store, mock.patch.object(main.delivery, 'run') as deliver:
            main.send_reminders('/nowhere', opts, link, dt.date(2026, 1, 1))
        open_store.assert_not_called()
        deliver.assert_not_called()

    def test_sends_with_broker_token_and_address(self):
        opts = dict(EMPTY, recipient_personas=['a=b'])
        link = BL.Lookup(opts, lambda line: None, client=Fake('NEWTOKEN'))
        with mock.patch.object(main.store, 'open_store'), mock.patch.object(main.delivery, 'run') as deliver, \
                mock.patch.object(main.delivery, 'send') as send:
            main.send_reminders('/nowhere', opts, link, dt.date(2026, 1, 1))
            deliver.call_args[0][3]('b', 'hello')
        send.assert_called_once_with('http://hub:9', 'NEWTOKEN', 'b', 'hello')


if __name__ == '__main__':
    unittest.main()

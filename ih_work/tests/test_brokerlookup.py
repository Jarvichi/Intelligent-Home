"""Broker-first lookup of the IH Tasks token with compare-first fallback. No live broker is used."""
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import brokerlookup as BL
import main
from tasks_client import TasksError

OWN = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY', 'tasks_api_url': 'http://own-host:1', 'tasks_api_token': 'OWNTOKEN'}
EMPTY = dict(OWN, tasks_api_token='')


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


def run(opts, fake):
    lines = []
    link = BL.LinkedTasksClient(opts, lines.append, client=fake)
    return link, link.refresh(), lines


class TestBrokerLookup(unittest.TestCase):
    def check(self, link, src, source, token, url):
        self.assertEqual((src['token'], link.token, link.url), (source, token, url))

    def test_match_uses_broker(self):
        fake = Fake('OWNTOKEN')
        link, src, _ = run(OWN, fake)
        self.check(link, src, 'broker', 'OWNTOKEN', 'http://hub:9')
        self.assertEqual(fake.asked, ['ih_tasks_api_token'])

    def test_empty_option_uses_broker(self):
        secrets = []
        link = BL.LinkedTasksClient(EMPTY, lambda line: None, client=Fake('NEWTOKEN'), secrets=secrets)
        self.check(link, link.refresh(), 'broker', 'NEWTOKEN', 'http://hub:9')
        self.assertEqual(secrets, ['NEWTOKEN'])

    def test_differs_keeps_option_and_address(self):
        link, src, lines = run(OWN, Fake('NEWTOKEN'))
        self.check(link, src, 'differs', 'OWNTOKEN', 'http://own-host:1')
        self.assertIn('tasks token: differs', lines)

    def test_broker_unset(self):
        fake = Fake('NEWTOKEN')
        link, src, _ = run(dict(OWN, broker_url='', broker_key=''), fake)
        self.check(link, src, 'option', 'OWNTOKEN', 'http://own-host:1')
        self.assertEqual(fake.asked, [])

    def test_broker_off_no_answer_or_raising(self):
        for fake in (Fake(None), Fake(boom=True)):
            link, src, _ = run(OWN, fake)
            self.check(link, src, 'option', 'OWNTOKEN', 'http://own-host:1')

    def test_no_address_answer_keeps_option_address(self):
        link, src, _ = run(OWN, Fake('OWNTOKEN', url=None))
        self.check(link, src, 'broker', 'OWNTOKEN', 'http://own-host:1')

    def test_fallback_restores_options(self):
        fake = Fake('NEWTOKEN')
        link, _, _ = run(EMPTY, fake)
        fake.token = None
        link.refresh()
        self.assertEqual((link.token, link.url), ('', 'http://own-host:1'))
        self.assertFalse(link.configured)

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake('OWNTOKEN'), Fake('BROKERVALUE'), Fake(boom=True)):
            link, _, lines = run(OWN, fake)
            count = len(lines)
            link.refresh()
            self.assertEqual(len(lines), count)
            for line in lines:
                self.assertRegex(line, r'^tasks (token|address): (broker|option|differs)$')

    def test_real_client_with_nothing_listening(self):
        link = BL.LinkedTasksClient(dict(OWN, broker_url='http://127.0.0.1:9'), lambda line: None)
        self.assertEqual(link.refresh(), {'token': 'option', 'url': 'option'})


class TestRequests(unittest.TestCase):
    def test_each_request_asks_again(self):
        seen = []

        def opener(req, timeout=None):
            seen.append((req.full_url, req.get_header('Authorization')))
            return io.BytesIO(b'{"tasks": []}')
        fake = Fake(None)
        link = BL.LinkedTasksClient(EMPTY, lambda line: None, client=fake, opener=opener)
        with self.assertRaises(TasksError):     # broker not up yet: nothing is sent
            link.approved()
        fake.token = 'NEWTOKEN'
        self.assertEqual(link.approved(), [])
        self.assertEqual(seen, [('http://hub:9/tasks?stage=approved', 'Bearer NEWTOKEN')])

    def test_options_are_loaded(self):
        path = os.path.join(tempfile.mkdtemp(), 'options.json')
        with open(path, 'w') as f:
            json.dump(OWN, f)
        o = main.load_options(path, log=lambda *a: None)
        self.assertEqual((o['broker_url'], o['broker_key']), ('http://b:8790', 'MODKEY'))


if __name__ == '__main__':
    unittest.main()

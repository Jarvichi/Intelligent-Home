"""Broker-first lookup with compare-first fallback. No live broker or peer is used."""
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import brokerlookup as BL
import main

OWN = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY',
       'cooking_url': 'http://own-cooking:1', 'cooking_api_token': 'OWNCOOK',
       'groceries_url': 'http://own-groceries:2', 'groceries_api_token': 'OWNGROC'}
EMPTY = dict(OWN, cooking_api_token='', groceries_api_token='')
URLS = {'ih_cooking': 'http://hub:8809', 'ih_lifestyle_groceries': 'http://hub:8801'}
CASES = (('cooking', 'ih_cooking_token', 'OWNCOOK', 'http://own-cooking:1', 'http://hub:8809'),
         ('groceries', 'ih_groceries_token', 'OWNGROC', 'http://own-groceries:2', 'http://hub:8801'))


class Fake:
    def __init__(self, token=None, urls=URLS, boom=False):
        self.token, self.urls, self.boom, self.asked = token, urls, boom, []

    def get_secret(self, name):
        self.asked.append(name)
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return self.token

    def find_addon(self, name):
        return {'url': self.urls[name]} if name in self.urls else None


def run(peer, opts, client):
    lines = []
    link = BL.Lookup(opts, lines.append, client=client)
    return link.pair(peer), lines, link


class TestBrokerLookup(unittest.TestCase):
    def test_match_uses_broker(self):
        for peer, secret, token, _own_url, hub in CASES:
            fake = Fake(token)
            pair, lines, _ = run(peer, OWN, fake)
            self.assertEqual(pair, (hub, token))
            self.assertEqual(fake.asked, [secret])
            self.assertEqual(lines, [peer + ' token: broker', peer + ' address: broker'])

    def test_empty_option_uses_broker(self):
        for peer, _secret, _token, _own_url, hub in CASES:
            self.assertEqual(run(peer, EMPTY, Fake('NEW'))[0], (hub, 'NEW'))

    def test_differs_keeps_option_and_address(self):
        for peer, _secret, token, own_url, _hub in CASES:
            pair, lines, _ = run(peer, OWN, Fake('NEW'))
            self.assertEqual(pair, (own_url, token))
            self.assertIn(peer + ' token: differs', lines)

    def test_broker_unset(self):
        fake = Fake('NEW')
        pair, _lines, _ = run('cooking', dict(OWN, broker_url='', broker_key=''), fake)
        self.assertEqual(pair, ('http://own-cooking:1', 'OWNCOOK'))
        self.assertEqual(fake.asked, [])

    def test_broker_off_no_answer_or_raising(self):
        for fake in (Fake(None), Fake(boom=True)):
            self.assertEqual(run('cooking', OWN, fake)[0], ('http://own-cooking:1', 'OWNCOOK'))

    def test_wrong_port_or_no_address_keeps_option_address(self):
        for urls in ({}, {'ih_lifestyle_groceries': 'http://hub:8802'}, {'ih_lifestyle_groceries': 'http://hub:bad'},
                     {'ih_lifestyle_groceries': None}):
            self.assertEqual(run('groceries', OWN, Fake('OWNGROC', urls))[0], ('http://own-groceries:2', 'OWNGROC'))

    def test_fallback_restores_options(self):
        fake = Fake('NEW')
        _pair, _lines, link = run('cooking', EMPTY, fake)
        fake.token = None
        self.assertEqual(link.pair('cooking'), ('http://own-cooking:1', ''))

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake('OWNCOOK'), Fake('BROKERVALUE'), Fake(boom=True)):
            _pair, lines, link = run('cooking', OWN, fake)
            count = len(lines)
            link.pair('cooking')
            self.assertEqual(len(lines), count)
            for line in lines:
                self.assertRegex(line, r'^cooking (token|address): (broker|option|differs)$')

    def test_real_client_with_nothing_listening(self):
        link = BL.Lookup(dict(OWN, broker_url='http://127.0.0.1:9'), lambda line: None)
        self.assertEqual(link.pair('cooking'), ('http://own-cooking:1', 'OWNCOOK'))


class TestWiring(unittest.TestCase):
    def requests(self, opts, client):
        seen = []

        def opener(req, timeout=None):
            url = req if isinstance(req, str) else req.full_url
            seen.append((url, None if isinstance(req, str) else req.get_header('Authorization')))
            return io.BytesIO(b'{"plan": [], "weeks": [], "due": [], "changes": []}')

        cooking, groceries, ledger = main.peer_clients(opts, BL.Lookup(opts, lambda line: None, client=client))
        cooking.opener = groceries.opener = ledger.opener = opener
        return cooking, groceries, ledger, seen

    def test_clients_use_broker_values(self):
        class Both(Fake):
            def get_secret(self, name):
                return {'ih_cooking_token': 'BC', 'ih_groceries_token': 'BG'}[name]

        cooking, groceries, ledger, seen = self.requests(dict(EMPTY, cooking_url='', groceries_url=''), Both())
        cooking.plan()
        self.assertEqual(ledger.post({}), 'posted')
        groceries.stats()
        self.assertEqual(seen[0], ('http://hub:8809/plan', 'Bearer BC'))
        self.assertEqual(seen[1], ('http://hub:8801/receipts', 'Bearer BG'))
        self.assertEqual(seen[2], ('http://hub:8801/stats/weeks', None))

    def test_clients_without_broker_are_unchanged(self):
        cooking, _groceries, ledger, seen = self.requests(dict(OWN, broker_url=''), Fake('NEW'))
        cooking.plan()
        ledger.post({})
        self.assertEqual(seen, [('http://own-cooking:1/plan', 'Bearer OWNCOOK'),
                                ('http://own-groceries:2/receipts', 'Bearer OWNGROC')])


if __name__ == '__main__':
    unittest.main()

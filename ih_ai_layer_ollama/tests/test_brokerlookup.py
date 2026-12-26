"""Broker-first lookup with compare-first fallback. No live broker is used."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import brokerlookup as BL

SECRETS = [p[0] for p in BL.PAIRS]
OWN = {'broker_url': 'http://b:8790', 'broker_key': 'MODKEY'}
for key, _s, _l, url_key, _a in BL.PAIRS:
    OWN[key] = 'OWN-' + key
    if url_key:
        OWN[url_key] = 'http://own-host:1'


class Fake:
    def __init__(self, values=None, url='http://hub:9', err=None, boom=False):
        self.values, self.url, self.last_error, self.boom = values or {}, url, err, boom

    def get_secret(self, name):
        if self.boom:
            raise RuntimeError('BROKERVALUE')
        return self.values.get(name)

    def find_addon(self, name):
        return {'url': self.url} if self.url else None


def answers(prefix):
    return {p[1]: prefix + p[0] for p in BL.PAIRS}


def run(opts, client):
    lines = []
    o = dict(opts)
    link = BL.Lookup(o, lines.append, client=client)
    return o, link.refresh(), lines, link


class TestBrokerLookup(unittest.TestCase):
    def check(self, out, src, source, values, url_from_broker):
        for key, _s, _l, url_key, _a in BL.PAIRS:
            self.assertEqual(src[key], source)
            self.assertEqual(out[key], values + key)
            if url_key:
                self.assertEqual(out[url_key], 'http://hub:9' if url_from_broker else 'http://own-host:1')

    def test_match_uses_broker(self):
        out, src, lines, _ = run(OWN, Fake(answers('OWN-')))
        self.check(out, src, 'broker', 'OWN-', True)

    def test_empty_option_uses_broker(self):
        out, src, _l, _ = run(dict(OWN, **{k: '' for k in SECRETS}), Fake(answers('NEW-')))
        self.check(out, src, 'broker', 'NEW-', True)

    def test_differs_keeps_option_and_address(self):
        out, src, lines, _ = run(OWN, Fake(answers('NEW-')))
        self.check(out, src, 'differs', 'OWN-', False)
        self.assertTrue(any(l.endswith(': differs') for l in lines))

    def test_not_set_up(self):
        out, src, lines, _ = run(dict(OWN, broker_url='', broker_key=''), Fake(answers('NEW-')))
        self.check(out, src, 'option', 'OWN-', False)
        self.assertTrue(any('broker not set up' in l for l in lines))

    def test_broker_off_or_raising(self):
        for fake in (Fake(err='http_403'), Fake(boom=True)):
            out, src, _l, _ = run(OWN, fake)
            self.check(out, src, 'option', 'OWN-', False)

    def test_no_address_answer_keeps_option_address(self):
        out, _s, _l, _ = run(OWN, Fake(answers('OWN-'), url=None))
        for _k, _s2, _l2, url_key, _a in BL.PAIRS:
            if url_key:
                self.assertEqual(out[url_key], 'http://own-host:1')

    def test_fallback_restores_option_after_broker_value(self):
        fake = Fake(answers('NEW-'))
        out, _s, _l, link = run(dict(OWN, **{k: '' for k in SECRETS}), fake)
        fake.values = {}
        link.refresh()
        for key in SECRETS:
            self.assertEqual(out[key], '')

    def test_no_values_in_logs_and_logged_once(self):
        for fake in (Fake(answers('OWN-')), Fake(answers('BROKERVALUE-')), Fake(boom=True)):
            _o, _s, lines, link = run(OWN, fake)
            n = len(lines)
            link.refresh()
            self.assertEqual(len(lines), n)
            for line in lines:
                for secret in ['OWN-', 'BROKERVALUE', 'MODKEY', 'http://']:
                    self.assertNotIn(secret, line)

    def test_real_client_with_nothing_listening(self):
        lines = []
        o = dict(OWN, broker_url='http://127.0.0.1:9')
        src = BL.Lookup(o, lines.append).refresh()
        self.assertEqual({src[k] for k in SECRETS}, {'option'})


if __name__ == '__main__':
    unittest.main()

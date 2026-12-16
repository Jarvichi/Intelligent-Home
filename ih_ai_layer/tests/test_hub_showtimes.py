"""Showtimes (hub only, no SerpApi) via the ih_data hub: fake servers only, no real network."""
import json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import datahub
from providers.serpapi import SerpApi

HUB = {'ok': True, 'data': {'showings': [{'day': 'Today', 'movie': 'Wicked', 'type': 'Standard', 'times': ['18:00', '20:30']},
                                         {'day': 'Today', 'movie': 'Other', 'type': 'IMAX', 'times': ['19:00']}]}}
SERP = {'showtimes': [{'day': 'Mon', 'movies': [{'name': 'Wicked', 'showing': [{'time': ['10:00'], 'type': 'Standard'}]}]}]}


class R:
    def __init__(s, d): s.d = json.dumps(d).encode()
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def read(s, n=-1): return s.d


def make(hub_reply, calls):
    def op(req, timeout=0):
        url = req.full_url if hasattr(req, 'full_url') else req
        calls.append(url)
        if '/data/showtimes' in url:
            assert req.get_header('Authorization') == 'Bearer tok'
            if isinstance(hub_reply, Exception):
                raise hub_reply
            return R(hub_reply)
        return R(SERP)
    return op


class T(unittest.TestCase):
    def prov(self, hub_reply, hub_on=True):
        calls = []
        op = make(hub_reply, calls)
        d = tempfile.mkdtemp()
        p = SerpApi(SerpApi.make_opts({'name': 'serpapi', 'enabled': True, 'key': 'k', 'settings': {'shadow': False, 'free_tier': True, 'daily_cap': 5}}), d, opener=op)
        p.hub = datahub.Hub('http://hub:8870', 'tok' if hub_on else '', op)
        return p, calls

    def ask(self, p):
        return p.ask({'request_id': 'r', 'capability': 'showtimes', 'text': 'wicked times', 'context': {'cinema': 'Odeon Taunton', 'film': 'Wicked'}})

    def test_hub_answers_without_serpapi(self):
        p, calls = self.prov(HUB)
        r = self.ask(p)
        self.assertTrue(r['ok']); self.assertIn('18:00, 20:30', r['answer']); self.assertNotIn('Other', r['answer']); self.assertEqual(r['source'], 'ih_data')
        self.assertEqual(len(calls), 1); self.assertEqual(p.used_today(), 0); self.assertEqual(p.status()['hub_hits'], 1)

    def test_hub_down_gives_clear_error_no_serpapi(self):
        for bad in (OSError('down'), urllib.error.HTTPError('u', 503, 'x', {}, None), {'ok': False}, {'ok': True, 'data': {'showings': []}}):
            p, calls = self.prov(bad)
            r = self.ask(p)
            self.assertFalse(r['ok']); self.assertIn('IH Data hub', r['answer']); self.assertEqual(p.used_today(), 0)
            self.assertFalse(any('serpapi.com' in c for c in calls))

    def test_hub_unset_clear_error_never_called(self):
        p, calls = self.prov(HUB, hub_on=False)
        r = self.ask(p)
        self.assertFalse(r['ok']); self.assertIn('not set up', r['answer']); self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()

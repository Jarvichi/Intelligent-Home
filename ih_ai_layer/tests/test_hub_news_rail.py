"""News and rail via the ih_data hub provider: fake hub only, no real network."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import datahub, ailayer
from providers.ih_data import IhData, format_news, format_rail

NEWS = {'ok': True, 'data': {'stories': [{'title': 'Storm hits Scotland', 'source': 'bbc', 'link': 'https://www.bbc.co.uk/n/1', 'summary': 'wind'},
                                         {'title': 'Chip maker results', 'source': 'guardian', 'link': 'https://www.theguardian.com/n/2', 'summary': ''}]}}
RAIL = {'ok': True, 'data': {'from': 'KGX', 'to': 'EDB', 'services': [{'scheduled': '2026-12-12T10:30:00', 'expected': '2026-12-12T10:35:00', 'destination': 'Edinburgh', 'platform': '4', 'cancelled': False}]}}


class R:
    def __init__(s, d): s.d = json.dumps(d).encode()
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def read(s, n=-1): return s.d


def hub(reply, calls=None):
    def op(req, timeout=0):
        url = req.full_url
        if calls is not None:
            calls.append(url)
        assert req.get_header('Authorization') == 'Bearer tok'
        if isinstance(reply, Exception):
            raise reply
        return R(NEWS if '/data/news' in url else RAIL if '/data/rail' in url else {'ok': False})
    return datahub.Hub('http://hub:8870', 'tok', op) if reply is not None else datahub.Hub('', '', op)


def prov(h, shadow=False):
    p = IhData(IhData.make_opts({'name': 'ih_data', 'enabled': True, 'settings': {'shadow': shadow}}), tempfile.mkdtemp())
    p.hub = h
    return p


def ask(p, cap, text, ctx=None):
    return p.ask({'text': text, 'capability': cap, 'request_id': 'r1', 'context': ctx or {}})


class T(unittest.TestCase):
    def test_hub_get(self):
        calls = []
        self.assertEqual(hub(NEWS, calls).get('news', {'limit': 3})['stories'][0]['title'], 'Storm hits Scotland')
        self.assertIn('/data/news?limit=3', calls[0])
        self.assertIsNone(hub(OSError('down')).get('news'))
        self.assertIsNone(hub(None).get('news'))
        self.assertIsNone(hub(NEWS).get('../x'))

    def test_news_all_and_topic(self):
        a = ask(prov(hub(NEWS)), 'news', "what's the latest news")
        self.assertTrue(a['ok'])
        self.assertIn('Storm hits Scotland', a['answer'])
        self.assertIn('https://www.bbc.co.uk/n/1', a['answer'])
        a = ask(prov(hub(NEWS)), 'news', 'news about storm')
        self.assertIn('Storm', a['answer'])
        self.assertNotIn('Chip', a['answer'])

    def test_news_no_match_fails_quiet(self):
        a = ask(prov(hub(NEWS)), 'news', 'news about cricket')
        self.assertFalse(a['ok'])
        self.assertEqual(a['why'], 'empty')

    def test_shadow_returns_nothing(self):
        a = ask(prov(hub(NEWS), shadow=True), 'news', 'news')
        self.assertFalse(a['ok'])
        self.assertEqual(a['why'], 'shadow')
        self.assertNotIn('Storm', a['answer'])

    def test_default_is_shadow(self):
        self.assertTrue(IhData.make_opts({'name': 'ih_data', 'enabled': True})['shadow'])

    def test_rail(self):
        calls = []
        a = ask(prov(hub(RAIL, calls)), 'rail', 'trains from kgx to edb')
        self.assertTrue(a['ok'])
        self.assertIn('10:30 (exp 10:35) to Edinburgh, platform 4', a['answer'])
        self.assertIn('from=KGX', calls[0])
        self.assertIn('to=EDB', calls[0])
        a = ask(prov(hub(RAIL)), 'rail', 'next train', {'from': 'kgx', 'to': 'edb'})
        self.assertTrue(a['ok'])

    def test_rail_without_codes(self):
        calls = []
        a = ask(prov(hub(RAIL, calls)), 'rail', 'trains to london')
        self.assertFalse(a['ok'])
        self.assertEqual(calls, [])

    def test_hub_down_or_unset(self):
        self.assertFalse(ask(prov(hub(OSError('x'))), 'news', 'news')['ok'])
        self.assertEqual(ask(prov(hub(None)), 'news', 'news')['why'], 'not_configured')

    def test_formats(self):
        self.assertIsNone(format_news([], 'news'))
        self.assertIsNone(format_rail({'services': []}))

    def test_classify(self):
        self.assertEqual(ailayer.classify('any train from kgx to edb'), 'rail')
        self.assertEqual(ailayer.classify('how do I training my dog'), None)
        self.assertEqual(ailayer.classify('show me the headlines'), 'news')


class Router(unittest.TestCase):
    """Whole router with a fake hub: hub first, web search as fallback."""
    def layer(self, hub_reply, shadow=False, serper=True):
        searched = []

        def op(req, timeout=0):
            url = req.full_url if hasattr(req, 'full_url') else req
            if 'serper' in url or 'google.serper' in url:
                searched.append(url)
                return R({'organic': [{'title': 'T', 'link': 'https://example.org/a', 'snippet': 's'}]})
            return hub(hub_reply).opener(req, timeout)
        provs = [{'name': 'ih_data', 'enabled': True, 'settings': {'shadow': shadow}}]
        L = ailayer.Layer({'shadow': False, 'agent_timeout_s': 20, 'max_tries': 2, 'data_url': 'http://hub:8870', 'data_token': 'tok', 'providers': provs,
                           'provider_keys': {}, 'register_key': 'k' * 20}, tempfile.mkdtemp(), provider_opener=op)
        return L, searched

    def test_news_from_hub(self):
        L, searched = self.layer(NEWS)
        code, r = L.request({'text': 'what is the news today', 'request_id': 'a1'})
        self.assertTrue(r['ok'], r)
        self.assertIn('Storm hits Scotland', r['answer'])
        self.assertEqual(searched, [])

    def test_shadow_falls_back_to_old_path(self):
        L, searched = self.layer(NEWS, shadow=True)
        code, r = L.request({'text': 'what is the news today', 'request_id': 'a2'})
        self.assertNotIn('Storm hits Scotland', json.dumps(r))

    def test_no_provider_enabled(self):
        L, _ = self.layer(NEWS)
        L.providers.clear()
        code, r = L.request({'text': 'show me the headlines', 'request_id': 'a3'})
        self.assertNotIn('Storm hits Scotland', json.dumps(r))


if __name__ == '__main__':
    unittest.main()

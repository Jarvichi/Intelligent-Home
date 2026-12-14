"""Streaming questions via the ih_data hub provider: fake hub only, no real network."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import datahub, ailayer
from providers.ih_data import IhData, streaming_title, format_streaming

HUB = {'ok': True, 'data': {'configured': True, 'stale': False, 'matches': [{'title': 'Inception', 'year': 2010, 'options': [
    {'service': 'Netflix', 'kind': 'subscription'}, {'service': 'BBC iPlayer', 'kind': 'free'},
    {'service': 'Prime Video', 'kind': 'rent', 'price': '3.49 GBP'}, {'service': 'Apple TV', 'kind': 'buy', 'price': '9.99 GBP'}]}]}}


class R:
    def __init__(s, d): s.d = json.dumps(d).encode()
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def read(s, n=-1): return s.d


def prov(reply, calls=None, shadow=False):
    def op(req, timeout=0):
        if calls is not None: calls.append(req.full_url)
        if isinstance(reply, Exception): raise reply
        return R(reply)
    p = IhData(IhData.make_opts({'name': 'ih_data', 'enabled': True, 'settings': {'shadow': shadow}}), tempfile.mkdtemp())
    p.hub = datahub.Hub('http://hub:8870', 'tok', op)
    return p


def ask(p, text, ctx=None):
    return p.ask({'text': text, 'capability': 'streaming', 'request_id': 'r1', 'context': ctx or {}})


class T(unittest.TestCase):
    def test_title(self):
        for q, t in (('Where can we watch Inception?', 'Inception'), ('where can i watch the film The Dark Knight in the UK', 'The Dark Knight'),
                     ('Is Succession on Netflix?', 'Succession'), ('where to watch "Severance" tonight', 'Severance'), ('streaming', None)):
            self.assertEqual(streaming_title(q), t, q)
        self.assertEqual(streaming_title('anything', {'title': 'Up'}), 'Up')

    def test_answer_order_and_request(self):
        calls = []
        a = ask(prov(HUB, calls), 'Where can we watch Inception?')
        self.assertTrue(a['ok'])
        self.assertEqual(a['answer'], 'Inception (2010): included with Netflix, BBC iPlayer; rent or buy on Prime Video (from 3.49 GBP), Apple TV (from 9.99 GBP).')
        self.assertIn('/data/streaming?title=Inception&country=gb', calls[0])

    def test_fails_quiet(self):
        for reply in (OSError('down'), {'ok': False}, {'ok': True, 'data': {'configured': False, 'matches': []}}, {'ok': True, 'data': {'configured': True, 'matches': []}}):
            a = ask(prov(reply), 'where can we watch Inception')
            self.assertFalse(a['ok'], reply)
        self.assertFalse(ask(prov(HUB), 'streaming')['ok'])

    def test_not_available_text_and_stale(self):
        self.assertIn('not on any UK', format_streaming({'matches': [{'title': 'X', 'options': []}]}))
        self.assertIn('Last known', format_streaming(dict(HUB['data'], stale=True)))

    def test_shadow(self):
        self.assertEqual(ask(prov(HUB, shadow=True), 'where can we watch Inception')['why'], 'shadow')

    def test_classify(self):
        for q in ('Where can we watch Inception?', 'where to watch the film Dune', 'is Succession streaming on Netflix'):
            self.assertEqual(ailayer.classify(q), 'streaming', q)
        self.assertEqual(ailayer.classify('what films are showing at the cinema'), 'showtimes')
        self.assertIn('streaming', ailayer.HUB_CAPS)


if __name__ == '__main__':
    unittest.main()

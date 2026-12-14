"""ih_data streaming topic: validation, normalising, sorting, cache, monthly cap, stale, not configured. No network."""
import io, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import streaming as S
from ihlib import db as ihdb

NOW = 1_796_660_000.0
TOK = 'client-token-0123456789'
SHOW = {'itemType': 'show', 'showType': 'movie', 'id': '1', 'imdbId': 'tt1375666', 'title': 'Inception', 'overview': 'A thief ' + 'x' * 400, 'releaseYear': 2010, 'rating': 84,
        'streamingOptions': {'gb': [
            {'service': {'id': 'apple', 'name': 'Apple TV'}, 'type': 'buy', 'link': 'https://tv.apple.com/x', 'quality': 'uhd', 'price': {'amount': '9.99', 'currency': 'GBP', 'formatted': '9.99 GBP'}},
            {'service': {'id': 'prime', 'name': 'Prime Video'}, 'type': 'rent', 'link': 'http://insecure', 'quality': 'hd', 'price': {'amount': '3.49', 'currency': 'GBP', 'formatted': '3.49 GBP'}},
            {'service': {'id': 'netflix', 'name': 'Netflix'}, 'type': 'subscription', 'link': 'https://netflix.com/t', 'quality': 'hd', 'expiresOn': 1798761600},
            {'service': {'id': 'prime', 'name': 'Prime Video'}, 'type': 'addon', 'addon': {'id': 'x', 'name': 'Some Channel'}, 'quality': 'hd'},
            {'service': {'id': 'iplayer', 'name': 'BBC iPlayer'}, 'type': 'free', 'quality': 'hd'},
            {'service': {'name': 'Weird'}, 'type': 'mystery'}, 'junk'],
            'us': [{'service': {'name': 'Hulu'}, 'type': 'subscription'}]}}


class Resp(io.BytesIO):
    headers = {'X-RateLimit-API-Request-Remaining': '950'}
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self): self.reqs, self.reply = [], [SHOW]
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        if isinstance(self.reply, int):
            raise urllib.error.HTTPError(req.full_url, self.reply, 'x', {}, io.BytesIO(b'{}'))
        if isinstance(self.reply, Exception): raise self.reply
        return Resp(json.dumps(self.reply).encode())


class T(unittest.TestCase):
    def make(self, opts=None, path=True):
        self.t, self.op = [NOW], Opener()
        d = tempfile.mkdtemp()
        self.path = os.path.join(d, 'streaming.json')
        o = dict({'clients': ['t:' + TOK], 'rapidapi_key': 'rapid-secret'}, **(opts or {}))
        return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=lambda: self.t[0], streaming_opener=self.op, streaming_cache=self.path)

    def ask(self, h, title='Inception', **kw):
        h._cache.clear()
        return h.get('streaming', dict({'title': title}, **kw), 't')

    def test_validation(self):
        h = self.make()
        for t, c in (('', 'gb'), ('x' * 101, 'gb'), ('a\x00b', 'gb'), ('a\nb', 'gb'), ('Inception', 'xx'), ('Inception', 'gbr'), ('Inception', 'g'), ('Inception', 'http://x')):
            self.assertEqual(self.ask(h, t, country=c)[0], 400, (t, c))
        self.assertEqual(self.op.reqs, [])

    def test_normalised_sorted_and_request(self):
        h = self.make()
        st, b = self.ask(h, ' Inception ')
        d = b['data']
        self.assertEqual((st, d['configured'], d['country'], d['stale'], d['cached'], d['remaining_requests']), (200, True, 'gb', False, False, 950))
        m = d['matches'][0]
        self.assertEqual((m['title'], m['year'], m['type'], m['imdb_id'], m['rating']), ('Inception', 2010, 'movie', 'tt1375666', 84))
        self.assertLessEqual(len(m['overview']), 240)
        self.assertEqual([(o['service'], o['kind']) for o in m['options']], [('Netflix', 'subscription'), ('BBC iPlayer', 'free'), ('Prime Video', 'addon'), ('Prime Video', 'rent'), ('Apple TV', 'buy')])
        o = {x['kind']: x for x in m['options']}
        self.assertEqual((o['addon']['addon_name'], o['rent']['price'], o['rent']['link'], o['buy']['link'], o['subscription']['expires']), ('Some Channel', '3.49 GBP', None, 'https://tv.apple.com/x', '2027-01-01'))
        q = self.op.reqs[0]
        self.assertEqual(q.full_url, 'https://streaming-availability.p.rapidapi.com/shows/search/title?title=Inception&country=gb')
        self.assertEqual((q.get_header('X-rapidapi-key'), q.get_header('X-rapidapi-host')), ('rapid-secret', 'streaming-availability.p.rapidapi.com'))
        self.assertNotIn('rapid-secret', json.dumps(b))
        self.assertNotIn('rapid-secret', open(self.path).read())

    def test_max_five_matches_and_defensive(self):
        h = self.make(); self.op.reply = [dict(SHOW, title='T%d' % i) for i in range(8)] + [{}, 'x', {'title': 'Bare'}]
        self.assertEqual(len(self.ask(h)[1]['data']['matches']), 5)
        h = self.make(); self.op.reply = [{'title': 'Bare'}, {'title': 'B2', 'streamingOptions': 'bad'}, {'title': 'B3', 'releaseYear': 'x'}]
        ms = self.ask(h)[1]['data']['matches']; self.assertEqual([m['options'] for m in ms], [[], [], []])
        h = self.make(); self.op.reply = {'not': 'a list'}
        self.assertEqual(self.ask(h)[1]['data']['matches'], [])

    def test_cache_12h_survives_restart(self):
        h = self.make()
        self.ask(h); self.t[0] += 11 * 3600; st, b = self.ask(h)
        self.assertTrue(b['data']['cached']); self.assertEqual(len(self.op.reqs), 1)
        self.ask(h, 'inception'); self.assertEqual(len(self.op.reqs), 1)      # case-insensitive key
        h2 = H.Hub(h.db, None, {'clients': ['t:' + TOK], 'rapidapi_key': 'k'}, clock=lambda: self.t[0], streaming_opener=self.op, streaming_cache=self.path)
        h2.get('streaming', {'title': 'Inception'}, 't'); self.assertEqual(len(self.op.reqs), 1)
        self.t[0] += 2 * 3600; h._cache.clear(); self.ask(h); self.assertEqual(len(self.op.reqs), 2)

    def test_monthly_cap_serves_stale_then_fails(self):
        h = self.make({'streaming_monthly_cap': 2})
        self.ask(h, 'A'); self.ask(h, 'B')
        self.t[0] += 13 * 3600
        st, b = self.ask(h, 'A'); self.assertEqual((st, b['stale']), (200, True)); self.assertIn('limit', b['data']['notice']); self.assertEqual(len(self.op.reqs), 2)
        self.assertEqual(self.ask(h, 'C')[0], 503)
        self.t[0] += 40 * 86400                                    # next month: calls resume
        self.assertEqual(self.ask(h, 'C')[0], 200)

    def test_errors_serve_stale_and_429_blocks(self):
        h = self.make(); self.ask(h); self.t[0] += 13 * 3600
        for bad in (500, OSError('down'), 403, 429):
            self.op.reply = bad; h.streaming.blocked = (0.0, '')
            st, b = self.ask(h); self.assertEqual((st, b['stale']), (200, True), bad); self.assertIn('last answer', b['data']['notice'])
        n = len(self.op.reqs); self.ask(h); self.assertEqual(len(self.op.reqs), n)       # 429 blocks further calls for an hour
        self.assertEqual(self.ask(h, 'Other')[0], 503)

    def test_not_configured(self):
        h = self.make({'rapidapi_key': ''})
        st, b = self.ask(h)
        self.assertEqual((st, b['data']['configured'], b['data']['matches']), (200, False, [])); self.assertIn('rapidapi_key', b['data']['notice'])
        self.assertEqual(self.op.reqs, [])

    def test_text(self):
        h = self.make(); d = self.ask(h)[1]['data']
        self.assertEqual(S.text(d), 'Inception (2010): on BBC iPlayer, Netflix; rent or buy on Apple TV, Prime Video.\n')


if __name__ == '__main__':
    unittest.main()

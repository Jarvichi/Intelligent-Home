"""ih_data apple_music_search topic: validation, picking, normalising, 3-call flow, cache, monthly cap, stale, partial failure. No network."""
import io, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import apple_music_search as A
from ihlib import db as ihdb

NOW = 1_796_660_000.0
TOK = 'client-token-0123456789'
SEARCH = {'status': 'ok', 'data': {'artists': [
    {'id': '324008615', 'attributes': {'name': 'Emeli Sandé', 'url': 'https://music.apple.com/ru/artist/x/324008615'}},
    {'id': '262836961', 'attributes': {'name': 'Adele', 'url': 'https://music.apple.com/ru/artist/adele/262836961'}},
    {'id': 'bad/../id', 'attributes': {'name': 'Adele'}}, 'junk']}}
DETAIL = {'data': {'artist': {'attributes': {'artistBio': 'Dozens of <i>British</i> artists ' + 'x ' * 400, 'genreNames': ['Pop', 'Soul'], 'origin': 'Tottenham, London, England',
                                               'bornOrFormed': 'May 5, 1988', 'isGroup': False, 'hero': [{'big': 1}]}}}}
def alb(n, d, **kw): return {'id': '1', 'attributes': dict({'name': n, 'releaseDate': d, 'trackCount': '12', 'url': 'https://music.apple.com/gb/album/x/1', 'isSingle': 'False', 'isCompilation': 'False'}, **kw)}
ALBUMS = {'data': {'items': [alb('19', '2008-01-28'), alb('30', '2021-11-19'), alb('Hello', '2015-10-23', isSingle='True'), {'attributes': {}}, 'x'], 'nextOffset': '3'}}


class Resp(io.BytesIO):
    headers = {'X-RateLimit-Requests-Remaining': '90'}
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self): self.reqs, self.fail = [], {}
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        kind = req.full_url.split('/artists/')[1].split('?')[0]
        f = self.fail.get(kind)
        if isinstance(f, int): raise urllib.error.HTTPError(req.full_url, f, 'x', {}, io.BytesIO(b'{}'))
        if isinstance(f, Exception): raise f
        return Resp(json.dumps({'search': SEARCH, 'detail': DETAIL, 'collections': ALBUMS}[kind]).encode())


class T(unittest.TestCase):
    def make(self, opts=None):
        self.t, self.op = [NOW], Opener()
        d = tempfile.mkdtemp()
        self.path = os.path.join(d, 'apple_music.json')
        o = dict({'clients': ['t:' + TOK], 'rapidapi_key': 'rapid-secret'}, **(opts or {}))
        return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=lambda: self.t[0], apple_music_opener=self.op, apple_music_cache=self.path)

    def ask(self, h, q='Adele'):
        h._cache.clear()
        return h.get('apple_music_search', {'q': q}, 't')

    def test_validation(self):
        h = self.make()
        for q in ('', '   ', 'x' * 81, 'a\x00b', 'a\nb'):
            self.assertEqual(self.ask(h, q)[0], 400, q)
        self.assertEqual(self.op.reqs, [])

    def test_three_calls_and_normalised(self):
        h = self.make()
        st, b = self.ask(h, ' Adele ')
        d = b['data']
        self.assertEqual((st, d['configured'], d['stale'], d['cached'], d['remaining_requests'], d['notice']), (200, True, False, False, 90, ''))
        a = d['artist']
        self.assertEqual((a['name'], a['genres'], a['origin'], a['born_or_formed'], a['group']), ('Adele', ['Pop', 'Soul'], 'Tottenham, London, England', 'May 5, 1988', False))
        self.assertNotIn('<', a['bio']); self.assertLessEqual(len(a['bio']), 304); self.assertTrue(a['bio'].startswith('Dozens of British'))
        self.assertEqual([(x['name'], x['kind']) for x in a['albums']], [('30', 'album'), ('Hello', 'single'), ('19', 'album')])
        self.assertEqual([r.full_url.split('/api/v1/artists/')[1] for r in self.op.reqs], [
            'search?query=Adele&limit=5', 'detail?artist_id=262836961&storefront=gb', 'collections?artist_id=262836961&collection=full-albums&storefront=gb&limit=10'])
        q = self.op.reqs[0]
        self.assertEqual((q.get_header('X-rapidapi-key'), q.get_header('X-rapidapi-host')), ('rapid-secret', 'apple-music-scraper.p.rapidapi.com'))
        self.assertNotIn('rapid-secret', json.dumps(b)); self.assertNotIn('rapid-secret', open(self.path).read())
        self.assertEqual(json.load(open(self.path))['used'], 3)

    def test_cache_12h_survives_restart(self):
        h = self.make()
        self.ask(h); self.t[0] += 11 * 3600; st, b = self.ask(h)
        self.assertTrue(b['data']['cached']); self.assertEqual(len(self.op.reqs), 3)
        self.ask(h, 'adele'); self.assertEqual(len(self.op.reqs), 3)
        h2 = H.Hub(h.db, None, {'clients': ['t:' + TOK], 'rapidapi_key': 'k'}, clock=lambda: self.t[0], apple_music_opener=self.op, apple_music_cache=self.path)
        h2.get('apple_music_search', {'q': 'Adele'}, 't'); self.assertEqual(len(self.op.reqs), 3)
        self.t[0] += 2 * 3600; self.ask(h); self.assertEqual(len(self.op.reqs), 6)

    def test_monthly_cap_counts_every_call(self):
        h = self.make({'apple_music_monthly_cap': 4})
        self.ask(h, 'A')                                                   # 3 calls
        st, b = self.ask(h, 'B')                                           # search only (4th); no room for detail and albums
        self.assertEqual((st, len(self.op.reqs), b['data']['notice'] != ''), (200, 4, True))
        self.assertEqual(b['data']['artist']['albums'], [])
        self.assertEqual(self.ask(h, 'C')[0], 503)                         # cap used up, nothing kept
        self.assertEqual(len(self.op.reqs), 4)
        self.t[0] += 13 * 3600
        st, b = self.ask(h, 'A'); self.assertEqual((st, b['stale']), (200, True)); self.assertIn('limit', b['data']['notice'])
        self.t[0] += 40 * 86400
        self.assertEqual(self.ask(h, 'C')[0], 200)

    def test_partial_failure_not_cached(self):
        h = self.make(); self.op.fail['collections'] = 500
        st, b = self.ask(h); self.assertEqual(st, 200); self.assertTrue(b['data']['notice']); self.assertEqual(b['data']['artist']['albums'], [])
        self.assertEqual(b['data']['artist']['name'], 'Adele')
        self.op.fail = {}; self.ask(h); self.assertEqual(len(self.op.reqs), 6)

    def test_errors_serve_stale_and_429_blocks(self):
        h = self.make(); self.ask(h); self.t[0] += 13 * 3600
        for bad in (500, OSError('down'), 403, 429):
            self.op.fail = {'search': bad}; h.apple_music.blocked = (0.0, '')
            st, b = self.ask(h); self.assertEqual((st, b['stale']), (200, True), bad); self.assertIn('last answer', b['data']['notice'])
        n = len(self.op.reqs); self.ask(h); self.assertEqual(len(self.op.reqs), n)
        self.assertEqual(self.ask(h, 'Other')[0], 503)

    def test_not_found_and_defensive(self):
        h = self.make(); orig = A.pick_artist
        self.assertIsNone(orig({'data': {'artists': []}}, 'x')); self.assertIsNone(orig('junk', 'x')); self.assertIsNone(orig({'data': 'x'}, 'x'))
        self.assertEqual(orig(SEARCH, 'Emeli Sandé')['id'], '324008615')
        self.assertEqual(A.normalise_albums('x'), []); self.assertEqual(A.normalise_detail(None)['genres'], [])

    def test_not_configured(self):
        h = self.make({'rapidapi_key': ''})
        st, b = self.ask(h)
        self.assertEqual((st, b['data']['configured'], b['data']['artist']), (200, False, None)); self.assertIn('rapidapi_key', b['data']['notice'])
        self.assertEqual(self.op.reqs, [])

    def test_text(self):
        h = self.make(); d = self.ask(h)[1]['data']
        t = A.text(d)
        self.assertTrue(t.startswith('Adele (Pop, Tottenham, London, England). Dozens of British')); self.assertIn('Latest: 30 (2021); Hello (2015); 19 (2008).', t)
        self.assertEqual(A.text({'q': 'x', 'configured': True, 'artist': None}), 'No artist found for x.\n')


if __name__ == '__main__':
    unittest.main()

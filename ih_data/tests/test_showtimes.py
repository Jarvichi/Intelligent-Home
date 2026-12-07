"""ih_data showtimes topic: fake SerpApi server (no network), parse, date filter, cache, cap, stale flag, key never leaks."""
import http.server, json, os, sys, tempfile, threading, unittest, urllib.parse, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import showtimes as S
from ihlib import db as ihdb

NOW = 1_796_660_000.0        # 2026-12-07 ~16:13 UTC (a Monday)
KEY = 'FAKE-KEY-NOT-REAL-123'
RESP = {'showtimes': [
    {'day': 'Today', 'movies': [{'name': 'Big Film', 'showing': [{'time': ['18:00', '20:30'], 'type': 'Standard'}]},
                                {'name': 'Small Film', 'showing': [{'time': ['19:00'], 'type': 'IMAX'}]}]},
    {'day': 'Tomorrow', 'movies': [{'name': 'Big Film', 'showing': [{'time': ['17:00']}]}]},
    {'day': 'Thu, Dec 10', 'movies': [{'name': 'Big Film', 'showing': [{'time': ['15:00'], 'type': '3D'}]}]},
    'junk']}


class Fake:
    def __init__(self):
        self.seen, self.fail, self.body = [], False, RESP
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                fake.seen.append(self.path)
                if fake.fail:
                    self.send_response(500)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                b = json.dumps(fake.body).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def opener(self):
        def op(req, timeout=5):
            u = urllib.parse.urlparse(req.full_url)
            assert u.hostname == 'serpapi.com'
            req.full_url = 'http://127.0.0.1:%d%s?%s' % (self.port, u.path, u.query)
            return urllib.request.build_opener().open(req, timeout=timeout)
        return op


class Clock:
    t = NOW

    def __call__(self):
        return self.t


class TShowtimes(unittest.TestCase):
    def make(self, key=KEY, **opts):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake, self.clock = Fake(), Clock()
        self.clock.t = NOW
        self.addCleanup(self.fake.srv.shutdown)
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)
        self.addCleanup(self.db.close)
        self.cache = os.path.join(self.tmp.name, 'showtimes.json')
        self.opts = dict({'clients': [], 'serpapi_key': key}, **opts)
        self.hub = H.Hub(self.db, None, self.opts, clock=self.clock, showtimes_opener=self.fake.opener(), showtimes_cache=self.cache)

    def get(self, **p):
        return self.hub.get('showtimes', p, 'a')

    def test_listing_and_film_filter(self):
        self.make()
        code, b = self.get(cinema='Some Cinema', film='big')
        d = b['data']
        self.assertEqual(code, 200)
        self.assertEqual([r['movie'] for r in d['showings']], ['Big Film'] * 3)
        self.assertEqual(d['showings'][0]['times'], ['18:00', '20:30'])
        self.assertFalse(d['stale'])
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.fake.seen[0]).query)
        self.assertEqual(q['q'], ['big showtimes Some Cinema'])
        self.assertEqual(q['gl'], ['uk'])

    def test_date_filter_uses_one_call(self):
        self.make()
        today = self.get(cinema='C', date='2026-12-07')[1]['data']['showings']
        self.assertEqual({r['movie'] for r in today}, {'Big Film', 'Small Film'})
        self.assertEqual([r['times'] for r in self.get(cinema='C', date='2026-12-08')[1]['data']['showings']], [['17:00']])
        self.assertEqual([r['type'] for r in self.get(cinema='C', date='2026-12-10')[1]['data']['showings']], ['3D'])
        d = self.get(cinema='C', date='2026-12-20')[1]['data']
        self.assertEqual((d['showings'], d['notice']), ([], 'No showtimes found.'))
        self.assertEqual(len(self.fake.seen), 1)

    def test_bad_params_and_no_key(self):
        self.make()
        self.assertEqual(self.get()[0], 400)
        self.assertEqual(self.get(cinema='C', date='tomorrow')[0], 400)
        self.assertEqual(len(self.fake.seen), 0)
        self.make(key='')
        self.assertEqual(self.get(cinema='C')[0], 503)
        self.assertEqual(len(self.fake.seen), 0)

    def test_default_cinema_option(self):
        self.make(showtimes_default_cinema='Default Place')
        self.assertEqual(self.get()[0], 200)
        self.assertIn('Default+Place', self.fake.seen[0])

    def test_strong_cache_and_restart(self):
        self.make()
        self.get(cinema='C')
        self.clock.t += 3600
        self.get(cinema='C')
        self.assertEqual(len(self.fake.seen), 1)
        again = H.Hub(self.db, None, self.opts, clock=self.clock, showtimes_opener=self.fake.opener(), showtimes_cache=self.cache)     # restart: cache from disk
        again.get('showtimes', {'cinema': 'C'}, 'a')
        self.assertEqual(len(self.fake.seen), 1)
        self.clock.t += 12 * 3600
        self.get(cinema='C')
        self.assertEqual(len(self.fake.seen), 2)

    def test_failure_serves_stale_then_503(self):
        self.make()
        self.get(cinema='C')
        self.fake.fail = True
        self.clock.t += 13 * 3600
        code, b = self.get(cinema='C')
        self.assertEqual((code, b['data']['stale']), (200, True))
        self.assertIn('older listing', b['data']['notice'])
        self.clock.t += S.STALE_KEEP_S
        self.assertEqual(self.get(cinema='C')[0], 503)

    def test_never_fetched_and_failing_is_503(self):
        self.make()
        self.fake.fail = True
        self.assertEqual(self.get(cinema='C')[0], 503)

    def test_daily_cap_serves_stale_and_resets(self):
        self.make(showtimes_daily_cap=2, showtimes_cache_h=1)
        for c in ('A', 'B'):
            self.assertEqual(self.get(cinema=c)[0], 200)
        self.assertEqual(self.get(cinema='C')[0], 503)              # cap reached, nothing cached for C
        self.assertEqual(len(self.fake.seen), 2)
        self.clock.t += 2 * 3600                                     # A expired but cap still holds: stale
        code, b = self.get(cinema='A')
        self.assertEqual((code, b['data']['stale']), (200, True))
        self.assertEqual(len(self.fake.seen), 2)
        self.clock.t += 24 * 3600                                    # next day: a live call again
        self.assertFalse(self.get(cinema='A')[1]['data']['stale'])
        self.assertEqual(len(self.fake.seen), 3)

    def test_empty_answer_not_cached(self):
        self.make()
        self.fake.body = {'organic_results': []}
        d = self.get(cinema='C')[1]['data']
        self.assertEqual(d['showings'], [])
        self.fake.body = RESP
        self.clock.t += 60
        self.hub._cache.clear()
        self.assertTrue(self.get(cinema='C')[1]['data']['showings'])
        self.assertEqual(len(self.fake.seen), 2)

    def test_key_never_stored_or_returned(self):
        self.make()
        code, b = self.get(cinema='C')
        self.assertNotIn(KEY, json.dumps(b))
        with open(self.cache) as f:
            self.assertNotIn(KEY, f.read())
        self.assertNotIn(KEY, json.dumps(self.db.query('SELECT body FROM last_good')))

    def test_text_and_listing(self):
        self.make()
        b = self.get(cinema='C', film='small')[1]
        self.assertIn('Today: Small Film (IMAX): 19:00', self.hub.text('showtimes', b))
        self.assertIn('showtimes', [t['topic'] for t in self.hub.topics()])


if __name__ == '__main__':
    unittest.main()

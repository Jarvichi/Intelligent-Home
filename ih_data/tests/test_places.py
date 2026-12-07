"""ih_data places and route topics: fake Nominatim/OSRM server (no network), fallbacks, 1.1 s gap, User-Agent, cache, stale, estimate."""
import http.server, json, os, sys, tempfile, threading, unittest, urllib.parse, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import places as P
from ihlib import db as ihdb

NOW = 1_796_660_000.0
KNOWN = {'ex1 1aa': ('51.5', '-3.0', 'Example Town'), 'town centre': ('51.6', '-3.1', 'Town Centre'), 'ab1 2cd': ('52.0', '-2.0', 'Other Place'), 'high st, town': ('51.7', '-3.2', 'High St')}


class Fake:
    def __init__(self):
        self.seen, self.fail, self.empty_routes = [], False, False
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                fake.seen.append((self.path, self.headers.get('User-Agent')))
                u = urllib.parse.urlparse(self.path)
                q = urllib.parse.parse_qs(u.query)
                if fake.fail:
                    code, body = 500, b''
                elif u.path == '/search':
                    k = KNOWN.get(q['q'][0].lower())
                    body = json.dumps([{'lat': k[0], 'lon': k[1], 'display_name': k[2]}] if k else []).encode()
                    code = 200
                elif u.path.startswith('/route/v1/driving/'):
                    body = json.dumps({'routes': [] if fake.empty_routes else [{'distance': 12345.0, 'duration': 1260.0}]}).encode()
                    code = 200
                else:
                    code, body = 404, b''
                self.send_response(code)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def opener(self):
        def op(req, timeout=5):
            u = urllib.parse.urlparse(req.full_url)
            assert u.hostname in ('nominatim.openstreetmap.org', 'router.project-osrm.org'), u.hostname
            req.full_url = 'http://127.0.0.1:%d%s%s?%s' % (self.port, u.path, ';' + u.params if u.params else '', u.query)
            return urllib.request.build_opener().open(req, timeout=timeout)
        return op


class Clock:
    t = NOW

    def __call__(self):
        return self.t


class TPlaces(unittest.TestCase):
    def make(self, **opts):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake, self.clock, self.slept = Fake(), Clock(), []
        self.clock.t = NOW
        self.addCleanup(self.fake.srv.shutdown)
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)
        self.addCleanup(self.db.close)
        self.cache = os.path.join(self.tmp.name, 'places.json')
        self.opts = dict({'clients': []}, **opts)
        self.mk = lambda: H.Hub(self.db, None, self.opts, clock=self.clock, places_opener=self.fake.opener(), places_cache=self.cache, places_sleep=self.slept.append)
        self.hub = self.mk()

    def get(self, topic, **p):
        return self.hub.get(topic, p, 'a')

    def geo_calls(self):
        return [p for p, _ in self.fake.seen if p.startswith('/search')]

    def test_geocode_full_string(self):
        self.make()
        code, b = self.get('places', q='Town Centre')
        d = b['data']
        self.assertEqual((code, d['found'], d['lat'], d['lon'], d['matched']), (200, True, 51.6, -3.1, 'Town Centre'))
        self.assertIn('countrycodes=gb', self.geo_calls()[0])

    def test_fallback_postcode_then_dropped_parts(self):
        self.make()
        d = self.get('places', q='Some Venue, 1 High St, EX1 1AA')[1]['data']
        self.assertEqual((d['found'], d['matched'], d['lat']), (True, 'EX1 1AA', 51.5))
        d = self.get('places', q='Venue Name, High St, Town')[1]['data']
        self.assertEqual((d['found'], d['matched']), (True, 'High St, Town'))
        self.assertEqual(P.tries('A, B, C, D'), ['A, B, C, D', 'B, C, D', 'C, D'])

    def test_not_found_is_ok_and_cached(self):
        self.make()
        d = self.get('places', q='Nowhere At All')[1]['data']
        self.assertEqual((d['found'], d['notice']), (False, 'Place not found.'))
        n = len(self.fake.seen)
        self.hub._cache.clear()
        self.assertFalse(self.get('places', q='nowhere at all')[1]['data']['found'])
        self.assertEqual(len(self.fake.seen), n)

    def test_bad_params(self):
        self.make()
        self.assertEqual(self.get('places')[0], 400)
        self.assertEqual(self.get('places', q='x' * 201)[0], 400)
        self.assertEqual(self.get('route', **{'from': '51,-3'})[0], 400)
        self.assertEqual(self.get('route', **{'from': '99,-3', 'to': '51,-3'})[0], 400)
        self.assertEqual(self.get('route', **{'from': 'Nowhere', 'to': '51,-3'})[0], 400)
        self.assertEqual(len(self.fake.seen), 1)       # only the unknown single-word place went out

    def test_user_agent_default_and_option(self):
        self.make()
        self.get('places', q='Town Centre')
        self.assertEqual(self.fake.seen[0][1], P.DEFAULT_UA)
        self.assertNotIn('@', P.DEFAULT_UA)
        self.make(places_user_agent='MyHome/1 (contact: me@example.invalid)')
        self.get('places', q='Town Centre')
        self.assertEqual(self.fake.seen[0][1], 'MyHome/1 (contact: me@example.invalid)')

    def test_rate_gap_between_outside_calls(self):
        self.make()
        self.get('places', q='A, B, EX1 1AA')       # full string (miss), postcode (hit): two calls
        self.assertEqual(len(self.geo_calls()), 2)
        self.assertEqual(len(self.slept), 1)
        self.assertTrue(0 < self.slept[0] <= P.MIN_GAP_S)     # the fake clock does not move: the whole gap is waited

    def test_cache_survives_restart_and_expires(self):
        self.make()
        self.get('places', q='Town Centre')
        self.hub = self.mk()
        self.clock.t += 80 * 86400
        self.get('places', q='Town Centre')
        self.assertEqual(len(self.geo_calls()), 1)
        self.clock.t += 20 * 86400
        self.get('places', q='Town Centre')
        self.assertEqual(len(self.geo_calls()), 2)

    def test_geocoder_down_serves_stale_then_503(self):
        self.make()
        self.assertEqual(self.get('places', q='Town Centre')[0], 200)
        self.fake.fail = True
        self.clock.t += 100 * 86400
        code, b = self.get('places', q='Town Centre')
        self.assertEqual((code, b['data']['stale'], b['data']['found']), (200, True, True))
        self.assertEqual(self.get('places', q='Never Seen')[0], 503)

    def test_route_coordinates_and_cache(self):
        self.make()
        code, b = self.get('route', **{'from': '51.5,-3.0', 'to': '52.0,-2.0'})
        d = b['data']
        self.assertEqual((code, d['km'], d['minutes'], d['estimate'], d['stale']), (200, 12.35, 21.0, False, False))
        path = [p for p, _ in self.fake.seen if p.startswith('/route')][0]
        self.assertIn('/driving/-3.000000,51.500000;-2.000000,52.000000', path)
        self.hub._cache.clear()
        self.get('route', **{'from': '51.5,-3.0', 'to': '52.0,-2.0'})
        self.assertEqual(len([1 for p, _ in self.fake.seen if p.startswith('/route')]), 1)

    def test_route_from_places(self):
        self.make()
        d = self.get('route', **{'from': 'EX1 1AA', 'to': 'Town Centre'})[1]['data']
        self.assertEqual((d['from_ll'], d['to_ll'], d['km']), ([51.5, -3.0], [51.6, -3.1], 12.35))
        self.assertIn('about 21 min', self.hub.text('route', {'ok': True, 'data': d}))

    def test_route_down_estimate_and_stale_cache(self):
        self.make()
        self.fake.fail = True
        code, b = self.get('route', **{'from': '51.5,-3.0', 'to': '52.0,-2.0'})
        d = b['data']
        self.assertEqual((code, d['estimate'], d['stale']), (200, True, True))
        self.assertGreater(d['km'], 100)
        self.fake.fail = False
        self.hub._cache.clear()
        self.assertFalse(self.get('route', **{'from': '51.5,-3.0', 'to': '52.0,-2.0'})[1]['data']['estimate'])    # estimate was not cached
        self.fake.fail = True
        self.clock.t += 40 * 86400
        d = self.get('route', **{'from': '51.5,-3.0', 'to': '52.0,-2.0'})[1]['data']
        self.assertEqual((d['estimate'], d['stale'], d['km']), (False, True, 12.35))

    def test_osrm_url_must_be_https_and_listing(self):
        self.make(osrm_url='http://insecure.example')
        self.assertEqual(self.hub.geo.osrm, P.DEFAULT_OSRM)
        self.assertTrue({'places', 'route'} <= {t['topic'] for t in self.hub.topics()})


if __name__ == '__main__':
    unittest.main()

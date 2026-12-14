"""ih_data flights topic: callsign handling, OpenSky parsing, cache sharing, 429 back-off, stale, daily cap, not found. No network."""
import io, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import flights as F
from ihlib import db as ihdb

NOW = 1_796_660_000.0
TOK = 'client-token-0123456789'
#          icao24   callsign   country   tpos  contact lon     lat     baro   ground vel   track  vrate sens geo
ROWS = [['a1', 'BAW123  ', 'United Kingdom', NOW - 5, NOW - 3, -0.4543, 51.47, 10000.0, False, 230.0, 271.4, 0, None, 10350.0, '1000', False, 0],
        ['a2', 'BAW123  ', 'United Kingdom', NOW - 90, NOW - 80, -0.45, 51.47, 0.0, True, 0.0, 90.0, 0, None, None, None, False, 0],
        ['b1', 'EZY12AB ', 'United Kingdom', NOW - 5, NOW - 4, 2.0, 49.0, 9000.0, False, 200.0, 10.0, 0, None, None, None, False, 0],
        ['c1', '        ', 'France', None, NOW, None, None, None, True, None, None, 0, None, None, None, False, 0]]


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self): self.reqs, self.fail, self.rows = [], None, ROWS
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        if isinstance(self.fail, int):
            raise urllib.error.HTTPError(req.full_url, self.fail, 'x', {'X-Rate-Limit-Retry-After-Seconds': '600'}, None)
        if self.fail: raise OSError('down')
        return Resp(json.dumps({'time': int(NOW), 'states': self.rows}).encode())


class T(unittest.TestCase):
    def make(self, opts=None):
        self.t, self.op = [NOW], Opener()
        d = tempfile.mkdtemp()
        return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, dict({'clients': ['t:' + TOK]}, **(opts or {})), clock=lambda: self.t[0], flights_opener=self.op)

    def test_normalise(self):
        for raw, want in (('baw123', 'BAW123'), ('BA 123', 'BAW123'), ('ba-0123', 'BAW123'), ('U21234', 'EZY1234'), ('EZY12AB', 'EZY12AB'), ('RYR9', 'RYR9'), ('ZZ123', 'ZZ123')):
            self.assertEqual(F.normalise(raw), want, raw)
        for bad in ('', 'B', 'AB', 'BAW123456789', 'BAW/123', 'BA123?x=1', None, 'http://x'):
            with self.assertRaises(ValueError): F.normalise(bad)

    def test_found_airborne_prefers_air_row(self):
        h = self.make()
        st, b = h.get('flights', {'callsign': 'BA123'}, 't')
        d = b['data']
        self.assertEqual((st, d['found'], d['state'], d['airborne'], d['callsign'], d['source'], d['stale']), (200, True, 'airborne', True, 'BAW123', 'opensky', False))
        self.assertEqual((d['lat'], d['lon'], d['altitude_m'], d['speed_kmh'], d['heading_deg']), (51.47, -0.4543, 10350, 828, 271))
        self.assertTrue(d['last_contact'].endswith('Z'))
        self.assertIn('no schedule', d['note'])
        self.assertEqual(len(self.op.reqs), 1)
        self.assertEqual(self.op.reqs[0].full_url, 'https://opensky-network.org/api/states/all')   # fixed host, nothing from the caller

    def test_ground_and_not_found(self):
        h = self.make()
        self.op.rows = [ROWS[1]]
        d = h.get('flights', {'callsign': 'BAW123'}, 't')[1]['data']
        self.assertEqual((d['state'], d['airborne']), ('ground', False))
        st, b = h.get('flights', {'callsign': 'VIR999'}, 't')
        d = b['data']
        self.assertEqual((st, d['found'], d['state']), (200, False, 'not_found'))
        self.assertIn('no schedules', d['note'])
        self.assertEqual(len(self.op.reqs), 1)        # one snapshot shared by every callsign

    def test_bad_input_400_and_no_call(self):
        h = self.make()
        for p in ({}, {'callsign': 'x'}, {'callsign': 'A/B/C/D'}):
            self.assertEqual(h.get('flights', p, 't')[0], 400)
        self.assertEqual(self.op.reqs, [])

    def test_snapshot_cache_and_refresh(self):
        h = self.make()
        h.get('flights', {'callsign': 'BAW123'}, 't'); self.t[0] += 40
        h.get('flights', {'callsign': 'EZY12AB'}, 't')
        self.assertEqual(len(self.op.reqs), 1)
        self.t[0] += 30
        h.get('flights', {'callsign': 'EZY12AB'}, 't')
        self.assertEqual(len(self.op.reqs), 2)

    def test_429_backs_off_and_serves_stale(self):
        h = self.make()
        h.get('flights', {'callsign': 'BAW123'}, 't')
        self.t[0] += 100; self.op.fail = 429
        st, b = h.get('flights', {'callsign': 'BAW123'}, 't')
        self.assertEqual((st, b['stale'], b['data']['stale'], b['data']['found']), (200, True, True, True))
        self.assertIn('rate limiting', b['data']['notice'])
        n = len(self.op.reqs)
        self.t[0] += 100
        h.get('flights', {'callsign': 'BAW123'}, 't')
        self.assertEqual(len(self.op.reqs), n)         # blocked for 600 s, no new call
        self.t[0] += 600; self.op.fail = None
        self.assertFalse(h.get('flights', {'callsign': 'BAW123'}, 't')[1]['data']['stale'])

    def test_down_without_snapshot_is_503_and_old_snapshot_expires(self):
        h = self.make()
        self.op.fail = True
        self.assertEqual(h.get('flights', {'callsign': 'BAW123'}, 't')[0], 503)
        self.op.fail = None
        h.get('flights', {'callsign': 'BAW123'}, 't')
        self.op.fail = True; self.t[0] += 120
        self.assertTrue(h.get('flights', {'callsign': 'BAW123'}, 't')[1]['data']['stale'])
        self.t[0] += F.STALE_MAX_S + 1
        self.assertEqual(h.get('flights', {'callsign': 'BAW123'}, 't')[0], 503)

    def test_daily_cap(self):
        h = self.make({'opensky_daily_cap': 2, 'opensky_min_interval_s': 10})
        for _ in range(4):
            h.get('flights', {'callsign': 'BAW123'}, 't'); self.t[0] += 60
        self.assertEqual(len(self.op.reqs), 2)
        d = h.get('flights', {'callsign': 'BAW123'}, 't')[1]['data']
        self.assertTrue(d['stale']); self.assertIn('limit', d['notice'])
        self.t[0] += 86400
        self.assertFalse(h.get('flights', {'callsign': 'BAW123'}, 't')[1]['data']['stale'])

    def test_text_and_listing(self):
        h = self.make()
        st, b = h.get('flights', {'callsign': 'BAW123'}, 't')
        self.assertIn('BAW123 is airborne', F.text(b['data']))
        self.assertIn('flights', [t['topic'] for t in h.topics()])


if __name__ == '__main__':
    unittest.main()

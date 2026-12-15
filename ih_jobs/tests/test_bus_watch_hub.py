"""bus_watch reads bus positions only from the ih_data hub (/data/bus); the own BODS poller is gone. A real local HTTP server plays the hub; fictional stops and numbers."""
import datetime as dt
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.http
import jobsdb
from plugins import bus_watch as B
import test_bus_watch_return as T

UTC = dt.timezone.utc
BASE = dt.datetime(2026, 11, 9, 15, 0, tzinfo=UTC)   # Monday, return rule 15:20 at town_stop (code S3)
TOKEN = 'test-token-0123456789'


class Hub:
    def __init__(self):
        self.status, self.doc, self.requests, self.auth = 200, None, [], []
        hub = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                hub.requests.append(self.path)
                hub.auth.append(self.headers.get('Authorization'))
                body = json.dumps(hub.doc).encode()
                self.send_response(hub.status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.srv = HTTPServer(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def hub_row(veh='X-1', lat=51.004, now=BASE, direction='outbound', **over):
    r = {'vehicle': veh, 'journey_code': 'JC-%s' % veh, 'direction': direction, 'origin': 'A', 'destination': 'B', 'lat': lat, 'lon': -3.0,
         'recorded_at': now.isoformat(), 'age_min': 0.0, 'stale': False, 'distance_km': 1.8, 'eta_method': 'route', 'rem_km': 1.8, 'off_route_km': 0.0, 'eta_min': 99}
    r.update(over)
    return r


def doc(rows, live=True):
    return {'ok': True, 'data': {'route': '99', 'stop': '', 'buses': rows, 'live': live, 'window_open': True, 'updated_at': BASE.isoformat()}}


class Http(T.FakeHttp):
    """Vehicle pages from the fake; /data/ URLs go over the real network client to the local hub."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.real = ihlib.http.Http()

    def get_json(self, url, headers=None, timeout=20, min_interval=0.0):
        return self.real.get_json(url, headers, timeout, min_interval)


class TestHub(unittest.TestCase):
    def setUp(self):
        self.hub = Hub()
        self.addCleanup(self.hub.close)
        self.addCleanup(jobsdb.close_all)
        self.dir = tempfile.mkdtemp()

    def ctx(self, http, url=None, token=TOKEN, now=BASE, dry=False, **over):
        c = T.Ctx(self.dir, T.base_settings(**over), now, http, dry)
        c.opts['data_url'] = self.hub.url if url is None else url
        c.opts['data_token'] = token
        return c

    def shadow(self):
        p = os.path.join(self.dir, 'shadow.jsonl')
        return [json.loads(l) for l in open(p).read().splitlines()] if os.path.exists(p) else []

    def test_shadow_copied_to_share_dir(self):
        self.hub.doc = doc([hub_row()])
        share = os.path.join(tempfile.mkdtemp(), 'bus_watch')
        c = self.ctx(Http(), share_dir=share)
        B.run(c)
        self.assertTrue(self.shadow())
        with open(os.path.join(share, 'shadow.jsonl')) as f:
            self.assertEqual(f.read(), open(os.path.join(self.dir, 'shadow.jsonl')).read())

    def test_no_share_copy_when_dir_empty_or_unwritable(self):
        self.hub.doc = doc([hub_row()])
        c = self.ctx(Http(), share_dir='/proc/nope/bus_watch')
        B.run(c)   # failure to copy must not break tracking
        self.assertTrue(self.shadow())

    def test_hub_used_first_no_bods_call(self):
        self.hub.doc = doc([hub_row(), hub_row('X-2', direction='inbound')])
        h = Http()
        c = self.ctx(h)
        s = c.settings
        buses = B.hub_buses(c, s, 'S3')
        self.assertEqual(h.feed_calls, 0)
        self.assertEqual(self.hub.auth, ['Bearer ' + TOKEN])
        self.assertIn('all=1', self.hub.requests[0])
        self.assertIn('route=99', self.hub.requests[0])
        self.assertIn('stop=S3', self.hub.requests[0])
        self.assertEqual((buses[0]['veh'], buses[0]['code'], buses[0]['dir']), ('X-1', 'JC-X-1', 'outbound'))
        self.assertEqual(buses[0]['rec'], BASE)

    def test_run_tracks_from_hub_with_route_label_and_all_row(self):
        self.hub.doc = doc([hub_row(), hub_row('X-2', lat=51.1), hub_row('X-3', direction='inbound')])
        h = Http([T.bus_at(51.0, BASE, 'FAKE-1')])   # the fake feed would show another bus: must not be asked
        c = self.ctx(h)
        B.run(c)
        self.assertEqual(h.feed_calls, 0)
        rows = self.shadow()
        allrow = [r for r in rows if r['kind'] == 'all'][0]
        self.assertEqual({b[0] for b in allrow['buses']}, {'X-1', 'X-2'})   # every bus of the line in the followed direction (all=1)
        poll = [r for r in rows if r['kind'] == 'poll'][0]
        self.assertEqual((poll['veh'], poll['rem_km'], poll['route']), ('X-1', 1.8, 'stops'))
        self.assertEqual(poll['eta_min'], round(1.8 * 1.25 / 35 * 60, 1))   # the plugin's own speed and factor, not the hub's eta_min

    def test_hub_route_used_even_when_plugin_has_no_route_stops(self):
        self.hub.doc = doc([hub_row(rem_km=3.0)])
        c = self.ctx(Http(), return_route_stops=[])
        cand = B.candidates(B.journey_settings(dict(c.settings, return_route_stops=[{'code': 'S3', 'lat': 51.02, 'lon': -3.0, 'name': 'x'}]), 'return'), 'town_stop',
                            B.hub_buses(c, c.settings, 'S3'), BASE)
        self.assertEqual((cand[0]['rem_km'], cand[0]['eta_method']), (3.0, 'route'))

    def test_passed_or_off_route_is_skipped_and_straight_line_is_recomputed(self):
        c = self.ctx(Http())
        s = B.journey_settings(c.settings, 'return')
        self.hub.doc = doc([hub_row(eta_method='passed_or_off_route', rem_km=None)])
        self.assertEqual(B.candidates(s, 'town_stop', B.hub_buses(c, c.settings, 'S3'), BASE), [])
        self.hub.doc = doc([hub_row(eta_method='straight_line', rem_km=None, eta_min=1.0)])
        cand = B.candidates(s, 'town_stop', B.hub_buses(c, c.settings, 'S3'), BASE)
        self.assertIsNone(cand[0]['eta_method'])
        self.assertAlmostEqual(cand[0]['rem_km'], 1.78, delta=0.1)   # the plugin's own projection

    def test_hub_unusable_raises(self):
        cases = {'unset url': dict(url=''), 'unset token': dict(token=''), 'bad url': dict(url='ftp://x')}
        for name, kw in cases.items():
            with self.subTest(name):
                self.hub.requests.clear()
                self.hub.doc = doc([hub_row()])
                c = self.ctx(Http(), **kw)
                with self.assertRaises(RuntimeError):
                    B.hub_buses(c, c.settings, 'S3')
                self.assertEqual(self.hub.requests, [])
        for name, status, d in [('401', 401, {'ok': False}), ('403', 403, {}), ('404', 404, {}), ('500', 500, {'ok': False}), ('503', 503, {}),
                                ('live false', 200, doc([hub_row()], live=False)), ('not ok', 200, {'ok': False, 'error': 'x'}), ('garbage', 200, [1, 2])]:
            with self.subTest(name):
                self.hub.status, self.hub.doc = status, d
                c = self.ctx(Http())
                with self.assertRaises(RuntimeError):
                    B.hub_buses(c, c.settings, 'S3')
        self.hub.status = 200

    def test_live_hub_without_usable_buses_is_empty_list(self):
        for name, d in [('empty', doc([])), ('bad rows', doc([{'vehicle': 'x'}]))]:
            with self.subTest(name):
                self.hub.doc = d
                c = self.ctx(Http())
                self.assertEqual(B.hub_buses(c, c.settings, 'S3'), [])

    def test_hub_down_run_records_nothing(self):
        h = Http([T.bus_at(51.004, BASE, 'B-1')])
        c = self.ctx(h, url='http://127.0.0.1:1')   # nothing listens
        self.assertFalse(B.run(c))
        self.assertEqual(h.feed_calls, 0)   # the fake feed is never asked: there is no second source
        self.assertEqual([r for r in self.shadow() if r['kind'] == 'poll'], [])
        self.assertFalse(any(TOKEN in m or '127.0.0.1' in m for m in c.logs))

    def test_live_false_run_records_nothing(self):
        self.hub.doc = doc([hub_row('H-1')], live=False)
        h = Http([T.bus_at(51.004, BASE, 'B-1')])
        B.run(self.ctx(h))
        self.assertEqual(h.feed_calls, 0)
        self.assertEqual([r for r in self.shadow() if r['kind'] == 'poll'], [])

    def test_hub_down_sensor_says_no_data(self):
        c = self.ctx(Http(), url='http://127.0.0.1:1')
        out = B.status(c, B.Box(c), c.settings, 'return', lambda code='': B.hub_buses(c, c.settings, code), BASE)
        self.assertEqual(out['state'], 'No data')

    def test_hub_route_method_reaches_candidates(self):
        """eta_method 'route' (hub-projected distance) must survive into the candidate, for the rows the plugin writes (task #584)."""
        self.hub.doc = doc([hub_row(rem_km=2.5)])
        c = self.ctx(Http())
        s = B.journey_settings(c.settings, 'return')
        cand = B.candidates(s, 'town_stop', B.hub_buses(c, c.settings, 'S3'), BASE)
        self.assertEqual((cand[0]['eta_method'], cand[0]['rem_km']), ('route', 2.5))

    def test_no_bods_key_needed(self):
        self.hub.doc = doc([hub_row()])
        c = self.ctx(Http())
        c.option = lambda n: {'data_url': self.hub.url, 'data_token': TOKEN}.get(n, '')
        self.assertTrue(B.run(c))

    def test_hub_once_per_pass_and_stop(self):
        self.hub.doc = doc([hub_row()])
        c = self.ctx(Http(), publish_entity='sensor.test_bus_home')
        B.run(c)
        self.assertEqual(len(self.hub.requests), len(set(self.hub.requests)))

    def test_status_sensor_from_hub(self):
        self.hub.doc = doc([hub_row()])
        c = self.ctx(Http())
        out = B.status(c, B.Box(c), c.settings, 'return', lambda code='': B.hub_buses(c, c.settings, code), BASE)
        self.assertEqual(out['vehicle'], 'X-1')
        self.assertEqual(out['km_away'], 1.8)


if __name__ == '__main__':
    unittest.main()

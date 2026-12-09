"""ih_data bus topic: fake BODS server (no network), key handling, window poll policy, cache, stale, 400s, no key leaks."""
import http.server, json, os, sys, tempfile, threading, unittest, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import bus as B
from ihlib import db as ihdb

KEY = 'bods-secret-key-ABCDEF'
TOK = 'assistant-token-0123456789'
TZ = ZoneInfo('Europe/London')
MON_0730 = datetime(2026, 12, 7, 7, 30, tzinfo=TZ).timestamp()     # a Monday


def activity(veh, lat, lon, rec, d='inbound', code=None):
    ref = '<FramedVehicleJourneyRef><DatedVehicleJourneyRef>%s</DatedVehicleJourneyRef></FramedVehicleJourneyRef>' % code if code else ''
    return ('<VehicleActivity><RecordedAtTime>%s</RecordedAtTime><MonitoredVehicleJourney><DirectionRef>%s</DirectionRef>%s<OriginName>Origin</OriginName>'
            '<DestinationName>Dest</DestinationName><VehicleRef>%s</VehicleRef><VehicleLocation><Latitude>%s</Latitude><Longitude>%s</Longitude></VehicleLocation>'
            '</MonitoredVehicleJourney></VehicleActivity>') % (rec, d, ref, veh, lat, lon)


def feed(rec, *acts):
    return ('<?xml version="1.0"?><Siri xmlns="http://www.siri.org.uk/siri"><ServiceDelivery><VehicleMonitoringDelivery>%s</VehicleMonitoringDelivery></ServiceDelivery></Siri>' % ''.join(acts)).encode()


class Fake:
    def __init__(self, clock):
        self.seen, self.code = [], 200
        rec = datetime.fromtimestamp(clock.t - 60, TZ).isoformat()
        self.body = feed(rec, activity('V-1', 50.95, -3.00, rec), activity('V-2', 50.90, -3.05, rec), activity('V-3', 50.99, -3.01, rec, 'outbound'))
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                fake.seen.append(self.path)
                self.send_response(fake.code)
                self.send_header('Content-Length', str(len(fake.body)))
                self.end_headers()
                self.wfile.write(fake.body)

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def opener(self):
        port = self.port

        class Opener:
            def open(self, req, timeout=5):
                req.full_url = req.full_url.replace('https://data.bus-data.dft.gov.uk', 'http://127.0.0.1:%d' % port)
                return urllib.request.build_opener(B.NoRedirect()).open(req, timeout=timeout)
        return Opener()

    def close(self):
        self.srv.shutdown()


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class TBus(unittest.TestCase):
    OPTS = {'clients': ['a:' + TOK], 'bods_api_key': KEY, 'bus_stops': ['STOP1:50.96:-3.00']}

    def make(self, t=MON_0730, **extra):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = Clock(t)
        self.fake = Fake(self.clock)
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)
        self.hub = H.Hub(self.db, None, dict(self.OPTS, **extra), clock=self.clock, bus_opener=self.fake.opener())
        return self.hub

    def tearDown(self):
        if hasattr(self, 'fake'):
            self.fake.close(); self.db.close(); self.tmp.cleanup()

    def test_shape_sorted_eta_and_key_only_in_request(self):
        h = self.make()
        code, b = h.get('bus', {'route': '30', 'stop': 'STOP1'}, 'a')
        self.assertEqual((code, b['ok'], b['stale']), (200, True, False))
        d = b['data']
        self.assertEqual([x['vehicle'] for x in d['buses']], ['V-1', 'V-3', 'V-2'])
        self.assertGreater(d['buses'][0]['eta_min'], 0)
        self.assertTrue(d['live'] and d['window_open'])
        self.assertIn('api_key=' + KEY, self.fake.seen[0]); self.assertIn('lineRef=30', self.fake.seen[0])
        self.assertNotIn(KEY, json.dumps(b))

    def test_direction_limit_and_no_stop(self):
        h = self.make()
        code, b = h.get('bus', {'route': '30', 'direction': 'inbound', 'limit': '1'}, 'a')
        self.assertEqual(len(b['data']['buses']), 1)
        self.assertNotIn('eta_min', b['data']['buses'][0])

    def test_bad_input_is_400(self):
        h = self.make()
        for p in ({}, {'route': '!!'}, {'route': '30', 'stop': 'NOPE1'}, {'route': '30', 'direction': 'up'}, {'route': '30', 'limit': 'x'}):
            self.assertEqual(h.get('bus', p, 'a')[0], 400, p)
        self.assertEqual(self.fake.seen, [])

    def test_no_key_is_503(self):
        h = self.make(bods_api_key='')
        self.assertEqual(h.get('bus', {'route': '30'}, 'a')[0], 503)
        self.assertEqual(self.fake.seen, [])

    def test_min_interval_cache(self):
        h = self.make()
        h.get('bus', {'route': '30'}, 'a')
        self.clock.t += 31      # hub cache expired; bus feed min interval is 30 s -> a new call
        h.get('bus', {'route': '30', 'stop': 'STOP1'}, 'a')     # different params, same feed: still within 30 s? no, 31 s passed
        self.assertEqual(len(self.fake.seen), 2)
        h.get('bus', {'route': '30', 'limit': '3'}, 'a')        # fresh feed shared by other params
        self.assertEqual(len(self.fake.seen), 2)

    def test_feed_down_serves_recent_stale_then_503(self):
        h = self.make()
        h.get('bus', {'route': '30'}, 'a')
        self.fake.code = 500
        self.clock.t += 60
        code, b = h.get('bus', {'route': '30'}, 'a')
        self.assertEqual((code, b['ok'], b['data']['live']), (200, True, False))
        self.assertTrue(b['data']['stale'])
        self.clock.t += 1200      # older than 15 min: not served
        self.assertEqual(h.get('bus', {'route': '30'}, 'a')[0], 503)

    def test_window_rule_inside_and_outside(self):
        # usual 07:45 on Monday: window 07:20 to 07:55
        h = self.make(bus_windows=['mon@07:45'])
        code, b = h.get('bus', {'route': '30'}, 'a')
        self.assertTrue(b['data']['live']); self.assertEqual(len(self.fake.seen), 1)
        self.clock.t = datetime(2026, 12, 7, 7, 56, tzinfo=TZ).timestamp()      # 1 min after the window
        code, b = h.get('bus', {'route': '30'}, 'a')
        d = b['data']
        self.assertEqual((code, d['live'], d['window_open'], d['stale']), (200, False, False, True))
        self.assertEqual(len(d['buses']), 3)                      # cached feed
        self.assertTrue(d['next_window'].startswith('2026-12-14T07:20'))
        self.assertEqual(len(self.fake.seen), 1)                  # BODS not called

    def test_window_edges_minus25_plus10(self):
        h = self.make(t=datetime(2026, 12, 7, 7, 19, tzinfo=TZ).timestamp(), bus_windows=['mon@07:45'])
        self.assertFalse(h.get('bus', {'route': '30'}, 'a')[1]['data']['window_open'])
        self.clock.t = datetime(2026, 12, 7, 7, 20, tzinfo=TZ).timestamp() + 1
        self.assertTrue(h.get('bus', {'route': '30'}, 'a')[1]['data']['window_open'])
        self.clock.t = datetime(2026, 12, 7, 7, 55, tzinfo=TZ).timestamp()
        self.assertTrue(h.get('bus', {'route': '30', 'limit': '2'}, 'a')[1]['data']['window_open'])
        self.clock.t += 61
        self.assertFalse(h.get('bus', {'route': '30', 'limit': '3'}, 'a')[1]['data']['window_open'])

    def test_parse_window_suffixes_and_sweep(self):
        pw = B.parse_windows
        self.assertEqual(pw(['mon@07:45-25+25']), [('', {0}, 465, 25, 25)])
        self.assertEqual(pw(['S:mon@07:45+25']), [('S', {0}, 465, None, 25)])
        self.assertEqual(pw(['mon@07:45+25-5']), [('', {0}, 465, 5, 25)])
        self.assertEqual(pw(['sat@07:00-09:00']), [('', {5}, 420, 0, 120)])
        self.assertEqual(pw(['mon@07:45-5-6', 'mon@07:45+x', 'mon@09:00-07:00', 'mon@07:45-300']), [])

    def test_window_per_entry_after_and_sweep(self):
        h = self.make(t=datetime(2026, 12, 7, 8, 9, tzinfo=TZ).timestamp(), bus_windows=['mon@07:45-25+25'])      # 24 min after usual
        self.assertTrue(h.get('bus', {'route': '30'}, 'a')[1]['data']['window_open'])
        self.clock.t = datetime(2026, 12, 7, 8, 11, tzinfo=TZ).timestamp()
        self.assertFalse(h.get('bus', {'route': '30', 'limit': '3'}, 'a')[1]['data']['window_open'])
        h = self.make(t=datetime(2026, 12, 7, 6, 59, tzinfo=TZ).timestamp(), bus_windows=['mon@07:00-09:00'])
        d = h.get('bus', {'route': '30'}, 'a')[1]['data']
        self.assertFalse(d['window_open']); self.assertTrue(d['next_window'].startswith('2026-12-07T07:00'))
        self.clock.t = datetime(2026, 12, 7, 8, 59, tzinfo=TZ).timestamp()
        self.assertTrue(h.get('bus', {'route': '30', 'limit': '2'}, 'a')[1]['data']['window_open'])
        self.clock.t = datetime(2026, 12, 7, 9, 1, tzinfo=TZ).timestamp()
        self.assertFalse(h.get('bus', {'route': '30', 'limit': '3'}, 'a')[1]['data']['window_open'])

    def test_closed_day_and_weekday_and_outside_with_empty_cache(self):
        h = self.make(bus_windows=['mon,tue@07:45'], bus_closed=['2026-12-07'])
        code, b = h.get('bus', {'route': '30'}, 'a')
        d = b['data']
        self.assertEqual((code, d['window_open'], d['buses']), (200, False, []))
        self.assertTrue(d['next_window'].startswith('2026-12-08T07:20'))
        self.assertEqual(self.fake.seen, [])
        self.assertIn('outside the poll window', h.text('bus', b))

    def test_window_for_one_stop_and_default_always_allowed(self):
        h = self.make(bus_windows=['STOP1:mon@12:00'])
        self.assertFalse(h.get('bus', {'route': '30', 'stop': 'STOP1'}, 'a')[1]['data']['window_open'])
        h2 = self.make()      # no windows: always allowed (3 AM Sunday too)
        self.clock.t = datetime(2026, 12, 13, 3, 0, tzinfo=TZ).timestamp()
        self.assertTrue(h2.get('bus', {'route': '30'}, 'a')[1]['data']['window_open'])

    def test_rate_cap_per_minute(self):
        h = self.make()
        for i in range(4):
            h.get('bus', {'route': 'L%d' % i}, 'a')
        self.assertEqual(h.get('bus', {'route': 'L9'}, 'a')[0], 503)
        self.assertEqual(len(self.fake.seen), 4)

    def test_parse_windows_ignores_bad_lines(self):
        self.assertEqual(B.parse_windows(['nonsense', 'mon@25:00', 'mon@07:45', 'S:tue,wed@08:00']), [('', {0}, 465, None, None), ('S', {1, 2}, 480, None, None)])

    def test_journey_code_and_all(self):
        h = self.make()
        d = h.get('bus', {'route': '30'}, 'a')[1]['data']
        self.assertTrue(all('journey_code' in b for b in d['buses']))
        # the shared fake feed has no ref: '' ; parse reads the DatedVehicleJourneyRef
        x = B.parse(feed('', activity('V9', 50.9, -3.0, '2026-12-07T07:30:00+00:00', code='OP-1234')).decode())
        self.assertEqual(x[0]['code'], 'OP-1234')
        self.assertEqual(d['buses'][0]['journey_code'], '')
        self.assertEqual(h.get('bus', {'route': '30', 'all': 'x'}, 'a')[0], 400)

    def test_all_returns_every_bus_default_cap_kept(self):
        h = self.make()
        rec = datetime.fromtimestamp(self.clock.t - 60, TZ).isoformat()
        self.fake.body = feed(rec, *[activity('V%d' % i, 50.9, -3.0, rec, code='C%d' % i) for i in range(30)])
        d = h.get('bus', {'route': '30', 'limit': '99'}, 'a')[1]['data']
        self.assertEqual(len(d['buses']), 20)                       # default behaviour: cap 20
        self.clock.t += 31                                          # past the feed cache and hub cache
        d = h.get('bus', {'route': '30', 'all': '1'}, 'a')[1]['data']
        self.assertEqual(len(d['buses']), 30)
        self.assertEqual(d['buses'][3]['journey_code'], 'C3')

    ROUTE = ['STOP1:inbound:50.90,-3.05;50.95,-3.00;STOP1@50.96,-3.00;50.97,-3.00']

    def test_route_eta_projected_along_route(self):
        h = self.make(bus_routes=self.ROUTE)
        d = h.get('bus', {'route': '30', 'stop': 'STOP1'}, 'a')[1]['data']
        by = {x['vehicle']: x for x in d['buses']}
        self.assertEqual([x['vehicle'] for x in d['buses']], ['V-1', 'V-2', 'V-3'])       # route ETA first, straight-line (outbound) last
        self.assertEqual((by['V-1']['eta_method'], by['V-2']['eta_method'], by['V-3']['eta_method']), ('route', 'route', 'straight_line'))
        self.assertAlmostEqual(by['V-1']['rem_km'], B.km((50.95, -3.00), (50.96, -3.00)), places=2)
        self.assertAlmostEqual(by['V-1']['eta_min'], by['V-1']['rem_km'] * 1.25 / 35 * 60, delta=0.1)
        self.assertAlmostEqual(by['V-2']['rem_km'], B.km((50.90, -3.05), (50.95, -3.00)) + by['V-1']['rem_km'], places=1)
        self.assertGreater(by['V-2']['eta_min'], by['V-1']['eta_min'])
        for k in ('vehicle', 'distance_km', 'eta_min', 'age_min', 'stale'):       # old fields stay
            self.assertIn(k, by['V-1'])

    def test_no_route_is_straight_line_unchanged(self):
        h = self.make()
        d = h.get('bus', {'route': '30', 'stop': 'STOP1'}, 'a')[1]['data']
        self.assertEqual({x['eta_method'] for x in d['buses']}, {'straight_line'})
        self.assertEqual([x['vehicle'] for x in d['buses']], ['V-1', 'V-3', 'V-2'])
        self.assertAlmostEqual(d['buses'][0]['eta_min'], d['buses'][0]['distance_km'] * 1.25 / 35 * 60, delta=0.1)

    def test_bus_past_stop_or_off_route_has_no_eta(self):
        h = self.make(bus_routes=self.ROUTE)
        rec = datetime.fromtimestamp(self.clock.t - 60, TZ).isoformat()
        self.fake.body = feed(rec, activity('P-1', 50.965, -3.00, rec), activity('F-1', 51.5, -2.0, rec))
        d = h.get('bus', {'route': '30', 'stop': 'STOP1'}, 'a')[1]['data']
        for x in d['buses']:
            self.assertEqual(x['eta_method'], 'passed_or_off_route')
            self.assertNotIn('eta_min', x)
        self.assertIn('route 30', h.text('bus', {'ok': True, 'data': d}).lower().replace('route30', 'route 30'))

    def test_parse_routes_ignores_bad_lines(self):
        stops = {'STOP1': (50.96, -3.00)}
        self.assertEqual(B.parse_routes(['x', 'STOP1:up:1,2;3,4', 'NOPE1:inbound:1,2;3,4', 'STOP1:inbound:50.9,-3;1,2', 'STOP1:inbound:STOP1@50.96,-3.0;50.97,-3.0'], stops), {})
        r = B.parse_routes(['STOP1:inbound:50.90,-3.05;50.95979,-3.00;50.97,-3.0'], stops)       # no code: nearest point within 0.1 km
        self.assertEqual(r[('STOP1', 'inbound')][1], 1)

    def test_route_does_not_change_polling(self):
        h = self.make(bus_routes=self.ROUTE, bus_windows=['mon@07:45'])
        h.get('bus', {'route': '30', 'stop': 'STOP1'}, 'a')
        self.assertEqual(len(self.fake.seen), 1)
        for i in range(3):
            h.get('bus', {'route': 'L%d' % i}, 'a')
        self.assertEqual(h.get('bus', {'route': 'L9'}, 'a')[0], 503)

    def test_topic_listed(self):
        h = self.make()
        self.assertIn('bus', [x['topic'] for x in h.topics()])


if __name__ == '__main__':
    unittest.main()

"""ih_data rail topic: fake Realtime Trains server (no network), token handling, limits, cache, stale, 400s, no token leaks."""
import http.server, json, os, sys, tempfile, threading, unittest, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import rail as R
from ihlib import db as ihdb

NOW = 1_796_660_000.0
RTT = 'rtt-secret-token-ABCDEF'
TOK = 'assistant-token-0123456789'


def service(sched='2026-12-07T17:05:00Z', exp='2026-12-07T17:07:00Z', cancelled=False):
    return {'temporalData': {'departure': {'scheduleAdvertised': sched, 'realtimeForecast': exp, 'isCancelled': cancelled}},
            'locationMetadata': {'platform': {'planned': '3'}}, 'scheduleMetadata': {'operator': {'name': 'GWR'}},
            'destination': [{'location': {'description': 'Bristol Temple Meads'}}]}


class Fake:
    """Fake RTT server: records requests, replies from self.reply."""
    def __init__(self):
        self.seen, self.reply = [], (200, {'services': [service()]}, {})
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                fake.seen.append((self.path, self.headers.get('Authorization')))
                code, body, hdr = fake.reply
                b = json.dumps(body).encode()
                self.send_response(code)
                for k, v in hdr.items():
                    self.send_header(k, v)
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def opener(self):
        port = self.port

        class Opener:
            """Stands in for the real opener: sends https://data.rtt.io/... to the fake server."""
            def open(self, req, timeout=5):
                req.full_url = req.full_url.replace('https://data.rtt.io', 'http://127.0.0.1:%d' % port)
                return urllib.request.build_opener(R.NoRedirect()).open(req, timeout=timeout)
        return Opener()

    def close(self):
        self.srv.shutdown()


class Clock:
    t = NOW

    def __call__(self):
        return self.t


class TRail(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake, self.clock = Fake(), Clock()
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)
        self.hub = H.Hub(self.db, None, {'clients': ['a:' + TOK], 'rtt_api_token': RTT}, clock=self.clock,
                         rail_db=os.path.join(self.tmp.name, 'rail.sqlite'), rail_opener=self.fake.opener())

    def tearDown(self):
        self.fake.close(); self.db.close(); self.tmp.cleanup()

    def test_departures_shape_and_token_header(self):
        code, b = self.hub.get('rail', {'from': 'tau', 'to': 'bri'}, 'a')
        self.assertEqual((code, b['ok'], b['stale']), (200, True, False))
        d = b['data']
        self.assertEqual((d['from'], d['to']), ('TAU', 'BRI'))
        self.assertEqual(d['services'][0], {'scheduled': '2026-12-07T17:05:00Z', 'expected': '2026-12-07T17:07:00Z', 'platform': '3', 'destination': 'Bristol Temple Meads', 'operator': 'GWR', 'cancelled': False})
        path, auth = self.fake.seen[0]
        self.assertIn('code=TAU', path); self.assertIn('filterTo=BRI', path)
        self.assertEqual(auth, 'Bearer ' + RTT)
        self.assertNotIn(RTT, json.dumps(b))

    def test_station_alias_and_when(self):
        code, b = self.hub.get('rail', {'station': 'TAU', 'when': '2026-12-08T08:00:00'}, 'a')
        self.assertEqual(code, 200)
        self.assertEqual(b['data']['to'], '')
        self.assertIn('timeFrom=2026-12-08T08%3A00%3A00', self.fake.seen[0][0])
        self.assertNotIn('filterTo', self.fake.seen[0][0])

    def test_no_matching_trains_is_an_empty_list(self):
        self.fake.reply = (200, {'systemStatus': {}, 'query': {'location': {}}}, {})
        code, b = self.hub.get('rail', {'from': 'KGX', 'to': 'PAD'}, 'a')
        self.assertEqual((code, b['ok'], b['data']['services']), (200, True, []))

    def test_reply_without_query_or_list_is_still_an_error(self):
        self.fake.reply = (200, {'error': 'x'}, {})
        self.assertEqual(self.hub.get('rail', {'from': 'TAU'}, 'a')[0], 503)

    def test_bad_input_is_400(self):
        for p in ({}, {'from': 'x'}, {'from': 'TAU', 'to': '!!'}, {'from': 'TAU', 'when': 'tomorrow-ish'}):
            self.assertEqual(self.hub.get('rail', p, 'a')[0], 400, p)
        self.assertEqual(self.fake.seen, [])

    def test_no_token_configured(self):
        h = H.Hub(self.db, None, {'clients': ['a:' + TOK]}, clock=self.clock, rail_db=os.path.join(self.tmp.name, 'r2.sqlite'), rail_opener=self.fake.opener())
        self.assertEqual(h.get('rail', {'from': 'TAU'}, 'a')[0], 503)
        self.assertEqual(self.fake.seen, [])

    def test_rail_cache_and_hub_cache(self):
        self.hub.get('rail', {'from': 'TAU'}, 'a')
        self.clock.t += 31      # hub cache expired, rail cache (5 min) still fresh
        code, b = self.hub.get('rail', {'from': 'TAU'}, 'a')
        self.assertEqual(len(self.fake.seen), 1)
        self.assertFalse(b['stale'])
        self.clock.t += 300
        self.hub.get('rail', {'from': 'TAU'}, 'a')
        self.assertEqual(len(self.fake.seen), 2)

    def test_service_down_serves_stale_flagged(self):
        self.hub.get('rail', {'from': 'TAU'}, 'a')
        self.fake.reply = (500, {}, {})
        self.clock.t += 400
        code, b = self.hub.get('rail', {'from': 'TAU'}, 'a')
        self.assertEqual((code, b['ok'], b['stale']), (200, True, True))
        self.assertTrue(b['data']['notice'])
        self.assertEqual(b['data']['services'][0]['platform'], '3')

    def test_down_with_nothing_cached_is_503(self):
        self.fake.reply = (500, {}, {})
        self.assertEqual(self.hub.get('rail', {'from': 'TAU'}, 'a')[0], 503)

    def test_rate_limit_per_minute_is_durable(self):
        for i in range(9):
            self.hub.get('rail', {'from': 'T%02d' % i}, 'a')
        self.assertEqual(len(self.fake.seen), 9)
        self.assertEqual(self.hub.get('rail', {'from': 'ZZZ'}, 'a')[0], 503)
        self.assertEqual(len(self.fake.seen), 9)
        # a new Rail on the same file still sees the limit
        r2 = R.Rail(self.hub.rail.path, RTT, clock=self.clock, opener=self.fake.opener())
        with self.assertRaises(R.RailError):
            r2.search('ZZY')
        self.clock.t += 61
        self.assertEqual(self.hub.get('rail', {'from': 'ZZZ'}, 'a')[0], 200)

    def test_429_blocks_until_retry_after(self):
        self.fake.reply = (429, {}, {'Retry-After': '120'})
        self.assertEqual(self.hub.get('rail', {'from': 'TAU'}, 'a')[0], 503)
        self.fake.reply = (200, {'services': [service()]}, {})
        self.clock.t += 60
        self.assertEqual(self.hub.get('rail', {'from': 'TAU'}, 'a')[0], 503)
        self.assertEqual(len(self.fake.seen), 1)
        self.clock.t += 61
        self.assertEqual(self.hub.get('rail', {'from': 'TAU'}, 'a')[0], 200)

    def test_refresh_token_exchange(self):
        r = R.Rail(os.path.join(self.tmp.name, 'x.sqlite'), 'refresh-tok', 'refresh', clock=self.clock, opener=self.fake.opener())
        replies = [(200, {'token': 'acc-1', 'validUntil': '2099-01-01T00:00:00Z'}, {}), (200, {'services': [service()]}, {})]
        orig = self.fake.reply

        class Seq:
            pass
        self.fake.reply = replies[0]
        # first call is the exchange, the second the departures: swap after the first request
        import threading as t
        done = t.Event()

        def swap():
            while len(self.fake.seen) < 1:
                pass
            self.fake.reply = replies[1]
            done.set()
        t.Thread(target=swap, daemon=True).start()
        out = r.search('TAU')
        self.assertEqual(len(out['services']), 1)
        self.assertEqual(self.fake.seen[0][0], '/api/get_access_token')
        self.assertEqual(self.fake.seen[1][1], 'Bearer acc-1')

    def test_unexpected_reply_is_error(self):
        self.fake.reply = (200, {'nope': 1}, {})
        self.assertEqual(self.hub.get('rail', {'from': 'TAU'}, 'a')[0], 503)

    def test_text_and_topic_listed(self):
        code, b = self.hub.get('rail', {'from': 'TAU', 'to': 'BRI'}, 'a')
        t = self.hub.text('rail', b)
        self.assertIn('Trains from TAU to BRI:', t)
        self.assertIn('Bristol Temple Meads', t)
        self.assertIn('rail', [x['topic'] for x in self.hub.topics()])


if __name__ == '__main__':
    unittest.main()

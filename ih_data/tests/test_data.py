"""ih_data: weather shape, source order and fallback, stale rule, days beyond 3, tokens, caching, stale-serve, no secrets. No network."""
import http.client, json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
import main as MAIN
from providers import weather as W
from ihlib import db as ihdb

NOW = 1_796_660_000.0     # 2026-12-07 ~16:13 UTC
SECRET = 'SECRET-KEY-123'
TOK_A, TOK_J = 'assistant-token-0123456789', 'jobs-token-0123456789ab'


def iso(t):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def day(offset, hi, lo, cond='cloudy', prob=40):
    return {'datetime': iso(NOW + offset * 86400), 'temperature': hi, 'templow': lo, 'condition': cond, 'precipitation_probability': prob, 'apikey': SECRET}


def best(source='met_office', n=3):
    return {'state': source, 'attributes': {'source': source, 'daily': [day(i, 9 + i, 5 + i) for i in range(n)],
                                           'hourly': [{'datetime': iso(NOW), 'condition': 'rainy', 'temperature': 8.2}]}}


def met(age_min):
    return {'state': iso(NOW - age_min * 60), 'attributes': {'fetched_at': iso(NOW - age_min * 60)}}


def entity_days(n=7):
    return [day(i, 20 + i, 10 + i, 'sunny', None) for i in range(n)]


class FakeHA:
    def __init__(self, best_=None, met_=None, daily=None, fail=False):
        self.best, self.met, self.daily, self.fail, self.calls = best_, met_, daily or [], fail, 0

    def get(self, path, timeout=30):
        self.calls += 1
        if self.fail:
            raise OSError('down')
        e = path.split('/', 1)[1]
        r = {W.BEST: self.best, W.MET: self.met}.get(e)
        if e == 'weather.forecast_home':
            return {'state': 'cloudy', 'attributes': {'temperature': 7.5}}
        if r is None:
            raise OSError('404')
        return r

    def post(self, path, data=None, timeout=30):
        self.calls += 1
        if self.fail:
            raise OSError('down')
        return {'service_response': {data['entity_id']: {'forecast': self.daily}}} if self.daily else {'service_response': {}}


class Clock:
    t = NOW

    def __call__(self):
        return self.t


class TWeather(unittest.TestCase):
    def test_shape_and_names(self):
        s = W.build(best(), met(24), [], None, NOW, 3)
        self.assertEqual([d['name'] for d in s['days']], ['today', 'tomorrow', 'wednesday'])
        self.assertEqual(s['now'], {'condition': 'Rainy', 'temperature_c': 8.2})
        self.assertEqual(s['days'][0], {'name': 'today', 'date': '2026-12-07', 'condition': 'Cloudy', 'high_c': 9.0, 'low_c': 5.0, 'rain_chance_pct': 40, 'rain_mm': None})
        self.assertEqual(s['source'], 'Met Office')
        self.assertEqual(s['forecast_age_min'], 24)
        self.assertNotIn(SECRET, json.dumps(s))

    def test_stale_met_office_uses_ha_weather(self):
        s = W.build(best(), met(200), entity_days(), {'attributes': {'temperature': 7.5}}, NOW, 3)
        self.assertEqual(s['source'], 'Home Assistant weather')
        self.assertIn('older than 3 hours', s['source_note'])
        self.assertEqual(s['days'][0]['high_c'], 20.0)

    def test_stale_with_no_ha_forecast_is_none(self):
        self.assertIsNone(W.build(best(), met(200), [], None, NOW, 3))

    def test_no_job_sensor_falls_back_and_current_temp_from_entity(self):
        s = W.build(None, None, entity_days(), {'attributes': {'temperature': 7.5}}, NOW, 2)
        self.assertEqual(s['source'], 'Home Assistant weather')
        self.assertEqual(s['now']['temperature_c'], 7.5)
        self.assertEqual(len(s['days']), 2)

    def test_more_than_three_days_extends_from_entity(self):
        s = W.build(best(), met(10), entity_days(), None, NOW, 6)
        self.assertEqual(len(s['days']), 6)
        self.assertEqual(s['source'], 'Met Office')
        self.assertEqual(s['days'][2]['high_c'], 11.0)        # still the job's value for day 3
        self.assertEqual(s['days'][3]['high_c'], 23.0)        # day 4 from the weather entity
        self.assertEqual(len({d['date'] for d in s['days']}), 6)

    def test_days_clamped(self):
        self.assertEqual(len(W.build(None, None, entity_days(7), None, NOW, 99)['days']), 7)
        self.assertEqual(len(W.build(None, None, entity_days(7), None, NOW, 0)['days']), 1)

    def test_text(self):
        t = W.text(W.build(best(), met(5), [], None, NOW, 3))
        self.assertIn('Today: Cloudy, high 9°C, low 5°C, rain chance 40%', t)
        self.assertIn('Source: Met Office', t)

    def test_card(self):
        c = W.card(FakeHA(best(), met(5)), NOW)
        self.assertEqual([r['name'] for r in c['rows']], ['Today', 'Tomorrow', 'Wednesday'])
        self.assertEqual(c['rows'][0]['value'], '9°')


class THub(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)
        self.clock = Clock()
        self.opts = {'clients': ['assistant:' + TOK_A, 'jobs:' + TOK_J, 'short:abc', 'nocolon']}

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def hub(self, ha):
        return H.Hub(self.db, ha, self.opts, clock=self.clock)

    def test_clients_parse_and_who(self):
        h = self.hub(FakeHA())
        self.assertEqual(sorted(h.clients.values()), ['assistant', 'jobs'])
        self.assertEqual(h.who('Bearer ' + TOK_A), 'assistant')
        self.assertEqual(h.who('bearer ' + TOK_J), 'jobs')
        self.assertIsNone(h.who('Bearer wrong'))
        self.assertIsNone(h.who(None))
        self.assertIsNone(h.who('Bearer '))

    def test_get_and_cache(self):
        ha = FakeHA(best(), met(5), entity_days())
        h = self.hub(ha)
        code, b = h.get('weather', {'days': '3'}, 'assistant')
        self.assertEqual((code, b['ok'], b['cached'], b['stale']), (200, True, False, False))
        n = ha.calls
        code, b = h.get('weather', {'days': '3'}, 'jobs')
        self.assertTrue(b['cached'])
        self.assertEqual(ha.calls, n)
        self.clock.t += 31
        self.assertFalse(h.get('weather', {'days': '3'}, 'jobs')[1]['cached'])

    def test_unknown_topic(self):
        code, b = self.hub(FakeHA()).get('nope', {}, 'assistant')
        self.assertEqual(code, 404)
        self.assertEqual(b['topics'], ['apple_music_playlists', 'apple_music_search', 'bus', 'bus_times', 'car', 'costs', 'fires', 'flight_schedule', 'flights', 'games', 'lookup', 'news', 'octopus', 'parcels', 'places', 'playing', 'property_search', 'rail', 'route', 'sensors', 'showtimes', 'streaming', 'weather'])

    def test_stale_served_then_503(self):
        ha = FakeHA(best(), met(5), entity_days())
        h = self.hub(ha)
        h.get('weather', {'days': '3'}, 'assistant')
        ha.fail = True
        self.clock.t += 100
        code, b = h.get('weather', {'days': '3'}, 'assistant')
        self.assertEqual((code, b['stale'], b['age_s']), (200, True, 100))
        self.clock.t += H.STALE_KEEP_S
        self.assertEqual(h.get('weather', {'days': '3'}, 'assistant')[0], 503)

    def test_usage_counted_per_client(self):
        h = self.hub(FakeHA(best(), met(5)))
        h.get('weather', {}, 'assistant'); h.get('weather', {}, 'assistant'); h.get('weather', {}, 'jobs')
        u = {x['client']: x['n'] for x in h.usage()}
        self.assertEqual(u, {'assistant': 2, 'jobs': 1})
        self.assertNotIn(TOK_A, json.dumps(self.db.query('SELECT * FROM usage')))

    def test_param_whitelist(self):
        ha = FakeHA(best(), met(5))
        h = self.hub(ha)
        h.get('weather', {'days': '3', 'x': 'y'}, 'a')
        self.assertTrue(h.get('weather', {'days': '3'}, 'a')[1]['cached'])


class THttp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def serve(self, opts):
        hub = H.Hub(self.db, FakeHA(best(), met(5), entity_days()), opts, clock=Clock())
        srv = MAIN.Server(('127.0.0.1', 0), MAIN.make_handler(hub))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def call(self, port, path, tok=None):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        c.request('GET', path, headers={'Authorization': 'Bearer ' + tok} if tok else {})
        r = c.getresponse()
        return r.status, r.read()

    def test_endpoints(self):
        p = self.serve({'clients': ['assistant:' + TOK_A]})
        self.assertEqual(self.call(p, '/healthz'), (200, b'ok'))
        self.assertEqual(self.call(p, '/data/weather')[0], 401)
        self.assertEqual(self.call(p, '/data/weather', 'bad')[0], 401)
        code, body = self.call(p, '/data/weather?days=6', TOK_A)
        d = json.loads(body)
        self.assertEqual((code, d['ok'], len(d['data']['days'])), (200, True, 6))
        self.assertNotIn(SECRET.encode(), body)
        code, body = self.call(p, '/data/weather?format=text', TOK_A)
        self.assertEqual(code, 200)
        self.assertTrue(body.startswith(b'Now:'))
        self.assertEqual(json.loads(self.call(p, '/data', TOK_A)[1])['topics'][22]['topic'], 'weather')
        self.assertEqual(self.call(p, '/data/nope', TOK_A)[0], 404)
        self.assertEqual(self.call(p, '/other', TOK_A)[0], 404)
        self.assertNotIn(TOK_A.encode(), self.call(p, '/status')[1])

    def test_off_without_clients(self):
        p = self.serve({'clients': []})
        self.assertEqual(self.call(p, '/data/weather', TOK_A)[0], 404)
        self.assertEqual(self.call(p, '/healthz')[0], 200)


if __name__ == '__main__':
    unittest.main()

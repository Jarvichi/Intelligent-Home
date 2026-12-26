"""ih_data car topic: option parsing, entity reading (fake HA, no network), shapes, 404/stale, no private data in the repo's defaults."""
import http.client, json, os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
import main as MAIN
from providers import car as C
from ihlib import db as ihdb

NOW = 1_796_660_000.0
TOK = 'assistant-token-0123456789'
LINES = ['car1:petrol:odometer=sensor.x_odometer,fuel=sensor.x_fuel,range=sensor.x_range,lock_state=binary_sensor.x_locked,doors=binary_sensor.x_doors,service_due=sensor.x_service,location=device_tracker.x',
         'ev1:electric:battery=sensor.e_soc,charging=binary_sensor.e_charging,lock_state=lock.e_lock,range=sensor.e_range',
         'bad id:petrol:fuel=sensor.a', 'car3:rocket:fuel=sensor.a', 'car4:petrol:fuel=NOT AN ENTITY', 'car5:petrol']


def row(state, unit='', **attrs):
    a = dict(attrs)
    if unit:
        a['unit_of_measurement'] = unit
    return {'state': state, 'attributes': a, 'last_updated': '2026-12-07T16:00:00+00:00'}


STATES = {'sensor.x_odometer': row('12345.6', 'mi', secret='LEAK'), 'sensor.x_fuel': row('55', '%'), 'sensor.x_range': row('310', 'mi'),
          'binary_sensor.x_locked': row('on'), 'binary_sensor.x_doors': row('off'), 'sensor.x_service': row('unavailable'),
          'sensor.e_soc': row('80', '%'), 'binary_sensor.e_charging': row('on'), 'lock.e_lock': row('unlocked'), 'sensor.e_range': row('150.5', 'km')}


class FakeHA:
    def __init__(self, states=None, fail=False):
        self.states, self.fail, self.calls = dict(STATES if states is None else states), fail, 0

    def get(self, path, timeout=30):
        self.calls += 1
        if self.fail:
            raise OSError('down')
        e = path.split('/', 1)[1]
        if e not in self.states:
            raise OSError('404')
        return self.states[e]


class Clock:
    t = NOW

    def __call__(self):
        return self.t


class TCar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)
        self.clock = Clock()
        self.ha = FakeHA()
        self.hub = H.Hub(self.db, self.ha, {'clients': ['assistant:' + TOK], 'cars': LINES}, clock=self.clock)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_parse_ignores_bad_lines_and_unknown_fields(self):
        cars = C.parse_cars(LINES)
        self.assertEqual(sorted(cars), ['car1', 'ev1'])
        self.assertNotIn('location', cars['car1']['entities'])      # position is never read
        self.assertEqual(C.parse_cars(None), {})

    def test_petrol_car(self):
        code, b = self.hub.get('car/car1', {}, 'assistant')
        d = b['data']
        self.assertEqual(code, 200)
        self.assertEqual((d['odometer'], d['fuel_pct'], d['range'], d['range_unit']), (12345.6, 55, 310, 'mi'))
        self.assertIs(d['locked'], True)
        self.assertEqual(d['open'], [])
        self.assertNotIn('service_due', d)                          # unavailable entity skipped
        self.assertEqual(d['metrics']['odometer'], {'value': 12345.6, 'unit': 'mi', 'updated': '2026-12-07T16:00:00+00:00'})
        self.assertNotIn('LEAK', json.dumps(b))

    def test_electric_car_and_open_doors(self):
        d = self.hub.get('car/ev1', {}, 'a')[1]['data']
        self.assertEqual((d['charge_pct'], d['range'], d['range_unit'], d['locked'], d['charging']), (80, 150.5, 'km', False, True))
        self.ha.states['binary_sensor.x_doors'] = row('on')
        self.clock.t += 60
        self.assertEqual(self.hub.get('car/car1', {}, 'a')[1]['data']['open'], ['doors'])

    def test_list_and_unknown(self):
        code, b = self.hub.get('car', {}, 'a')
        self.assertEqual([c['id'] for c in b['data']['cars']], ['car1', 'ev1'])
        code, b = self.hub.get('car/nope', {}, 'a')
        self.assertEqual((code, b['ok']), (404, False))
        self.assertEqual(self.hub.get('weather/x', {}, 'a')[0], 404)

    def test_cache_per_car(self):
        self.hub.get('car/car1', {}, 'a')
        n = self.ha.calls
        self.assertTrue(self.hub.get('car/car1', {}, 'a')[1]['cached'])
        self.assertEqual(self.ha.calls, n)
        self.assertFalse(self.hub.get('car/ev1', {}, 'a')[1]['cached'])

    def test_ha_down_serves_stale_then_503(self):
        self.hub.get('car/car1', {}, 'a')
        self.ha.fail = True
        self.clock.t += 100
        code, b = self.hub.get('car/car1', {}, 'a')
        self.assertEqual((code, b['stale']), (200, True))
        self.clock.t += H.STALE_KEEP_S
        self.assertEqual(self.hub.get('car/car1', {}, 'a')[0], 503)

    def test_partial_read_reports_missing(self):
        del self.ha.states['sensor.x_range']
        d = self.hub.get('car/car1', {}, 'a')[1]['data']
        self.assertEqual(d['missing'], 1)
        self.assertNotIn('range', d)

    def test_no_cars_option(self):
        h = H.Hub(self.db, self.ha, {}, clock=self.clock)
        self.assertEqual(h.get('car', {}, 'a')[1]['data'], {'cars': []})
        self.assertEqual(h.get('car/car1', {}, 'a')[0], 404)

    def test_text(self):
        t = self.hub.text('car/car1', self.hub.get('car/car1', {}, 'a')[1])
        self.assertIn('Odometer: 12345.6', t)
        self.assertIn('Locked: yes', t)

    def test_http_path(self):
        srv = MAIN.Server(('127.0.0.1', 0), MAIN.make_handler(self.hub))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        def call(path):
            c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1], timeout=5)
            c.request('GET', path, headers={'Authorization': 'Bearer ' + TOK})
            r = c.getresponse()
            return r.status, r.read()
        code, body = call('/data/car/car1')
        self.assertEqual((code, json.loads(body)['data']['fuel_pct']), (200, 55))
        self.assertEqual(call('/data/car/zzz')[0], 404)
        self.assertEqual(call('/data/car/car1?format=text')[0], 200)

    def test_repo_has_no_private_defaults(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
        for f in ('config.yaml', 'options.example.json'):
            self.assertNotIn('garage', open(os.path.join(root, f)).read().lower())


class Basic(unittest.TestCase):
    """car_basic_clients: every car, only battery, fuel, range and charging."""
    FULL, LIM = 'full', 'clara'
    HIDDEN = ('odometer', '12345', 'lock', 'door', 'window', 'boot', 'bonnet', 'secured', 'service', '"open"')

    def setUp(self):
        d = tempfile.mkdtemp()
        self.ha, self.clock = FakeHA(), Clock()
        self.db = ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS)
        self.opts = {'clients': ['full:' + TOK, 'clara:' + TOK + '-c'], 'car_basic_clients': [' Clara '],
                     'cars': LINES + ['van:diesel:odometer=sensor.x_odometer,lock_state=lock.e_lock']}
        self.hub = H.Hub(self.db, self.ha, self.opts, clock=self.clock)

    def clean(self, body):
        s = json.dumps(body).lower()
        for word in self.HIDDEN:
            self.assertNotIn(word, s)

    def test_all_cars_allowed_fields_only(self):
        d = self.hub.get('car', {}, self.LIM)[1]['data']
        self.assertEqual([(c['id'], c['fields']) for c in d['cars']], [('car1', ['fuel', 'range']), ('ev1', ['battery', 'charging', 'range']), ('van', [])])
        self.clean(d)
        a = self.hub.get('car/car1', {}, self.LIM)[1]['data']
        self.assertEqual(set(a), {'id', 'fuel_type', 'metrics', 'fuel_pct', 'range', 'range_unit', 'updated_at', 'read_at', 'limited'})
        self.assertEqual(set(a['metrics']), {'fuel', 'range'})
        b = self.hub.get('car/ev1', {}, self.LIM)[1]['data']
        self.assertEqual((b['charge_pct'], b['charging'], b['range']), (80, True, 150.5))
        self.clean(b)

    def test_hidden_entities_are_not_read(self):
        asked = []
        real = self.ha.get
        self.ha.get = lambda path, timeout=30: asked.append(path) or real(path, timeout)
        self.hub.get('car/car1', {}, self.LIM)
        self.assertEqual(sorted(asked), ['states/sensor.x_fuel', 'states/sensor.x_range'])

    def test_car_with_nothing_allowed_is_empty_not_error(self):
        code, b = self.hub.get('car/van', {}, self.LIM)
        self.assertEqual((code, b['data']['metrics']), (200, {}))
        self.clean(b)

    def test_cache_is_not_shared(self):
        full = self.hub.get('car/car1', {}, self.FULL)[1]['data']
        lim = self.hub.get('car/car1', {}, self.LIM)[1]
        self.assertFalse(lim['cached'])
        self.clean(lim)
        self.assertEqual(self.hub.get('car/car1', {}, self.FULL)[1]['data'], full)
        self.assertEqual((full['odometer'], full['locked']), (12345.6, True))
        self.assertNotIn('limited', full)
        self.clean(self.hub.get('car', {}, self.LIM)[1])
        self.assertIn('lock_state', self.hub.get('car', {}, self.FULL)[1]['data']['cars'][0]['fields'])

    def test_stale_never_serves_the_full_answer(self):
        self.hub.get('car/car1', {}, self.FULL)
        self.ha.fail = True
        self.clock.t += 100
        self.assertEqual(self.hub.get('car/car1', {}, self.LIM)[0], 503)     # only a full last_good exists
        self.ha.fail = False
        self.hub.get('car/car1', {}, self.LIM)
        self.ha.fail = True
        self.clock.t += 100
        code, b = self.hub.get('car/car1', {}, self.LIM)
        self.assertEqual((code, b['stale']), (200, True))
        self.clean(b)

    def test_text_and_http_by_token(self):
        t = self.hub.text('car/ev1', self.hub.get('car/ev1', {}, self.LIM)[1])
        self.assertIn('Charging: yes', t)
        self.assertNotIn('Locked', t)
        srv = MAIN.Server(('127.0.0.1', 0), MAIN.make_handler(self.hub))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        def call(path):
            c = http.client.HTTPConnection('127.0.0.1', srv.server_address[1], timeout=5)
            c.request('GET', path, headers={'Authorization': 'Bearer ' + TOK + '-c'})
            r = c.getresponse()
            return r.status, r.read().decode()
        for path in ('/data/car', '/data/car/car1', '/data/car/car1?format=text', '/data/car?format=text', '/data/car/car1?id=van&format=json'):
            code, body = call(path)
            self.assertEqual(code, 200, path)
            for word in ('odometer', '12345', 'locked', 'lock_state', 'doors'):
                self.assertNotIn(word, body.lower(), path)
        about = [x for x in json.loads(call('/data')[1])['topics'] if x['topic'] == 'car'][0]['description']
        self.assertEqual(about, C.BASIC_DESCRIPTION)

    def test_client_topics_still_applies(self):
        h = H.Hub(self.db, self.ha, dict(self.opts, client_topics=['clara:weather']), clock=self.clock)
        self.assertEqual(h.get('car/car1', {}, self.LIM)[0], 403)


if __name__ == '__main__':
    unittest.main()

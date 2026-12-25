import http.client
import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import cars
import fuel
import jobsdb
import main

# Fake data only: three full tanks. 100 miles on 10 L at 150p/L etc.
ROWS = [
    {'date': '2026-10-01', 'litres': 40, 'cost_gbp': 60.0, 'odometer': 1000, 'full': True},
    {'date': '2026-10-20', 'litres': 30, 'cost_gbp': 45.0, 'odometer': 1300, 'full': True},
    {'date': '2026-11-10', 'litres': 20, 'cost_gbp': 31.0, 'odometer': 1500, 'full': False},   # part fill: no mpg of its own
    {'date': '2026-12-01', 'litres': 25, 'cost_gbp': 38.0, 'odometer': 1700, 'full': True},
]


class Maths(unittest.TestCase):
    def test_stats(self):
        s = fuel.compute([fuel.clean(r) for r in ROWS], today='2026-12-02')
        self.assertEqual(s['n'], 4)
        self.assertEqual(s['month_cost'], 38.0); self.assertEqual(s['month_litres'], 25.0)
        # intervals: 300 mi on 30 L, 400 mi on 45 L (a part fill does not close an interval, but its litres were burnt in it)
        want = [300 / (30 / fuel.GAL), 400 / (45 / fuel.GAL)]
        self.assertEqual(s['mpg'], round(sum(want) / 2, 1))
        self.assertEqual(s['ppm'], round((45 * 100 / 300 + (31 + 38) * 100 / 400) / 2, 1))
        self.assertEqual(s['last']['ppl'], 152.0); self.assertEqual(s['avg_ppl'], round(174 / 115 * 100, 1))
        self.assertEqual(s['series'][0]['date'], '2026-10-01'); self.assertEqual(s['rows'][0]['date'], '2026-12-01')
        self.assertEqual(s['odometer'], 1700)

    def test_empty_and_no_odometer(self):
        s = fuel.compute([], today='2026-12-02')
        self.assertEqual((s['n'], s['last'], s['mpg'], s['series'], s['month_cost']), (0, None, None, [], 0))
        s = fuel.compute([fuel.clean({'date': '2026-12-01', 'litres': 10, 'cost_gbp': 15})], today='2026-12-02')
        self.assertIsNone(s['mpg']); self.assertEqual(s['last']['ppl'], 150.0)

    def test_validation(self):
        for bad in ({'litres': 0, 'cost_gbp': 5}, {'litres': 201, 'cost_gbp': 5}, {'litres': 5, 'cost_gbp': 0}, {'litres': 'x', 'cost_gbp': 5}, {'litres': True, 'cost_gbp': 5},
                    {'litres': 5, 'cost_gbp': 5, 'odometer': 'abc'}, {'litres': 5, 'cost_gbp': 5, 'date': '2026-13-01'}, {'litres': 5, 'cost_gbp': 5, 'full': 'yes'}, 'x'):
            with self.assertRaises(fuel.Invalid, msg=str(bad)): fuel.clean(bad)


class Api(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.addCleanup(jobsdb.close_all)
        self.svc = main.Services(self.temp.name, {'api_token': 'read', 'api_admin_token': 'admin'}, ha=type('H', (), {'get': lambda self, p, t=30: []})())
        self.car = self.svc.cars.save({'source': 'ha_entities', 'name': 'Petrol', 'fuel_type': 'petrol', 'entities': {'fuel': 'sensor.fuel'}, 'actions': {}})['id']
    def call(self, method, path, token='admin', body=None):
        server = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(self.svc)); threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port); headers = {'Authorization': 'Bearer ' + token} if token else {}
            data = json.dumps(body).encode() if body is not None else None
            if data: headers.update({'Content-Length': str(len(data)), 'Content-Type': 'application/json'})
            conn.request(method, path, data, headers); r = conn.getresponse(); return r.status, json.loads(r.read() or b'{}')
        finally: server.shutdown(); server.server_close()
    def test_import_add_read_delete(self):
        base = '/cars/%s/fuel' % self.car
        self.assertEqual(self.call('GET', base, 'read')[1]['n'], 0)
        code, out = self.call('POST', base + '/import', body={'rows': ROWS}); self.assertEqual((code, out), (200, {'added': 4, 'skipped': 0}))
        self.assertEqual(self.call('POST', base + '/import', body={'rows': ROWS})[1], {'added': 0, 'skipped': 4})   # repeat is harmless
        self.assertEqual(self.call('POST', base + '/import', body={'rows': ROWS + [{'litres': -1, 'cost_gbp': 1}]})[0], 400)
        code, out = self.call('GET', base, 'read'); self.assertEqual((code, out['n'], out['last']['date']), (200, 4, '2026-12-01')); self.assertIsNotNone(out['mpg'])
        code, out = self.call('POST', base, body={'date': '2026-12-02', 'litres': 10, 'cost_gbp': 15, 'odometer': 1800}); self.assertEqual((code, out['n'], out['last']['ppl']), (201, 5, 150.0))
        ident = self.svc.fuel.rows(self.car)[-1]['id']
        self.assertEqual(self.call('DELETE', '%s/%d' % (base, ident))[1], {'removed': True}); self.assertEqual(self.call('GET', base)[1]['n'], 4)
        self.assertEqual(self.call('DELETE', '%s/%d' % (base, ident))[1], {'removed': False})
    def test_read_token_cannot_write_and_unknown_car(self):
        base = '/cars/%s/fuel' % self.car
        self.assertEqual(self.call('POST', base, 'read', {'litres': 5, 'cost_gbp': 5})[0], 405)
        self.assertEqual(self.call('POST', base + '/import', 'read', {'rows': ROWS})[0], 405)
        self.assertEqual(self.call('DELETE', base + '/1', 'read')[0], 405)
        self.assertEqual(self.call('GET', '/cars/%s/fuel' % ('0' * 32), 'read')[0], 400)
        self.assertEqual(self.call('GET', base, None)[0], 401)
    def test_fuel_rows_are_kept_per_car_and_bus_answers_still_work(self):
        other = self.svc.cars.save({'source': 'ha_entities', 'name': 'Other', 'fuel_type': 'petrol', 'entities': {'fuel': 'sensor.f2'}, 'actions': {}})['id']
        self.svc.fuel.add(self.car, ROWS[0]); self.assertEqual(self.svc.fuel.stats(other)['n'], 0)
        j = jobsdb.shared(str(self.svc.root), legacy_dir=str(self.svc.bus.folder)); self.assertEqual(j.set_override('OP-12345', 'single')[0], True); self.assertEqual(j.overrides()['12345'], 'single')
        self.assertEqual(j.db.schema_version(), len(jobsdb.MIGRATIONS))
    def test_string_lease_attributes_are_kept(self):
        states = [{'entity_id': 'sensor.a', 'state': '20055', 'attributes': {'unit_of_measurement': 'mi', 'lease_end_allowance': '24000', 'odometer': 'n/a'}}]
        m = cars.build('x', cars.validate({'source': 'ha_entities', 'name': 'T', 'fuel_type': 'petrol', 'entities': {'allowed_mileage': 'sensor.a'}, 'actions': {}}), states)['metrics']['allowed_mileage']
        self.assertEqual(m['lease_end_allowance'], 24000.0); self.assertNotIn('odometer', m)

if __name__ == '__main__': unittest.main()

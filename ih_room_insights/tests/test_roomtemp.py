import os, sys, unittest, tempfile
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import roomtemp as RT
import engine as E
from ihlib import db as ihdb

ST = {
    'sensor.fire_temp': {'state': '19.1', 'attributes': {'device_class': 'temperature'}},
    'sensor.fire_hum': {'state': '50', 'attributes': {'device_class': 'humidity'}},
    'climate.living_trv': {'state': 'heat', 'attributes': {'current_temperature': 17.3}},
    'climate.bed_a': {'state': 'heat', 'attributes': {'current_temperature': 18.0}},
    'climate.bed_b': {'state': 'heat', 'attributes': {'current_temperature': 19.0}},
    'climate.bath_underfloor': {'state': 'heat', 'attributes': {'current_temperature': 22.0}},
    'input_number.heating_target_living': {'state': '21'},
    'input_number.heating_target_bedroom': {'state': '19'},
}
AREAS = [['Living', ['sensor.fire_temp', 'sensor.fire_hum', 'climate.living_trv']],
         ['Bedroom', ['climate.bed_a', 'climate.bed_b']], ['Bathroom', ['climate.bath_underfloor']], ['Empty', []]]


class Pure(unittest.TestCase):
    def test_map(self):
        m = RT.room_map(AREAS, ST, ['underfloor'])
        self.assertEqual(sorted(m), ['bedroom', 'living'])
        self.assertEqual(m['living']['sensors'], ['sensor.fire_temp'])
        self.assertEqual(m['living']['valves'], ['climate.living_trv'])

    def test_source(self):
        self.assertEqual(RT.room_temperature(['19.1'], [17.3]), (19.1, 'sensor', 1))
        self.assertEqual(RT.room_temperature(['unavailable'], [18, 19]), (18.5, 'valves', 2))
        self.assertEqual(RT.room_temperature([], [None, 99]), (None, 'none', 0))

    def test_would_set(self):
        self.assertEqual(RT.would_set(21, 19.1), 22.0)      # 21 + .5*1.9 = 21.95 -> 22.0
        self.assertEqual(RT.would_set(21, 23), 20.0)
        self.assertEqual(RT.would_set(21, 0.5, hi=22), 22.0)  # clamped
        self.assertEqual(RT.would_set(21, 40, lo=18), 18.0)
        self.assertIsNone(RT.would_set(None, 19))

    def test_overrides(self):
        m = RT.apply_overrides(RT.room_map(AREAS, ST), [{'room': 'Bedroom', 'sensors': ['sensor.x'], 'target': 'input_number.t'}])
        self.assertEqual(m['bedroom']['sensors'], ['sensor.x'])
        self.assertEqual(RT.target_entity('bedroom', m), 'input_number.t')
        self.assertEqual(RT.target_entity('living', m), 'input_number.heating_target_living')


class FakeHA:
    def __init__(self): self.posts = []
    def get(self, path, timeout=30): return [dict(v, entity_id=k) for k, v in ST.items()]
    def post(self, path, data=None, timeout=30):
        self.posts.append((path, data))
        return AREAS if path == 'template' else None
    def call_service(self, *a): raise AssertionError('no service calls')


class Eng(unittest.TestCase):
    def test_run_and_publish(self):
        d = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        ha = FakeHA()
        eng = E.Engine(d, ha, {}, clock=lambda: datetime(2026, 12, 19, 3, 0, tzinfo=timezone.utc))
        out = eng.room_temperatures(eng.clock())
        self.assertEqual(out['living']['temp'], 19.1)
        self.assertEqual(out['living']['source'], 'sensor')
        self.assertEqual(out['living']['would_set'], 22.0)
        self.assertEqual(out['bedroom']['temp'], 18.5)
        self.assertEqual(out['bedroom']['source'], 'valves')
        self.assertEqual(d.query('SELECT COUNT(*) FROM room_temp')[0][0], 2)
        eng.publish({'rooms': {}, 'frozen': [], 'mould': {}, 'mould_pct': 70, 'mould_hours': 2, 'room_temps': out})
        pubs = [p for p in ha.posts if p[0].startswith('states/sensor.room_temp_')]
        self.assertEqual(sorted(p[0] for p in pubs), ['states/sensor.room_temp_bedroom', 'states/sensor.room_temp_living'])

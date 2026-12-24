"""ih_data sensors topic: allowlist, device classes, unavailable, room filter, client scope. No network."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import sensors as S
from ihlib import db as ihdb

NOW = 1_796_731_200.0
TOK = 'client-token-0123456789'
ENTS = ['sensor.snug_temp|Snug temperature', 'sensor.snug_hum|Snug humidity', 'sensor.hall_batt|Hall battery', 'sensor.gone|Spare room temperature',
        'sensor.power|Power', 'bad entity|x']


def st(eid, state, dc, unit):
    return {'entity_id': eid, 'state': state, 'last_changed': '2026-12-19T01:00:00+00:00', 'attributes': {'device_class': dc, 'unit_of_measurement': unit}}


STATES = [st('sensor.snug_temp', '19.46', 'temperature', 'C'), st('sensor.snug_hum', 'unavailable', 'humidity', '%'),
          st('sensor.hall_batt', '87', 'battery', '%'), st('sensor.power', '500', 'power', 'W'), st('sensor.secret_other', '1', 'temperature', 'C')]


class FakeHA:
    def get(self, path, timeout=30):
        return STATES


def hub(clients=('clara',)):
    d = tempfile.mkdtemp()
    o = {'clients': ['clara:' + TOK, 'other:' + TOK + 'x'], 'sensors_clients': list(clients), 'sensors_entities': ENTS}
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), FakeHA(), o, clock=lambda: NOW)


class T(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(len(S.parse_entities(ENTS)), 5)
        self.assertEqual(S.parse_entities(['sensor.a'])[0], ('sensor.a', 'sensor.a'))

    def test_values_and_unavailable(self):
        code, b = hub().get('sensors', {}, 'clara')
        self.assertEqual(code, 200)
        rows = {r['label']: r for r in b['data']['sensors']}
        self.assertEqual(rows['Snug temperature']['value'], 19.5)
        self.assertEqual(rows['Hall battery']['value'], 87.0)
        self.assertEqual(rows['Snug humidity']['status'], 'unavailable')
        self.assertEqual(rows['Spare room temperature']['status'], 'unavailable')   # entity missing from HA
        self.assertIn('not a temperature', rows['Power']['status'])               # wrong device class never shown
        self.assertNotIn('secret_other', str(b))                                  # not on the list, never shown

    def test_room(self):
        code, b = hub().get('sensors', {'room': 'SNUG'}, 'clara')
        self.assertEqual([r['label'] for r in b['data']['sensors']], ['Snug temperature', 'Snug humidity'])

    def test_403_for_others(self):
        self.assertEqual(hub().get('sensors', {}, 'other')[0], 403)
        self.assertEqual(hub(clients=()).get('sensors', {}, 'clara')[0], 403)

    def test_ingress_ok_and_no_list(self):
        self.assertEqual(hub().get('sensors', {}, 'ingress page')[0], 200)
        d = tempfile.mkdtemp()
        h = H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), FakeHA(), {'sensors_clients': ['clara']}, clock=lambda: NOW)
        self.assertEqual(h.get('sensors', {}, 'clara')[0], 400)

    def test_text(self):
        h = hub()
        code, b = h.get('sensors', {'room': 'snug'}, 'clara')
        self.assertEqual(h.text('sensors', b), 'Snug temperature: 19.5 C\nSnug humidity: unavailable')


if __name__ == '__main__':
    unittest.main()

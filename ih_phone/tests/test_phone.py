import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine as E
from ihlib import db as ihdb

TA, TB, TC = 'a' * 20, 'b' * 20, 'c' * 20


class FakeHA:
    def get(self, path, timeout=30):
        def s(e, v, **a):
            return {'entity_id': e, 'state': v, 'attributes': a}
        return [s('sensor.pa_battery_level', '80', unit_of_measurement='%'), s('sensor.pa_steps', '1234'),
                s('sensor.pa_heart_rate', '61'), s('sensor.pa_geocoded_location', '1 Secret Street'),
                s('sensor.pa_ssid', 'wifi'), s('sensor.pa_unrelated', 'x'), s('sensor.pa_sleep_deep', 'unavailable'),
                s('sensor.pb_battery_level', '50'), s('sensor.pb_heart_rate', '99'),
                s('device_tracker.ta', 'home', latitude=51.0, longitude=-1.0), s('device_tracker.tb', 'not_home')]


OPTS = {'owners': ['person_a|device_tracker.ta|sensor.pa_', 'person_b|device_tracker.tb|sensor.pb_'],
        'tokens': ['person_a|' + TA, 'person_b|' + TB, 'person_c|' + TC, 'x|short'],
        'enabled_people': ['person_a']}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = ihdb.open(os.path.join(self.tmp, 'ih.db'), E.MIGRATIONS)
        self.now = 1_800_000_000
        self.e = E.Engine(self.db, FakeHA(), OPTS, clock=lambda: self.now)
        self.e.collect()

    def test_allow_and_deny_lists(self):
        got = {r[0] for r in self.db.query("SELECT metric FROM samples WHERE person='person_a'")}
        self.assertEqual(got, {'battery_level', 'steps', 'heart_rate', 'zone'})

    def test_zone_name_only_no_coordinates(self):
        dump = str(self.db.query('SELECT * FROM samples'))
        self.assertNotIn('51.0', dump)
        self.assertNotIn('Secret', dump)

    def test_own_data_served(self):
        c, b = self.e.serve(TA, '/phone/person_a/latest')
        self.assertEqual(c, 200)
        self.assertEqual(b['metrics']['steps']['value'], '1234')
        self.assertEqual(b['metrics']['zone']['value'], 'home')

    def test_other_persons_token_cannot_read(self):
        for tok in (TB, TC):
            c, b = self.e.serve(tok, '/phone/person_a/latest')
            self.assertEqual(c, 403)
            self.assertNotIn('metrics', b)

    def test_person_not_enabled_is_refused(self):
        c, b = self.e.serve(TB, '/phone/person_b/latest')
        self.assertEqual(c, 403)
        self.assertNotIn('metrics', b)
        self.assertEqual(self.e.serve(TC, '/phone/person_c/latest')[0], 403)

    def test_enabling_serves(self):
        self.e.enabled.add('person_b')
        self.assertEqual(self.e.serve(TB, '/phone/person_b/latest')[0], 200)
        self.assertEqual(self.e.serve(TB, '/phone/person_a/latest')[0], 403)

    def test_bad_and_short_tokens(self):
        self.assertEqual(self.e.serve('', '/phone/person_a/latest')[0], 401)
        self.assertEqual(self.e.serve('nope', '/phone/person_a/latest')[0], 401)
        self.assertEqual(self.e.serve('short', '/phone/x/latest')[0], 401)

    def test_history_and_audit(self):
        c, b = self.e.serve(TA, '/phone/person_a/history?metric=steps&days=7')
        self.assertEqual((c, len(b['samples'])), (200, 1))
        self.e.serve(TB, '/phone/person_a/latest')
        st = [r[0] for r in self.db.query('SELECT status FROM audit ORDER BY id')]
        self.assertEqual(st, [200, 403])

    def test_retention(self):
        self.now += 91 * 86400
        self.e.collect()
        self.assertEqual(self.db.query('SELECT COUNT(*) FROM samples WHERE at<?', (self.now - 90 * 86400,))[0][0], 0)


class HeartTests(unittest.TestCase):
    def test_walking_average_and_sensor_time(self):
        class HA:
            def get(self, path, timeout=30):
                return [{'entity_id': 'sensor.pa_walking_heart_rate_average', 'state': '90', 'attributes': {}, 'last_updated': '2027-01-01T00:00:00+00:00'},
                        {'entity_id': 'sensor.pa_heart_pulse', 'state': '60', 'attributes': {}, 'last_updated': 'bad'}]
        db = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        e = E.Engine(db, HA(), OPTS, clock=lambda: 1_800_000_000)
        e.collect()
        e.collect()
        m = e.serve(TA, '/phone/person_a/latest')[1]['metrics']
        self.assertEqual(m['walking_heart_rate']['at'], 1_798_761_600)
        self.assertEqual(m['heart_pulse']['at'], 1_800_000_000)
        self.assertEqual(len(db.query("SELECT 1 FROM samples WHERE metric='walking_heart_rate'")), 1)


if __name__ == '__main__':
    unittest.main()


class WithingsTests(unittest.TestCase):
    def test_withings_pulse_second_prefix_and_only_allowlisted(self):
        class HA:
            def get(self, path, timeout=30):
                s = lambda e, v: {'entity_id': e, 'state': v, 'attributes': {'unit_of_measurement': 'bpm'}}
                return [s('sensor.pa_heart_rate', '61'), s('sensor.withings_heart_pulse', '64'), s('sensor.withings_secret_thing', '1'),
                        s('sensor.other_heart_pulse', '70')]
        tmp = tempfile.mkdtemp()
        db = ihdb.open(os.path.join(tmp, 'ih.db'), E.MIGRATIONS)
        e = E.Engine(db, HA(), {'owners': ['person_a||sensor.pa_,sensor.withings_'], 'tokens': ['person_a|' + TA], 'enabled_people': ['person_a']}, clock=lambda: 1_800_000_000)
        e.collect()
        got = {r[0]: r[1] for r in db.query("SELECT metric,value FROM samples WHERE person='person_a'")}
        self.assertEqual(got, {'heart_rate': '61', 'heart_pulse': '64'})
        c, b = e.serve(TA, '/phone/person_a/latest')
        self.assertEqual(b['metrics']['heart_pulse']['value'], '64')
        self.assertEqual(e.serve(TB, '/phone/person_a/latest')[0], 401)

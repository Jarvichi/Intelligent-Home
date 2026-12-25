import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import plugins.car_log as car_log


class Ctx:
    def __init__(self, settings, states, saved):
        self.settings, self.saved, self.published, self.dry = settings, saved, {}, False
        self.now = dt.datetime(2026, 12, 25, 2, 0)
        self.ha = type('HA', (), {'state': lambda _, e: states.get(e)})()
        self.state = self

    def load(self, key):
        return self.saved.get(key, {})

    def save(self, key, value):
        self.saved[key] = value

    def publish(self, entity, state, attributes):
        self.published[entity] = (state, attributes)

    def log(self, text):
        pass


FIRST = dict(car_log.DEFAULTS, soc_entity='sensor.a_soc', plug_entity='sensor.a_plug', rate_entity='sensor.rate',
             publish_entity='sensor.a_history')
SECOND = {'id': 'second', 'soc_entity': 'sensor.b_soc', 'plug_entity': 'sensor.b_plug', 'plug_value': 'CONNECTED',
          'rate_entity': 'sensor.rate', 'battery_kwh': 79.0, 'publish_entity': 'sensor.b_history', 'friendly_name': 'B history'}


class TwoCars(unittest.TestCase):
    def test_each_car_keeps_its_own_sessions_and_sensor(self):
        states = {'sensor.a_soc': '50', 'sensor.a_plug': 'unplugged', 'sensor.b_soc': '60', 'sensor.b_plug': 'Connected', 'sensor.rate': '0.10'}
        saved = {}
        ctx = Ctx(dict(FIRST, cars=[SECOND]), states, saved)
        car_log.run(ctx)
        states['sensor.b_soc'] = '70'
        car_log.run(ctx)
        self.assertEqual(ctx.published['sensor.a_history'][1]['n'], 0)
        state, attributes = ctx.published['sensor.b_history']
        self.assertEqual(attributes['n'], 1)
        self.assertEqual(attributes['friendly_name'], 'B history')
        self.assertEqual(attributes['last']['kwh'], 8.98)
        self.assertEqual(state, '0.9')
        self.assertEqual(sorted(saved), ['charges', 'charges.second'])

    def test_extra_car_never_reads_the_first_cars_entities(self):
        ctx = Ctx(dict(FIRST, cars=[{'id': 'second'}]), {'sensor.a_soc': '50', 'sensor.a_plug': 'x'}, {})
        car_log.run(ctx)
        self.assertEqual(sorted(ctx.saved), ['charges'])


if __name__ == '__main__':
    unittest.main()

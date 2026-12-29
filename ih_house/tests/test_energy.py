import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import energy
import house
import ui_server

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
M = 'octopus_energy_electricity_abc_123_'


def st(eid, state='x', **attrs):
    return {'entity_id': eid, 'state': state, 'attributes': attrs}


def rate(a, b, p):
    return {'start': '2026-01-01T%s:00+00:00' % a, 'end': '2026-01-01T%s:00+00:00' % b, 'value_inc_vat': p}


class Prices(unittest.TestCase):
    def test_future_slots_and_first_cheap_run(self):
        rows = [rate('11:00', '11:30', 0.01), rate('12:00', '12:30', 0.3), rate('12:30', '13:00', 0.1),
                rate('13:00', '13:30', 0.1), rate('13:30', '14:00', 0.3), rate('14:00', '14:30', 0.1)]
        d = energy.prices(house.index_states([st('event.' + M + 'current_day_rates', rates=rows)]), NOW)
        self.assertEqual(len(d['slots']), 5)
        self.assertEqual((d['cheap']['price'], d['cheap']['end'] - d['cheap']['start']), (0.1, 3600))

    def test_flat_export_and_bad_data(self):
        by = house.index_states([st('event.' + M + 'current_day_rates', rates=[rate('12:00', '12:30', 0.2), None, {'start': 'x'}]),
                                 st('event.octopus_energy_electricity_abc_1_export_current_day_rates', rates=[rate('13:00', '13:30', 0.05)])])
        d = energy.prices(by, NOW)
        self.assertEqual([len(d['slots']), d['cheap']], [1, None])
        self.assertEqual(energy.prices({}, NOW), {'slots': [], 'cheap': None})


class Rounding(unittest.TestCase):
    def test_price_is_not_rounded_before_display(self):
        by = house.index_states([st('event.' + M + 'current_day_rates', rates=[rate('12:00', '12:30', 0.133488)])])
        self.assertEqual('%.1f' % (energy.prices(by, NOW)['slots'][0]['price'] * 100), '13.3')


class Sessions(unittest.TestCase):
    def test_next_and_now(self):
        by = house.index_states([
            st('event.octopus_energy_a_1_octoplus_saving_session_events', joined_events=[{'start': '2026-01-02T17:00:00+00:00', 'end': '2026-01-02T18:00:00+00:00'}]),
            st('event.octopus_energy_a_1_octoplus_free_electricity_session_events', events=[{'start': '2026-01-01T11:00:00+00:00', 'end': '2026-01-01T13:00:00+00:00'}])])
        saving, free = energy.sessions(by, NOW)
        self.assertIsNone(saving['now'])
        self.assertTrue(saving['next'])
        self.assertTrue(free['now'])

    def test_unavailable_is_not_none_coming(self):
        d = energy.sessions(house.index_states([st('binary_sensor.octopus_energy_a_1_octoplus_saving_sessions', 'unavailable')]), NOW)
        self.assertEqual(d, [{'title': 'Saving sessions', 'known': False, 'now': None, 'next': None}])


class Graphs(unittest.TestCase):
    ROWS = [{'state': '100', 'last_changed': '2026-01-01T11:00:00+00:00'}, {'state': '300', 'last_changed': '2026-01-01T11:05:00+00:00'},
            {'state': 'unavailable', 'last_changed': '2026-01-01T11:06:00+00:00'}]

    def test_buckets(self):
        self.assertEqual([p[1] for p in energy.graph(self.ROWS, NOW, 'mean')], [200.0])
        self.assertEqual([p[1] for p in energy.graph(self.ROWS, NOW, 'last')], [300.0])
        d = house.energy_payload(house.index_states([st('sensor.' + M + 'current_demand', '5')]), {'demand': self.ROWS}, NOW)
        self.assertEqual([g['key'] for g in d['graphs']], ['demand'])

    def test_latest_is_the_current_state(self):
        by = house.index_states([st('sensor.' + M + 'current_demand', '695')])
        self.assertEqual(energy.extras(by, {'demand': self.ROWS}, NOW)['graphs'][0]['latest'], 695.0)
        by = house.index_states([st('sensor.' + M + 'current_demand', 'unavailable')])
        self.assertIsNone(energy.extras(by, {'demand': self.ROWS}, NOW)['graphs'][0]['latest'])

    def test_history_read_is_cached_and_survives_failure(self):
        class Ha:
            calls = 0

            def get(self, path):
                self.calls += 1
                if self.calls > 1:
                    raise OSError
                return [[{'state': '1'}]]
        ha, by = Ha(), house.index_states([st('sensor.' + M + 'current_demand', '5')])
        ui_server._history.clear()
        self.assertEqual(ui_server.fetch_history(ha, by, 1000)['demand'], [{'state': '1'}])
        ui_server.fetch_history(ha, by, 1100)
        self.assertEqual(ha.calls, 1)
        self.assertEqual(ui_server.fetch_history(ha, by, 2000)['demand'], [{'state': '1'}])


if __name__ == '__main__':
    unittest.main()

"""One test per Today condition. Made-up names and states only."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import house as H
import today as T

NOW = datetime(2026, 6, 10, 19, 0, tzinfo=timezone.utc)


def st(state, changed=None, **attrs):
    return {'state': state, 'attributes': attrs, 'last_changed': (changed or NOW).isoformat()}


def ago(**kw):
    return (NOW - timedelta(**kw)).isoformat()


def rows(states, now=NOW, reg=None):
    out = T.build(states, now, reg)
    assert out['issues'] == [], out['issues']
    return out['rows']


def titles(states, **kw):
    return [r['title'] for r in rows(states, **kw)]


class Today(unittest.TestCase):
    def has(self, states, text, **kw):
        got = titles(states, **kw)
        self.assertTrue(any(text in t for t in got), (text, got))

    def none(self, states, **kw):
        self.assertEqual(titles(states, **kw), [])

    def test_no_states(self):
        self.assertFalse(T.build({}, NOW)['available'])

    def test_bins(self):
        key = 'sensor.waste_collection_schedule_recycling_collection'
        self.has({key: st('x', **{'2026-06-11': 'Recycling'})}, 'Bins TOMORROW: Recycling')
        self.has({key: st('x', **{'2026-06-10': 'Recycling'})}, 'collected today')
        self.has({key: st('x', **{'2026-06-15': 'Recycling'})}, 'Bins Mon 15 Jun')

    def test_dishwasher(self):
        flag, at = 'input_boolean.dishwasher_needs_unloading', 'input_datetime.dishwasher_finished_at'
        self.has({flag: st('on'), at: st('2026-06-10 18:00:00')}, 'cooling')
        self.has({flag: st('on'), at: st('2026-06-10 09:00:00')}, 'ready to unload')
        self.none({flag: st('off')})

    def test_free_power_oven_wheel_booking(self):
        ev = 'event.octopus_energy_x_octoplus_power_up_events'
        a, b, c = [(NOW + timedelta(hours=h)).isoformat() for h in (-1, 1, 2)]
        states = {ev: st('x', events=[{'start': a, 'end': b}, {'start': b, 'end': c}]), 'input_boolean.oven_needs_a_clean': st('on'),
                  'input_text.wheel_of_fortune_result': st('spun 2'), 'input_text.free_electricity_auto_book_status': st('failed: x')}
        for text in ('Free electricity NOW, until 21:00', 'Oven needs a clean', 'wheel ×2', 'booking failed'):
            self.has(states, text)

    def test_robot_not_run_parts_and_faults(self):
        states = {'vacuum.r_one': st('docked', friendly_name='Robo'), 'sensor.robo_last_completed_run': st(ago(days=3)),
                  'sensor.r_one_filter_lifespan': st('5')}
        self.has(states, 'Robo hasn’t run for 3 days')
        self.has(states, 'Robo: replace filter')
        self.has({'vacuum.a': st('unavailable')}, 'a is offline')
        self.has({'vacuum.a': st('error'), 'sensor.a_error': st('5', description='DustbagError: dust bag full')}, 'a: dust bag full')
        self.has({'vacuum.a': st('cleaning', NOW - timedelta(hours=3))}, 'lost? out 3h')
        self.has({'vacuum.a': st('idle'), 'sensor.a_last_error': st(ago(hours=1), code=7)}, 'stopped, error 7')

    def test_mower_stored_or_out_of_season(self):
        states = {'lawn_mower.m': st('docked'), 'sensor.m_last_completed_run': st(ago(days=9))}
        self.has(states, 'hasn’t run')
        self.none(states, now=NOW.replace(month=12))
        self.none(dict(states, **{'input_boolean.m_stored_for_winter': st('on')}))

    def test_kindle(self):
        self.has({'sensor.kindle_last_seen': st(ago(hours=3))}, 'checked in, 3 h')
        self.has({'sensor.kindle_last_seen': st(ago(minutes=5)), 'sensor.kindle_battery': st('15')}, 'Charge the Kindle, 15%')

    def test_safety_backup_frost_health(self):
        self.has({'binary_sensor.hall_smoke': st('on', device_class='smoke')}, 'SMOKE ALARM')
        self.has({'binary_sensor.smoke_alarm_offline': st('on')}, 'Smoke alarm is offline')
        self.has({'binary_sensor.pi_hole_down': st('on')}, 'Pi-hole is down')
        self.has({'sensor.backup_last_successful_automatic_backup': st(ago(days=4))}, 'No backup for 4 days')
        self.has({'sensor.weather_forecast': st('x', daily=[{'templow': 8}, {'templow': 1}])}, 'Frost tonight')
        self.has({'sensor.system_monitor_disk_free': st('4')}, 'disk almost full')

    def test_batteries(self):
        e = 'sensor.door_battery'
        reg = {'devices': {'d': {'name': 'Door sensor', 'model_id': 'SWD', 'area_id': 'h'}}, 'entities': {e: {'device_id': 'd'}}, 'area_names': {'h': 'Hall'}}
        r = rows({e: st('9', device_class='battery')}, reg=reg)[0]
        self.assertEqual(r['title'], 'Door sensor (Hall): 9%')
        self.assertIn('Battery type: 2×AAA', r['more'])
        self.has({e: st('unavailable', device_class='battery')}, 'offline, check battery', reg=reg)
        self.none({e: st('80', device_class='battery')}, reg=reg)
        self.none({e: st('9', device_class='battery'), 'input_text.kindle_ignored_devices': st('d')}, reg=reg)

    def test_tomorrow_and_messages(self):
        states = {'sensor.family_tomorrow_first_event': st('09:00|Dentist'), 'input_text.kindle_msg_1': st('Parcel | at the door')}
        self.assertEqual(titles(states), ['Parcel', 'Tomorrow 09:00, Dentist'])
        self.none({'sensor.family_tomorrow_first_event': st('09:00|Dentist')}, now=NOW.replace(hour=12))

    def test_tab_is_built(self):
        out = H.build_all({'binary_sensor.pi_hole_down': st('on')}, None, NOW.date(), now=NOW)
        self.assertEqual(out['data']['today']['rows'][0]['kind'], 'pihole')


if __name__ == '__main__':
    unittest.main()

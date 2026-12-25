"""battery_watch plugin: forecast maths, drop-outs, swap detector, dry/live. Fake clock, fake Home Assistant, fictional devices."""
import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.state
from plugins import battery_watch as B

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
T = NOW.timestamp()
DAY = int(T // 86400)


def days(vals):
    """vals = one mean per day, oldest first, ending today -> {day: [mean]}"""
    n = len(vals)
    return {DAY - n + 1 + i: [v] for i, v in enumerate(vals)}


class Maths(unittest.TestCase):
    def fc(self, series, model='SML001', states=None, solo=None, skip=()):
        ents = [{'entity_id': 'sensor.a_battery', 'device_id': 'd1', 'area_id': 'ar1'}]
        devs = [{'id': 'd1', 'model_id': model, 'name': 'Hall sensor'}]
        st = {'sensor.a_battery': '60'} if states is None else states
        return B.forecast({'sensor.a_battery': series}, st, ents, devs, [{'area_id': 'ar1', 'name': 'Hall'}], solo or {}, T, UTC, skip).get('sensor.a_battery')

    def test_slope_and_floor_motion_sensor(self):
        # 100 down by 2/day for 21 days: 60 now; Hue motion floor 25 -> (60-25)/2 = 17.5 days
        r = self.fc(days([100 - 2 * i for i in range(21)]))
        self.assertEqual(r['d'], 17.5)
        self.assertEqual(r['r'], 60.0)
        self.assertEqual(r['e'], '2026-12-21')
        self.assertEqual(r['c'], '2026-12-14')
        self.assertEqual((r['n'], r['a'], r['k'], r['b']), ('Hall sensor', 'Hall', 'Hue motion sensor', '2×AAA'))
        self.assertEqual(r['p'], '60')

    def test_default_floor_is_5(self):
        r = self.fc(days([100 - 2 * i for i in range(21)]), model='XYZ')
        self.assertEqual(r['d'], 27.5)

    def test_reset_jump_restarts_series(self):
        # old battery drained to 20, then a new one at 100 (jump 80): only 3 days since -> no forecast
        r = self.fc(days([40, 30, 20, 100, 99, 98]))
        self.assertIsNone(r['d'])
        r = self.fc(days([40, 30, 20] + [100 - i for i in range(8)]))
        self.assertIsNotNone(r['d'])

    def test_too_short_or_flat(self):
        self.assertIsNone(self.fc(days([90, 89, 88, 87, 86, 85]))['d'])          # 6 days
        self.assertIsNone(self.fc(days([90, 90, 90, 90, 90, 90, 89.5]))['d'])    # fall < 2

    def test_stuck_at_100(self):
        r = self.fc(days([100.0] * 9))
        self.assertEqual(r['s'], 1)
        self.assertIsNone(r['d'])
        self.assertNotIn('s', self.fc(days([100.0] * 8 + [98.0])))

    def test_solo_flag_and_skip(self):
        self.assertEqual(self.fc(days([100.0] * 9), solo={'sensor.a_battery': 2})['f'], 2)
        self.assertIsNone(self.fc(days([100.0] * 9), skip=['sensor.a_battery']))
        self.assertIsNone(self.fc(days([100.0] * 9), states={}))   # gone entity

    def test_device_battery_type_setting(self):
        ents = [{'entity_id': 'sensor.a_battery', 'device_id': 'd1'}]
        devs = [{'id': 'd1', 'model': 'XYZ', 'name': 'Pack'}]
        r = B.forecast({'sensor.a_battery': days([50.0] * 3)}, {'sensor.a_battery': '50'}, ents, devs, [], {}, T, UTC, (), {'d1': 'recharge the battery pack'})
        self.assertEqual(r['sensor.a_battery']['b'], 'recharge the battery pack')

    def test_keys(self):
        r = self.fc(days([100 - 2 * i for i in range(21)]))
        self.assertEqual(set(r), set('derc') | set('pnakb'))

    def test_day_series_units(self):
        ms = (DAY * 86400 + 3600) * 1000
        self.assertEqual(B.day_series({'x': [{'start': ms, 'mean': 5}, {'start': ms, 'mean': None}, {'start': '2026-12-03T05:00:00+00:00', 'mean': 7}]}),
                         {'x': {DAY: [5, 7]}})


def row(state, ts):
    return {'state': state, 'last_updated': dt.datetime.fromtimestamp(ts, UTC).isoformat()}


class DropOuts(unittest.TestCase):
    def test_solo_vs_restart(self):
        t0 = T - 3600
        h = {'a': [row('80', t0 - 5000), row('unavailable', t0), row('80', t0 + 600)]}
        for i in range(5):    # five others went offline at the same time: a restart
            h['o%d' % i] = [row('50', t0 - 5000), row('unavailable', t0 + i * 10)]
        self.assertEqual(B.drop_outs(h, T), {})
        del h['o0'], h['o1'], h['o2']   # only 2 others: solo
        self.assertEqual(B.drop_outs(h, T)['a'], 1)

    def test_repeated_unavailable_not_counted_and_old_ignored(self):
        h = {'a': [row('80', T - 9e5), row('unavailable', T - 5e5), row('unavailable', T - 3000)]}
        self.assertEqual(B.drop_outs(h, T), {})

    def test_new_battery_clears_count(self):
        h = {'a': [row('10', T - 100000), row('unavailable', T - 90000), row('10', T - 80000), row('90', T - 70000), row('unavailable', T - 600)]}
        self.assertEqual(B.drop_outs(h, T)['a'], 1)    # only the drop after the jump
        h = {'a': [row('10', T - 100000), row('unavailable', T - 90000), row('10', T - 80000), row('90', T - 70000)]}
        self.assertEqual(B.drop_outs(h, T), {})


class Swap(unittest.TestCase):
    R = lambda self, v: [('sensor.x', str(v), '3×AA', 'Valve')]

    def go(self, st, v, now, stocks=None):
        return B.swap_run(self.R(v), {'AA': 10} if stocks is None else stocks, st, now)

    def test_replacement_after_hold(self):
        st = {}
        self.go(st, 10, 0)
        self.assertEqual(self.go(st, 100, 300)[0], [])          # candidate
        ev, setv, _ = self.go(st, 100, 300 + 540)
        self.assertEqual(setv, {'AA': 7})
        self.assertEqual((ev[0]['pct_before'], ev[0]['pct_after'], ev[0]['stock_before'], ev[0]['stock_after']), (10, 100, 10, 7))

    def test_hold_too_short_and_glitch(self):
        st = {}
        self.go(st, 10, 0)
        self.go(st, 100, 300)
        self.assertEqual(self.go(st, 100, 300 + 539)[1], {})
        st = {}
        self.go(st, 10, 0)
        self.go(st, 100, 300)
        self.assertEqual(self.go(st, 12, 600), ([], {}, 0))     # glitch ended
        self.assertEqual(st['sensor.x']['base'], 10)            # old base kept

    def test_small_rise_and_unavailable(self):
        st = {}
        self.go(st, 10, 0)
        self.go(st, 39, 300)
        self.assertNotIn('cand', st['sensor.x'])
        self.assertEqual(self.go(st, 'unavailable', 600), ([], {}, 0))

    def test_stale_state_reseeds(self):
        st = {'sensor.x': {'base': 5, 't': 0}}
        self.assertEqual(self.go(st, 100, 90000)[2], 1)
        self.assertEqual(st['sensor.x']['base'], 100)

    def test_stock_floor_and_missing_helper_and_rechargeable(self):
        st = {}
        self.go(st, 10, 0, {'AA': 1})
        self.go(st, 100, 300, {'AA': 1})
        self.assertEqual(self.go(st, 100, 900, {'AA': 1})[1], {'AA': 0})
        st = {}
        self.go(st, 10, 0, {})
        self.go(st, 100, 300, {})
        ev, setv, _ = self.go(st, 100, 900, {})
        self.assertEqual((setv, ev[0]['skip']), ({}, 'no stock helper'))
        st = {}
        for v, t in ((10, 0), (100, 300), (100, 900)):
            r = B.swap_run([('sensor.c', str(v), 'recharge the camera (USB)', 'Cam')], {}, st, t)
        self.assertEqual(r[:2], ([], {}))


class FakeHA:
    def __init__(self, bat=60):
        self.bat, self.calls, self.posts, self.ws_calls = bat, [], [], 0
        self.history_rows = []

    def get(self, path, timeout=30):
        self.calls.append(path)
        if path == 'states':
            return [{'entity_id': 'sensor.a_battery', 'state': str(self.bat), 'attributes': {'unit_of_measurement': '%'}},
                    {'entity_id': 'sensor.temp', 'state': '5', 'attributes': {'unit_of_measurement': '°C'}},
                    {'entity_id': 'input_number.battery_stock_aa', 'state': '10', 'attributes': {'friendly_name': 'Battery stock AA'}}]

    def post(self, path, data=None, timeout=30):
        self.posts.append((path, data))

    def call_service(self, domain, service, data=None):
        self.posts.append(('services/%s/%s' % (domain, service), data))

    def history(self, entity, start, end=None):
        return self.history_rows

    def ws_many(self, messages):
        self.ws_calls += 1
        base = (DAY - 20) * 86400 * 1000
        stats = {'sensor.a_battery': [{'start': base + i * 86400000, 'mean': 100.0 - 2 * i} for i in range(21)]}
        return [stats, [{'entity_id': 'sensor.a_battery', 'device_id': 'd1'}], [{'id': 'd1', 'model': 'TRVZB', 'name': 'Valve'}], []]


class Ctx:
    def __init__(self, ha, dry, folder, now=NOW):
        self.ha, self.dry, self.now, self.settings = ha, dry, now, dict(B.DEFAULTS)
        self.state, self.logs = ihlib.state.Store(folder), []

    def log(self, m):
        self.logs.append(m)

    def publish(self, entity, state, attributes=None, timeout=30):
        if self.dry:
            self.log('[DRY] would publish ' + entity)
            return False
        self.ha.post('states/' + entity, {'state': state, 'attributes': attributes})
        return True

    def service(self, d, s, data=None):
        if self.dry:
            self.log('[DRY] would call %s.%s' % (d, s))
            return None
        return self.ha.call_service(d, s, data)


class Alerts(unittest.TestCase):
    TODAY = dt.date(2026, 12, 11)
    FC = {'sensor.kitchen_battery': {'p': '39', 'c': '2026-12-29', 'n': 'Kitchen', 'k': 'door lock', 'a': 'Kitchen', 'b': 'recharge the battery pack'},
          'sensor.far': {'p': '80', 'c': '2027-06-01', 'n': 'Far'}, 'sensor.low': {'p': '20', 'c': None, 'n': 'Low'},
          'sensor.bad': {'p': 'unavailable', 'c': '2026-12-12'}}

    def test_due_by_date_or_percent(self):
        rows, keep = B.due_alerts(self.FC, [], self.TODAY, 21, 25.0)
        self.assertEqual(sorted(keep), ['sensor.kitchen_battery', 'sensor.low'])
        self.assertIn('Kitchen** (door lock in the Kitchen) is at 39%; change it by Tue 29 Dec. Recharge the battery pack.', dict(rows)['sensor.kitchen_battery'])

    def test_sent_once_then_rearmed(self):
        rows, keep = B.due_alerts(self.FC, ['sensor.kitchen_battery', 'sensor.low'], self.TODAY, 21, 25.0)
        self.assertEqual(rows, [])
        fc = dict(self.FC, **{'sensor.low': {'p': '100', 'c': None, 'n': 'Low'}})
        rows, keep = B.due_alerts(fc, keep, self.TODAY, 21, 25.0)
        self.assertEqual(keep, ['sensor.kitchen_battery'])


class RunIt(unittest.TestCase):
    def setUp(self):
        B._LAST.update(ts=0, fc=None)
        self.tmp = tempfile.mkdtemp()

    def test_dry_writes_nothing(self):
        ha = FakeHA()
        c = Ctx(ha, True, self.tmp)
        self.assertTrue(B.run(c))
        self.assertEqual(ha.posts, [])
        self.assertEqual(os.listdir(self.tmp), [])
        self.assertTrue(any('would publish sensor.battery_forecast' in m for m in c.logs))
        self.assertTrue(any('swap: 1 readings' in m for m in c.logs))

    def test_live_publishes_forecast_and_swaps(self):
        ha = FakeHA(bat=10)
        c = Ctx(ha, False, self.tmp)
        B.run(c)
        p = dict((a, b) for a, b in ha.posts)
        f = p['states/sensor.battery_forecast']['attributes']['forecast']['sensor.a_battery']
        self.assertEqual((f['k'], f['b'], f['n']), ('radiator valve', '3×AA', 'Valve'))
        self.assertIn('states/sensor.battery_swap_log', p)     # first run publishes the (empty) log
        ha.bat = 100
        B.run(Ctx(ha, False, self.tmp, NOW + dt.timedelta(minutes=5)))
        ha.posts.clear()
        B.run(Ctx(ha, False, self.tmp, NOW + dt.timedelta(minutes=15)))
        p = dict((a, b) for a, b in ha.posts)
        self.assertEqual(p['services/input_number/set_value'], {'entity_id': 'input_number.battery_stock_aa', 'value': 7})
        rows = p['states/sensor.battery_swap_log']['attributes']['rows']
        self.assertEqual((p['states/sensor.battery_swap_log']['state'], rows[0]['dev']), ('1', 'Valve'))
        self.assertEqual(ha.ws_calls, 1)                        # forecast only once inside 6 h

    def test_forecast_skips_car_platforms(self):
        ents = [{'entity_id': 'sensor.car_battery', 'platform': 'cardata'}]
        series = {'sensor.car_battery': {d: [36.0] for d in range(3)}}
        out = B.forecast(series, {'sensor.car_battery': '36'}, ents, [], [], {}, T, UTC, skip_platforms=B.DEFAULTS['skip_platforms'])
        self.assertEqual(out, {})

    def test_forecast_again_after_6h(self):
        ha = FakeHA()
        B.run(Ctx(ha, True, self.tmp))
        B.run(Ctx(ha, True, self.tmp, NOW + dt.timedelta(hours=6, minutes=5)))
        self.assertEqual(ha.ws_calls, 2)

    def test_forecast_failure_skips_swap(self):
        ha = FakeHA()
        ha.ws_many = lambda m: (_ for _ in ()).throw(OSError('down'))
        c = Ctx(ha, True, self.tmp)
        self.assertFalse(B.run(c))


if __name__ == '__main__':
    unittest.main()

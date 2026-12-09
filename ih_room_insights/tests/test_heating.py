import os, sys, tempfile, unittest
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import heating as H
import engine as E
from ihlib import db as ihdb

UTC = ZoneInfo('UTC')
T0 = datetime(2026, 11, 10, 0, 0, tzinfo=timezone.utc)
NOW = (T0 + timedelta(days=5)).timestamp()
LIVING, OFFICE = 'climate.living_room_thermostat_thermostat', 'climate.office_thermostat_thermostat'
GUEST = 'climate.guest_bedroom_thermostat_thermostat'
ROOMS, BOOST = H.rooms_from_options([{'name': 'Living room', 'climates': [LIVING], 'target': 'input_number.heating_target_living_room'},
                                     {'name': 'Office', 'climates': [OFFICE], 'target': 'input_number.heating_target_office'},
                                     {'name': 'Guest bedroom', 'climates': [GUEST]}])


def r(t, state, **attrs):
    return {'last_updated': t.isoformat(), 'state': state, 'attributes': attrs}


class Race(unittest.TestCase):
    def test_minutes_warm_and_open(self):
        start = T0 + timedelta(days=4, hours=6)
        boiler = [r(start, 'on'), r(start + timedelta(minutes=60), 'off')]
        trvs = {LIVING: [r(start - timedelta(hours=1), 'heat', hvac_action='heating'), r(start + timedelta(minutes=25), 'heat', hvac_action='idle')],
                OFFICE: [r(start - timedelta(hours=1), 'heat', hvac_action='idle')],
                'climate.guest_bedroom_thermostat_thermostat': [r(start - timedelta(hours=1), 'heat', hvac_action='heating')]}
        out = H.race(boiler, trvs, NOW, tz=UTC, rooms=ROOMS)
        rooms = dict(map(tuple, out['last']['rooms']))
        self.assertEqual(rooms['Living room'], 25)
        self.assertEqual(rooms['Office'], 'warm')
        self.assertEqual(rooms['Guest bedroom'], 'open')
        self.assertEqual(out['last']['start'], '06:00')
        self.assertEqual(out['avg']['Living room'], [25, 1])
        self.assertEqual(out['days'], 14)
        self.assertEqual(out['last']['rooms'][0], ['Living room', 25])   # minutes first, then open, then warm

    def test_short_blip_ignored(self):
        s = T0 + timedelta(days=4)
        out = H.race([r(s, 'on'), r(s + timedelta(minutes=5), 'off')], {LIVING: [r(s, 'heat', hvac_action='idle')]}, NOW, tz=UTC, rooms=ROOMS)
        self.assertIsNone(out['last'])
        self.assertEqual(out['avg'], {})


class Nest(unittest.TestCase):
    def test_learns_repeated_steps_ignores_one_off(self):
        rows = []
        for d in range(4):
            day = T0 + timedelta(days=d)
            rows += [r(day + timedelta(hours=6), 'heat', temperature=19), r(day + timedelta(hours=18, minutes=30), 'heat', temperature=21)]
        rows.append(r(T0 + timedelta(days=1, hours=12), 'heat', temperature=24))   # one-off nudge
        rows.sort(key=lambda x: x['last_updated'])
        out = H.nest_schedule(rows, NOW, tz=UTC)
        self.assertEqual(out['days'], 4)
        self.assertEqual([s['c'] for s in out['schedule']], [19.0, 21.0])
        self.assertEqual([s['t'] for s in out['schedule']], [360, 1110])

    def test_no_data(self):
        self.assertEqual(H.nest_schedule([], NOW), {'schedule': [], 'days': 0})


class Days(unittest.TestCase):
    def test_minutes_cost_gas_fire(self):
        day = T0 + timedelta(days=3)
        boiler = [r(day + timedelta(hours=6), 'on'), r(day + timedelta(hours=7), 'off')]
        cost = [r(day + timedelta(days=1, hours=1), '2.50')]
        kwh = [r(day + timedelta(days=1, hours=1), '30.0')]
        out = H.heating_days(boiler, cost, kwh, [day.strftime('%Y-%m-%dT07:15:00')], NOW, tz=UTC)
        row = next(x for x in out['rows'] if x['d'] == day.date().isoformat())
        self.assertEqual((row['min'], row['h'], row['gas'], row['kwh'], row['est']), (60, '1h 00m', '£2.50', 30.0, '£0.69'))
        self.assertEqual(row['fire'], '🔥 07:15')
        self.assertEqual(out['fire_days'], 1)
        self.assertEqual(out['rows'][0]['note'], 'today so far')

    def test_repeated_gas_figure_blanked(self):
        a = T0 + timedelta(days=2, hours=1)
        kwh = [r(a, '30.0'), r(a + timedelta(days=1), '30.0')]
        out = H.heating_days([r(T0, 'off')], [], kwh, [], NOW, tz=UTC)
        got = {x['d']: x['kwh'] for x in out['rows']}
        self.assertEqual(got[(a - timedelta(days=1)).date().isoformat()], 30.0)
        self.assertIsNone(got[a.date().isoformat()])


class GasPerHdd(unittest.TestCase):
    def test_hdd_ratio_groups_and_render(self):
        first = date(2026, 11, 7)
        weather = [r(datetime(2026, 11, 6, tzinfo=timezone.utc), 'sunny', temperature=5.5)]
        prev = [r(datetime(2026, 11, 8, 1, tzinfo=timezone.utc), '50')]   # = figure for 7 Nov
        cur = [r(datetime(2026, 11, 8, 12, tzinfo=timezone.utc), '20'), r(datetime(2026, 11, 8, 20, tzinfo=timezone.utc), '40')]
        res = H.gas_per_degree_day(prev, cur, weather, ['2026-11-07T08:00:00'], NOW, first=first, boost=date(2026, 11, 8),
                                   change=date(2026, 11, 9), tz=UTC)
        rows = {x['d']: x for x in res['rows']}
        self.assertAlmostEqual(rows[date(2026, 11, 7)]['k'], 5.0)   # 50 kWh / (15.5-5.5)
        self.assertEqual(rows[date(2026, 11, 7)]['grp'], 'BEFORE')
        self.assertTrue(rows[date(2026, 11, 7)]['fire'])
        self.assertEqual(rows[date(2026, 11, 8)]['grp'], 'EXCL')
        self.assertEqual((rows[date(2026, 11, 8)]['g'], rows[date(2026, 11, 8)]['est']), (40.0, True))   # fallback = day max
        self.assertEqual(rows[date(2026, 11, 9)]['grp'], 'AFTER')
        self.assertEqual(res['summary']['before']['n'], 1)
        self.assertFalse(res['verdict']['enough_days'])
        txt = H.render_gas_per_hdd(res)
        self.assertIn('VERDICT: NOT YET', txt)
        self.assertIn('40.0*', txt)
        self.assertIn('FIRE', txt)


class Boost(unittest.TestCase):
    def test_boost_day_vs_others(self):
        d1, d2 = date(2026, 11, 7), date(2026, 11, 8)
        s = lambda d, h: datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc)
        cur = [r(s(d1, 12), '30'), r(s(d2, 12), '60')]
        weather = [r(s(d1, 0) - timedelta(hours=1), 'x', temperature=5.5)]
        boiler = [r(s(d1, 6), 'on'), r(s(d1, 8), 'off'), r(s(d2, 6), 'on'), r(s(d2, 11), 'off')]
        trvs = {OFFICE: [r(s(d1, 0) - timedelta(hours=1), 'heat', current_temperature=17.0)]}
        out = H.boost_compare([d1, d2], d2, cur, weather, boiler, trvs, {'input_number.heating_target_office': 20.0}, NOW, tz=UTC, rooms=BOOST)
        x = {q['d']: q for q in out['rows']}
        self.assertEqual(x[d1]['gas'], 30.0)
        self.assertAlmostEqual(x[d1]['kdd'], 3.0)
        self.assertAlmostEqual(x[d2]['boil'], 5.0)
        self.assertEqual(x[d1]['under']['office_thermostat_thermostat'], 24 * 60)
        self.assertEqual(out['verdict']['median_gas'], 30.0)
        self.assertEqual(out['verdict']['test_day']['gas'], 60.0)


class WarmRoom(unittest.TestCase):
    def test_status_read_only(self):
        st = {OFFICE: {'attributes': {'current_temperature': 19.0, 'temperature': 20.0}},
              H.NEST: {'attributes': {'temperature': 19, 'hvac_action': 'idle'}}}
        a = H.warm_room_status(st, OFFICE)
        self.assertEqual((a['current'], a['target'], a['reached'], a['nest_setting']), (19.0, 20.0, False, 19))
        st[OFFICE]['attributes']['current_temperature'] = 20.0
        self.assertTrue(H.warm_room_status(st, OFFICE)['reached'])
        self.assertFalse(H.warm_room_status({}, OFFICE)['reached'])


class StrictHA:
    """Fake HA that FAILS the test on any service call or write."""
    def __init__(self):
        self.reads = []
        self.prefix = 'sensor.octopus_energy_gas_TESTMETER_'

    def get(self, path, timeout=30):
        self.reads.append(path)
        return [{'entity_id': LIVING, 'state': 'heat', 'attributes': {'current_temperature': 19, 'temperature': 21}},
                {'entity_id': self.prefix + 'previous_accumulative_consumption_kwh', 'state': '10', 'attributes': {}}]

    def history(self, ent, start, end=None):
        self.reads.append(ent)
        return [r(T0, 'on' if ent == H.BOILER else 'heat', temperature=19, current_temperature=18, hvac_action='idle')]

    def post(self, *a, **k):
        raise AssertionError('write attempted: post %r' % (a,))

    def call_service(self, *a, **k):
        raise AssertionError('service call attempted: %r' % (a,))

    def __getattr__(self, name):
        if name.startswith(('set_', 'turn_', 'put', 'delete')):
            raise AssertionError('write method used: ' + name)
        raise AttributeError(name)


class NoWrites(unittest.TestCase):
    def test_engine_heating_makes_no_service_call_or_write(self):
        d = ihdb.open(os.path.join(tempfile.mkdtemp(), 'ih.db'), E.MIGRATIONS)
        ha = StrictHA()
        eng = E.Engine(d, ha, {'heating_rooms': [{'name': 'Living room', 'climates': [LIVING]}]}, clock=lambda: T0 + timedelta(days=5))
        out = eng.run_once()   # post/call_service would raise
        h = out['heating']
        self.assertEqual(set(h), {'race', 'nest_schedule', 'heating_days', 'gas_per_degree_day', 'warm_room'})
        self.assertIn(LIVING, h['warm_room'])
        self.assertTrue(ha.reads)
        self.assertIn('sensor.octopus_energy_gas_TESTMETER_previous_accumulative_cost', ha.reads)   # prefix found from the entity list
        self.assertIs(eng.heating_insights(T0 + timedelta(days=5, minutes=5)), eng.heating)   # cached inside the hour

    def test_source_has_no_write_calls(self):
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
        src = open(os.path.join(base, 'heating.py')).read()
        for bad in ('call_service', '.post(', 'urllib', 'requests', 'subprocess', 'open('):
            self.assertNotIn(bad, src)
        self.assertNotIn('call_service', open(os.path.join(base, 'engine.py')).read())

    def test_no_private_meter_id_in_source(self):
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'heating.py')).read()
        self.assertNotRegex(src, r'\d{8,}')

    def test_entities_read_are_history_only(self):
        ents = H.all_entities('sensor.octopus_energy_gas_X_')
        self.assertIn(H.BOILER, ents)
        self.assertTrue(all(e.split('.')[0] in ('binary_sensor', 'climate', 'weather', 'sensor', 'input_number') for e in ents))


if __name__ == '__main__':
    unittest.main()

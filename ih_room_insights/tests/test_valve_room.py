import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import valve_room as V

T0 = 1_800_000_000


def iso(t):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def valve(points):   # (minute, cur, target, action)
    return [{'state': 'heat', 'last_updated': iso(T0 + m * 60), 'attributes': {'current_temperature': c, 'temperature': t, 'hvac_action': a}} for m, c, t, a in points]


def sens(points):
    return [{'state': str(v), 'last_updated': iso(T0 + m * 60), 'attributes': {}} for m, v in points]


class Events(unittest.TestCase):
    def run_it(self, v, r, b, tgt=None, gap=1.0, mins=30, end=240):
        return V.find_events(v, r, tgt or [], b, T0, T0 + end * 60, gap, mins)

    def test_event_when_valve_warm_room_cold_boiler_on(self):
        ev = self.run_it(valve([(0, 20.8, 21, 'idle')]), sens([(0, 19.0)]), [{'state': 'on', 'last_updated': iso(T0), 'attributes': {}}])
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]['gap'], 2.0)
        self.assertTrue(ev[0]['ongoing'])
        self.assertGreaterEqual(ev[0]['boiler_min'], 15)

    def test_no_event_when_boiler_off(self):
        b = [{'state': 'off', 'last_updated': iso(T0), 'attributes': {}}]
        self.assertEqual(self.run_it(valve([(0, 21, 21, 'idle')]), sens([(0, 19.0)]), b), [])

    def test_no_event_when_valve_still_heating(self):
        b = [{'state': 'on', 'last_updated': iso(T0), 'attributes': {}}]
        self.assertEqual(self.run_it(valve([(0, 19.5, 21, 'heating')]), sens([(0, 19.0)]), b), [])

    def test_short_stretch_ignored(self):
        b = [{'state': 'on', 'last_updated': iso(T0), 'attributes': {}}]
        ev = self.run_it(valve([(0, 21, 21, 'idle')]), sens([(0, 19.0), (20, 21.0)]), b)
        self.assertEqual(ev, [])

    def test_helper_target_wins_and_closed_event_not_ongoing(self):
        b = [{'state': 'on', 'last_updated': iso(T0), 'attributes': {}}]
        ev = self.run_it(valve([(0, 20, 18, 'idle')]), sens([(0, 18.5), (100, 20.5)]), b, tgt=sens([(0, 20.5)]), end=240)
        self.assertEqual(len(ev), 1)
        self.assertFalse(ev[0]['ongoing'])
        self.assertEqual(ev[0]['target'], 20.5)
        self.assertEqual(ev[0]['minutes'], 100)


class EngineTable(unittest.TestCase):
    def test_engine_logs_and_dedups(self):
        import tempfile
        from datetime import datetime, timedelta, timezone
        import engine as E
        from ihlib import db as ihdb
        now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
        t0 = (now - timedelta(days=2)).timestamp()

        class HA:
            def get(self, p): return []
            def history(self, ent, s, e=None):
                m0 = lambda m: datetime.fromtimestamp(t0 + m * 60, timezone.utc).isoformat()
                if ent == 'climate.v':
                    return [{'state': 'heat', 'last_updated': m0(0), 'attributes': {'current_temperature': 21, 'temperature': 21, 'hvac_action': 'idle'}}]
                if ent == 'sensor.r':
                    return [{'state': '19', 'last_updated': m0(0), 'attributes': {}}, {'state': '21', 'last_updated': m0(120), 'attributes': {}}]
                if ent == 'binary_sensor.b':
                    return [{'state': 'on', 'last_updated': m0(0), 'attributes': {}}]
                return []
        with tempfile.TemporaryDirectory() as d:
            db = ihdb.open(os.path.join(d, 'x.db'), E.MIGRATIONS)
            eng = E.Engine(db, HA(), {'valve_checks': [{'name': 'living_room', 'climate': 'climate.v', 'room_sensor': 'sensor.r'}], 'boiler_entity': 'binary_sensor.b'})
            r1 = eng.valve_vs_room(now)
            r2 = eng.valve_vs_room(now)
            self.assertEqual(len(r1['events']), 1)
            self.assertEqual(len(r2['events']), 1)
            self.assertEqual(r2['events'][0]['room'], 'living_room')
            self.assertEqual(r2['events'][0]['minutes'], 120)


if __name__ == '__main__':
    unittest.main()

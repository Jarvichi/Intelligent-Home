"""One cold-room stretch is one row however often it is replayed; a warm-up run is completed, not frozen at its first reading."""
import os, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import engine as E
import insights as I
from ihlib import db as ihdb

T0 = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)


def row(t, state, **attrs):
    return {'state': state, 'last_updated': t.isoformat(), 'attributes': attrs}


class HA:
    def get(self, p): return []

    def history(self, ent, s, e=None):
        a = max(T0, s)      # like HA: the state at the start of the window is reported at the window start
        if ent == 'climate.v':
            return [row(a, 'heat', current_temperature=21, temperature=21, hvac_action='idle')]
        if ent == 'sensor.r':
            return [row(a, '19')]
        if ent == 'binary_sensor.b':
            return [row(a, 'on')]
        return []


class Base(unittest.TestCase):
    def mk(self, **o):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        opts = {'valve_checks': [{'name': 'lounge', 'climate': 'climate.v', 'room_sensor': 'sensor.r'}], 'boiler_entity': 'binary_sensor.b'}
        opts.update(o)
        return E.Engine(ihdb.open(os.path.join(d.name, 'x.db'), E.MIGRATIONS), HA(), opts)


class Valve(Base):
    def test_one_stretch_is_one_row_while_the_window_slides(self):
        eng = self.mk(history_days=1)
        for k in range(8):          # before and after the stretch start has left the window
            out = eng.valve_vs_room(T0 + timedelta(hours=23) + timedelta(minutes=37 * k, seconds=13 * k))
        self.assertEqual(len(out['events']), 1)
        self.assertEqual(out['events'][0]['start'], T0.isoformat())
        self.assertGreater(out['events'][0]['minutes'], 24 * 60)

    def test_old_duplicates_are_merged(self):
        eng = self.mk()
        for m in (0, 7, 14):
            eng.db.execute('INSERT INTO valve_events(room,start,minutes,valve,room_temp,target,gap,boiler_min,ongoing) VALUES(?,?,?,?,?,?,?,?,1)',
                           ('lounge', (T0 + timedelta(minutes=m)).isoformat(), 60, 21, 19, 21, 2, 60))
        self.assertEqual(len(eng.valve_vs_room(T0 + timedelta(hours=3))['events']), 1)


class Learn(Base):
    def samples(self, start, minutes):
        return I.samples_from_history([row(T0 + timedelta(minutes=m), 'heat', current_temperature=17 + max(0, m - 20) * 0.05,
                                           temperature=21, hvac_action='heating') for m in range(start, minutes + 1, 5)])

    def test_running_warm_up_is_completed_and_truncation_is_not_a_new_run(self):
        eng = self.mk()
        eng.learn('climate.v', self.samples(0, 35))
        eng.learn('climate.v', self.samples(0, 60))
        eng.learn('climate.v', self.samples(15, 60))      # the window now starts inside the run
        rows = eng.db.query('SELECT minutes FROM runs')
        self.assertEqual([r[0] for r in rows], [60.0])


if __name__ == '__main__': unittest.main()

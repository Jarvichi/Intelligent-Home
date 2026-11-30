"""next_pickup: forward simulation of the gate with fixed clocks. No network."""
import os, sys, unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import gate as G

NOON = datetime(2026, 11, 5, 12, 0)
EVE = datetime(2026, 11, 5, 22, 0)


def npk(pace, when=NOON, session=10, week=40, stopped=False):
    return G.next_pickup(pace, session, week, stopped, when)


class NextPickup(unittest.TestCase):
    def test_now_when_open(self):
        p = npk(-6.0)
        self.assertEqual((p.at, p.hours, p.reason), (None, 0.0, 'now'))

    def test_plus_15_by_day_waits_for_day_level(self):
        # +15 -> below -5 needs 20 / 0.595 = 33.6 h; the night level (-1) is not reached before 06:00 (pace +4.3), so a day moment wins
        p = npk(15.0)
        self.assertEqual(p.at.date(), datetime(2026, 11, 6).date())
        self.assertAlmostEqual(p.hours, 20 * 168 / 100, delta=0.3)
        self.assertIn('day band', p.reason)
        self.assertIn('-5', p.reason)

    def test_band_switch_night_is_sooner(self):
        # pace 0 at 22:00: the day level (-5) would take 8.4 h (06:24), but the night band opens at 23:00 with level -1 -> about 23:41
        p = npk(0.0, EVE)
        self.assertEqual((p.at.hour, p.at.date()), (23, EVE.date()))
        self.assertIn('night band', p.reason)
        self.assertLess(p.hours, 2.0)

    def test_stopped(self):
        p = npk(-9.0, stopped=True)
        self.assertIsNone(p.at); self.assertIsNone(p.hours); self.assertIn('stopped', p.reason)

    def test_unreadable(self):
        self.assertIn('cannot be read', G.next_pickup(None, None, None, False, NOON).reason)

    def test_sprint_ignores_pace(self):
        # week 95%, pace +6.9 -> about 20 h to the reset; the sprint (last 8 h) starts in about 12 h although pace is still above every level
        p = npk(6.9, week=95)
        self.assertIn('sprint', p.reason)
        self.assertAlmostEqual(p.hours, 12.0, delta=0.5)

    def test_in_sprint_now(self):
        # week 96%, elapsed 98% -> pace -2, about 3.4 h to the reset: the sprint is open now
        self.assertEqual(G.next_pickup(-2.0, 10, 96.0, False, NOON).hours, 0.0)

    def test_week_full_in_sprint(self):
        # 3 h to reset (elapsed 98.2%), week 99.8%: sprint stop reached, so nothing more before the reset
        p = G.next_pickup(1.6, 10, 99.8, False, NOON)
        self.assertIsNone(p.at); self.assertIn('full', p.reason)


if __name__ == '__main__':
    unittest.main()

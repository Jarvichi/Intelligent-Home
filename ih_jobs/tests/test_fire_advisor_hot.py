"""fire_advisor second check: room well above thermostat setpoint and outside temperature."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from plugins import fire_advisor as F


def series(vals, step=600):
    return [(1000 + i * step, v) for i, v in enumerate(vals)]


class FindHot(unittest.TestCase):
    SLOW = series([21.1, 21.1, 21.2, 21.3, 21.45, 21.7, 22.03, 22.41, 22.79, 23.0])   # Snug 12 Dec: no 1.3 rise inside 30 min

    def test_rise_check_misses_slow_fire(self):
        self.assertEqual(F.find_rises(self.SLOW, 1.3, 30, 21.0, 240), [])

    def test_hot_check_catches_it(self):
        h = F.find_hot(self.SLOW, 21.0, 1.5, 21.0)
        self.assertIsNotNone(h)
        self.assertEqual(h[2], 23.0)
        self.assertEqual(h[0], self.SLOW[7][0])      # last sample below the line (21+1.5=22.5) is 22.41, index 7

    def test_not_hot_enough(self):
        self.assertIsNone(F.find_hot(self.SLOW, 21.0, 2.5, 21.0))

    def test_outside_warmer_than_setpoint_wins(self):
        self.assertIsNone(F.find_hot(self.SLOW, 22.0, 1.5, 21.0))

    def test_no_reference_or_data(self):
        self.assertIsNone(F.find_hot(self.SLOW, None, 1.5, 21.0))
        self.assertIsNone(F.find_hot([], 21.0, 1.5, 21.0))

    def test_below_min_temp(self):
        self.assertIsNone(F.find_hot(self.SLOW, 15.0, 1.5, 30.0))


if __name__ == '__main__':
    unittest.main()

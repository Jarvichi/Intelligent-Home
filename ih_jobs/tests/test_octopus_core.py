"""octopus_booking decision logic (plugins/_octopus_core): scoring from real usage, token fit, more than one pair, already booked."""
import sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from plugins import _octopus_core as core

UTC = timezone.utc
TZ = ZoneInfo('Europe/London')
NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)          # a Friday
SUN = datetime(2026, 12, 20, 0, 0, tzinfo=UTC)           # next Sunday, UTC = London in winter


def slot(code, hour, cost=2, day=SUN):
    a = day + timedelta(hours=hour)
    return {'code': code, 'start': a.isoformat(), 'end': (a + timedelta(hours=1)).isoformat(), 'token_cost': cost}


def sunday_hours(values):
    """Eight weeks of Sundays: values = {hour: kWh}."""
    rows = []
    for w in range(1, 9):
        for h, k in values.items():
            rows.append({'start': (SUN - timedelta(weeks=w) + timedelta(hours=h)).timestamp(), 'change': k})
    return rows


class Profile(unittest.TestCase):
    def test_mean_per_weekday_hour(self):
        p = core.usage_profile(sunday_hours({12: 1.0, 13: 2.0}), NOW, TZ)
        self.assertAlmostEqual(p[(6, 12)], 1.0)
        self.assertAlmostEqual(p[(6, 13)], 2.0)

    def test_old_and_future_and_bad_rows_ignored(self):
        rows = [{'start': (NOW - timedelta(weeks=20)).timestamp(), 'change': 9}, {'start': (NOW + timedelta(hours=2)).timestamp(), 'change': 9},
                {'start': (NOW - timedelta(days=1)).timestamp(), 'change': None}, {'start': 'junk', 'change': 1}, {'start': (NOW - timedelta(days=1)).timestamp(), 'change': -3}]
        self.assertEqual(core.usage_profile(rows, NOW, TZ), {})


class Pairs(unittest.TestCase):
    def setUp(self):
        self.slots = core.clean_slots([slot('a', 10), slot('b', 11), slot('c', 12), slot('d', 13), slot('e', 14)], NOW)

    def test_best_pair_follows_real_usage(self):
        prof = core.usage_profile(sunday_hours({10: 0.3, 11: 0.5, 12: 0.4, 13: 2.5, 14: 2.0}), NOW, TZ)
        best = core.choose_pairs(self.slots, 4, prof, TZ, 1)[0]
        self.assertEqual([s['code'] for s in best['slots']], ['d', 'e'])

    def test_token_gate(self):
        prof = {}
        self.assertEqual(core.choose_pairs(self.slots, 3, prof, TZ), [])          # each pair costs 4
        self.assertEqual(len(core.choose_pairs(self.slots, 4, prof, TZ, 5)), 1)

    def test_cheaper_wins_a_tie(self):
        s = core.clean_slots([slot('a', 10, 3), slot('b', 11, 3), slot('c', 12, 2), slot('d', 13, 2)], NOW)
        best = core.choose_pairs(s, 6, {}, TZ, 1)[0]
        self.assertEqual([x['code'] for x in best['slots']], ['c', 'd'])

    def test_more_than_one_pair_without_overlap(self):
        prof = core.usage_profile(sunday_hours({10: 1, 11: 1, 12: 3, 13: 3, 14: 2, 15: 2}), NOW, TZ)
        s = core.clean_slots([slot(c, h) for c, h in zip('abcdef', range(10, 16))], NOW)
        got = core.choose_pairs(s, 8, prof, TZ, 3)
        codes = [[x['code'] for x in p['slots']] for p in got]
        self.assertEqual(codes, [['c', 'd'], ['e', 'f']])
        self.assertEqual(sum(p['cost'] for p in got), 8)

    def test_max_pairs_and_tokens_limit_the_count(self):
        s = core.clean_slots([slot(c, h) for c, h in zip('abcdef', range(10, 16))], NOW)
        self.assertEqual(len(core.choose_pairs(s, 8, {}, TZ, 1)), 1)
        self.assertEqual(len(core.choose_pairs(s, 7, {}, TZ, 3)), 1)

    def test_no_adjacent_slots_no_pair(self):
        s = core.clean_slots([slot('a', 10), slot('b', 12)], NOW)
        self.assertEqual(core.choose_pairs(s, 10, {}, TZ), [])

    def test_past_and_broken_slots_dropped(self):
        raw = [slot('old', 1, day=NOW - timedelta(days=3)), {'start': 'x', 'end': 'y', 'code': 'z'}, {'start': SUN.isoformat()}, 'nope', slot('ok', 9)]
        self.assertEqual([s['code'] for s in core.clean_slots(raw, NOW)], ['ok'])

    def test_missing_cost_defaults_to_two(self):
        raw = [{'code': 'a', 'start': (SUN + timedelta(hours=9)).isoformat(), 'end': (SUN + timedelta(hours=10)).isoformat()}]
        self.assertEqual(core.clean_slots(raw, NOW)[0]['cost'], 2)

    def test_half_hour_slots_use_hour_share(self):
        a = {'code': 'h', 'start': (SUN + timedelta(hours=12)).isoformat(), 'end': (SUN + timedelta(hours=12, minutes=30)).isoformat()}
        got = core.slot_kwh(core.clean_slots([a], NOW)[0], {(6, 12): 2.0}, TZ)
        self.assertAlmostEqual(got, 1.0)


class Decide(unittest.TestCase):
    def setUp(self):
        self.avail = [slot('a', 12), slot('b', 13)]

    def run_d(self, **kw):
        a = dict(now=NOW, tz=TZ, tokens=4, available=self.avail, booked_events=[], profile={})
        a.update(kw)
        return core.decide(**a)

    def test_books_when_tokens_cover(self):
        d = self.run_d()
        self.assertEqual((d['action'], len(d['pairs'])), ('book', 1))
        self.assertEqual(d['pairs'][0]['codes'], ['a', 'b'])
        self.assertEqual(core.status_text(d, False).split(' ')[:2], ['would', 'book'])
        self.assertTrue(core.status_text(d, True).startswith('booking '))

    def test_waits_when_tokens_too_low(self):
        self.assertEqual(self.run_d(tokens=3)['action'], 'wait')
        self.assertIn('fits 3', self.run_d(tokens=3)['reason'])
        self.assertEqual(self.run_d(tokens=0)['action'], 'wait')
        self.assertEqual(self.run_d(tokens=None)['action'], 'wait')

    def test_already_booked_future_hour_blocks(self):
        booked = [{'start': SUN.isoformat(), 'end': (SUN + timedelta(hours=1)).isoformat()}]
        d = self.run_d(booked_events=booked)
        self.assertEqual(d['action'], 'wait')
        self.assertIn('already booked', d['reason'])

    def test_finished_booking_does_not_block(self):
        old = [{'start': (NOW - timedelta(days=5)).isoformat(), 'end': (NOW - timedelta(days=5) + timedelta(hours=1)).isoformat()}]
        self.assertEqual(self.run_d(booked_events=old)['action'], 'book')

    def test_paused(self):
        self.assertEqual(self.run_d(paused=True)['action'], 'wait')

    def test_no_slots(self):
        self.assertEqual(self.run_d(available=[])['action'], 'wait')


if __name__ == '__main__':
    unittest.main()

"""Adaptive check-ins (shadow only): score, target, gates. run: python3 tests/test_adaptive_checkins.py"""
import datetime, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import planner
from store import PersonaStore
from main import Assistant, in_quiet

H = 3600
MON9 = datetime.datetime(2026, 1, 5, 9, tzinfo=datetime.timezone.utc).timestamp()   # a Monday


class ScoreTests(unittest.TestCase):
    def test_fast_reply_beats_no_reply(self):
        sent = [MON9, MON9 + 7 * 24 * H, MON9 + 8 * H]            # Mon 09:00 twice, Mon 17:00 once
        recv = [MON9 + 300, MON9 + 7 * 24 * H + 600]              # replies after 5 and 10 minutes; 17:00 unanswered
        sc = planner.reply_scores(sent, recv)
        self.assertGreater(sc[(0, 9)], sc[(0, 17)])
        self.assertLess(sc[(0, 17)], planner.PRIOR_SCORE)

    def test_late_reply_counts_as_none(self):
        sc = planner.reply_scores([MON9], [MON9 + 3 * H])
        self.assertLess(sc[(0, 9)], planner.PRIOR_SCORE)

    def test_unknown_hour_gets_prior(self):
        self.assertEqual(planner.hour_score({}, 2, 600), planner.PRIOR_SCORE)


class TargetTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(planner.parse_target('5-7'), (5, 7))
        self.assertEqual(planner.parse_target(6), (6, 6))
        self.assertEqual(planner.parse_target('7-5'), (5, 7))
        self.assertEqual(planner.parse_target('99'), (12, 12))
        self.assertIsNone(planner.parse_target('x'))
        self.assertEqual(planner.target_option('x'), '5-7')
        self.assertEqual(planner.target_option(None), '5-7')

    def test_pick_in_range(self):
        for i in range(30):
            self.assertIn(planner.pick_adaptive_target('5-7', 's%d' % i), (5, 6, 7))


class GateTests(unittest.TestCase):
    def plan(self, seed, **kw):
        quiet = lambda t: in_quiet(t, '22:00', '08:00')
        a = dict(seed=seed, wake=(9 * 60, 21 * 60 + 30), busy=[(12 * 60 + 30, 13 * 60 + 30)], target=7, gap_min=120, floor=0,
                 scores={}, weekday=0, quiet_fn=quiet)
        a.update(kw)
        return planner.make_adaptive_plan(**a)

    def test_replayed_days_respect_gates(self):
        counts = []
        for i in range(60):
            sl = self.plan('d%d' % i)
            counts.append(len(sl))
            ts = [planner.mins(x['time']) for x in sl]
            self.assertLessEqual(len(sl), 7)
            for t in ts:
                self.assertTrue(9 * 60 <= t <= 21 * 60 + 30)
                self.assertFalse(in_quiet(t, '22:00', '08:00'))
                self.assertFalse(12 * 60 + 30 <= t < 13 * 60 + 30)
            for a, b in zip(ts, ts[1:]):
                self.assertGreaterEqual(b - a, 120)
        self.assertGreaterEqual(sum(counts) / len(counts), 4)   # 2 h gap in a 12 h window fits 5-6

    def test_away_gives_none(self):
        self.assertEqual(self.plan('x', away=True), [])

    def test_target_zero_gives_none(self):
        self.assertEqual(self.plan('x', target=0), [])

    def test_floor_respected(self):
        for i in range(20):
            for x in self.plan('f%d' % i, floor=18 * 60):
                self.assertGreaterEqual(planner.mins(x['time']), 18 * 60)

    def test_good_hours_picked_more(self):
        scores = {(0, h): (0.95 if h in (10, 11) else 0.05) for h in range(9, 22)}
        hits = {True: 0, False: 0}
        for i in range(300):
            for x in self.plan('g%d' % i, scores=scores, target=1, busy=[]):
                hits[planner.mins(x['time']) // 60 in (10, 11)] += 1
        self.assertGreater(hits[True], hits[False] * 0.5)   # 2 good hours of 13 get far more than their even share


class ShadowTests(unittest.TestCase):
    def make(self, mode='shadow'):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory()
        a.clock = lambda: 1793955600.0; a.tz = None
        a.cfg = {'aa': {'checkin_target': '5-7', 'adaptive_mode': mode, 'quiet_start': '22:00', 'quiet_end': '08:00'}}
        a.stores = {'aa': PersonaStore(self.tmp.name, 'aa', a.clock)}
        a.ha = None; a.logs = []
        a.log = a.logs.append
        a.checkin_cap = lambda k: 5
        a._own_entity = lambda k: ''
        return a

    def test_shadow_stores_times_and_sends_nothing(self):
        a = self.make()
        day = datetime.date(2026, 11, 6)
        a.shadow_adaptive('aa', day, [], 0, (540, 1290), [{'time': '12:30'}])
        rec = a.shadow_report('aa')[day.isoformat()]
        self.assertTrue(rec['adaptive'])
        self.assertEqual(rec['current'], ['12:30'])
        self.assertEqual(a.stores['aa'].read_inbox(0, 50), [])   # no event queued
        self.assertTrue(any('SHADOW' in m for m in a.logs))

    def test_level_zero_means_none(self):
        a = self.make(); a.checkin_cap = lambda k: 0
        day = datetime.date(2026, 11, 6)
        a.shadow_adaptive('aa', day, [], 0, (540, 1290), [])
        self.assertEqual(a.shadow_report('aa')[day.isoformat()]['adaptive'], [])


if __name__ == '__main__':
    unittest.main()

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

    def test_held_by_messages(self):
        h = Assistant.held_by_messages
        self.assertEqual(h(['10:00', '11:30', '13:00'], [600], 2.0), ['10:00', '11:30'])   # a message at 10:00 holds slots up to 2 h later
        self.assertEqual(h(['09:00'], [600], 2.0), [])   # a later message does not hold an earlier slot
        self.assertEqual(h(['10:00'], [], 2.0), [])

    def test_shadow_held_empty_without_messages(self):
        a = self.make(); a.cfg['aa']['quiet_if_messaged_h'] = 2.0
        day = datetime.date(2026, 11, 6)
        a.shadow_adaptive('aa', day, [], 0, (540, 1290), [])
        self.assertEqual(a.shadow_report('aa')[day.isoformat()]['held'], [])

    def test_level_zero_means_none(self):
        a = self.make(); a.checkin_cap = lambda k: 0
        day = datetime.date(2026, 11, 6)
        a.shadow_adaptive('aa', day, [], 0, (540, 1290), [])
        self.assertEqual(a.shadow_report('aa')[day.isoformat()]['adaptive'], [])


class ReasonTests(unittest.TestCase):
    WAKE = (390, 1320)
    BUSY = [(480, 720), (780, 960)]          # weekday work

    def plan(self, weekday, reasons, seed='x'):
        return planner.make_adaptive_plan(seed, self.WAKE, self.BUSY, 6, 120, 0, {}, weekday, lambda t: t >= 1320 or t < 390, False, reasons)

    def test_window_parse(self):
        self.assertEqual(planner.parse_reason_window('17:30-19:30'), (1050, 1170))
        for bad in ('', None, 'x', '19:30-17:30', '17:30-25:00'):
            self.assertIsNone(planner.parse_reason_window(bad))

    def test_health_every_day_inside_window(self):
        r = [('health', (1050, 1170), None)]
        for i in range(40):
            sl = self.plan(i % 7, r, 's%d' % i)
            h = [x for x in sl if x['why'] == 'health']
            self.assertEqual(len(h), 1)
            self.assertTrue(1050 <= planner.mins(h[0]['time']) <= 1170)

    def test_friday_pulse_only_on_friday(self):
        r = [('friday_pulse', (870, 1020), (4,))]
        self.assertTrue(any(x['why'] == 'friday_pulse' for x in self.plan(4, r)))
        self.assertFalse(any(x['why'] == 'friday_pulse' for x in self.plan(2, r)))

    def test_reasons_respect_gap_busy_and_target(self):
        r = [('friday_pulse', (870, 1020), (4,)), ('health', (1050, 1170), None)]
        for i in range(40):
            sl = self.plan(4, r, 's%d' % i)
            ts = [planner.mins(x['time']) for x in sl]
            self.assertLessEqual(len(sl), 6)
            self.assertTrue(all(b - a >= 120 for a, b in zip(ts, ts[1:])))
            self.assertFalse(any(480 <= t < 720 or 780 <= t < 960 for t in ts))

    def test_off_by_default(self):
        self.assertFalse(any(x['why'] in ('health', 'friday_pulse') for x in self.plan(4, None)))
        self.assertEqual(Assistant.reason_list({}), [])
        self.assertEqual([x[0] for x in Assistant.reason_list({'friday_pulse': '14:30-17:00', 'health_checkin': '17:30-19:30'})], ['friday_pulse', 'health'])


class LiveTests(unittest.TestCase):
    """adaptive_mode=live: real slots from the adaptive planner; the gates, cap and fixed times behave."""
    FRI = datetime.date(2026, 12, 4)       # a Friday
    WAKE = (390, 1320)
    BUSY = [(480, 720), (780, 960)]

    def make(self, sent_today=0, cap=5, age=None, checkins=('12:30',)):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory()
        a.clock = lambda: 1793955600.0; a.tz = datetime.timezone.utc
        a.cfg = {'aa': {'checkin_target': '5-7', 'adaptive_mode': 'live', 'checkin_plan': True, 'quiet_start': '22:00', 'quiet_end': '06:30',
                        'min_gap_h': 2.5, 'levels': {'checkin_level': 10}, 'health_checkin': '17:30-19:30', 'friday_pulse': '14:30-17:00',
                        'quiet_if_messaged_h': 2.0, 'wake_start': '06:30', 'wake_end': '22:00', 'checkins': list(checkins)}}
        a.stores = {'aa': PersonaStore(self.tmp.name, 'aa', a.clock)}
        a.ha = None; a.log = lambda *x: None
        a.checkin_cap = lambda k: cap
        a.checkins_today = lambda k: sent_today
        a._own_entity = lambda k: ''
        a.reply_scores = lambda k: {}
        a.now = lambda: datetime.datetime(2026, 12, 4, 5, 0, tzinfo=datetime.timezone.utc)
        a.minutes_since_message = lambda k: age
        a.minutes_since_sent = lambda k: None
        return a

    def slots(self, a, agreed=(), keep=()):
        return a.live_adaptive_slots('aa', self.FRI, self.BUSY, 0, self.WAKE, list(agreed), list(keep), False)

    def test_gap_is_the_personas_2_5_hours(self):
        a = self.make(); self.assertEqual(a.adaptive_gap_min('aa'), 150)
        for i in range(30):
            a.cfg['aa']['x'] = i
            sl = a.live_adaptive_slots('aa', datetime.date(2026, 12, 4 + i % 3), self.BUSY, 0, self.WAKE, [], [], False)
            ts = [planner.mins(x['time']) for x in sl]
            self.assertTrue(all(b - a_ >= 150 for a_, b in zip(ts, ts[1:])), ts)

    def test_live_slots_are_adaptive_kind_with_reasons_and_capped(self):
        a = self.make(cap=5)
        sl = self.slots(a)
        self.assertTrue(sl and all(x['kind'] == 'adaptive' and x['status'] == 'pending' for x in sl))
        self.assertLessEqual(len(sl), 5)
        self.assertEqual({x['why'] for x in sl} & {'health', 'friday_pulse'}, {'health', 'friday_pulse'})

    def test_cap_counts_what_was_already_sent(self):
        a = self.make(cap=5, sent_today=4)
        self.assertLessEqual(len(self.slots(a)), 1)
        self.assertEqual(self.slots(self.make(cap=5, sent_today=5)), [])

    def test_agreed_time_kept_and_counted(self):
        a = self.make(cap=5)
        sl = self.slots(a, agreed=['12:30'])
        self.assertIn(('12:30', 'agreed'), [(x['time'], x['kind']) for x in sl])
        self.assertLessEqual(len(sl), 5)

    def test_cap_below_target_is_flagged(self):
        a = self.make(); a.cfg['aa']['max_per_day'] = 5
        self.assertIn('max_per_day 5 is below checkin_target 5-7', a.cap_warning('aa'))
        a.cfg['aa']['max_per_day'] = 7; self.assertEqual(a.cap_warning('aa'), '')
        a.cfg['aa']['max_per_day'] = 3; a.cfg['aa']['adaptive_mode'] = 'off'; self.assertEqual(a.cap_warning('aa'), '')

    def test_rebuild_today_only_in_live(self):
        a = self.make(); a.cfg['aa']['adaptive_mode'] = 'shadow'
        self.assertEqual(a.plan_rebuild('aa')[0], 409)

    def test_rebuild_replaces_pending_and_keeps_done(self):
        a = self.make()
        cur = [datetime.datetime(2026, 12, 4, 9, 0, tzinfo=datetime.timezone.utc)]
        a.now = lambda: cur[0]; a.clock = lambda: cur[0].timestamp(); a.stores['aa'].clock = a.clock
        a.busy_for = lambda k, d: (self.BUSY, ''); a._day = lambda: '2026-12-04'
        a.cfg['aa'].update(checkins_per_day='3-5', calendars=[], meal_fact='', busy_windows=[], free_windows=[])
        old = {'target': 3, 'note': '', 'tried': 0, 'slots': [{'time': '07:00', 'kind': 'random', 'status': 'sent'}, {'time': '13:00', 'kind': 'random', 'status': 'pending'}, {'time': '12:30', 'kind': 'agreed', 'status': 'pending'}]}
        a.stores['aa'].update_state(lambda s: s.setdefault('plans', {}).__setitem__('2026-12-04', old))
        a.checkins_today = lambda k: 1
        code, v = a.plan_rebuild('aa')
        self.assertEqual(code, 200)
        sl = v['slots']
        self.assertIn(('07:00', 'sent'), [(x['time'], x['status']) for x in sl])          # done stays
        self.assertIn(('12:30', 'agreed'), [(x['time'], x['kind']) for x in sl])          # agreed stays
        self.assertNotIn('13:00', [x['time'] for x in sl if x['kind'] == 'random'])       # old random pending replaced
        ad = [x for x in sl if x['kind'] == 'adaptive']
        self.assertTrue(ad and all(planner.mins(x['time']) >= 9 * 60 + 10 for x in ad))   # only from now on
        self.assertLessEqual(len(ad) + 1 + 1, 5)                                          # cap 5: 1 sent + agreed + adaptive

    def test_cap_zero_means_none(self):
        self.assertEqual(self.slots(self.make(cap=0)), [])

    def test_fixed_times_off_only_when_live(self):
        a = self.make(); self.assertTrue(a.adaptive_live('aa'))
        a.cfg['aa']['adaptive_mode'] = 'shadow'; self.assertFalse(a.adaptive_live('aa'))
        a.cfg['aa']['adaptive_mode'] = 'live'; a.cfg['aa']['checkin_plan'] = False; self.assertFalse(a.adaptive_live('aa'))

    def test_messaged_recently_holds_an_adaptive_slot_at_send_time(self):
        a = self.make(age=30)
        a._fired_times = lambda k: []
        why = a._skip_reason('aa', {'time': '18:00', 'kind': 'adaptive', 'why': 'health', 'status': 'pending'}, 18 * 60)
        self.assertEqual(why, 'messaged recently')
        from main import SOFT_SKIP
        self.assertIn(why, SOFT_SKIP)        # held and retried, not dropped
        a2 = self.make(age=300); a2._fired_times = lambda k: []
        a2.busy_for = lambda k, d: ([], '')
        a2.last_message_ts = lambda k: None
        self.assertIsNone(a2._skip_reason('aa', {'time': '18:00', 'kind': 'adaptive', 'status': 'pending'}, 18 * 60))

    def test_cap_stops_send_time(self):
        a = self.make(sent_today=5, cap=5)
        self.assertEqual(a._skip_reason('aa', {'time': '18:00', 'kind': 'adaptive', 'status': 'pending'}, 18 * 60), 'max per day')

    def test_a_whole_day_end_to_end(self):
        a = self.make(checkins=('12:30',))
        cur = [datetime.datetime(2026, 12, 4, 0, 5, tzinfo=datetime.timezone.utc)]
        a.now = lambda: cur[0]; a.clock = lambda: cur[0].timestamp(); a.stores['aa'].clock = a.clock
        a.busy_for = lambda k, d: (self.BUSY, ''); a._day = lambda: '2026-12-04'
        sent = []
        a.queue_checkin = lambda key, planned, reason, slot=None, why=None: sent.append((planned, reason, why))
        a.maybe_intro = lambda k: None; a._count_out = lambda k, x: None; a._note_fired = lambda k, t: None
        a.last_message_ts = lambda k: None; a._fired_times = lambda k: [x[0] for x in sent]
        a.cfg['aa'].update(checkins_per_day='3-5', calendars=[], meal_fact='', busy_windows=[], free_windows=[])
        a.day_allowed = lambda k, n=None: True; a.checkins_today = lambda k: len(sent)
        for mnt in range(0, 24 * 60, 5):
            cur[0] = datetime.datetime(2026, 12, 4, mnt // 60, mnt % 60, tzinfo=datetime.timezone.utc)
            a.tick_checkins('aa')
        self.assertTrue(1 <= len(sent) <= 5)
        self.assertNotIn('fixed', [x[1] for x in sent])          # the fixed 12:30 never fires in live mode
        self.assertTrue(all(x[1] == 'adaptive' for x in sent))
        ts = [planner.mins(x[0]) for x in sent]
        self.assertTrue(all(b - a_ >= 150 for a_, b in zip(ts, ts[1:])))
        self.assertTrue(all(390 <= t < 1320 and not (480 <= t < 720 or 780 <= t < 960) for t in ts))
        log = a.stores['aa'].state()['live_log']['2026-12-04']
        self.assertEqual(sum(1 for v in log.values() if v['status'] == 'sent'), len(sent))
        self.assertEqual(a.plan_view('aa')['mode'], 'live')


class OffWorkTests(unittest.TestCase):
    W = ['holiday', 'off work']

    def ev(self, summary, s, e):
        return {'summary': summary, 'start': {'date': s}, 'end': {'date': e}}

    def test_all_day_holiday_covers_each_day_until_the_end_date(self):
        e = self.ev('Holiday', '2026-12-19', '2027-01-04')
        f = Assistant._off_work_event
        self.assertTrue(f(e, datetime.date(2026, 12, 19), self.W))
        self.assertTrue(f(e, datetime.date(2027, 1, 3), self.W))
        self.assertFalse(f(e, datetime.date(2027, 1, 4), self.W))        # end date is exclusive
        self.assertFalse(f(e, datetime.date(2026, 12, 18), self.W))

    def test_words_title_and_timed_events(self):
        f = Assistant._off_work_event; d = datetime.date(2026, 10, 23)
        self.assertTrue(f(self.ev('Andrew off work', '2026-10-23', '2026-10-24'), d, self.W))
        self.assertFalse(f(self.ev('Dentist', '2026-10-23', '2026-10-24'), d, self.W))
        self.assertFalse(f({'summary': 'Holiday', 'start': {'dateTime': '2026-10-23T09:00:00Z'}, 'end': {'dateTime': '2026-10-23T10:00:00Z'}}, d, self.W))
        self.assertFalse(f(self.ev('Holiday', '2026-10-23', '2026-10-24'), d, []))          # off by default
        self.assertFalse(f({'summary': 'Holiday'}, d, self.W))                                # malformed

    def test_busy_for_drops_work_windows_on_a_holiday_only(self):
        a = Assistant.__new__(Assistant)
        a.tz = datetime.timezone.utc; a.opts = {}
        a.log = lambda *x: None
        class HA:
            def __init__(s, evs): s.evs = evs
            def calendar_events(s, ent, st, en): return s.evs
        a.cfg = {'aa': {'calendars': ['calendar.x'], 'meal_plan_entity': '', 'meal_fact': '', 'busy_windows': ['mon-fri 08:00-12:00'], 'free_windows': [], 'off_work_words': self.W}}
        fri = datetime.date(2026, 12, 4)
        a.ha = HA([])
        self.assertIn((480, 720), a.busy_for('aa', fri)[0])
        a.ha = HA([self.ev('Holiday', '2026-12-04', '2026-12-05')])
        self.assertNotIn((480, 720), a.busy_for('aa', fri)[0])
        self.assertTrue(a._off_work_days[('aa', fri)])


if __name__ == '__main__':
    unittest.main()

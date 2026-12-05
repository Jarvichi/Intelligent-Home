import datetime, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from store import PersonaStore
from main import Assistant

DAY = datetime.date(2026, 12, 7)


def allday(title, d=DAY):
    return {'summary': title, 'start': {'date': d.isoformat()}, 'end': {'date': (d + datetime.timedelta(days=1)).isoformat()}}


class FakeHA:
    def __init__(self): self.events = {}; self.fail = False
    def calendar_events(self, ent, a, b):
        if self.fail: raise OSError('down')
        return self.events.get(ent, [])
    def state(self, e): return 'home'


class OffWorkTests(unittest.TestCase):
    def make(self):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory()
        a.opts = {'mode': 'dry'}; a.log = lambda *x: None; a.tz = None
        a.t = 1793900000.0; a.clock = lambda: a.t
        a.now = lambda: datetime.datetime(2026, 12, 7, 8, 0)
        a._day = lambda: DAY.isoformat()
        base = {'live': True, 'meal_plan_entity': '', 'busy_windows': ['mon-fri 09:00-17:00'], 'free_windows': [], 'checkin_plan': True, 'adaptive_mode': 'off',
                'checkins_per_day': 3, 'wake_start': '09:00', 'wake_end': '21:30', 'min_gap_h': 1.0, 'quiet_start': '23:00', 'quiet_end': '07:00',
                'calendar_read': [], 'calendar_write': [], 'levels': {'checkin_level': 10}}
        a.cfg = {'aa': dict(base, calendars=['calendar.aa'], off_work_words=['holiday', 'off work']),
                 'bb': dict(base, calendars=['calendar.bb'], off_work_words=['holiday'])}
        a.stores = {k: PersonaStore(self.tmp.name, k, a.clock) for k in ('aa', 'bb')}
        a.ha = FakeHA()
        a.cap_warning = lambda k: ''
        a.checkin_cap = lambda k: 9
        return a

    def test_matching_whole_words_and_hyphens(self):
        f = Assistant._off_work_event
        self.assertFalse(f(allday('Holiday Inn'), DAY, ['holiday inn x']))
        self.assertTrue(f(allday('Holiday'), DAY, ['holiday']))
        self.assertTrue(f(allday('Off-Work'), DAY, ['off work']))
        self.assertTrue(f(allday('off_work day'), DAY, ['off work']))
        self.assertFalse(f(allday('Holidays'), DAY, ['holiday']))
        self.assertFalse(f(allday('Workshop'), DAY, ['work']))
        self.assertTrue(f(allday('Annual leave (Mon)'), DAY, ['annual leave']))
        self.assertFalse(f(allday('Holiday', DAY - datetime.timedelta(days=3)), DAY, ['holiday']))   # another day
        self.assertFalse(f({'summary': 'Holiday', 'start': {'dateTime': '2026-12-07T09:00:00'}, 'end': {'dateTime': '2026-12-07T10:00:00'}}, DAY, ['holiday']))   # timed

    def test_plan_view_reads_calendar_not_memory(self):
        a = self.make()
        self.assertFalse(a.plan_view('aa')['off_work'])
        a.ha.events['calendar.aa'] = [allday('Holiday')]
        self.assertTrue(a.plan_view('aa')['off_work'])   # fresh instance state: _off_work_days never filled
        self.assertFalse(a.plan_view('bb')['off_work'])  # other persona's calendar is separate

    def test_plan_view_falls_back_when_calendar_unreadable(self):
        a = self.make()
        a.ha.events['calendar.aa'] = [allday('Holiday')]
        a.busy_for('aa', DAY)
        a.ha.fail = True
        self.assertTrue(a.plan_view('aa')['off_work'])
        self.assertFalse(a.plan_view('bb')['off_work'])

    def test_make_day_plan_end_to_end(self):
        a = self.make()
        a.ha.events['calendar.aa'] = [allday('Holiday')]
        a.ha.events['calendar.bb'] = []
        self.assertTrue(a.make_day_plan('aa', DAY)); self.assertTrue(a.make_day_plan('bb', DAY))
        pa, pb = [a.stores[k].state()['plans'][DAY.isoformat()] for k in ('aa', 'bb')]
        self.assertTrue(pa['off_work']); self.assertFalse(pb['off_work'])
        busy_a, _ = a.busy_for('aa', DAY); busy_b, _ = a.busy_for('bb', DAY)
        self.assertFalse(any(x < 17 * 60 and y > 9 * 60 + 30 and (y - x) > 400 for x, y in busy_a))   # no 09-17 work block on the holiday
        self.assertIn((9 * 60, 17 * 60), [tuple(b) for b in busy_b])

    def test_event_added_mid_day_rebuilds_plan(self):
        a = self.make()
        a.make_day_plan('aa', DAY)
        self.assertFalse(a.stores['aa'].state()['plans'][DAY.isoformat()]['off_work'])
        a.ha.events['calendar.aa'] = [allday('Annual leave', DAY)]
        a.cfg['aa']['off_work_words'] = ['annual leave']
        a.t += 600
        a.tick_plan('aa')
        self.assertTrue(a.stores['aa'].state()['plans'][DAY.isoformat()]['off_work'])

    def test_prune_to_three_days(self):
        a = self.make()
        for i in range(6):
            a.busy_for('aa', DAY - datetime.timedelta(days=5 - i))
        days = sorted(d for (k, d) in a._off_work_days)
        self.assertEqual(days, [DAY - datetime.timedelta(days=n) for n in (3, 2, 1, 0)])


if __name__ == '__main__':
    unittest.main()

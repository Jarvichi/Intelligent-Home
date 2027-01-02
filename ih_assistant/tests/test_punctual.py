"""Task 959: her alarm clock, the shops' telephones, ringing ahead and what being late costs."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import punctual as P
import world as W
from test_outfit import Base, ts

NAMES = {}


def world(at):
    s = {}
    w = W.load(s, at)
    w.update(job='garden shop', checked=W.local(at).date().isoformat(), coins=0)
    return s, w


class Alarm(unittest.TestCase):
    def test_it_gets_her_up_and_she_goes_to_work_on_time(self):
        s, w = world(ts(2027, 1, 13, 22))
        W.bedtime(w, ts(2027, 1, 13, 22))
        self.assertIn('Alarm set for 07:30', P.set_alarm(w, ts(2027, 1, 13, 23), '07:30'))
        W.settle(w, ts(2027, 1, 14, 7, 29))
        self.assertEqual(w['routine']['to'], 'bed')
        W.settle(w, ts(2027, 1, 14, 7, 30))
        self.assertEqual(w['routine'], {'to': 'day', 'at': ts(2027, 1, 14, 7, 30)})
        W.settle(w, ts(2027, 1, 14, 8, 20))
        W.settle(w, ts(2027, 1, 14, 9, 0))
        self.assertEqual((w['shift']['job'], w['shift']['pay'], w.get('late')), ('garden shop', 16, None))

    def test_with_no_alarm_she_sleeps_on_and_it_is_said(self):
        s, w = world(ts(2027, 1, 13, 22))
        W.bedtime(w, ts(2027, 1, 13, 22))
        W.settle(w, ts(2027, 1, 14, 8, 55))
        self.assertEqual(w['routine']['to'], 'bed')
        said = P.line(w, ts(2027, 1, 14, 8, 55))
        self.assertIn('60 minutes late', said)
        self.assertIn('Get up now', said)

    def test_set_in_the_morning_it_waits_for_the_next_one(self):
        s, w = world(ts(2027, 1, 13, 22))
        W.bedtime(w, ts(2027, 1, 13, 22))
        P.set_alarm(w, ts(2027, 1, 14, 8, 52), '07:00')
        W.settle(w, ts(2027, 1, 14, 9))
        self.assertEqual(w['routine']['to'], 'bed')
        with self.assertRaises(ValueError):
            P.set_alarm(w, ts(2027, 1, 14, 9), '25:00')


class Late(unittest.TestCase):
    def shift(self, w, minutes, day=14):
        w.update(place='town', trip=None, shift=None, spot=None)
        W.work(w, ts(2027, 1, day, 9, minutes), 'garden shop')
        return w['shift']['pay']

    def test_silent_costs_double_and_a_warning(self):
        _, w = world(ts(2027, 1, 14, 8))
        self.assertEqual(self.shift(w, 50), 16 - 8)
        self.assertEqual((w['late']['points'], w['late']['docked']), (2, 8))
        self.assertIn('did not ring', P.line(w, ts(2027, 1, 14, 12)))
        self.assertIn('warning', P.line(w, ts(2027, 1, 14, 12)))

    def test_a_call_ahead_goes_better(self):
        _, w = world(ts(2027, 1, 14, 8))
        self.assertIn('ringing ahead', P.ring_place(w, ts(2027, 1, 14, 8, 50), 'garden shop', (9, 18), '9 to 18'))
        self.assertEqual(self.shift(w, 50), 16 - 4)
        self.assertEqual(w['late']['points'], 1)

    def test_a_few_minutes_is_forgiven(self):
        _, w = world(ts(2027, 1, 14, 8))
        self.assertEqual(self.shift(w, 5), 16)
        self.assertNotIn('late', w)

    def test_too_often_and_the_job_goes(self):
        _, w = world(ts(2027, 1, 14, 8))
        for day in (14, 16, 19):                       # Thursday, Saturday, Tuesday
            self.shift(w, 30, day)
        self.assertEqual((w['job'], w['sacked']['job']), (None, 'garden shop'))

    def test_waiting_in_town_is_not_late_however_late_it_is_looked_at(self):
        s, w = world(ts(2027, 1, 14, 8))
        w.update(place='town', arrived=ts(2027, 1, 14, 8, 30))
        W.settle(w, ts(2027, 1, 14, 9, 40))
        self.assertEqual((w['shift']['pay'], w.get('late')), (16, None))

    def test_not_turning_up_is_counted_from_the_first_day_of_the_rule_only(self):
        s, w = world(ts(2027, 1, 13, 8))
        w['strict_from'] = '2027-01-16'
        W.load(s, ts(2027, 1, 18, 12))
        self.assertEqual(w['strikes'], [['2027-01-16', 2]])
        self.assertEqual(w['job'], 'garden shop')


class Shops(Base):
    def setUp(self):
        super().setUp()
        self.at(2027, 1, 14, 8, 50)
        self.call('clara_world', {})
        self.app.stores['clara'].update_state(lambda s: s['world'].update(job='garden shop'))

    def test_every_place_has_a_number_and_the_shop_answers(self):
        text, err = self.call('clara_world', {'action': 'phone_book'})
        self.assertFalse(err, text)
        for place in W.TOWN:
            self.assertIn(place, text)
        self.assertIn('garden shop (your work): 01632 960', text)
        text, err = self.call('clara_world', {'action': 'call', 'who': 'the garden shop'})
        self.assertFalse(err, text)
        self.assertIn('ringing ahead', text)
        self.assertEqual(self.state()['world']['rang'], [['2027-01-14', 'ahead']])
        text, err = self.call('clara_world', {'action': 'call', 'who': 'library'})
        self.assertFalse(err, text)
        self.assertIn('Hello, the library', text)
        self.at(2027, 1, 14, 22)
        self.assertIn('answering machine', self.call('clara_world', {'action': 'call', 'who': 'library'})[0])

    def test_the_alarm_through_the_tool(self):
        text, err = self.call('clara_world', {'action': 'alarm', 'at': '07:30'})
        self.assertFalse(err, text)
        self.assertEqual(self.state()['world']['alarm']['at'], '07:30')


if __name__ == '__main__':
    unittest.main()

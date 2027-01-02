"""Task 928: each job's shift pattern and days off, UK holidays, uniforms on her screen and calling in sick with a cold."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import character as C
import outfit
import world as W
import workrules as R
from test_outfit import Base, ts

D = datetime.date


class Days(unittest.TestCase):
    def test_uk_holidays(self):
        self.assertEqual(R.easter(2027), D(2027, 3, 28))
        self.assertEqual([d for d in sorted(R.bank_holidays(2027)) if d.month == 12], [D(2027, 12, 27), D(2027, 12, 28)])
        self.assertIn(D(2027, 5, 31), R.bank_holidays(2027))
        self.assertEqual(R.closed('cafe', D(2027, 12, 25)), 'Christmas Day')
        self.assertEqual(R.closed('cafe', D(2027, 3, 28)), 'Easter Sunday')
        self.assertEqual(R.closed('cafe', D(2027, 5, 31)), '')
        self.assertEqual(R.closed('bank', D(2027, 5, 31)), 'the spring bank holiday')

    def test_pubs_and_bars_shut_only_on_christmas_day(self):
        days = [D(2027, 1, 1) + datetime.timedelta(n) for n in range(365)]
        for spot in ('pub', 'bar'):
            self.assertEqual([d for d in days if R.closed(spot, d)], [D(2027, 12, 25)])

    def test_every_job_has_its_own_pattern_days_off_and_uniform(self):
        self.assertEqual(set(R.JOBS), set(W.JOBS) - {'drawing'})
        self.assertEqual(set(R.UNIFORMS), set(R.JOBS))
        self.assertEqual(set(R.CLOSING), set(W.TOWN))
        self.assertEqual(len({r['days'] for r in R.JOBS.values()}), len(R.JOBS))
        for job, rules in R.JOBS.items():
            self.assertTrue(0 < len(rules['days']) < 7, job)
            first = rules['start'] * 60                                    # the whole shift, and the latest clock on, fit the opening times
            opens, shuts = W.HOURS[job]
            self.assertTrue(opens <= first and first + max(W.JOBS[job][0], R.LATE_MINUTES) <= shuts, job)
            for layer in R.UNIFORMS[job].values():
                if layer:
                    C.sanitise(layer)


class Breaks(unittest.TestCase):
    def test_only_the_largest_break_applies(self):
        for minutes, length in ((120, 0), (180, 0), (181, 5), (240, 5), (359, 5), (360, 15), (479, 15), (480, 60), (600, 60)):
            self.assertEqual(R.break_of(minutes), (minutes // 2, length) if length else None, minutes)
        self.assertEqual(R.break_words('garden shop', 240), '5 minutes at 11:00')
        self.assertEqual(R.break_words('cafe', 180), 'none')

    def test_the_break_is_found_from_the_saved_shift(self):
        shift = {'job': 'bar', 'ends': ts(2027, 1, 14, 22), 'pay': 18}
        self.assertEqual(W.shift_break(shift, ts(2027, 1, 14, 18)), (ts(2027, 1, 14, 20), ts(2027, 1, 14, 20, 5)))
        self.assertIsNone(W.shift_break(shift, ts(2027, 1, 14, 20, 5)))
        self.assertIsNone(W.shift_break({'job': 'drawing', 'ends': 0}, 0))


class Rules(unittest.TestCase):
    def world(self, job, at):
        s = {}
        w = W.load(s, at)
        w.update(job=job, place='town', checked=W.local(at).date().isoformat())
        return s, w

    def test_no_shift_on_a_day_off_or_a_holiday_or_twice(self):
        _, w = self.world('bar', ts(2027, 1, 13, 17))                     # a Wednesday: her day off
        with self.assertRaisesRegex(W.WorldError, 'day off'):
            W.work(w, ts(2027, 1, 13, 17), 'bar')
        with self.assertRaisesRegex(W.WorldError, 'starts at 18:00'):
            W.work(w, ts(2027, 1, 14, 12), 'bar')
        W.work(w, ts(2027, 1, 14, 18), 'bar')
        W.settle(w, ts(2027, 1, 14, 22, 30))
        w['place'] = 'town'
        with self.assertRaisesRegex(W.WorldError, 'done your shift'):
            W.work(w, ts(2027, 1, 14, 22, 30), 'bar')
        _, w = self.world('cafe', ts(2027, 12, 25, 9))                     # a Saturday, and Christmas
        with self.assertRaisesRegex(W.WorldError, 'Christmas Day: you have the day off'):
            W.work(w, ts(2027, 12, 25, 9), 'cafe')
        with self.assertRaisesRegex(W.WorldError, 'shut today'):
            W.visit(w, 'bar', ts(2027, 12, 25, 13))

    def test_a_shut_day_is_not_a_missed_shift(self):
        s, w = self.world('cafe', ts(2027, 12, 20, 9))                     # Mon, Wed, Fri, Sat; the Saturday is Christmas
        W.load(s, ts(2027, 12, 28, 9))
        self.assertEqual(w['missed'], ['2027-12-22', '2027-12-24', '2027-12-27'])
        self.assertEqual(w['job'], 'cafe')

    def test_the_sack_follows_the_jobs_own_rota(self):
        s, w = self.world('pet store', ts(2027, 1, 11, 9))                 # Wed, Fri, Sun
        W.load(s, ts(2027, 1, 17, 23))
        self.assertEqual(w['missed'], ['2027-01-13', '2027-01-15'])
        W.load(s, ts(2027, 1, 21, 9))
        self.assertEqual((w['job'], w['sacked']['on']), (None, '2027-01-20'))

    def test_days_before_the_new_rules_are_not_judged_by_them(self):
        old = dict(W.new(), job='garden shop', checked='2027-01-01', missed=['2027-01-01'])
        s = {'world': old}
        w = W.load(s, ts(2027, 1, 20, 9))
        self.assertEqual((w['job'], w['missed'], w['checked'], w['rota_from']), ('garden shop', ['2027-01-01'], '2027-01-20', '2027-01-20'))

    def test_a_sick_call_needs_a_cold_and_is_not_a_missed_shift(self):
        now = ts(2027, 1, 14, 8)
        s, w = self.world('garden shop', now)
        with self.assertRaisesRegex(W.WorldError, 'not ill'):
            W.call_sick(w, now, 0)
        with self.assertRaisesRegex(W.WorldError, 'do not have a shift today'):
            W.call_sick(w, ts(2027, 1, 15, 8), 2)
        self.assertEqual(W.call_sick(w, now, 1), 'garden shop')
        with self.assertRaisesRegex(W.WorldError, 'already'):
            W.call_sick(w, now, 1)
        with self.assertRaisesRegex(W.WorldError, 'called in sick'):
            W.work(w, ts(2027, 1, 14, 9), 'garden shop')
        W.load(s, ts(2027, 1, 16, 9))
        self.assertEqual((w['checked'], w.get('missed', [])), ('2027-01-15', []))


class InTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def put(self, **keys):
        self.world(action='look')
        self.app.stores['clara'].update_state(lambda s: s['world'].update(keys))

    def cold(self, days):
        self.assertEqual(self.app.feelings_set({'cold_days': days})[0], 200)

    def test_the_uniform_is_on_for_the_shift_and_her_own_outfit_comes_back(self):
        self.call('character_wear', {'torso': 'crate'})
        saved, own = self.doc()['current'], self.app.screen_outfit.info()
        self.put(place='town', job='garden shop')
        self.at(2027, 1, 14, 8, 59)
        self.assertEqual(self.app.world_on_shift(), '')
        self.at(2027, 1, 14, 9)
        self.assertFalse(self.world(action='work', job='garden shop')[1])
        self.assertEqual(self.app.world_on_shift(), 'garden shop')
        parts = self.app.screen_outfit._now()[0]
        self.assertIn('#4d8a52', parts['body'])
        on_shift = self.app.screen_outfit.info()
        self.assertNotEqual(on_shift['version'], own['version'])
        self.assertEqual(on_shift['look'], own['look'])                    # no "I am going to change": her outfit is the same
        self.assertEqual(self.doc()['current'], saved)
        self.at(2027, 1, 14, 13)
        self.assertEqual((self.app.world_on_shift(), self.app.screen_outfit.info()['version']), ('', own['version']))

    def test_drawing_has_no_uniform(self):
        self.assertFalse(self.world(action='work', job='drawing')[1])
        self.assertEqual((self.app.world_on_shift(), self.app.screen_uniform()), ('', None))

    def test_the_dress_code_takes_off_hats_and_body_things(self):
        doc = {'slots': {'torso': {}, 'neck': {}, 'hair': {}, 'mouth': {}, 'accessory': {
            'woolly hat': {'anchor': 'head', 'layers': {'main': '<hat/>'}}, 'earrings': {'anchor': 'head', 'layers': {'main': '<ear/>'}},
            'brooch': {'anchor': 'body', 'layers': {'main': '<pin/>'}}}}}
        parts, torso, hat = outfit.layers(doc, {'accessories': ['woolly hat', 'earrings', 'brooch']}, R.UNIFORMS['bar'])
        self.assertEqual((parts['head'], hat), ('<ear/>', False))
        self.assertNotIn('<pin/>', parts['body'])
        self.assertIn('#5c2538', torso)

    def test_with_a_cold_she_is_offered_the_choice_and_may_call_in(self):
        self.put(job='garden shop')
        self.at(2027, 1, 14, 8)
        self.assertNotIn('call in sick', self.app.behaviour('clara')['prompt'])
        self.assertTrue(self.world(action='sick')[1])
        self.cold(3)
        self.assertIn('call in sick', self.app.behaviour('clara')['prompt'])
        text, err = self.world(action='sick')
        self.assertFalse(err, text)
        self.assertNotIn('shift days at the garden shop', self.app.behaviour('clara')['prompt'])
        self.assertIn('"called_in_sick_today":true', self.world()[0])

    def test_late_is_fine_for_an_hour_and_the_break_is_told(self):
        self.put(place='town', job='garden shop')
        self.at(2027, 1, 14, 10)
        text, err = self.world(action='work', job='garden shop')
        self.assertFalse(err, text)
        self.assertIn('until 13:00 (your 5 minute break is at 11:00)', text)
        self.assertEqual(sorted(self.state()['world']['shift']), ['ends', 'job', 'pay'])
        self.at(2027, 1, 14, 11, 2)
        self.assertIn('on your break until 11:05', self.app.behaviour('clara')['prompt'])
        self.at(2027, 1, 14, 11, 5)
        self.assertNotIn('break', self.app.behaviour('clara')['prompt'])

    def test_with_a_cold_she_may_still_work(self):
        self.put(place='town', job='garden shop')
        self.at(2027, 1, 14, 9)
        self.cold(1)
        self.assertFalse(self.world(action='work', job='garden shop')[1])
        self.assertEqual(self.app.world_on_shift(), 'garden shop')


if __name__ == '__main__':
    unittest.main()

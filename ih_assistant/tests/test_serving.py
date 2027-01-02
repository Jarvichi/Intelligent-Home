"""Task 940: serving the customers on a shift. Ready written, no AI calls."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import customers as C
import serving as S
import world as W
from test_outfit import Base, ts

STRANGER = C._FIRST_STRANGER


def day(mood, n):
    """A date on which this person is in this mood."""
    return next(d for d in ((datetime.date(2027, 1, 1) + datetime.timedelta(i)).isoformat() for i in range(200)) if S.mood(n, d) == mood)


class Counter(unittest.TestCase):
    def test_enough_written_and_names_of_their_own(self):
        self.assertEqual(set(S.NEEDS), set(C.CALLS_ON))
        for rows in S.NEEDS.values():
            self.assertGreater(len(rows), S.ASKED_KEEP)
            self.assertTrue(all(len(r) == 5 and len(set(r[1:4])) == 3 for r in rows))
        self.assertEqual(len(S.STRANGER_NAMES), C.STRANGERS)
        self.assertFalse(set(S.STRANGER_NAMES) & {p[1] for p in C.PEOPLE})

    def test_every_outcome_and_the_mayor_is_grumpy(self):
        got = {S.outcome(f, m) for f in ('good', 'fine', 'miss') for m in (-1, 0, 1)}
        self.assertEqual(got, set(S.OUTCOMES))
        mayor = C._NUMBER[C.MAYOR]
        days = [(datetime.date(2027, 1, 1) + datetime.timedelta(i)).isoformat() for i in range(100)]
        self.assertGreater(sum(S.mood(mayor, d) == -1 for d in days), 60)
        self.assertNotIn(1, {S.mood(mayor, d) for d in days})

    def test_cross_is_remembered_and_mended(self):
        w = {}
        bad, good = day(-1, 4), day(1, 4)
        S.greet(w, 'cafe', (4,), bad)
        row = S.NEEDS['cafe'][w['serving']['need']]
        self.assertEqual(S.serve(w, 'cafe', (4,), bad, row[3])[1], 'cross')
        with self.assertRaisesRegex(S.NotNow, 'already today'):
            S.greet(w, 'cafe', (4,), bad, C.name(4))
        self.assertIn('still put out', S.told_met(w)[0])
        hello = S.greet(w, 'cafe', (4,), good)
        self.assertTrue(any(line.format(name=C.name(4)) in hello for line in S.GREET['sore']), hello)
        said, how = S.serve(w, 'cafe', (4,), good, S.NEEDS['cafe'][w['serving']['need']][1])
        self.assertEqual(how, 'delighted')
        self.assertTrue(any(line in said for line in S.MENDED), said)
        self.assertFalse(S.sore(w['people']['4']))

    def test_needs_do_not_come_round_fast_and_names_are_learned(self):
        w, seen = {}, []
        for i in range(10, 25):
            S.greet(w, 'bar', (STRANGER,), '2027-01-%d' % i)
            self.assertNotIn(w['serving']['need'], seen[-S.ASKED_KEEP:])
            seen.append(w['serving']['need'])
        self.assertEqual(C.told((STRANGER,), {STRANGER: S.name_of(STRANGER)}), 'Edith Marl')
        with self.assertRaises(S.NotNow):
            S.serve(w, 'bar', (), '2027-01-24', 'a lemonade')


class InTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def test_only_on_shift_and_saved_in_the_same_format(self):
        self.world()
        self.assertTrue(self.world(action='greet')[1])
        self.app.stores['clara'].update_state(lambda s: s['world'].update(place='town', job='garden shop', checked='2027-01-13'))
        for minutes in range(0, 61, 30):                                   # clock on, at a moment with somebody in
            self.at(2027, 1, 14, 9 + minutes // 60, minutes % 60)
            if C.present('garden shop', W.local(self.app.clock(), self.app.tz), W.HOURS):
                break
        text, err = self.world(action='greet')
        self.assertFalse(err, text)
        text, err = self.world(action='serve', suggestion='let me think about a fern')
        self.assertFalse(err, text)
        saved = self.state()['world']
        self.assertEqual((saved['v'], 'serving' in saved, len(saved['people'])), (1, False, 1))
        self.assertIn('served 1 times', self.world()[0])


if __name__ == '__main__':
    unittest.main()

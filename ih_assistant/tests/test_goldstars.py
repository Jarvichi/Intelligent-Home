"""Task 963: gold stars for good service."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import goldstars as G
import serving


def shift():
    return {'shift': {'job': 'cafe'}, 'coins': 0}


def serve_days(w, how, days):
    return [G.served(w, 'Ann', how, '2027-03-%02d' % d) for d in range(1, days + 1)]


class Stars(unittest.TestCase):
    def test_stars_come_from_good_service_one_a_day(self):
        w = shift()
        said = serve_days(w, 'delighted', 8)
        given = [s for s in said if 'gold star' in s]
        self.assertTrue(0 < len(given) < 8, said)                 # only some customers tell the boss
        self.assertEqual(w['stars'], len(given) % G.STARS)
        day = '2027-03-%02d' % (said.index(given[-1]) + 1)
        self.assertEqual(G.served(w, 'Ann', 'delighted', day), '')  # no second one that day
        self.assertEqual(serve_days(shift(), 'so-so', 20) + serve_days(shift(), 'grumpy', 20), [''] * 40)

    def test_five_bring_a_reward_and_start_again(self):
        w = shift()
        said = ' '.join(serve_days(w, 'delighted', 31) + [G.served(w, 'Bo', 'delighted', '2027-04-%02d' % d) for d in range(1, 31)])
        self.assertIn('bonus of %d buttons' % G.BONUS, said)
        self.assertIn('pay rise', said)
        self.assertIn('promotes you', said)
        self.assertLess(w['stars'], G.STARS)
        self.assertEqual(G.pay(w, 'cafe', 12), 12 + 2 * G.RISE)
        self.assertEqual(G.pay(w, 'bar', 18), 18)
        self.assertEqual(w['coins'], G.BONUS * (w['rewarded'] - 2))
        G.let_go(w, 'cafe')
        self.assertEqual((G.pay(w, 'cafe', 12), w.get('stars', 0)), (12, 0))

    def test_a_complaint_or_lateness_takes_one(self):
        w = dict(shift(), stars=3)
        said = serve_days(w, 'cross', 2)
        lost = sum('complains' in s for s in said)
        self.assertEqual(w['stars'], 3 - lost)
        G.lose(w)
        self.assertEqual(w['stars'], 2 - lost)
        self.assertEqual(G.lose({}), '')


class Waiting(unittest.TestCase):   # task 964
    def test_one_left_waiting_complains_once_a_day(self):
        w = {'stars': 2}
        serving.watch(w, 'cafe', (7, 8), '2027-03-01')
        serving.watch(w, 'cafe', (7, 8), '2027-03-01')
        self.assertNotIn('complaint', w)                  # still in
        w.setdefault('people', {})['7'] = {'last': '2027-03-01'}
        serving.watch(w, 'cafe', (9,), '2027-03-01')      # 7 was served, 8 was not
        self.assertEqual(w['stars'], 1)
        self.assertIn('was not served', G.words(w)['complaint_today'])
        serving.watch(w, 'cafe', (), '2027-03-01')
        self.assertEqual(w['stars'], 1)                   # one a day
        serving.watch(w, 'cafe', (), '2027-03-02')
        self.assertEqual(w['stars'], 1)                   # nobody carried over from yesterday


if __name__ == '__main__':
    unittest.main()

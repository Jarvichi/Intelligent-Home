import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))

import place_picture as P
import scene_motion as M

SCENES = ('bus', 'bike', 'car', 'train-ride', 'flying')


def layout(name):
    with open(os.path.join(P.FOLDER, 'v2', 'motion', name + '.json')) as f:
        return json.load(f)


class SceneMotion(unittest.TestCase):
    def test_every_journey_has_an_atlas_of_the_stated_size(self):
        for name in SCENES:
            d = layout(name)
            rows = P.rows(M.png(name + '-v2-motion.png'), P.W, d['height'], 4)
            band = d['scroll'][0]
            clean = P.rows(P._read(os.path.join(P.FOLDER, 'v2', 'motion', name + '-clean.png')), P.W, P.H, 3)
            self.assertEqual(rows[band['clean']][0::4], clean[band['y']][0::3], name)
            for spin in d['spin']:
                self.assertTrue(any(rows[spin['ay'] + y][3::4].count(0) < P.W for y in range(spin['h'])), name)

    def test_night_darkens_scenery_and_keeps_see_through(self):
        d = layout('bus')
        day = P.rows(M.png('bus-v2-motion.png'), P.W, d['height'], 4)
        night = P.rows(M.png('bus-v2-w23-motion.png'), P.W, d['height'], 4)
        at = d['scroll'][0]['strips'][0][0] + 80
        self.assertLess(sum(night[at]), sum(day[at]))
        self.assertEqual(night[at][3::4], day[at][3::4])

    def test_bike_without_her_legs_when_she_wears_something_else(self):
        self.assertNotEqual(M.png('bike-v2-motion.png'), M.png('bike-v2-motion.png', ('bare', 'skirt', 'heels', (90, 60, 120), (90, 60, 120), '')))

    def test_bike_legs_go_round_in_what_she_has_on(self):
        d = layout('bike')
        legs, fix = next(s for s in d['spin'] if s.get('legs')), d['fix']

        def box(rows, x, y):
            return [bytes(r[4 * x:4 * (x + legs['w'])]) for r in rows[y:y + legs['h']]]

        for wear in (None, ('bare', 'skirt', 'heels', (200, 40, 90), (200, 40, 90), '')):
            rows = P.rows(M.png('bike-v2-motion.png', wear), P.W, d['height'], 4)
            per = P.W // legs['w']
            frames = [box(rows, k % per * legs['w'], legs['ay'] + k // per * legs['h']) for k in range(legs['frames'])]
            self.assertEqual(len({b''.join(f) for f in frames}), legs['frames'])
            self.assertNotEqual(box(rows, fix['ax'], fix['ay']), frames[0])

    def test_only_these_names(self):
        for name in ('bike-motion.png', 'hilltop-v2-motion.png', 'cafe-v2-motion.png', '../bike-v2-motion.png', 'bike-v2.png'):
            self.assertIsNone(M.png(name), name)
        self.assertIsNone(P.png('bike-v2-motion.png'))


if __name__ == '__main__':
    unittest.main()

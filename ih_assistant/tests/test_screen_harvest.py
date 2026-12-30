"""Harvesting Clara's garden and what she makes of it (task #906). Fake Home Assistant only."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import feelings
import garden
import mcp_extra
import mcp_toolbox as M
from test_screen_garden import App

BEDS = '1 pumpkin (flower, day 34 of 34); 2 tulip (bud, day 20 of 34); 3 strawberry (dead); 4 sunflower (flower, day 12 of 12, fading); food: yes'


def app(kept='empty', **kw):
    a = App(growing=BEDS, **kw)
    a.ha.state = lambda entity: kept if entity == garden.PANTRY_ENTITY else BEDS
    return a


def call(a, args):
    r = M.Toolbox(a, 8830).call('clara', 'screen_garden', args)
    return r['content'][0]['text'], r['isError']


class Harvest(unittest.TestCase):
    def test_grown_ones_are_picked(self):
        a = app()
        self.assertFalse(call(a, {'action': 'harvest', 'spot': 1})[1])
        self.assertFalse(call(a, {'action': 'harvest', 'spot': 4})[1])
        self.assertEqual(a.ha.calls, [('esphome', 'clara_screen_garden_harvest', {'spot': 1}), ('esphome', 'clara_screen_garden_harvest', {'spot': 4})])

    def test_unripe_dead_full_or_old_screen_changes_nothing(self):
        for a, args in ((app(), {'action': 'harvest', 'spot': 2}), (app(), {'action': 'harvest', 'spot': 3}), (app(), {'action': 'harvest'}),
                        (app('pumpkin:3;soup:1;jam:9'), {'action': 'harvest', 'spot': 1}), (app('unknown'), {'action': 'harvest', 'spot': 1})):
            self.assertTrue(call(a, args)[1], args)
            self.assertEqual(a.ha.calls, [])

    def test_make_and_eat_need_something_good(self):
        a = app('pumpkin:3;strawberries:off;soup:1')
        self.assertFalse(call(a, {'action': 'make', 'thing': 'soup'})[1])
        self.assertFalse(call(a, {'action': 'make', 'thing': 'lantern'})[1])
        self.assertFalse(call(a, {'action': 'eat', 'thing': 'soup'})[1])
        for bad in ({'action': 'make', 'thing': 'jam'}, {'action': 'eat', 'thing': 'strawberries'}, {'action': 'eat', 'thing': 'lantern'},
                    {'action': 'make'}):
            self.assertTrue(call(a, bad)[1], bad)
        self.assertEqual([c[2] for c in a.ha.calls], [{'what': 'soup'}, {'what': 'lantern'}, {'what': 'eat_soup'}])

    def test_full_porch_and_dry(self):
        a = app('pumpkin:3;lantern:2;lantern:off')
        self.assertTrue(call(a, {'action': 'make', 'thing': 'lantern'})[1])
        self.assertEqual(a.ha.calls, [])
        dry = app('pumpkin:3', live=False)
        self.assertFalse(call(dry, {'action': 'make', 'thing': 'soup'})[1])
        self.assertEqual(dry.ha.calls, [])

    def test_look_says_what_she_keeps(self):
        text = call(app('soup:1;tulip:off'), {})[0]
        self.assertIn('pumpkin soup on your kitchen shelf (1 more day)', text)
        self.assertIn('(gone off)', text)

    def test_porch_is_a_place_outside(self):
        self.assertIn('porch', mcp_extra.FACE_PLACES)
        self.assertIn('porch', feelings.PLACES)
        self.assertIn('porch', feelings.OUTSIDE)

    def test_new_places(self):   # task 910
        for place in ('bathroom', 'cellar', 'dressing room', 'pond', 'hallway'):
            self.assertIn(place, mcp_extra.FACE_PLACES)
            self.assertIn(place, feelings.PLACES)
        self.assertIn('pond', feelings.OUTSIDE)
        self.assertNotIn('cellar', feelings.OUTSIDE)

    def test_batch_two_places(self):   # task 911
        for place in ('ballroom', 'cinema room', 'driveway', 'tool shed'):
            self.assertIn(place, mcp_extra.FACE_PLACES)
            self.assertIn(place, feelings.PLACES)
        self.assertIn('driveway', feelings.OUTSIDE)
        self.assertNotIn('tool shed', feelings.OUTSIDE)
        self.assertEqual(mcp_extra.FACE_PLACES[-2:], mcp_extra.BEDS)   # ways of being in bed, not places of their own
        self.assertEqual(mcp_extra.FACE_PLACES[1:-2], tuple('soft lights' if p == 'lights' else p for p in feelings.PLACES))


if __name__ == '__main__':
    unittest.main()

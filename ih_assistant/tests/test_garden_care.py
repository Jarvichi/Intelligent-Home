"""Looking after Clara's garden (task #899): the actions, the weekly plant food and the silent daily nudge. Fake Home Assistant only."""
import datetime, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import garden
import mcp_toolbox as M
from test_screen_garden import App

CARE = 'clara_screen_garden_care'
BEDS = ('1 sunflower (leaves, day 5 of 12, droopy, weeds); 2 tulip (shoot, day 6 of 34, nibbled); 3 pumpkin (dead); '
        '4 lavender (flower, day 21 of 21); food: yes')


class Tool(unittest.TestCase):
    def call(self, app, args, name='screen_garden'):
        r = M.Toolbox(app, 8830).call('clara', name, args)
        return r['content'][0]['text'], r['isError']

    def test_water_weed_shoo_reach_only_the_care_action(self):
        app = App(growing=BEDS)
        for args in ({'action': 'water'}, {'action': 'weed', 'spot': 1}, {'action': 'shoo', 'spot': 2}):
            self.assertFalse(self.call(app, args)[1], args)
        self.assertEqual(app.ha.calls, [('esphome', CARE, {'what': 'water', 'spot': 0}), ('esphome', CARE, {'what': 'weed', 'spot': 1}),
                                        ('esphome', CARE, {'what': 'shoo', 'spot': 2})])

    def test_food_goes_on_a_growing_plant(self):
        app = App(growing=BEDS)
        self.assertFalse(self.call(app, {'action': 'feed', 'spot': 2})[1])
        self.assertEqual(app.ha.calls, [('esphome', CARE, {'what': 'feed', 'spot': 2})])

    def test_food_is_never_wasted(self):
        for growing, spot, word in ((BEDS, 3, 'dead'), (BEDS, 4, 'grown'), (BEDS.replace('4 lavender (flower, day 21 of 21)', '4 empty'), 4, 'nothing grows'),
                                    (BEDS.replace('food: yes', 'food: no'), 1, 'Monday'), ('1 tulip (bud, day 15); 2 empty; 3 empty; 4 empty', 1, 'update'),
                                    ('unavailable', 1, 'cannot be read')):
            app = App(growing=growing)
            text, error = self.call(app, {'action': 'feed', 'spot': spot})
            self.assertTrue(error, growing)
            self.assertIn(word, text)
            self.assertEqual(app.ha.calls, [])
        self.assertTrue(self.call(App(growing=BEDS), {'action': 'feed'})[1])

    def test_bad_or_dry(self):
        app = App(growing=BEDS)
        for bad in ({'action': 'burn'}, {'action': 'water', 'spot': 0}, {'action': 'water', 'spot': '1'}):
            self.assertTrue(self.call(app, bad)[1], bad)
        self.assertEqual(app.ha.calls, [])
        dry = App(live=False, growing=BEDS)
        self.assertFalse(self.call(dry, {'action': 'water'})[1])
        self.assertEqual(dry.ha.calls, [])
        self.assertTrue(self.call(App(broken=True), {'action': 'water'})[1])

    def test_gerald_at_a_shoot(self):
        app = App(growing='nibbling|garden')
        self.assertIn('nibbling', self.call(app, {}, 'screen_gerald')[0])
        self.assertTrue(self.call(app, {'action': 'pick_up'}, 'screen_gerald')[1])
        self.assertEqual(app.ha.calls, [])


OLD = ('1 tulip (flower, day 34 of 34, fading); 2 sunflower (dead, died of old age); 3 pumpkin (flower, day 34 of 34, droopy, fading); '
       '4 empty; food: yes')


class OldAge(unittest.TestCase):
    def test_look_says_it_as_the_screen_does(self):
        text, error = Tool.call(self, App(growing=OLD), {})
        self.assertFalse(error)
        self.assertIn('fading', text)
        self.assertIn('died of old age', text)

    def test_the_nudge_names_old_age_and_leaves_fading_alone(self):
        todo = garden.needs(OLD)
        self.assertEqual(todo, ['spot 2 (sunflower) has died of old age (plant something new, or clear it)',
                                'spot 3 (pumpkin) is drooping (water it)'])

    def test_no_food_on_an_old_plant(self):
        for spot, word in ((1, 'grown'), (2, 'old age')):
            app = App(growing=OLD)
            text, error = Tool.call(self, app, {'action': 'feed', 'spot': spot})
            self.assertTrue(error)
            self.assertIn(word, text)
            self.assertEqual(app.ha.calls, [])


class Needs(unittest.TestCase):
    def test_what_needs_doing(self):
        todo = garden.needs(BEDS)
        self.assertEqual(len(todo), 4)
        for spot, word in ((1, 'water'), (1, 'weed'), (2, 'shoo'), (3, 'dead')):
            self.assertTrue(any(x.startswith('spot %d' % spot) and word in x for x in todo), word)

    def test_food_and_a_healthy_garden_are_no_reason(self):
        self.assertEqual(garden.needs('1 tulip (bud, day 15 of 34); 2 empty; 3 empty; 4 empty; food: yes'), [])
        for gone in (None, 'unknown', 'unavailable', ''):
            self.assertEqual((garden.needs(gone), garden.beds(gone), garden.food(gone)), ([], {}, None))


if __name__ == '__main__':
    unittest.main()

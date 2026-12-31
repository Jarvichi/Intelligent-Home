"""Her outfits are where she is: the wardrobe at home, a bag when out."""
import unittest

from test_outfit import Base


class Location(Base):
    def setUp(self):
        super().setUp()
        self.home = True
        self.app.world_home = lambda: self.home
        self.app.character.wear('clara', {'torso': 'box'})

    def torso(self):
        return self.doc()['current']['torso']

    def test_outfit_at_home_waits_until_she_is_back(self):
        self.home = False
        text, error = self.call('character_wear', {'torso': 'crate', 'accessories': ['beanie']})
        self.assertFalse(error)
        self.assertIn('at home in your wardrobe', text)
        self.assertEqual((self.torso(), self.doc()['current']['accessories']), ('box', ['beanie']))
        self.app.tick_outfit('clara')
        self.assertEqual(self.torso(), 'box')
        self.home = True
        self.app.tick_outfit('clara')
        self.assertEqual(self.torso(), 'crate')
        self.assertNotIn('later', self.doc())
        self.assertNotIn('bag', self.doc())

    def test_packed_and_taken_off_are_with_her(self):
        self.assertFalse(self.call('clara_world', {'action': 'pack', 'outfit': 'crate'})[1])
        self.app.character.sync('clara')                     # packing survives while she is still home
        self.home = False
        self.app.character.wear('clara', {'torso': 'crate'})
        self.assertEqual(self.torso(), 'crate')
        self.app.character.wear('clara', {'torso': 'box'})   # the one she took off is in the bag
        self.assertEqual(self.torso(), 'box')
        text, error = self.call('clara_world', {'action': 'pack', 'outfit': 't-shirt'})
        self.assertTrue(error)
        self.assertIn('at home', text)

    def test_bought_while_out_is_with_her(self):
        self.home = False
        self.app.clothes_cost = lambda slot: None
        self.app.clothes_blocked = lambda slot: ''
        _, pid = self.app.character.propose('clara', 'torso', 'party dress', {'layers': {'main': '<circle cx="1" cy="1" r="1"/>'}})
        self.app.character.decide('clara', pid, True)
        self.app.character.wear('clara', {'torso': 'party dress'})
        self.assertEqual(self.torso(), 'party dress')

    def test_daily_outfit_while_away_comes_from_the_bag(self):
        self.app.character.pack('clara', 'crate')
        self.home = False
        self.at(2027, 1, 14, 7)
        self.app.outfit_daily('clara')
        self.assertEqual(self.torso(), 'crate')


class Where(Base):
    def test_home_only_when_not_out(self):
        self.app.world_on = lambda: True
        self.assertTrue(self.app.world_home())
        self.app.world_go('town', 'bike')
        self.assertFalse(self.app.world_home())               # on the way
        self.t[0] += 3600
        self.assertFalse(self.app.world_home())               # in town
        self.app.world_go('home', 'bike')
        self.assertFalse(self.app.world_home())               # on the way back
        self.t[0] += 3600
        self.assertTrue(self.app.world_home())


if __name__ == '__main__':
    unittest.main()

"""Every move goes step by step and everything takes time (journey.py): the legs, the screen's pictures and being busy."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey
import place_picture
import sky_picture
import world as W
from test_outfit import Base


class Legs(unittest.TestCase):
    def test_through_the_doors_of_the_house(self):
        self.assertEqual(journey.house_path('kitchen', 'driveway'), ['kitchen', 'hallway', 'porch', 'driveway'])
        self.assertEqual(journey.house_path('driveway', 'hallway'), ['driveway', 'porch', 'hallway'])

    def test_by_bus_there_and_back(self):
        start = 15 * 900                                       # on the quarter hour
        there = journey.trip_legs(start, 'town', 'bus', 30, room='kitchen')
        self.assertEqual([leg for leg, _ in there], ['room:kitchen', 'room:hallway', 'room:porch', 'stop', 'bus', 'square'])
        stop, bus = there[3][1], there[4][1]
        self.assertEqual((stop % 900, bus - stop), (0, 30 * 60))     # until the next bus, then half an hour
        home = journey.trip_legs(start, 'home', 'bus', 30, spot='bank')
        self.assertEqual([leg for leg, _ in home], ['walk', 'square', 'stop', 'bus', 'room:driveway', 'room:porch', 'room:hallway'])
        for legs in (there, home):
            ends = [start] + [until for _, until in legs]
            self.assertTrue(all(b - a >= 60 for a, b in zip(ends, ends[1:])), legs)      # long enough for a 30 s screen

    def test_between_places_by_way_of_the_square(self):
        self.assertEqual([leg for leg, _ in journey.walk_legs('garden shop', 'bank')], ['walk', 'square', 'walk'])
        self.assertEqual(sum(m for _, m in journey.walk_legs(None, 'bank')), 3)
        self.assertEqual(sum(m for _, m in journey.walk_legs('garden shop', 'bank')), 5)

    def test_turning_round_retraces_what_is_done(self):
        legs = journey.trip_legs(0, 'town', 'bike', 20, room='hallway')
        home = journey.back(legs, 0, 600)
        self.assertEqual([leg for leg, _ in home], ['bike', 'room:driveway', 'room:porch', 'room:hallway'])


class InTheAddOn(Base):
    def setUp(self):
        super().setUp()
        self.at(2027, 1, 13, 10, 0)

    def do(self, **args):
        return self.call('clara_world', args)

    def now_at(self, seconds):
        self.t[0] += seconds

    def pictures(self, minutes):
        """The screen's picture, minute by minute, each change once. Read only, as the screen's own looks are."""
        seen = []
        for _ in range(minutes):
            name = self.app.world_place()
            if not seen or seen[-1] != name:
                seen.append(name)
            self.now_at(60)
        return seen

    def test_home_to_the_shops_and_the_bank_and_home(self):
        walking, shop = place_picture.moving('walking'), lambda n: self.app.world_place().startswith(n)
        self.assertFalse(self.do(action='go', to='town')[1])
        seen = self.pictures(50)
        self.assertEqual(seen[:7], ['at-kitchen', 'at-hallway', 'at-porch', 'bus-stop', 'bus', 'town-centre', 'town-centre'][:len(seen[:7])])
        self.assertFalse(self.do(action='visit', place='garden shop')[1])
        self.assertEqual(self.pictures(3), ['town-centre', walking])
        self.assertTrue(shop('garden-shop'))
        self.assertFalse(self.do(action='visit', place='bank')[1])
        self.assertEqual(self.pictures(5), [walking, 'town-centre', walking])
        self.assertTrue(shop('bank'))
        self.assertFalse(self.do(action='go', to='home')[1])
        seen = self.pictures(60)
        self.assertEqual(seen, [walking, 'town-centre', 'bus-stop', 'bus', 'at-driveway', 'at-porch', 'at-hallway', ''])

    def test_a_restart_keeps_the_journey(self):
        self.do(action='go', to='town')
        legs = self.state()['world']['trip']['legs']
        self.now_at(120)
        self.assertEqual(self.app.world_place(), 'at-porch')
        self.assertEqual(self.state()['world']['trip']['legs'], legs)

    def test_busy_until_it_is_done(self):
        self.do(action='go', to='town')
        self.now_at(3600)
        self.do(action='visit', place='bank')
        text, err = self.do(action='visit', place='bakery')
        self.assertTrue(err)
        self.now_at(600)
        text, err = self.do(action='deposit', amount=1)
        self.assertIn('This takes 5 minutes: you are busy paying money in until', text)
        self.assertIn('busy paying money in', self.app.behaviour('clara')['prompt'])
        text, err = self.do(action='go', to='home')
        self.assertTrue(err)
        self.assertIn('not yet: you are busy paying money in until', text)
        self.assertFalse(self.do()[1])                                  # looking is always fine
        self.now_at(360)
        self.assertFalse(self.do(action='go', to='home')[1])

    def test_something_at_another_place_sets_her_walking_there_first(self):
        self.do(action='go', to='town')
        self.now_at(3600)
        before = self.state()['world']
        text, err = self.do(action='deposit', amount=1)
        self.assertTrue(err)
        self.assertIn('set off walking to the bank, 3 minutes', text)
        w = self.state()['world']
        self.assertEqual((w['stroll']['to'], w['spot'], w['bank']), ('bank', None, before['bank']))
        self.now_at(240)
        self.assertFalse(self.do(action='deposit', amount=1)[1])

    def test_every_leg_has_a_picture(self):
        for name in ['at-%s' % r for r in ('kitchen', 'hallway', 'porch', 'driveway')] + ['bus-stop', 'town-centre']:
            for sky in (sky_picture.FAIR, (2, 3)):
                got = place_picture.under_sky(name, *sky)
                self.assertTrue(place_picture.png(got + '.png'), got)
                self.assertLessEqual(len(got), 40)
        walking = place_picture.under_sky(place_picture.moving('walking'), 2, 3)
        self.assertTrue(place_picture.png(walking + '.png'))
        self.assertTrue(place_picture.png(walking + '-loop.png'))
        self.assertEqual(place_picture.loop_text(walking + '-loop.txt'), b'600 8 1 0 146 448 124')


if __name__ == '__main__':
    unittest.main()

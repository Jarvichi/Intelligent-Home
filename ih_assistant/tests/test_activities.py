"""Things to do (activities.py, task 951 stage 3): a ticket, a while there, then a mood and something to show for it."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import activities as A
import camera
import mcp_extra
import phones
import place_picture as pic
import rewards as R
import screen_moves
import world as W
import test_tired
from test_cures import Screen
from test_outfit import Base


class Activities(Base):
    tick = test_tired.Tired.tick

    def setUp(self):
        super().setUp()
        self.app.ha = self.ha = Screen()
        self.at(2027, 1, 13, 10)
        self.call('clara_world', {})
        self.world(coins=100)

    def world(self, **change):
        self.app.stores['clara'].update_state(lambda s: s['world'].update(change))

    def saved(self):
        return self.state()['world']

    def do(self, action, **more):
        said, err = self.call('clara_world', dict({'action': action}, **more))
        self.assertFalse(err, said)
        return said

    def no(self, action, **more):
        said, err = self.call('clara_world', dict({'action': action}, **more))
        self.assertTrue(err, said)
        return said

    def town(self, spot=None):
        self.world(place='town', spot=spot, trip=None)

    def moods(self):
        return sorted(json.loads(self.do('look'))['good_moods'])

    def go(self, item, hour=13, coins=100):
        self.at(2027, 1, 13, hour)
        self.world(coins=coins, current=0, activity=None)
        self.town()
        return self.do('buy', item=item)

    def finish(self, item, hour=13):
        minutes = A.ACTIVITIES[item][2]
        self.at(2027, 1, 13, hour + minutes // 60, minutes % 60 + 1)
        self.do('look')

    def test_every_activity_has_a_place_a_ticket_and_moving_pictures(self):
        for item, (spot, price, minutes, mood, _) in A.ACTIVITIES.items():
            self.assertEqual(W.MENU[spot][item], price)
            self.assertIn(item, W.ITEMS)
            self.assertIn(spot, W.TOWN)
            self.assertIn(mood, R.MOODS)
            name = pic.moving(W.slug(spot))
            self.assertTrue(name.startswith('own-'), spot)
            for sky in ('', '-w23'):
                self.assertTrue(pic.png(name + sky + '.png'), spot)
                self.assertTrue(pic.png(name + sky + '-loop.png'), spot)
            self.assertTrue(pic.loop_text(name + '-loop.txt'))
        self.assertTrue(set(A.DANCES) <= {m['name'] for m in screen_moves.SHIPPED})

    def test_a_film_takes_a_while_and_comes_with_popcorn(self):
        said = self.go('cinema ticket')
        self.assertIn('popcorn', said)
        self.assertEqual(self.saved()['treats'], {'popcorn': 1})
        self.assertEqual(self.saved()['coins'], 92)
        self.assertIn('until it ends', self.no('go', to='home'))
        self.assertIn('until it ends', self.no('bed'))
        self.do('treat', item='popcorn')                      # eaten in her seat
        self.finish('cinema ticket')
        self.assertIsNone(self.saved().get('activity'))
        self.assertEqual(len(self.saved()['films']), 1)
        self.assertIn('relaxed', self.moods())
        self.do('go', to='home')

    def test_each_one_leaves_something(self):
        for item in ('swim', 'swim', 'swim', 'bowling game', 'art class', 'art class', 'pottery class', 'dance class'):
            self.go(item, hour=13)
            self.finish(item)
        w = self.saved()
        self.assertEqual((w['swims'], A.badges(w)), (3, ['tadpole badge']))
        self.assertEqual(w['bowling']['games'], 1)
        self.assertEqual(w['made'], [A.PAINTINGS[0], A.PAINTINGS[1], A.POTS[0]])
        self.assertEqual(w['dances'], ['dance_sway'])
        seen = json.loads(self.do('look', about='things_you_did'))['things_you_did']
        self.assertEqual(seen['dances_you_know'], ['dance_sway'])
        self.assertEqual(A.keepsakes(w, 'hallway'), ['painting-1'])
        self.assertEqual(A.keepsakes(w, 'kitchen'), ['pot-0'])
        self.assertEqual(A.keepsakes(w, 'attic'), [])
        room = camera.room('kitchen', (0, 1), 1)
        self.assertNotEqual(camera.keepsakes(room, A.keepsakes(w, 'kitchen')), room)
        for n in range(5):
            for kind in ('pot', 'painting'):
                self.assertTrue(camera.keepsakes(room, ['%s-%d' % (kind, n)]))

    def test_too_late_and_too_poor_cost_nothing(self):
        self.at(2027, 1, 13, 22, 30)
        self.world(coins=100, current=0)
        self.town()
        self.assertIn('too late', self.no('buy', item='cinema ticket'))
        self.assertEqual(self.saved()['coins'], 100)
        self.at(2027, 1, 14, 13)
        self.world(coins=1, current=0)
        self.town()
        self.no('buy', item='swim')
        self.assertIsNone(self.saved().get('activity'))

    def test_a_dance_must_be_learned(self):
        said, err = self.call('screen_face', {'gesture': 'dance_hop'})
        self.assertTrue(err)
        self.assertIn('not learned', said)
        self.world(dances=['dance_hop'])
        self.assertFalse(self.call('screen_face', {'gesture': 'dance_hop'})[1])

    def test_the_place_moves_alone_and_takes_company(self):
        self.go('swim')
        self.assertEqual(self.app.world_place(), pic.moving('swimming-pool'))
        self.assertTrue(pic.png('swimming-pool-c%02d0000.png' % next(iter(phones.customers.ASSISTANTS))))

    def test_she_can_meet_somebody_there(self):
        self.world(place='town', spot=None, trip=None)
        self.assertIn('bowling alley', W.TOWN)
        self.assertTrue(W.HOURS['bowling alley'])

    def test_a_long_look_still_fits(self):
        self.world(dances=list(A.DANCES), made=list(A.PAINTINGS + A.POTS), films=list(A.FILMS), swims=30,
                   bowling={'games': 9, 'best': 150}, done='x' * 120, treats={i: 9 for i in R.TREATS})
        said = self.do('look')
        self.assertLessEqual(len(said), mcp_extra.LOOK_MAX)
        self.assertTrue(json.loads(said)['things_you_did'])


if __name__ == '__main__':
    unittest.main()

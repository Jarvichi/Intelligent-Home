"""Big days out (daysout.py, task 951 stage 6): bought at the travel agent, gone for the day, home with a long mood and a souvenir."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import camera
import daysout as D
import place_picture as pic
import rewards as R
import test_tired
from test_cures import Screen
from test_outfit import Base


class DaysOut(Base):
    tick = test_tired.Tired.tick

    def setUp(self):
        super().setUp()
        self.app.ha = self.ha = Screen()
        self.at(2027, 1, 13, 10)
        self.call('clara_world', {})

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

    def out(self, item='camping trip', day=13, hour=10, coins=100):
        self.at(2027, 1, day, hour)
        self.world(coins=coins, current=0, activity=None, job=None)
        self.town()
        return self.do('buy', item=item)

    def test_a_day_out_takes_her_away_and_brings_her_home(self):
        self.assertIn('You are off', self.out())
        self.assertEqual(self.saved()['coins'], 100 - D.MENU['camping trip'])
        self.assertEqual(pic.slug_of(self.app.world_place()), 'campsite')
        self.assertIn('camping trip', self.no('go', to='home'))
        self.at(2027, 1, 13, 18, 1)
        self.do('look')
        w = self.saved()
        self.assertEqual((w['place'], w['activity'] if 'activity' in w else None), ('home', None))
        self.assertEqual(w['souvenirs'], ['camping trip'])
        self.assertEqual(w['found']['move'], 'show_lantern')
        self.assertIn('souvenir-campsite', D.keepsakes(w, 'porch'))
        self.assertGreater(w['moods']['relaxed'] - w['mood_from']['relaxed'], 23 * R.HOUR)

    def test_the_souvenir_movement_is_hers_only_after_the_trip(self):
        self.assertEqual(self.app.world_locked('show_lantern'), 'camping trip')
        self.out()
        self.at(2027, 1, 13, 18, 1)
        self.do('look')
        self.assertEqual(self.app.world_locked('show_lantern'), '')

    def test_not_late_not_on_a_shift_day_not_without_the_buttons(self):
        self.at(2027, 1, 13, 14)
        self.world(coins=100)
        self.town()
        self.assertIn('coach', self.no('buy', item='farm trip'))
        self.at(2027, 1, 14, 10)
        self.world(coins=5, current=0, job=None)
        self.town()
        self.assertIn('costs', self.no('buy', item='farm trip'))

    def test_a_long_mood_is_not_newer_than_a_later_short_one(self):
        w = {}
        R.grant(w, 'proud', 1000, 48)
        R.grant(w, 'relaxed', 5000)
        self.assertEqual(R.newest(w, 6000), 'relaxed')

    def test_every_picture_is_there(self):
        for item in D.OUTINGS:
            self.assertIn(D.SLUGS[item], pic.NAMES)
            self.assertTrue(pic.png(pic.moving(D.SLUGS[item]) + '.png'))
            self.assertTrue(camera.keepsakes(camera.room(D.ROOMS[item], (0, 0), 1), [D.souvenir(item)]))



if __name__ == '__main__':
    unittest.main()

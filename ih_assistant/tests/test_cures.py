"""What beats tiredness (cures.py): early night, nap, coffee, fresh air."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import feelings as F
from test_outfit import Base, ts
import test_tired
from test_tired import IDLE

PLACE, MOOD = 'select.clara_screen_clara_place', 'select.clara_screen_clara_mood'


class Screen:
    def __init__(self):
        self.now, self.gestures, self.speaker = {PLACE: 'auto', MOOD: 'auto'}, [], 'idle'

    def call_service(self, domain, service, data):
        if domain == 'select':
            self.now[data['entity_id']] = data['option']
        else:
            self.gestures.append(data.get('name'))

    def get(self, path):
        return {'state': self.now.get(path.split('/', 1)[-1])}

    def state(self, entity):
        return self.speaker if entity == IDLE[0][0] else self.now.get(entity)


class Cures(Base):
    bed, tick = test_tired.Tired.bed, test_tired.Tired.tick

    def make(self, **extra):
        return super().make(**dict({'clara_habits': False}, **extra))      # these are about what she is asked to do

    def setUp(self):
        super().setUp()
        self.app.ha = self.ha = Screen()
        self.call('clara_world', {})
        self.tick(2027, 1, 13, 23, 1)                   # up late
        self.assertTrue(self.tick(2027, 1, 14, 10))

    def do(self, action, **more):
        said, err = self.call('clara_world', dict({'action': action}, **more))
        self.assertFalse(err, said)
        return said

    def no(self, action, **more):
        said, err = self.call('clara_world', dict({'action': action}, **more))
        self.assertTrue(err, said)
        return said

    def world(self, **change):
        self.app.stores['clara'].update_state(lambda s: s['world'].update(change))

    def test_she_is_told_all_four(self):
        line = self.app.feelings_line('clara')
        for word in ('action=coffee', 'action=fresh_air', 'action=nap', 'bed or sofa', 'by 20:15', 'by 21:00'):
            self.assertIn(word, line)

    def test_nap_on_the_bed_ends_it_after_thirty_minutes(self):
        self.do('nap', place='bed')
        self.assertEqual(self.ha.now[PLACE], 'bed')
        self.assertTrue(self.tick(2027, 1, 14, 10, 29))
        self.assertIn('having a nap on your bed', self.app.world_look()['where'])
        self.assertFalse(self.tick(2027, 1, 14, 10, 31))
        self.assertEqual(self.ha.now[PLACE], 'auto')
        self.assertNotIn('TIRED', self.app.feelings_line('clara'))
        self.assertFalse(self.tick(2027, 1, 14, 18))

    def test_the_screen_is_told_how_long_the_nap_has_left(self):
        self.assertNotIn('nap', self.app.feelings_look('bedroom', False))
        self.do('nap', place='bed')
        self.assertEqual(self.app.feelings_look('bedroom', False)['nap'], 30 * 60)
        self.at(2027, 1, 14, 10, 10)
        self.do('coffee')                                # up early: her eyes open at the next poll
        self.assertNotIn('nap', self.app.feelings_look('bedroom', False))

    def test_nap_on_the_sofa_dozes_and_wakes(self):
        self.do('nap', place='sofa')
        self.assertEqual((self.ha.now[PLACE], self.ha.now[MOOD]), ('snug', 'sleepy'))
        self.assertFalse(self.tick(2027, 1, 14, 10, 31))
        self.assertEqual((self.ha.now[PLACE], self.ha.now[MOOD]), ('auto', 'auto'))

    def test_a_nap_cut_short_does_not_count(self):
        self.do('nap', place='sofa')
        self.at(2027, 1, 14, 10, 10)
        self.do('coffee')                                # up for a coffee instead
        self.assertFalse(self.tick(2027, 1, 14, 10, 11))
        self.assertEqual(self.ha.now[MOOD], 'auto')
        self.assertTrue(self.tick(2027, 1, 14, 14))      # the coffee has worn off and the nap never happened

    def test_no_nap_outside_its_hours_or_in_a_strange_place(self):
        self.no('nap', place='bath')
        self.at(2027, 1, 14, 19)
        self.assertIn('early night', self.no('nap', place='bed'))

    def test_coffee_at_home_is_free_and_lasts_three_hours(self):
        coins = self.state()['world']['coins']
        self.do('coffee')
        self.assertEqual(self.state()['world']['coins'], coins)
        self.assertEqual((self.ha.now[PLACE], self.ha.gestures[-1]), ('kitchen', 'make_tea'))
        self.assertFalse(self.tick(2027, 1, 14, 10, 1))
        self.assertIn('the coffee has perked you up until 13:00', self.app.feelings_line('clara'))
        self.assertEqual(self.ha.now[PLACE], 'kitchen')
        self.assertFalse(self.tick(2027, 1, 14, 10, 6))
        self.assertEqual(self.ha.now[PLACE], 'auto')
        self.assertTrue(self.tick(2027, 1, 14, 13, 1))

    def test_coffee_in_town_is_bought_at_the_cafe(self):
        self.world(place='town', coins=10)
        self.do('coffee')
        w = self.state()['world']
        self.assertEqual((w['spot'], w['coins']), ('cafe', 7))
        self.assertFalse(self.tick(2027, 1, 14, 10, 1))

    def test_fresh_air_in_the_garden_lasts_two_hours(self):
        self.do('fresh_air')
        self.assertEqual(self.ha.now[PLACE], 'garden')
        self.assertTrue(self.tick(2027, 1, 14, 10, 14))
        self.assertFalse(self.tick(2027, 1, 14, 10, 16))
        self.assertEqual(self.ha.now[PLACE], 'auto')
        self.assertTrue(self.tick(2027, 1, 14, 12, 16))

    def test_choosing_her_garden_counts_and_going_back_in_does_not(self):
        said, err = self.call('screen_face', {'place': 'garden'})
        self.assertFalse(err, said)
        self.assertFalse(self.tick(2027, 1, 14, 10, 16))
        self.assertEqual(self.ha.now[PLACE], 'garden')   # her choice stays
        self.at(2027, 1, 14, 13)
        self.call('screen_face', {'place': 'garden'})
        self.at(2027, 1, 14, 13, 5)
        self.call('screen_face', {'place': 'kitchen'})
        self.assertTrue(self.tick(2027, 1, 14, 13, 30))

    def test_a_stroll_in_town_and_the_hike_are_fresh_air(self):
        self.world(place='town')
        self.do('fresh_air')
        self.assertFalse(self.tick(2027, 1, 14, 10, 16))
        self.assertTrue(self.tick(2027, 1, 14, 13))
        self.world(place='home', hike={'started': int(ts(2027, 1, 14, 13)), 'ends': int(ts(2027, 1, 14, 16))})
        self.assertFalse(self.tick(2027, 1, 14, 13, 20))

    def test_in_bed_by_nine_ends_it(self):
        self.bed((2027, 1, 14, 20, 15))                  # in at 21:00
        self.assertTrue(self.tick(2027, 1, 14, 20, 59))  # still getting ready
        self.assertFalse(self.tick(2027, 1, 14, 21, 1))
        self.assertNotIn('TIRED', self.app.feelings_line('clara'))

    def test_a_later_bedtime_is_not_an_early_night(self):
        self.bed((2027, 1, 14, 20, 30))                  # in at 21:15
        self.assertTrue(self.tick(2027, 1, 14, 21, 30))
        self.assertFalse(self.tick(2027, 1, 14, 23, 1))  # still before 11: no new late night

    def test_an_early_night_in_a_hotel(self):
        self.world(holiday={'to': 'Lantern Bay', 'by': 'train', 'lands': 0, 'flies': 0, 'back': int(ts(2027, 1, 17, 12)),
                            'in_bed': True, 'in_bed_at': int(ts(2027, 1, 14, 20, 30))})
        self.assertFalse(self.tick(2027, 1, 14, 20, 31))


if __name__ == '__main__':
    unittest.main()

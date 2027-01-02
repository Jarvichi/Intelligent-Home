"""Skills (skills.py, task 951 stage 5): levels rise with what she does, once a day each, and unlock things."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import activities as A
import camera
import meals
import place_picture as pic
import rewards as R
import screen_moves
import skills
import world as W
from test_activities import Activities as Base

AT = 1_800_000_000
DAY = 86400


class Rules(unittest.TestCase):
    def test_each_kind_counts_once_a_day_and_a_level_unlocks(self):
        w = {}
        self.assertEqual(skills.practise(w, 'art class', AT), '')
        self.assertEqual(skills.practise(w, 'art class', AT + 60), '')
        self.assertEqual(skills.points(w, 'painting'), 3)
        said = skills.practise(w, 'art class', AT + DAY)
        self.assertIn('learner at painting', said)
        self.assertEqual(skills.level(w, 'painting'), 1)
        self.assertIn('proud', R.active(w, AT + DAY + 1))
        self.assertEqual(w['found']['move'], 'paint_easel')

    def test_a_level_is_never_lost_and_stops_at_the_top(self):
        w = {'skills': {'music': 45}}
        self.assertEqual(skills.level(w, 'music'), skills.TOP)
        self.assertEqual(skills.practise(w, 'music lesson', AT), '')
        self.assertIn('level 4 of 4, 48 points)', skills.words(w)['music'])

    def test_gardening_brings_a_packet_of_seeds(self):
        w = {'skills': {'gardening': 3}}
        self.assertIn('seeds', skills.practise(w, 'water', AT))
        self.assertEqual(w['treats'], {'packet of seeds': 1})

    def test_a_learned_dish_is_cooked_only_when_asked(self):
        w = {'skills': {'cooking': 4}, 'pantry': {'eggs': 1, 'milk': 1, 'bananas': 1}}
        self.assertEqual(meals.can_cook(w), ['pancakes'])
        self.assertEqual(meals.can_cook({'pantry': dict(w['pantry'])}), [])
        self.assertEqual(meals.take(dict(w, pantry=dict(w['pantry'])), 'dinner', __import__('datetime').date(2027, 1, 13)),
                         meals.TOAST['dinner'])
        self.assertEqual(meals.take(w, 'dinner', __import__('datetime').date(2027, 1, 13), 'pancakes'), 'pancakes')

    def test_every_room_picture_is_there(self):
        w = {'skills': {s: 99 for s in skills.HOW}}
        for skill, room in skills.ROOMS.items():
            names = skills.keepsakes(w, room)
            self.assertEqual(names, ['skill-' + skill, 'skill-%s-best' % skill])
            for name in names:
                self.assertTrue(os.path.exists(os.path.join(pic.FOLDER, 'keepsakes', name + '.png')), name)
            self.assertNotEqual(camera.keepsakes(camera.room(room, (0, 0), 1), names), camera.room(room, (0, 0), 1))
            self.assertEqual(skills.keepsakes({}, room), [])


class Playing(Base):
    def test_a_music_lesson_and_her_look(self):
        self.town()
        self.go('music lesson')
        self.finish('music lesson')
        self.assertEqual(self.saved()['skills'], {'music': 3})
        self.assertNotIn('made', self.saved())
        seen = json.loads(self.do('look', about='skills'))['skills']
        self.assertTrue(seen['music'].startswith('beginner (level 0 of 4, 3 points, learner at 4)'), seen)

    def test_her_ukulele_is_hers_from_learner_and_playing_it_is_practice(self):
        real = screen_moves.names
        screen_moves.names = lambda app: real(app) + ['play_ukulele']
        try:
            said, err = self.call('screen_face', {'gesture': 'play_ukulele'})
            self.assertTrue(err, said)
            self.assertIn('practise music', said)
            self.world(skills={'music': 11})
            said, err = self.call('screen_face', {'gesture': 'play_ukulele'})
            self.assertFalse(err, said)
        finally:
            screen_moves.names = real
        self.assertEqual(self.saved()['skills'], {'music': 12})
        self.assertIn('keen at music', said)

    def test_drawing_pays_more_and_counts(self):
        self.world(skills={'painting': 12}, place='home', routine=None)
        self.assertEqual(W.JOBS['drawing'][1], 6)
        self.do('work', job='drawing')
        self.assertEqual(self.saved()['shift']['pay'], 8)
        self.at(2027, 1, 13, 13)
        self.do('look')
        self.assertEqual(self.saved()['skills'], {'painting': 14})


del Base
if __name__ == '__main__':
    unittest.main()

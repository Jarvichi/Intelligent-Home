"""Collections (album.py, task 951 stage 4): they come from what she does already; a full set gives a reward once."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import activities as A
import album
import camera
import place_picture as pic
import rewards as R
import screen_moves
import world as W
from test_activities import Activities as Base

AT = 1_800_000_000


class Rules(unittest.TestCase):
    def world(self):
        return {'album': {}}

    def test_a_full_set_rewards_once(self):
        w = self.world()
        for i in range(5):
            album.hike(w, AT + i * 86400)
        self.assertTrue(album.full(w, 'fossils'))
        self.assertEqual(w['found']['move'], 'rosette')
        self.assertEqual(w['treats'][album.PRIZE], 3)
        self.assertIn('proud', R.active(w, AT + 4 * 86400 + 1))
        self.assertEqual(album.has(w, 'stamps'), ['Bramble Hill'])
        album.hike(w, AT + 10 * 86400)
        self.assertEqual(w['treats'][album.PRIZE], 3)
        self.assertEqual(len(album.has(w, 'fossils')), 5)

    def test_trips_bring_stamps_and_shells(self):
        w = self.world()
        album.trip(w, {'to': 'Lantern Bay', 'day': True, 'back': AT, 'lands': AT - 100})
        self.assertEqual(album.has(w, 'shells'), ['scallop'])
        album.trip(w, {'to': 'Lantern Bay', 'back': AT + 7 * 86400, 'lands': AT})
        self.assertEqual(len(album.has(w, 'shells')), 4)
        album.trip(w, {'to': 'Snowcap Peak', 'back': AT + 8 * 86400, 'lands': AT})
        self.assertEqual(album.has(w, 'stamps'), ['Lantern Bay', 'Snowcap Peak'])

    def test_what_she_did_before_counts_and_is_not_shown_off(self):
        w = {'swims': 4, 'hikes': 2, 'holidays': ['Lantern Bay'], 'made': ['a green bowl']}
        album.seed(w, AT)
        self.assertEqual(album.has(w, 'town'), ['swim', 'pottery class'])
        self.assertEqual(album.has(w, 'stamps'), ['Bramble Hill', 'Lantern Bay'])
        self.assertEqual(len(album.has(w, 'fossils')), 2)
        self.assertNotIn('found', w)

    def test_every_thing_has_its_place_and_picture(self):
        self.assertEqual(set(album.SETS['town'][1]), set(A.ACTIVITIES) - {'music lesson'})
        self.assertTrue(set(album.SETS['treats'][1]) <= {t[0] for t in R.TREATS.values()})
        w = {'album': {p: list(t) for p, (_, t) in album.SETS.items()}}
        for room in ('snug', 'hallway'):
            names = album.keepsakes(w, room)
            self.assertTrue(names)
            for name in names:
                self.assertTrue(os.path.exists(os.path.join(pic.FOLDER, 'keepsakes', name + '.png')), name)
            self.assertNotEqual(camera.keepsakes(camera.room(room, (0, 0), 1), names), camera.room(room, (0, 0), 1))
        self.assertEqual(album.keepsakes({}, 'snug'), [])


class Playing(Base):
    def test_a_treat_and_an_activity_give_stickers(self):
        self.town()
        said = self.do('buy', item='iced bun')
        self.assertIn('treat stickers: bakery (1 of 6)', said)
        self.go('swim')
        self.finish('swim')
        self.assertEqual(self.saved()['album'], {'treats': ['bakery'], 'town': ['swim']})
        seen = json.loads(self.do('look', about='collections'))['collections']
        self.assertTrue(seen['town stickers'].startswith('1 of 6 (swim)'), seen)
        self.assertIn('gesture sticker_book', seen['newest'])

    def test_a_new_find_is_shown_once_when_her_screen_has_the_movement(self):
        self.town()
        self.do('buy', item='iced bun')
        played = lambda: [g for g in self.ha.gestures if g == 'sticker_book']
        self.app.tick_tired('clara')
        self.assertEqual(played(), [])                      # not on the card yet: nothing sent
        real = screen_moves.names
        screen_moves.names = lambda app: real(app) + ['sticker_book']
        try:
            self.app.tick_tired('clara')
            self.app.tick_tired('clara')
        finally:
            screen_moves.names = real
        self.assertEqual(len(played()), 1)


del Base
if __name__ == '__main__':
    unittest.main()

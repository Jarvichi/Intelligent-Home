"""Clara's camera: bought with buttons, photos from the existing art, sent only to her person and only a few a day."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import camera as C
import place_picture
from test_outfit import Base, PNG


class Photos(Base):
    def setUp(self):
        super().setUp()
        os.environ['IHP_PHOTOS'] = os.path.join(self.tmp.name, 'photos'); self.addCleanup(os.environ.pop, 'IHP_PHOTOS', None)
        self.sent = []
        self.app.discord['clara'].send_file = lambda *a: self.sent.append(a) or True
        self.app.discord['clara'].open_dm = lambda user: 'dm-' + str(user)
        self.world()

    def world(self, **args):
        return self.call('clara_world', args)

    def put(self, **keys):
        self.app.stores['clara'].update_state(lambda s: s['world'].update(keys))

    def test_no_camera_no_photo_then_bought_taken_and_sent(self):
        self.assertIn('no camera', self.world(action='take_photo')[0])
        self.put(coins=30)
        self.assertIn('mail order', self.world(action='buy', item='camera')[0])
        self.assertIn('Nothing more paid', self.world(action='buy', item='camera')[0])
        self.assertEqual(self.state()['world']['coins'], 10)
        self.assertIn('no camera', self.world(action='take_photo')[0])
        self.at(2027, 1, 16, 12, 0)
        self.world()                                                       # it has arrived
        self.put(place='town', spot='post office')
        text, err = self.world(action='take_photo', selfie=True, caption='Me at the post office')
        self.assertFalse(err, text)
        self.assertIn('at the post office', text)
        self.assertIn('<image', self.drawn[-1]['svg_string'])
        self.assertEqual((self.drawn[-1]['width'], self.drawn[-1]['height']), (448, 368))
        self.assertEqual(self.sent, [])                                    # taking never sends
        text, err = self.world(action='send_photo')
        self.assertFalse(err, text)
        self.assertEqual((self.sent[0][0], self.sent[0][4]), ('dm-1', 'Me at the post office'))
        self.assertTrue(self.world(action='send_photo')[1])                # not the same one twice
        for minute in range(1, C.SENT_A_DAY + 2):
            self.at(2027, 1, 16, 12, minute)
            self.world(action='take_photo')
            self.world(action='send_photo')
        self.assertEqual(len(self.sent), C.SENT_A_DAY)
        self.assertIn('Me at the post office', self.world(action='album')[0])

    def test_ten_a_day_and_an_asked_for_one_is_outside_the_count_and_the_hour(self):
        self.put(things={'camera': {}})

        def send(day, hour, minute):
            self.at(2027, 1, day, hour, minute)
            self.world(action='take_photo', selfie=True)
            return self.world(action='send_photo')

        def asks(text, kind='message'):                  # what claim() notes about the open turn
            st = self.app.work.state('clara')
            st['inflight'] = {'at': self.t[0], 'id': 'w', 'photo': bool(C.ASK_RE.search(text))}
            self.app.work.save('clara', st)

        for minute in range(10):
            self.assertFalse(send(16, 12, minute)[1])
        self.assertIn('10 photos', send(16, 12, 11)[0])
        self.at(2027, 1, 16, 12, 12)
        asks('Send me a selfie!')
        self.assertFalse(send(16, 12, 12)[1])            # asked: not refused at ten
        self.at(2027, 1, 16, 12, 30)
        self.assertTrue(self.world(action='send_photo')[1])      # the ask was that turn's, not for good
        self.assertFalse(send(17, 12, 0)[1])             # a new day
        self.at(2027, 1, 17, 23, 30)
        self.assertIn('quiet hours', send(17, 23, 30)[0])
        asks('how are you?')
        self.assertIn('quiet hours', self.world(action='send_photo')[0])
        asks('can I have a pic?')
        self.assertFalse(self.world(action='send_photo')[1])
        self.assertEqual(self.state()['photos_sent'], {'day': '2027-01-17', 'n': 1})

    def test_quiet_hours_home_scenes_and_the_album_limit(self):
        self.put(things={'camera': {}})
        for minute in range(C.ALBUM_KEEP + 3):
            self.at(2027, 1, 16, 12, minute)
            self.assertFalse(self.world(action='take_photo')[1])
        self.assertEqual(len(self.state()['album']), C.ALBUM_KEEP)
        self.assertEqual(len(os.listdir(C.folder())), C.ALBUM_KEEP)
        self.at(2027, 1, 16, 23, 30)
        self.assertIn('quiet hours', self.world(action='send_photo')[0])
        snug = C.room('snug', (1, 3), 1)
        for name in ('bike', 'hilltop', 'cafe', ''):
            svg = C.svg(name, (1, 3), self.doc(), {'torso': next(iter(self.doc()['slots']['torso'])), 'accessories': []}, False, at_home=snug)
            self.assertIn('</svg>', svg)
        bomb, close = 'x="6" y="264"', 'x="88" y="180"'
        self.assertEqual(C.svg('', (1, 3), None, None, False, at_home=snug).count('<image'), 1)
        self.assertIn(bomb, C.svg('', (1, 3), None, None, False, tortoise='in'))
        self.assertIn(close, C.svg('', (1, 3), self.doc(), {'torso': next(iter(self.doc()['slots']['torso'])), 'accessories': []}, False, tortoise='of'))
        self.assertIn(bomb, C.svg('', (1, 3), None, None, True, tortoise='of'))
        self.assertNotIn(bomb, C.svg('cafe', ('day', 'clear'), None, None, False, tortoise='in'))
        self.assertFalse(self.world(action='take_photo', gerald=True)[1])
        self.assertIn(close, self.drawn[-1]['svg_string'])
        self.assertEqual(place_picture.rows(C.sleeved(place_picture.png('bus-v2-front.png'), '#112233'), 448, 368, 4)[0][3], 0)

    def test_guests_in_the_room_are_in_the_photo(self):
        from test_party import body, rgb
        from unittest import mock
        shy = mock.patch.object(C.random, 'random', lambda: 1.0)       # no tortoise wandering into this one
        shy.start(); self.addCleanup(shy.stop)
        self.put(things={'camera': {}})
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('feelings', {'place': 'snug', 'at': self.t[0]}))
        code, got = self.app.party_set(body(until=self.soon(), room='snug', rooms={'snug': rgb(bytes((1, 2, 3)))}))
        self.assertEqual(code, 200, got)
        text, err = self.world(action='take_photo')
        self.assertFalse(err, text)
        self.assertIn('with g0 and g1 in it too', text)
        self.assertEqual(self.drawn[-1]['svg_string'].count('<image'), 2)        # the room with them, then her body
        text, err = self.world(action='take_photo', selfie=True)
        self.assertIn('with g0 and g1', text)
        self.assertEqual(self.drawn[-1]['svg_string'].count('<image'), 1)        # her face fills the front of a selfie

    def soon(self):
        import datetime
        return (datetime.datetime.fromtimestamp(self.t[0]) + datetime.timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M')

    def test_the_room_is_the_one_she_is_in(self):
        now = 1000000
        said = {'place': 'kitchen', 'at': now - 60}
        self.assertEqual(C.room_key(said, 'up', now), 'kitchen')
        self.assertEqual(C.room_key({'place': 'dressing room', 'at': now}, 'up', now), 'dressing')
        old = {'place': 'library', 'at': now - 3600}
        self.assertEqual(C.room_key(old, 'tea', now), 'kitchen')
        self.assertEqual(C.room_key(old, 'bed', now), 'bedroom')
        self.assertEqual(C.room_key(old, 'up', now), 'library')
        self.assertEqual(C.room_key({}, 'up', now), C.USUAL_ROOM)
        # she has just chosen another room: her screen has not moved or reported yet
        self.assertEqual(C.room_key(said, 'up', now, 'balcony'), 'balcony')
        self.assertEqual(C.room_key(said, 'up', now, 'bed reading'), 'bedroom')
        self.assertEqual(C.room_key(said, 'up', now, 'soft lights'), 'lights')
        for none in ('auto', 'unavailable', None):
            self.assertEqual(C.room_key(said, 'up', now, none), 'kitchen')

    def test_home_shows_that_room_and_out_shows_the_place(self):
        self.put(things={'camera': {}})
        self.app.stores['clara'].update_state(lambda s: s.update(feelings={'place': 'ballroom', 'at': self.app.clock()}))
        asked, real = [], C.room
        self.addCleanup(setattr, C, 'room', real)
        C.room = lambda key, sky, month: asked.append((key, real(key, sky, month))) or asked[-1][1]
        self.assertFalse(self.world(action='take_photo', selfie=True)[1])
        self.assertEqual([k for k, _ in asked], ['ballroom'])
        self.assertIn(C.data(asked[0][1]), self.drawn[-1]['svg_string'])
        # she walked to the balcony a moment ago: the screen's last report still says ballroom
        self.app._chosen_room = lambda: 'balcony'
        del asked[:]
        self.assertIn('your balcony', self.world(action='take_photo', selfie=True)[0])
        self.assertEqual([k for k, _ in asked], ['balcony'])
        del self.app._chosen_room
        self.put(place='town', spot='library')
        self.assertFalse(self.world(action='take_photo', selfie=True)[1])
        shown = place_picture.under_sky(self.app.world_place(), *C.sky_picture.now(getattr(self.app, 'ha', None)))
        self.assertIn(C.data(place_picture.png(shown + '.png')), self.drawn[-1]['svg_string'])
        self.assertEqual(len(asked), 1)                    # out: no room of her house

    def test_every_room_has_pictures_and_its_sky_follows_the_weather(self):
        for key, _, _, _ in C.houserooms.ROOMS:
            for month in (1, 4, 7, 10):
                for time in (0, 1, 2):
                    self.assertEqual(place_picture.rows(C.room(key, (time, 1), month), 448, 368, 3)[0].__len__(), 1344)
        self.assertNotEqual(C.room('window', (0, 3), 1), C.room('window', (0, 1), 1))
        self.assertNotEqual(C.room('window', (2, 1), 1), C.room('window', (0, 1), 1))
        self.assertEqual(C.room('snug', (0, 3), 1), C.room('snug', (0, 1), 1))     # no window

    def test_a_selfie_has_a_pose_and_never_the_last_one_again(self):
        self.put(things={'camera': {}})
        seen = []
        for minute in range(12):
            self.at(2027, 1, 16, 12, minute)
            self.assertFalse(self.world(action='take_photo', selfie=True)[1])
            seen.append(self.state()['album'][-1]['pose'])
            self.assertIn('transform="translate(', self.drawn[-1]['svg_string'])
        self.assertTrue(set(seen) <= set(C.poses.SUITS['home']))
        self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])))
        self.assertFalse(self.world(action='take_photo')[1])              # not a selfie: no pose, no arms
        self.assertNotIn('pose', self.state()['album'][-1])
        self.assertNotIn('<line', self.drawn[-1]['svg_string'])

    def test_she_can_choose_a_pose(self):
        self.put(things={'camera': {}})
        text, err = self.world(action='take_photo', pose='peace')
        self.assertFalse(err, text)
        self.assertIn('a peace sign', text)
        row = self.state()['album'][-1]
        self.assertEqual((row['pose'], row['selfie']), ('peace', True))
        self.assertIn('no such pose', self.world(action='take_photo', pose='handstand')[0])

    def test_the_pose_suits_the_moment(self):
        import random
        P = C.poses
        self.assertEqual(P.occasion(2, 'cafe', 'up', 12, False, 'snug', None), 'poorly')
        self.assertEqual(P.occasion(0, 'cafe', 'up', 12, True, '', 'cafe'), 'work')
        self.assertEqual(P.occasion(0, '', 'pjs', 20, False, 'dressing', None), 'bedtime')
        self.assertEqual(P.occasion(0, '', 'up', 15, False, 'ballroom', None), 'party')
        self.assertEqual(P.occasion(0, '', 'up', 12, True, '', 'library'), 'out')
        rng = random.Random(1)
        self.assertEqual(P.pick('party', 'sad', False, '', rng), 'smile')
        for when in P.SUITS:
            self.assertIn(P.pick(when, 'normal', True, 'smile', rng), P.FACE_ONLY + P.SUITS[when])
            self.assertTrue(set(P.SUITS[when]) <= set(P.POSES))

    def test_the_face_and_the_arms_of_a_pose(self):
        P = C.poses
        doc = {'slots': {'face': {'wink': {}}}}
        self.assertEqual(P.with_face(doc, {'face': 'normal', 'mouth': 'x', 'torso': 't'}, 'wink'), {'face': 'wink', 'torso': 't'})
        self.assertEqual(P.with_face(doc, {'face': 'normal'}, 'laughing'), {'face': 'normal'})
        for name in P.POSES:
            self.assertIn('#112233', P.arms(name, '#112233'))
            self.assertNotIn('#112233', P.arms(name, '#112233', True))
        uniform = {'slots': {'torso': {'__uniform': {'layers': {'main': '<path fill="#33303a"/>'}}}}}
        self.assertEqual(C.sleeve_for(uniform, {'torso': '__uniform'}, '#ffffff'), ('#33303a', False))
        self.assertEqual(C.sleeve_for({}, {'torso': 'party dress'}, '#ffffff'), ('#ffffff', True))
        self.assertEqual(C.sleeve_for({}, {'torso': 'jumper'}, ''), C.SLEEVE)


if __name__ == '__main__':
    unittest.main()

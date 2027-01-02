"""Task 941: guests at Clara's. Plain made-up pictures."""
import base64, os, struct, sys, threading, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import party
import place_picture as pic
import screen_tour
from test_outfit import Base, ts

W, H = pic.W, pic.H


def rgb(colour, w=W, h=H):
    return base64.b64encode(pic._png([bytearray(colour * w) for _ in range(h)], len(colour))).decode()


CLEAR, RED = bytes(4), bytes((200, 0, 0, 255))


def body(**extra):
    wear = {n: rgb(CLEAR) for n in party.WEAR}
    return dict({'until': '2027-01-14T01:00', 'room': 'ballroom', 'rooms': {'ballroom': rgb(bytes((1, 2, 3))), 'kitchen': rgb(bytes((4, 5, 6)))},
                 'guests': [{'name': 'g%d' % i, 'png': rgb(RED, 4, 6)} for i in range(3)], 'spots': [40, 100], 'floor': 356,
                 'front': rgb(CLEAR), 'wear': wear, 'x': 141, 'y': 97}, **extra)


class Party(Base):
    def setUp(self):
        super().setUp()
        self.app.world_place = lambda: ''
        self.assertEqual(self.app.party_set(body())[0], 200)
        self.see('ballroom')

    def see(self, place):
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('feelings', {'place': place, 'at': self.t[0]}))

    def test_the_room_she_is_in_has_its_guests(self):
        name, x, y = self.app.party_name().split('|')
        self.assertRegex(name, r'^party-[0-9a-f]{8}-0-3-v2$')            # two spots, so two of the three
        self.assertEqual((x, y), ('141', '97'))
        self.assertLessEqual(len(self.app.party_name()), 40)             # what the screen accepts
        back = pic.rows(self.app.party_png(name + '.png'), W, H, 3)
        self.assertEqual(bytes(back[355][3 * 40:3 * 40 + 3]), RED[:3])
        self.assertEqual(bytes(back[0][0:3]), bytes((1, 2, 3)))
        front = self.app.party_png(name + '-front.png')
        self.assertEqual(len(pic.rows(front, W, H, 4)), H)
        self.assertIsNotNone(party.png(self.app.party_folder(), self.t[0], name + '-front.png',
                                       ('bare', 'skirt', 'heels', (1, 2, 3), (1, 2, 3), '')))

    def test_nothing_when_she_is_out_elsewhere_stale_over_or_switched_off(self):
        self.see('bedroom')
        self.assertEqual(self.app.party_name(), '')
        self.see('ballroom')
        self.app.world_place = lambda: 'cafe'
        self.assertEqual(self.app.party_name(), '')
        self.app.world_place = lambda: ''
        self.t[0] += party.ROOM_FRESH_S
        self.assertEqual(self.app.party_name(), '')
        self.t[0] = ts(2027, 1, 14, 1, 0)
        self.see('ballroom')
        self.assertEqual(self.app.party_name(), '')
        self.t[0] = ts(2027, 1, 13, 12)
        self.see('ballroom')
        self.assertNotEqual(self.app.party_name(), '')
        self.assertEqual(self.app.party_set({'off': True})[0], 200)
        self.assertEqual(self.app.party_name(), '')

    def test_guests_move_between_rooms_by_the_clock(self):
        row = party.current(self.app.party_folder(), self.t[0])
        self.assertEqual(party.where(row, self.t[0]), ['ballroom'] * 3)
        seen = [party.where(row, self.t[0] + n * party.STAY_S) for n in range(1, 30)]
        self.assertEqual({r for turn in seen for r in turn}, {'ballroom', 'kitchen'})
        self.assertEqual(seen[5], party.where(row, self.t[0] + 6 * party.STAY_S))

    def test_bad_input_and_broken_files_fail_open(self):
        for bad in ({'until': 'soon'}, {'until': '2027-02-01T00:00'}, {'x': 400}, {'guests': []}, {'front': 'x'}, {'rooms': {'moon': ''}, 'room': 'moon'},
                    {'spots': []}, {'wear': {'upper-bare': rgb(CLEAR)}}):
            code, got = self.app.party_set(body(**bad))
            self.assertEqual(code, 400, (bad, got))
        with open(os.path.join(self.app.party_folder(), 'party.json'), 'w') as f:
            f.write('{nonsense')
        self.assertEqual(self.app.party_name(), '')
        self.assertIsNone(self.app.party_png('party-00000000-0-1-v2.png'))


class Moving(Party):
    """Task 955: guests with face pictures move, and are in photos."""

    def load(self, faces=True):
        def figure(face):
            rows = [bytearray(RED * 4) for _ in range(6)]
            rows[1][4:8] = face                          # one pixel of the "face"
            return base64.b64encode(pic._png(rows, 4)).decode()
        extra = {'faces': [figure(bytes((0, n, 0, 255))) for n in (10, 20, 30, 40)]} if faces else {}
        guests = [dict({'name': 'g%d' % i, 'png': figure(RED)}, **extra) for i in range(2)]
        self.assertEqual(self.app.party_set(body(guests=guests))[0], 200)
        return self.app.party_name().split('|')[0]

    def test_guests_with_faces_move(self):
        name = self.load()
        words = [int(n) for n in self.app.party_loop(name + '-loop.txt').split()]
        ms, frames, boxes = words[:3]
        self.assertEqual((ms, frames, boxes), (party.LOOP_MS, 1 + len(party.TURNS), 2))
        self.assertEqual(words[3:7], [40 - 2 + 1, 356 - 6 + 1, 1, 1])        # only the pixel that changes
        atlas = pic.rows(self.app.party_loop(name + '-loop.png'), 1, 2 * frames, 3)
        self.assertEqual(bytes(atlas[0]), RED[:3])                           # the still picture first
        self.assertEqual(bytes(atlas[2]), bytes((0, 10, 0)))                  # then the first one blinks
        self.assertLessEqual(len(self.app.party_loop(name + '-loop.txt')), 127)   # the screen's buffer

    def test_without_faces_or_for_another_party_it_stays_still(self):
        name = self.load(faces=False)
        self.assertIsNone(self.app.party_loop(name + '-loop.txt'))
        self.assertIsNone(self.app.party_loop('party-00000000-0-3-v2-loop.txt'))

    def test_faces_must_fit(self):
        guests = [{'name': 'g', 'png': rgb(RED, 4, 6), 'faces': [rgb(RED, 5, 6)]}]
        self.assertEqual(self.app.party_set(body(guests=guests))[0], 400)

    def test_a_photo_knows_who_is_in_the_room(self):
        self.load()
        shown = party.photo(self.app.party_folder(), self.t[0], 'ballroom')
        self.assertEqual(shown[4], ['g0', 'g1'])
        self.assertEqual(bytes(pic.rows(shown[0], W, H, 3)[355][3 * 40:3 * 40 + 3]), RED[:3])
        self.assertIsNone(party.photo(self.app.party_folder(), self.t[0], 'kitchen'))
        self.assertIsNone(party.photo(self.app.party_folder(), self.t[0], 'attic'))


class Arrivals(Base):
    QUIET = {'binary_sensor.clara_screen_muted': 'off', 'switch.clara_screen_ghost_mode': 'off', screen_tour.SATELLITE: 'idle',
             screen_tour.VOICE_STATE: 'idle', 'media_player.clara_screen_speaker': 'idle', 'select.clara_screen_clara_place': 'snug',
             'number.clara_screen_night_starts': '23.0', 'number.clara_screen_night_ends': '7.0'}

    def setUp(self):
        super().setUp()
        self.t[0] = ts(2027, 1, 13, 18, 0)
        self.states, self.posts = dict(self.QUIET), []
        self.app.world_place, self.app.world_on = lambda: '', lambda: False
        states, posts = self.states, self.posts

        class Ha:
            state = staticmethod(lambda e: states.get(e))
            post = staticmethod(lambda path, data=None, timeout=30: posts.append((path, data)))
            call_service = staticmethod(lambda d, s, data=None: posts.append(('%s.%s' % (d, s), data)))
        self.app.ha = Ha
        self.rung = []
        self.ring, self.app.party_ring = self.app.party_ring, self.rung.append
        scene = {'picture': rgb(bytes((7, 8, 9))), 'seconds': 60, 'spot': 300, 'front': rgb(CLEAR), 'x': 10, 'y': 20}
        guests = [{'name': 'Ann', 'png': rgb(RED, 4, 6), 'empty': rgb(bytes((0, 200, 0, 255)), 4, 6), 'at': '2027-01-13T19:00', 'hello': 'Ann!'},
                  {'name': 'Bo', 'png': rgb(RED, 4, 6), 'at': '2027-01-13T20:00'}]
        self.load = body(guests=guests, bell='http://screen.test/bell.wav', arrive=[scene, dict(scene, drink=True, x=30)])
        self.assertEqual(self.app.party_set(self.load)[0], 200)

    def at(self, hour, minute, second=0, place='snug'):
        self.t[0] = ts(2027, 1, 13, hour, minute) + second
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('feelings', {'place': place, 'at': self.t[0]}))
        name = self.app.party_name()
        for thread in threading.enumerate():
            if thread is not threading.current_thread() and thread.daemon:
                thread.join(0.2)
        return name

    def pixel(self, name, x):
        return bytes(pic.rows(self.app.party_png(name.split('|')[0] + '.png'), W, H, 3)[355][3 * x:3 * x + 3])

    def test_nobody_at_first_then_the_door_the_drink_and_the_party(self):
        self.assertEqual(self.at(18, 30), '')                                       # her own snug
        self.assertRegex(self.at(18, 30, place='ballroom'), r'-0-0-v2')             # the room is ready, empty
        self.assertEqual(self.rung, [])
        door = self.at(19, 0)
        self.assertRegex(door, r'-2-1-v2\|10\|20$')
        self.assertEqual([g['name'] for g in self.rung], ['Ann'])
        self.assertEqual(self.pixel(door, 300), bytes((0, 200, 0)))                 # no drink yet
        drink = self.at(19, 1)
        self.assertRegex(drink, r'-3-1-v2\|30\|20$')
        self.assertEqual(self.pixel(drink, 300), RED[:3])
        self.assertIsNotNone(self.app.party_png(drink.split('|')[0] + '-front.png'))
        self.assertEqual(self.at(19, 2), '')
        self.assertRegex(self.at(19, 2, place='ballroom'), r'-0-1-v2')
        self.app.party_set(self.load)                                               # loaded again: no second bell
        self.at(19, 3)
        self.assertEqual(len(self.rung), 1)

    def test_busy_in_bed_or_at_night_she_is_not_rung_and_the_guest_just_arrives(self):
        for entity, value in ((screen_tour.VOICE_STATE, 'listening'), ('media_player.clara_screen_speaker', 'playing'),
                              ('binary_sensor.clara_screen_muted', 'on'), ('select.clara_screen_clara_place', 'bed'),
                              (screen_tour.SATELLITE, None)):
            self.states.update(self.QUIET)
            self.states[entity] = value
            self.assertEqual(self.at(19, 0), '', entity)
        self.states.update(self.QUIET)
        self.states['number.clara_screen_night_starts'] = '19'
        self.assertEqual(self.at(19, 5), '')
        self.states.update(self.QUIET)
        self.assertRegex(self.at(19, 15, place='ballroom'), r'-0-1-v2')
        self.assertEqual(self.rung, [])

    def test_the_bell_is_on_her_screen_only_and_not_over_anything(self):
        self.ring({'name': 'Ann', 'hello': 'Ann!'})
        self.assertEqual(self.posts[0], ('services/assist_satellite/announce', {'entity_id': screen_tour.SATELLITE, 'message': 'Ann!',
                                         'preannounce': True, 'preannounce_media_id': 'http://screen.test/bell.wav'}))
        self.assertEqual(self.posts[1][1]['option'], 'ballroom')
        del self.posts[:]
        self.states[screen_tour.VOICE_STATE] = 'speaking'
        self.ring({'name': 'Bo'})
        self.assertEqual(self.posts, [])


class AfterParty(Party):
    def queued(self):
        return [e for e in self.app.stores['clara'].read_inbox(0, 100) if e.get('source') == 'party']

    def test_one_silent_turn_when_it_runs_out(self):
        self.app.is_live = lambda key: True
        self.assertFalse(self.app.tick_party('clara'))            # still on
        self.t[0] = ts(2027, 1, 14, 1, 0)
        self.assertTrue(self.app.tick_party('clara'))
        self.assertFalse(self.app.tick_party('clara'))
        ev, = self.queued()
        self.assertEqual((ev['type'], ev['facts']['kind']), ('reminder_due', 'party_over'))
        self.assertIn('SILENT', self.app.work.render('clara', ev))
        self.assertFalse(self.app._auto_reply('clara', {}))

    def test_none_when_switched_off_or_long_over(self):
        self.app.is_live = lambda key: True
        self.t[0] = ts(2027, 1, 14, 1, 0) + party.TELL_S
        self.assertFalse(self.app.tick_party('clara'))
        self.app.party_set({'off': True})
        self.t[0] = ts(2027, 1, 14, 1, 0)
        self.assertFalse(self.app.tick_party('clara'))
        self.assertEqual(self.queued(), [])

    def test_party_clothes_do_not_cancel_the_morning_outfit(self):
        self.app.is_live = lambda key: True
        self.t[0] = ts(2027, 1, 14, 0, 42)
        self.app.character.wear('clara', {'torso': 't-shirt'})
        self.t[0] = ts(2027, 1, 14, 1, 0)
        self.app.tick_party('clara')
        self.t[0] = ts(2027, 1, 14, 6, 0)
        self.assertIsNotNone(self.app.outfit_daily('clara'))


if __name__ == '__main__':
    unittest.main()

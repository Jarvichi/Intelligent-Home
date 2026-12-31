"""Task 941: guests at Clara's. Plain made-up pictures."""
import base64, os, struct, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import party
import place_picture as pic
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


if __name__ == '__main__':
    unittest.main()

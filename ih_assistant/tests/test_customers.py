"""Task 925: the invented customers of the town. Who is in comes from the clock alone, fits the opening times, shows in her screen's
picture (drawn into it by the add-on) and in what she is told."""
import datetime, json, os, re, sys, unittest, zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import customers as C
import place_picture
import world as W
from test_outfit import Base


def moments(days=60):
    start = datetime.datetime(2027, 1, 1)
    return (start + datetime.timedelta(minutes=30 * i) for i in range(48 * days))


class Window(unittest.TestCase):
    def test_the_shop_window_follows_the_sun(self):
        for name in ('garden-shop', 'garden-shop-c120300'):
            tail = name[len('garden-shop'):]
            self.assertEqual(place_picture.lit(name, 20), name)
            self.assertEqual(place_picture.lit(name, None), name)
            self.assertEqual(place_picture.lit(name, 0), 'garden-shop-dusk' + tail)
            self.assertEqual(place_picture.lit(name, -10), 'garden-shop-night' + tail)
        for name in ('', 'cafe-c010000', 'bike|133|66'):
            self.assertEqual(place_picture.lit(name, -10), name)

    def test_the_dark_pictures_are_served_with_and_without_people(self):
        for name in ('garden-shop-night', 'garden-shop-dusk', 'garden-shop-night-c010000', 'garden-shop-night-c010000-anim'):
            self.assertIsNotNone(place_picture.png(name + '.png'), name)
        self.assertIsNone(place_picture.png('cafe-night-c010000.png'))


class Who(unittest.TestCase):
    def test_every_town_place_has_regulars_with_their_own_name_and_drawing(self):
        self.assertEqual(set(C.PLACES), set(W.TOWN))
        names = [p[1] for p in C.PEOPLE if p[0]]
        self.assertEqual(len(names), len(set(names)))
        self.assertLess(len(C.PEOPLE), 100)                                  # two digits in a picture name
        for spot in W.TOWN:
            self.assertGreaterEqual(len(C.regulars(spot)), 2)
        for n in range(1, len(C.PEOPLE) + 1):
            with open(os.path.join(place_picture.PEOPLE_FOLDER, '%d.png' % n), 'rb') as f:
                self.assertEqual(len(place_picture.rows(f.read(), 84, 200, 4)), 200)

    def test_only_while_open_never_more_than_there_is_room_and_the_same_every_time(self):
        for spot in ('garden shop', 'train station', 'pub'):
            seen = [(t, C.present(spot, t, W.HOURS)) for t in moments(20)]
            C._day.cache_clear()
            self.assertEqual(seen, [(t, C.present(spot, t, W.HOURS)) for t in moments(20)])
            opens, shuts = C.STATION_HOURS if spot == 'train station' else W.HOURS[spot]
            for t, here in seen:
                if not opens <= t.hour * 60 + t.minute < shuts:
                    self.assertEqual(here, (), (spot, t))
                self.assertLessEqual(len(here), C.ROOM)
                self.assertEqual(len(here), len(set(here)))
                self.assertTrue(all(C.stranger(n) or C.PEOPLE[n - 1][0] == spot for n in here))

    def test_the_garden_shop_is_usually_busy_and_its_regulars_come_back(self):
        open_now = [C.present('garden shop', t, W.HOURS) for t in moments() if 9 <= t.hour < 18]
        self.assertGreater(sum(1 for h in open_now if h) / len(open_now), 0.6)
        for n in C.regulars('garden shop'):
            self.assertGreater(len({t.date() for t in moments() if n in C.present('garden shop', t, W.HOURS)}), 20)

    def test_who_was_in_and_the_words_for_it(self):
        day = datetime.datetime(2027, 1, 13)
        all_day = C.between('cafe', day, day.replace(hour=23), W.HOURS)
        for t in (day.replace(hour=h) for h in range(8, 17)):
            self.assertTrue(set(C.present('cafe', t, W.HOURS)) <= set(all_day))
        self.assertEqual(C.told([]), '')
        self.assertEqual(C.told([len(C._REGULARS) + 1]), 'one person you do not know')
        self.assertIn('Mrs Pennywhistle (wears a straw hat', C.told([1, len(C._REGULARS) + 1]))
        self.assertIn(', one other person you do not know', C.told([1, len(C._REGULARS) + 1]))


class Pictures(unittest.TestCase):
    def test_a_name_the_screen_accepts_and_a_picture_with_them_in_it(self):
        for spot in W.TOWN:
            for t in moments(2):
                name = C.picture(spot, t, W.HOURS)
                self.assertRegex(name, r'^[a-z0-9-]{1,40}$')                 # the firmware takes nothing else
        empty, two = place_picture.png('cafe.png'), place_picture.png('cafe-c040500.png')
        before, after = place_picture.rows(empty, 448, 368, 3), place_picture.rows(two, 448, 368, 3)
        changed = {(x // 3, y) for y in range(368) for x in range(448 * 3) if before[y][x] != after[y][x]}
        self.assertTrue(changed)
        for x, y in changed:   # beside her (right and left), below the clock
            self.assertTrue(y >= 164 and (x < 84 or x >= 294), (x, y))
        self.assertTrue(any(x < 84 for x, _ in changed) and any(x >= 294 for x, _ in changed))

    def test_the_faces_fit_the_picture_and_only_the_face_moves(self):   # task 927
        w, h = place_picture.FACE[2:]
        for name, people in (('cafe-c040500', (4, 5, 0)), ('town-hall-c434400', (43, 44, 0)), ('bar-c111210', (11, 12, 10))):
            still = place_picture.rows(place_picture.png(name + '.png'), 448, 368, 3)
            atlas = place_picture.rows(place_picture.png(name + '-anim.png'), 3 * w, h * (1 + place_picture.FRAMES), 3)
            for slot, n in enumerate(people):
                left, top = place_picture.face_at(slot)
                box = lambda frame: [atlas[frame * h + y][3 * slot * w:3 * (slot + 1) * w] for y in range(h)]
                self.assertEqual(box(0), [still[top + y][3 * left:3 * (left + w)] for y in range(h)], (name, slot))
                frames = [box(f) for f in range(1, 1 + place_picture.FRAMES)]
                if n:
                    self.assertTrue(all(f != box(0) for f in frames), (name, slot))
                else:
                    self.assertTrue(all(f == box(0) for f in frames), (name, slot))

    def test_where_the_screen_copies_a_face(self):
        self.assertEqual([place_picture.face_at(s) for s in range(3)], [(308, 196), (14, 196), (372, 196)])

    def test_only_real_places_and_people(self):
        for bad in ('cafe-c990000.png', 'bike-c010000.png', 'town-c010000.png', 'moon-c010000.png', 'cafe-c01.png',
                    '../cafe-c010000.png', 'people/1.png', 'cafe-anim.png', 'cafe-c990000-anim.png', 'bike-c010000-anim.png'):
            self.assertIsNone(place_picture.png(bad), bad)


class InTheAddOn(Base):
    def look(self):
        return json.loads(self.call('clara_world', {})[0])

    def put(self, **world):
        self.app.stores[W.KEY].update_state(lambda s: s.__setitem__('world', dict(W.new(), **world)))

    def at_a_time_with_regulars(self):
        for hour in range(9, 14):
            self.at(2027, 1, 13, hour)
            here = C.present('garden shop', W.local(self.app.clock(), self.app.tz), W.HOURS)
            if any(not C.stranger(n) for n in here):
                return here
        self.fail('no regular on this morning')

    def test_at_work_she_is_told_who_is_in_and_the_screen_shows_them(self):
        self.put(place='town', job='garden shop', checked='2027-01-13')
        here = self.at_a_time_with_regulars()
        self.assertFalse(self.call('clara_world', {'action': 'work', 'job': 'garden shop'})[1])
        regular = next(C.name(n) for n in here if not C.stranger(n))
        self.assertIn('In the garden shop with you just now', self.app.behaviour('clara')['prompt'])
        self.assertIn(regular, self.app.behaviour('clara')['prompt'])
        name = self.app.world_place()
        self.assertTrue(name.startswith('garden-shop-c'), name)
        self.assertTrue(place_picture.png(name + '.png'))
        got = self.look()['customers']
        self.assertIn(regular, got['in_now'])
        self.assertIn(regular, got['in_during_your_shift_today'])

    def test_at_home_in_the_evening_she_can_still_say_who_came_in(self):
        self.put(place='town', job='garden shop', checked='2027-01-13')
        here = self.at_a_time_with_regulars()
        self.call('clara_world', {'action': 'work', 'job': 'garden shop'})
        self.at(2027, 1, 13, 21)
        self.app.stores[W.KEY].update_state(lambda s: s['world'].update(place='home', spot=None))
        got = self.look()['customers']
        self.assertEqual((got['in_now'], got['you_are_there']), ('nobody', False))
        for n in here:
            if not C.stranger(n):
                self.assertIn(C.name(n), got['in_during_your_shift_today'])
                self.assertIn(C.name(n), got['in_earlier_today'])
        self.assertNotIn('with you just now', self.app.behaviour('clara')['prompt'])
        self.assertEqual(self.app.world_place(), '')


if __name__ == '__main__':
    unittest.main()

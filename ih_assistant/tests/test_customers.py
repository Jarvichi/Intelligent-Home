"""Task 925: the invented customers of the town. Who is in comes from the clock alone, fits the opening times, shows in her screen's
picture (drawn into it by the add-on) and in what she is told."""
from unittest import mock
import datetime, json, os, re, sys, unittest, zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import customers as C
import outfit
import place_picture
import sky_picture
import world as W
from test_outfit import Base


def moments(days=60):
    start = datetime.datetime(2027, 1, 1)
    return (start + datetime.timedelta(minutes=30 * i) for i in range(48 * days))


class Sky(unittest.TestCase):
    def test_the_name_follows_the_sun_and_weather(self):
        under = place_picture.under_sky
        for name in ('garden-shop', 'garden-shop-c120300', 'train-station-c010000', 'bike'):
            self.assertEqual(under(name, 0, 1), name)
        self.assertEqual(under('garden-shop-c120300', 2, 3), 'garden-shop-w23-c120300')
        self.assertEqual(under('bike', 1, 5), 'bike-w15')
        self.assertEqual(under('flying', 0, 3), 'flying')
        self.assertEqual(under('flying', 2, 3), 'flying-w20')
        for name in ('', 'cafe-c010000', 'town'):
            self.assertEqual(under(name, 2, 3), name)
        self.assertEqual(place_picture.answer('bike-w23'), 'bike-w23|133|66')
        longest = max(len(place_picture.answer(n + '-w26')) for n in place_picture.SCENES)
        self.assertLessEqual(longest, 40)                                # the screen takes no longer name

    def test_the_sun_and_weather_from_home_assistant(self):
        def ha(elevation, weather):
            states = {'states/sun.sun': {'attributes': {'elevation': elevation}}, 'states/weather.forecast_home': {'state': weather}}
            return type('HA', (), {'get': lambda self, path: states[path]})()
        self.assertEqual(sky_picture.now(ha(30, 'sunny')), (0, 0))
        self.assertEqual(sky_picture.now(ha(0, 'pouring')), (1, 3))
        self.assertEqual(sky_picture.now(ha(-20, 'fog')), (2, 6))
        self.assertEqual(sky_picture.now(None), (0, 1))

    def test_every_picture_with_a_sky_is_served(self):
        places = [n for n in place_picture.NAMES if sky_picture.has_sky(place_picture.FOLDER, n)]
        self.assertEqual(len(places), 5 + 2 * 16 + 17 + 9 + 6 + 6 + 3 + 1)         # the six places for things to do, the six days out, the three town events, three houses in three states, station, shop, town centre, ice-cream van, flower stall, the scenes and their fronts, Lantern Bay
        for name in places:
            place, front = (name[:-6], '-front') if name.endswith('-front') else (name, '')
            data = place_picture.png('%s-w23%s.png' % (place, front))
            got = place_picture.rows(data, 448, 368, 4 if front else 3)
            if not front:   # a front layer can be empty or only her own arm, which keeps its colour
                self.assertNotEqual(got, place_picture.rows(place_picture.png(name + '.png'), 448, 368, 3), name)
        for name in ('garden-shop-w20-c010000', 'garden-shop-w20-c010000-anim', 'train-station-w15-c010000'):
            self.assertIsNotNone(place_picture.png(name + '.png'), name)
        for name in ('cafe-w20', 'town-w20', 'garden-shop-w33', 'bike-w20-c010000'):
            self.assertIsNone(place_picture.png(name + '.png'), name)


class SmallBody(unittest.TestCase):
    def test_only_a_screen_that_asks_gets_the_small_pictures(self):
        answer = place_picture.answer
        self.assertEqual(answer('bike'), 'bike|133|66')                   # old firmware: as before
        self.assertEqual(answer('bike', True), 'bike-v2|166|90|s')
        self.assertEqual(answer('bike-w23', True), 'bike-v2-w23|166|90|s')
        self.assertEqual(answer('bus', True), 'bus-v2|169|130')           # facing us: her shoulders are drawn
        for name in ('', 'cafe-c010000', 'garden-shop-w23-c010000', 'town'):
            self.assertEqual(answer(name, True), name)
        for name in place_picture.SCENES:
            got = answer(name + '-w26', True)
            self.assertLessEqual(len(got), 40)                            # what the screen takes
            x, y = (int(n) for n in got.split('|')[1:3])
            self.assertTrue(0 <= x <= 298 and 0 <= y <= 218, got)

    def test_every_small_picture_is_served_under_every_kind_of_sky(self):
        self.assertEqual(set(place_picture.SMALL), set(place_picture.SCENES))
        for name in place_picture.SMALL:
            for suffix in ('', '-w23'):
                for front, channels in (('', 3), ('-front', 4)):
                    data = place_picture.png('%s-v2%s%s.png' % (name, suffix, front))
                    self.assertIsNotNone(data, (name, suffix, front))
                    self.assertEqual(len(place_picture.rows(data, 448, 368, channels)), 368)
            self.assertNotEqual(place_picture.png(name + '-v2-front.png'), place_picture.png(name + '-front.png'), name)
        for name in ('cafe-v2', 'town-v2', 'bike-v2-c010000', 'bike-v3'):
            self.assertIsNone(place_picture.png(name + '.png'), name)


class Clothes(unittest.TestCase):
    def test_what_she_has_on_is_what_the_pictures_show(self):
        w = lambda torso, on=None, acc=(), owned=(), walking=False: outfit.scene_wear(torso, on or torso, list(acc), owned, walking)
        self.assertEqual(w('hoodie', owned=['walking boots'], walking=True)[:3], ('sleeved', 'trousers', 'boots'))
        self.assertEqual(w('hoodie', owned=['walking boots', 'trainers'])[2], 'trainers')   # off the paths
        self.assertEqual(w('hoodie', owned=['wellies'], walking=True)[2], 'wellies')
        # no practical overrides: her party dress, heels and sequins go on the hike, and the dress stays under a coat
        self.assertEqual(w('party dress', owned=['walking boots'], walking=True), ('bare', 'skirt', 'heels', 'party dress', 'party dress', 'sequins'))
        self.assertEqual(w('party dress', on='raincoat'), ('sleeved', 'skirt', 'heels', None, 'party dress', 'sequins'))
        self.assertEqual(w('summer dress')[:3], ('bare', 'skirt', 'trainers'))
        self.assertEqual(w('denim skirt')[:2], ('sleeved', 'skirt'))
        self.assertEqual(w('beach shorts')[1], 'shorts')
        self.assertEqual(w('pyjamas')[1:3], ('trousers', 'slippers'))
        self.assertEqual(w('dungarees')[:2], ('bib', 'trousers'))
        self.assertEqual(w('summer vest')[:2], ('bare', 'trousers'))
        self.assertEqual(w('hoodie', acc=['red heels'])[2], 'heels')

    def test_the_add_on_reads_it_from_her_wardrobe(self):
        class Wardrobe:
            renderer = None

            def __init__(self, torso):
                self.doc = {'slots': {'torso': {torso: {'layers': {}}}}, 'current': {'torso': torso}}

            def load(self, key):
                return self.doc
        with mock.patch.object(outfit.charmod, 'current', lambda doc: dict(doc['current'])):
            party = outfit.Screen(Wardrobe('party dress')).wear([], True)
            self.assertEqual(party[:3] + party[5:], ('bare', 'skirt', 'heels', 'sequins'))
            self.assertIsNone(outfit.Screen(Wardrobe('hoodie')).wear(['walking boots'], True))       # the shipped pictures
            self.assertIsNone(outfit.Screen(Wardrobe('party dress'), uniform=lambda: {'main': 'x'}).wear([], False))

    def test_every_scene_can_be_put_together_in_every_kind_of_clothes(self):
        for name in place_picture.SMALL:
            for part in ['upper-sleeved', 'upper-bare', 'upper-bib', 'legs-trousers', 'legs-skirt', 'legs-shorts'] + [
                    'shoes-' + s for _, s in outfit.FOOTWEAR]:
                self.assertTrue(os.path.exists(os.path.join(place_picture.WEAR, '%s-%s.png' % (name, part))), (name, part))
        party = ('bare', 'skirt', 'heels', (91, 42, 110), (91, 42, 110), 'sequins')
        for name in ('bike', 'car', 'old-oak'):
            for suffix in ('', '-w23'):
                for front, channels in (('', 3), ('-front', 4)):
                    data = place_picture.png('%s-v2%s%s.png' % (name, suffix, front), party)
                    self.assertEqual(len(place_picture.rows(data, 448, 368, channels)), 368, (name, suffix, front))
        worn = place_picture.rows(place_picture.png('old-oak-v2-front.png', party), 448, 368, 4)
        plain = place_picture.rows(place_picture.png('old-oak-v2-front.png'), 448, 368, 4)
        self.assertNotEqual(worn, plain)
        key = sum(1 for row in worn for i in range(0, len(row), 4) if row[i + 3] == 255 and row[i] < 20 and row[i + 1] > 200 and row[i + 2] > 200)
        self.assertEqual(key, 0)   # nothing left in the "paint me" colour
        self.assertEqual(place_picture.png('old-oak-front.png', party), place_picture.png('old-oak-front.png'))   # old firmware: as before


class Who(unittest.TestCase):
    def test_every_town_place_has_regulars_with_their_own_name_and_drawing(self):
        self.assertEqual(set(C.PLACES), set(W.TOWN) - set(W.activities.PLACES))   # those have nobody: their pictures move
        names = [p[1] for p in C.PEOPLE if p[0]]
        self.assertEqual(len(names), len(set(names)))
        self.assertLess(len(C.PEOPLE), 100)                                  # two digits in a picture name
        for spot in C.PLACES:
            self.assertGreaterEqual(len(C.regulars(spot)), 2)
        for n in tuple(range(1, len(C.PEOPLE) + 1)) + tuple(C.ASSISTANTS):
            for frame in range(place_picture.FRAMES + 1):
                self.assertEqual(len(place_picture._person(n, frame)), 200)
                self.assertEqual(len(place_picture._person(n, frame, '-near')), place_picture.NEAR_H)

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
                self.assertTrue(all(C.stranger(n) or C.PEOPLE[n - 1][0] == spot or (C.name(n) == C.MAYOR and spot in C.CALLS_ON) for n in here))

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


class Coming(unittest.TestCase):   # task 964
    def test_they_stay_five_minutes_and_move_about(self):
        opens, shuts = W.HOURS['garden shop']
        minutes = C._day('garden shop', '2027-01-13', opens, shuts)
        on_duty = {n for n in C.regulars('garden shop') if C.name(n) in C.DUTY}
        stays, since = [], {}
        for i, here in enumerate(minutes + ((),)):
            for n in set(here) - set(since) - on_duty:
                since[n] = i
            for n in [n for n in since if n not in here]:
                stays.append(i - since.pop(n))
        self.assertGreater(len(stays), 60)
        self.assertLessEqual(max(stays), C.VISIT)
        self.assertGreater(stays.count(C.VISIT) / len(stays), 0.9)          # shorter only at closing time
        day = datetime.datetime(2027, 1, 13, 9)
        where = {C.picture('garden shop', day + datetime.timedelta(minutes=m), W.HOURS, (C.CLAIRE,))[13:15] for m in range(0, 120, C.MOVE)}
        self.assertEqual(where, {'%02d' % C.CLAIRE})                        # who she meets stays by her
        spots = {}
        for m in range(0, 540):
            name = C.picture('garden shop', day + datetime.timedelta(minutes=m), W.HOURS)
            for slot in range(3):
                n = name[13 + 2 * slot:15 + 2 * slot] if '-c' in name else '00'
                spots.setdefault(n, set()).add(slot)
        self.assertTrue(any(len(s) == 3 for n, s in spots.items() if n != '00'))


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
        for day, hour, minute in [(d, 9, m) for d in (13, 14, 16) for m in range(1, 40)]:    # clock-on time, her shift days
            self.at(2027, 1, day, hour, minute)
            self.day = day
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
        self.at(2027, 1, self.day, 21)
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

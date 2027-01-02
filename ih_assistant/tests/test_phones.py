"""Phones: the landline, the mobiles, ringing the town's people and the meetings that then happen."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import customers
import party
import phones
import place_picture as pic
import world as W
from test_outfit import Base, ts

SCREEN = 'select.clara_screen_clara_place'


class Screen:
    """Home Assistant as far as the screen matters here."""
    def __init__(self):
        self.room, self.calls = 'auto', []

    def state(self, entity):
        return self.room if entity == SCREEN else None

    def get(self, path):
        return None

    def call_service(self, domain, service, data, *a):
        self.calls.append((domain, service, data))
        if data.get('entity_id') == SCREEN:
            self.room = data['option']

    post = None


class Phone(Base):
    def setUp(self):
        super().setUp()
        self.at(2027, 1, 13, 10)                     # a Wednesday morning
        self.app.ha = self.screen = Screen()
        self.world()
        self.put(job=None)                           # no shifts in the way

    def world(self, **args):
        return self.call('clara_world', args)

    def put(self, **keys):
        self.app.stores['clara'].update_state(lambda s: s['world'].update(keys))

    def saved(self):
        return self.state()['world']

    def ok(self, **args):
        text, err = self.world(**args)
        self.assertFalse(err, text)
        return text

    def no(self, **args):
        text, err = self.world(**args)
        self.assertTrue(err, text)
        return text

    def own(self, *names):
        self.put(things=dict(self.saved()['things'], **{n: {'at': 0} for n in names}))

    def tick(self):
        self.app.tick_plans('clara')
        self.app._world(lambda w, now: None)

    def plan(self):
        return self.saved()['plans'][-1]

    def test_the_shop_sells_dumb_phones_cheap_and_smart_ones_near_a_holiday(self):
        self.put(place='town', coins=300)
        self.ok(action='buy', item='button phone')
        self.ok(action='buy', item='smartphone')
        self.assertEqual(self.saved()['coins'], 300 - 12 - 240)
        self.assertLess(max(phones.PRICES['button phone'], phones.PRICES['flip phone']), 25)
        self.assertGreater(phones.PRICES['smartphone'], W.HOLIDAYS['Lantern Bay'])
        self.assertLessEqual(phones.PRICES['deluxe smartphone'], W.HOLIDAYS['Snowcap Peak'])
        self.assertIn('already have', self.ok(action='buy', item='smartphone'))
        self.assertTrue(pic.png('electronics-shop.png'))

    def test_the_landline_works_at_home_only_and_she_walks_to_the_hall(self):
        said = self.ok(action='call', who='Mrs Honeysett')
        self.assertIn('landline', said)
        self.assertEqual(self.screen.room, 'hallway')
        self.put(place='town')
        self.assertIn('mobile', self.no(action='call', who='Mrs Honeysett'))
        self.own('button phone')
        self.assertIn('button phone', self.ok(action='call', who='honeysett'))

    def test_dumb_phones_ring_in_the_day_a_smart_one_can_text(self):
        self.at(2027, 1, 13, 23)
        self.assertIn('nobody picks up', self.no(action='call', who='Hearth', invite='tea', at='tomorrow 15:00'))
        self.own('smartphone')
        self.assertIn('Arranged', self.ok(action='call', who='Hearth', invite='tea', at='tomorrow 15:00'))

    def test_the_phone_book_and_who_is_free(self):
        plain = self.ok(action='phone_book')
        self.assertIn('Mrs Honeysett (pharmacy)', plain)
        self.assertIn('Hearth', plain)
        self.assertNotIn('free', plain)
        self.own('smartphone')
        self.assertIn('Mrs Honeysett (pharmacy): at work until 18:00', self.ok(action='phone_book'))

    def test_assistants_are_only_the_game_and_nothing_is_sent(self):
        self.assertNotIn(customers.ROB, self.app.phone_names())          # no name in its profile: not listed
        self.app.stores['rob'].profile = lambda: {'name': 'Pip'}
        names = self.app.phone_names()
        before = {k: (self.app.stores[k].state(), self.app.stores[k].read_inbox(0, 100)) for k in ('rob',)}
        said = self.ok(action='call', who=names[customers.ROB], invite='drinks', at='17:00')
        self.assertIn('Only your game', said)
        self.assertEqual(before, {k: (self.app.stores[k].state(), self.app.stores[k].read_inbox(0, 100)) for k in ('rob',)})
        self.assertEqual(self.app.discord['clara'].__dict__, type(self.app.discord['clara'])().__dict__)

    def test_refusals(self):
        self.assertIn('phone_book', self.no(action='call', who='Nobody Atall'))
        self.assertIn('at least', self.no(action='call', who='Hearth', invite='tea', at='10:05'))
        self.assertIn('shut', self.no(action='call', who='Hearth', invite='coffee', place='cafe', at='19:00'))
        self.assertIn('one person', self.no(action='call', who='Hearth, Mrs Honeysett', invite='tea', at='19:00'))
        self.assertIn('at work then', self.ok(action='call', who='Mrs Honeysett', invite='tea', at='15:00'))
        self.assertFalse(self.saved().get('plans'))
        self.ok(action='call', who='Hearth', invite='tea', at='15:00')
        self.assertIn('too close', self.no(action='call', who='Bertie Cole', invite='tea', at='16:00'))
        self.put(job='cafe')
        self.assertIn('you work', self.ok(action='call', who='Bertie Cole', invite='tea', at='2027-01-18 10:00'))
        self.assertIn('called it off', self.ok(action='cancel', who='Hearth'))
        self.assertFalse(phones.pending(self.saved()))

    def test_a_meeting_in_town_happens(self):
        self.ok(action='call', who='Bertie Cole', invite='coffee', place='cafe', at='15:00')
        self.at(2027, 1, 13, 14, 35)
        self.tick()
        self.assertEqual((self.saved()['trip']['to'], self.saved()['trip']['by']), ('town', 'bike'))
        self.at(2027, 1, 13, 15, 0)
        self.tick()
        self.assertEqual((self.saved()['spot'], self.plan()['state']), ('cafe', 'on'))
        name = self.app.world_place()
        n = customers._NUMBER['Bertie Cole']
        self.assertTrue(name.startswith('cafe-c%02d' % n), name)
        self.assertTrue(pic.png(name + '.png') and pic.png(name + '-anim.png'))      # they blink: animated by the screen as it is
        self.assertIn('Bertie Cole is with you', self.app.world_line('clara'))
        self.at(2027, 1, 13, 16, 1)
        self.tick()
        self.assertEqual((self.plan()['state'], self.saved()['trip']['to']), ('done', 'home'))

    def test_an_assistant_has_a_figure_in_town(self):
        for n in customers.ASSISTANTS:
            name = customers.picture('cafe', __import__('datetime').datetime(2027, 1, 13, 15), W.HOURS, (n,))
            self.assertTrue(pic.png(name + '.png') and pic.png(name + '-anim.png'), name)

    def test_asleep_or_away_means_it_is_missed(self):
        self.ok(action='call', who='Hearth', invite='tea', at='15:00')
        self.put(place='town')
        self.at(2027, 1, 13, 15, 40)
        self.tick()
        self.assertEqual(self.plan()['state'], 'missed')

    def test_a_visit_at_home_rings_and_shows_them_then_is_cleared_away(self):
        self.ok(action='call', who='Bertie Cole', invite='tea', at='15:00')
        self.at(2027, 1, 13, 14, 56)
        self.tick()
        folder = self.app.visit_folder()
        self.assertEqual(self.app.guests_folder(), folder)
        self.at(2027, 1, 13, 15, 0)
        self.tick()
        self.app.party_free, self.app.party_ring = lambda: True, lambda g: None
        self.screen.room = 'snug'

        def seen():
            self.app.stores['clara'].update_state(lambda s: s.__setitem__('feelings', {'place': 'snug', 'at': self.t[0]}))
            return self.app.party_name().split('|')
        door = seen()
        self.assertRegex(door[0], r'^party-[0-9a-f]{8}-1-1-v2$')
        self.assertTrue(self.app.party_png(door[0] + '.png') and self.app.party_png(door[0] + '-front.png'))
        self.t[0] += 90
        room = seen()
        self.assertRegex(room[0], r'^party-[0-9a-f]{8}-0-1-v2$')
        back = pic.rows(self.app.party_png(room[0] + '.png'), pic.W, pic.H, 3)
        self.assertEqual(len(back), pic.H)
        self.assertTrue(self.app.party_png(room[0] + '-front.png'))
        self.at(2027, 1, 13, 16, 31)
        self.tick()
        self.assertFalse(os.path.exists(folder))
        self.assertEqual((self.plan()['state'], self.screen.room), ('done', 'auto'))

    def test_an_owners_party_is_never_touched(self):
        os.makedirs(self.app.party_folder())
        party._save(self.app.party_folder(), {'until': ts(2027, 1, 14, 1), 'mine': True})
        self.ok(action='call', who='Bertie Cole', invite='tea', at='15:00')
        self.at(2027, 1, 13, 15)
        self.tick()
        self.assertEqual(self.app.guests_folder(), self.app.party_folder())
        self.assertTrue(party.current(self.app.party_folder(), self.t[0])['mine'])

    def test_a_smartphone_takes_photos(self):
        self.assertIn('no camera', self.no(action='take_photo'))
        self.own('smartphone')
        self.assertNotIn('no camera', self.world(action='take_photo')[0])

    def test_visitors_are_whole_her_size_and_come_in_by_the_front_door(self):
        for n in (customers._NUMBER['Bertie Cole'],) + tuple(customers.ASSISTANTS):
            self.assertEqual(len(pic.rows(phones._sprite(n), pic.PERSON_W, phones.FULL_H, 4)), phones.FULL_H)
        left, top, right, bottom = phones.DOORWAY
        self.assertTrue(left + pic.PERSON_W // 2 - 5 < phones.DOOR[2] < right - pic.PERSON_W // 2 + 30)
        closed = pic._read(os.path.join(os.path.dirname(pic.FOLDER), 'places', 'rooms', 'hallway-0.png'))
        day, night = (pic.rows(phones._doorway(closed, (t, 1)), pic.W, pic.H, 3) for t in (0, 2))
        before = pic.rows(closed, pic.W, pic.H, 3)
        at = lambda rows, x, y: bytes(rows[y][3 * x:3 * x + 3])
        self.assertNotEqual(at(day, 70, 150), at(before, 70, 150))                        # open where the screen draws the door
        self.assertNotEqual(at(day, 70, 150), at(night, 70, 150))                         # the sky of the hour
        self.assertEqual(at(day, 300, 200), at(before, 300, 200))                         # nothing opened anywhere else

    def test_visitors_have_faces_to_move(self):
        for n in (1, 90, 91, 92):
            self.assertEqual(len(phones._faces(n)), pic.FRAMES, n)
            full = pic.rows(pic._read(os.path.join(pic.PEOPLE_FOLDER, '%d-full.png' % n)), pic.PERSON_W, phones.FULL_H, 4)
            self.assertNotEqual(pic.rows(phones._faces(n)[0], pic.PERSON_W, phones.FULL_H, 4), full)   # the blink

    def test_somebody_she_is_meeting_stands_taller_and_the_rest_do_not(self):
        n = customers._NUMBER['Bertie Cole']
        name = 'cafe-c%02d0000' % n
        self.addCleanup(setattr, pic, 'NEAR', frozenset())
        pic.NEAR = frozenset()
        low = pic.png(name + '.png')
        pic.NEAR = frozenset((n,))
        self.assertNotEqual(pic.png(name + '.png'), low)
        self.assertTrue(pic.png(name + '-anim.png'))
        self.assertEqual(len(pic._person(n, 1, '-near')), pic.NEAR_H)          # somebody near blinks too
        self.assertEqual(pic.png('cafe-c010000.png'), pic._with('cafe', None, (1, 0, 0)))

if __name__ == '__main__':
    unittest.main()

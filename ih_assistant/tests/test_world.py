"""Tasks 923, 924: jobs, opening times, things that cost, hotels and day trips. Task 914: Clara's world core. Where she is, travel time, pretend coins, belongings, the off switch, and that nothing real waits."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import mcp_toolbox as M
import place_picture
import world as W
from test_character import dot
from test_outfit import Base, ts

NOON = ts(2027, 1, 13, 12)          # a Wednesday
HOUR, DAY = 3600, 86400


class Rules(unittest.TestCase):
    def test_the_bus_takes_half_an_hour_and_the_way_back_is_included(self):
        s = {}
        w = W.load(s, 0)
        self.assertEqual(W.set_off(w, 0, 'town', 'bus'), (4, 30))
        self.assertEqual(W.load(s, 30 * 60 - 1)['place'], 'home')
        self.assertEqual(W.load(s, 30 * 60)['place'], 'town')
        w['coins'] = 0
        self.assertEqual(W.set_off(w, 1800, 'home', 'bus'), (0, 30))
        self.assertEqual(W.load(s, 3600)['place'], 'home')
        with self.assertRaises(W.WorldError):
            W.set_off(w, 3600, 'town', 'bus')

    def test_no_second_journey_and_only_known_places(self):
        w = W.new()
        for to, way in (('moon', 'bus'), ('town', 'rocket'), ('home', 'bus')):
            with self.assertRaises(W.WorldError):
                W.set_off(w, 0, to, way)
        W.set_off(w, 0, 'town', 'bus')
        with self.assertRaises(W.WorldError):
            W.set_off(w, 1, 'home', 'bus')
        self.assertEqual(w['coins'], 16)

    def test_coins_never_go_below_nothing_and_what_is_hers_is_not_charged_again(self):
        w = W.new()
        self.assertEqual(W.acquire(w, 0, 'walking shoes', 15), 'bought')
        self.assertEqual(W.acquire(w, 1, 'walking shoes', 15), 'owned')
        self.assertEqual(W.acquire(w, 2, 'hat', 6), 'short')
        self.assertEqual((w['coins'], sorted(w['things'])), (5, ['walking shoes']))
        W.earn(w, 3, 7, 'a shift')
        self.assertEqual(w['coins'], 12)
        self.assertEqual([x['coins'] for x in w['ledger']], [-15, 7])
        for bad in (-1, 1.5):
            with self.assertRaises(ValueError):
                W.spend(w, 4, bad, 'x')

    def test_a_newer_saved_world_is_left_alone(self):
        for doc in ({'v': W.FORMAT + 1, 'coins': 99}, 'junk', {}):
            s = {'world': doc}
            with self.assertRaises(W.WorldError):
                W.load(s, 0)
            self.assertEqual(s, {'world': doc})

    def test_the_old_format_is_backed_up_before_it_is_changed(self):
        old = W.new()
        W.FORMAT, W.MIGRATIONS[1] = 2, lambda w: dict(w, extra=True)
        try:
            s = {'world': dict(old)}
            w = W.load(s, 0)
        finally:
            W.FORMAT = 1
            del W.MIGRATIONS[1]
        self.assertEqual((w['v'], w['extra'], s['world_backup']), (2, True, old))


class InTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def prompt(self):
        return self.app.behaviour('clara')['prompt']

    def test_she_goes_to_town_and_arrives_by_the_clock(self):
        self.assertIn('"buttons_in_purse":20', self.world()[0])
        self.assertNotIn('a pretend game you chose to play', self.prompt())
        text, err = self.world(action='go', to='town', by='bus')
        self.assertFalse(err, text)
        self.assertIn('arriving at 12:30 (30 minutes)', text)
        self.assertIn('on the bus to Bramble Bottom', self.prompt())
        self.at(2027, 1, 13, 12, 30)
        self.assertIn('"where":"in Bramble Bottom"', self.world()[0])
        self.assertIn('you are in Bramble Bottom', self.prompt())
        self.assertEqual(self.state()['world']['coins'], 16)
        self.assertTrue(self.world(action='go', to='town')[1])

    def test_switched_off_everything_is_shut_and_the_world_is_kept(self):
        self.world(action='go', to='town')
        saved = self.state()['world']
        self.app = self.make(clara_world=False)
        self.at(2027, 1, 13, 14)
        self.assertEqual(self.world(), ('your world is switched off', True))
        self.assertTrue(self.world(action='go', to='home')[1])
        self.assertNotIn('YOUR WORLD', self.prompt())
        self.assertEqual(self.state()['world'], saved)

    def test_a_reminder_still_fires_while_she_is_on_the_way(self):
        self.world(action='go', to='town')
        self.assertEqual(self.app.remind_add('clara', {'when': '2027-01-13 12:10', 'text': 'bins'})[0], 200)
        self.at(2027, 1, 13, 12, 10)
        self.assertEqual(self.app.tick_reminders('clara'), 1)

    def test_only_clara_has_it(self):
        self.assertIn('clara_world', {t['name'] for t in M.tools_for('clara')})
        self.assertNotIn('clara_world', {t['name'] for t in M.tools_for('rob')})
        self.assertEqual(self.app.world_line('rob'), '')

    def test_wardrobe_is_untouched_and_a_broken_world_never_stops_the_prompt(self):
        before = self.doc()
        self.world(action='go', to='town')
        self.assertEqual(self.doc(), before)
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('world', {'v': 99}))
        self.assertTrue(self.world()[1])
        self.assertNotIn('YOUR WORLD', self.prompt())


class TownRules(unittest.TestCase):
    def test_a_shift_takes_time_is_paid_once_and_holds_her_there(self):
        s, t = {}, NOON - 4 * HOUR                                # 8:00, when the cafe shift starts
        w = W.load(s, t)
        w['job'] = 'cafe'
        with self.assertRaises(W.WorldError):
            W.work(w, t, 'cafe')                                   # not in town
        W.set_off(w, t, 'town', 'bus')
        w = W.load(s, t + 1800)
        self.assertEqual(W.work(w, t + 1800, 'cafe'), (180, 12))
        self.assertEqual(w['spot'], 'cafe')
        for blocked in (lambda: W.set_off(w, t + 1900, 'home', 'bus'), lambda: W.visit(w, 'bank', t + 1900), lambda: W.work(w, t + 1900, 'bar')):
            with self.assertRaises(W.WorldError):
                blocked()
        self.assertEqual(W.load(s, t + 180 * 60 - 1)['coins'], 16)
        self.assertEqual(W.load(s, t + 180 * 60)['coins'], 24)     # half an hour late, no call: 4 docked
        self.assertEqual(W.load(s, t + 6 * HOUR)['coins'], 24)
        W.set_off(w, t + 6 * HOUR, 'home', 'bus')
        self.assertIsNone(w['spot'])

    def test_drawing_is_at_home_and_shoes_are_bought_once(self):
        w = W.new()
        self.assertEqual(W.work(w, 0, 'drawing'), (120, 6))
        W.settle(w, 7200)
        self.assertEqual(w['coins'], 26)
        with self.assertRaises(W.WorldError):
            W.buy(w, NOON, 'walking boots')                         # not in town
        w['place'] = 'town'
        with self.assertRaises(W.WorldError):
            W.work(w, NOON, 'drawing')
        self.assertEqual(W.buy(w, NOON, 'walking boots'), 'bought')
        self.assertEqual(W.buy(w, NOON + 1, 'walking boots'), 'owned')
        self.assertEqual((w['coins'], w['spot']), (11, 'clothes shop'))
        w['coins'] = 0
        with self.assertRaises(W.WorldError):
            W.buy(w, NOON + 2, 'wellies')


class TownInTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def draw(self, name, slot='torso', colour='c01'):
        more = {'anchor': 'body'} if slot == 'accessory' else {}
        text, err = self.call('character_new', dict({'slot': slot, 'name': name, 'layers': {'main': dot(colour)}}, **more))
        self.assertFalse(err, text)
        return self.call('character_keep', {'id': self.doc()['pending']['id'], 'keep': True})

    def coins(self):
        return self.state()['world']['coins']

    def test_town_work_and_pay(self):
        self.world(action='go', to='town')
        self.app.stores['clara'].update_state(lambda s: s['world'].__setitem__('job', 'garden shop'))
        self.at(2027, 1, 14, 9, 30)
        text, err = self.world(action='work', job='garden shop')
        self.assertFalse(err, text)
        self.assertIn('until 13:00', text)
        self.assertIn('working a shift', self.app.behaviour('clara')['prompt'])
        self.assertTrue(self.world(action='go', to='home')[1])
        self.at(2027, 1, 14, 13)
        self.assertIn('"buttons_in_purse":32', self.world()[0])

    def test_drawing_at_home_shows_in_her_prompt(self):
        self.assertFalse(self.world(action='work', job='drawing')[1])
        self.assertIn('drawing for pay until 14:00', self.app.behaviour('clara')['prompt'])

    def test_new_clothes_cost_coins_and_old_ones_are_free(self):
        self.call('character_wear', {'torso': 'crate'})
        self.world()
        self.app.stores['clara'].update_state(lambda s: s['world'].update(place='town', spot='clothes shop'))
        text, err = self.draw('moon jumper')
        self.assertFalse(err, text)
        self.assertIn('You paid 12 buttons and have 8 buttons left', text)
        self.assertIn('paid 6', self.draw('moon pin', 'accessory', 'c02')[0])
        text, err = self.draw('moon hat', 'accessory', 'c03')
        self.assertTrue(err)
        self.assertIn('costs 6 buttons and your card and purse cannot cover it', text)
        self.assertNotIn('moon hat', self.doc()['slots']['accessory'])
        self.assertEqual(self.coins(), 2)
        self.assertFalse(self.call('character_wear', {'torso': 'moon jumper'})[1])
        self.assertEqual(self.coins(), 2)

    def test_dropping_a_preview_costs_nothing(self):
        self.call('character_new', {'slot': 'torso', 'name': 'plan', 'layers': {'main': dot('c01')}})
        self.call('character_keep', {'id': self.doc()['pending']['id'], 'keep': False})
        self.assertIn('"buttons_in_purse":20', self.world()[0])

    def test_the_weekly_trip_says_what_she_can_pay(self):
        self.at(2027, 1, 16, 11)
        self.assertTrue(self.app.shop_weekly('clara'))
        self.assertIn('you have 20, so keep only', self.events()[0]['text'])
        self.world()
        self.app.stores['clara'].update_state(lambda s: s['world'].__setitem__('coins', 1))
        self.assertIn('draw nothing this time', self.call('character_shop')[0])

    def test_game_off_or_unreadable_clothes_are_free(self):
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('world', {'v': 99}))
        text, err = self.draw('free jumper')
        self.assertFalse(err, text)
        self.app = self.make(clara_world=False)
        self.app.stores['clara'].update_state(lambda s: s.pop('world'))
        text, err = self.draw('free pin', 'accessory', 'c02')
        self.assertNotIn('paid', text)
        self.assertFalse(err, text)
        self.assertNotIn('world game', self.app.shop_text('clara'))


class HikeRules(unittest.TestCase):
    def walker(self):
        s = {}
        w = W.load(s, 0)
        w['things']['walking boots'] = {'at': 0}
        return s, w

    def test_the_loop_is_eight_stops_eight_miles_three_hours(self):
        self.assertEqual((len(W.HIKE), W.HIKE_MILES, W.HIKE_MINUTES), (8, 8.0, 180))

    def test_it_needs_shoes_and_starts_at_home(self):
        w = W.new()
        with self.assertRaisesRegex(W.WorldError, 'good shoes'):
            W.hike(w, 0)
        self.assertNotIn(W.ENCLOSURE, w['things'])
        _, w = self.walker()
        w['place'] = 'town'
        with self.assertRaisesRegex(W.WorldError, 'from home'):
            W.hike(w, 0)

    def test_no_way_home_until_the_loop_is_finished(self):
        s, w = self.walker()
        W.hike(w, 0)
        self.assertIn(W.ENCLOSURE, w['things'])
        self.assertEqual([W.hike_at(w, t) for t in (0, 1199, 1200, 9600, 10799)], [0, 0, 1, 8, 8])
        for blocked in (lambda: W.set_off(w, 60, 'home', 'bus'), lambda: W.set_off(w, 60, 'town', 'bus'), lambda: W.work(w, 60, 'drawing'),
                        lambda: W.hike(w, 60), lambda: W.visit(w, 'cafe', 60)):
            with self.assertRaisesRegex(W.WorldError, 'until the loop is finished'):
                blocked()
        self.assertTrue(W.load(s, 180 * 60 - 1)['hike'])
        w = W.load(s, 180 * 60)
        self.assertEqual((w['hike'], w['hikes'], w['place'], w['coins']), (None, 1, 'home', 20))


class HikeInTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def shoe(self):
        self.world()
        self.app.stores['clara'].update_state(lambda s: s['world']['things'].__setitem__('walking boots', {'at': 0}))

    def test_poor_signal_shows_and_nothing_real_waits(self):
        self.assertTrue(self.world(action='hike')[1])
        self.shoe()
        text, err = self.world(action='hike')
        self.assertFalse(err, text)
        self.assertIn('home at 15:00', text)
        prompt = self.app.behaviour('clara')['prompt']
        self.assertIn('Phone signal is poor', prompt)
        self.assertIn('answer them at once', prompt)
        self.assertEqual(self.app.remind_add('clara', {'when': '2027-01-13 12:10', 'text': 'bins'})[0], 200)
        self.at(2027, 1, 13, 12, 25)
        self.assertEqual(self.app.tick_reminders('clara'), 1)
        self.assertIn('past the old stile (stop 1 of 8)', self.world()[0])
        self.assertTrue(self.world(action='go', to='home')[1])
        self.at(2027, 1, 13, 15)
        self.assertNotIn('a pretend game you chose to play', self.app.behaviour('clara')['prompt'])
        self.assertIn('"finished":1', self.world()[0])

    def test_gerald_stays_at_home_while_she_walks(self):
        self.shoe()
        self.world(action='hike')
        self.assertEqual(self.call('screen_gerald'), ('Gerald is safe at home in his new enclosure while you are out on your hike', False))
        self.assertTrue(self.call('screen_gerald', {'action': 'pick_up'})[1])
        self.at(2027, 1, 13, 15)
        self.assertNotIn('enclosure', self.call('screen_gerald')[0])


class CarRules(unittest.TestCase):
    def test_bus_bike_and_the_way_home(self):
        s = {}
        w = W.load(s, 0)
        self.assertEqual(W.set_off(w, 0, 'town', 'bike'), (0, 20))
        w = W.load(s, 20 * 60)
        self.assertEqual(w['place'], 'town')
        with self.assertRaisesRegex(W.WorldError, 'go back that way'):
            W.set_off(w, 1200, 'home', 'bus')
        self.assertEqual(W.set_off(w, 1200, 'home'), (0, 20))

    def test_a_world_saved_in_town_before_this_came_by_bus(self):
        w = dict(W.new(), place='town')
        self.assertEqual(W.set_off(w, 0, 'home'), (0, 30))
        self.assertEqual(w['trip']['by'], 'bus')

    def test_lessons_then_repair_then_fuel(self):
        s = {}
        w = W.load(s, 0)
        w['coins'] = 100
        with self.assertRaisesRegex(W.WorldError, 'learn to drive'):
            W.set_off(w, 0, 'town', 'car')
        base = NOON - 3 * HOUR
        with self.assertRaisesRegex(W.WorldError, 'go there first'):
            W.driving_lesson(w, base)
        w['place'] = 'town'
        with self.assertRaisesRegex(W.WorldError, 'learn to drive'):
            W.repair_car(w, base)
        t = base
        for n in range(W.LESSONS):
            W.driving_lesson(w, t)
            with self.assertRaisesRegex(W.WorldError, 'driving lesson'):
                W.set_off(w, t + 1, 'home')
            self.assertEqual(W.car(W.load(s, t + 3599))['lessons'], n)
            t += 3600
            self.assertEqual(W.car(W.load(s, t))['lessons'], n + 1)
        with self.assertRaisesRegex(W.WorldError, 'already'):
            W.driving_lesson(w, t)
        with self.assertRaisesRegex(W.WorldError, 'repair'):
            W.fill_up(w, t)
        self.assertEqual((W.repair_car(w, t), W.repair_car(w, t)), ('bought', 'owned'))
        self.assertEqual((W.fill_up(w, t), W.fill_up(w, t)), ('bought', 'owned'))
        self.assertEqual(w['coins'], 100 - 3 * 8 - 25 - 8)
        w['place'] = 'home'
        for _ in range(W.TANK):
            self.assertEqual(W.set_off(w, t, 'town', 'car'), (0, 10))
            t += 600
            W.settle(w, t)
            W.set_off(w, t, 'home')
            t += 600
            W.settle(w, t)
        with self.assertRaisesRegex(W.WorldError, 'no fuel'):
            W.set_off(w, t, 'town', 'car')

    def test_no_coins_no_lesson(self):
        w = dict(W.new(), place='town', coins=7)
        with self.assertRaisesRegex(W.WorldError, 'costs'):
            W.driving_lesson(w, NOON)
        self.assertEqual(w['coins'], 7)


class PlaceForTheScreen(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def test_the_picture_follows_her_and_goes_when_she_is_home(self):
        self.assertEqual(self.app.world_place(), '')
        self.assertFalse(self.world(action='go', to='town', by='bike')[1])
        self.assertEqual(self.app.world_place(), 'bike')
        self.at(2027, 1, 13, 12, 20)
        self.assertEqual(self.app.world_place(), 'town-centre')   # in town, not at a place
        self.assertIsNotNone(place_picture.png('town-centre.png'))
        self.assertNotEqual(place_picture.png('town-centre-w20.png'), place_picture.png('town-centre.png'))
        self.assertFalse(self.world(action='visit', place='travel agent')[1])
        self.assertRegex(self.app.world_place(), r'^travel-agent(-c\d{6})?$')   # task 925: with anyone who is in
        self.assertFalse(self.world(action='go', to='home')[1])
        self.assertEqual(self.app.world_place(), 'bike')
        self.at(2027, 1, 13, 12, 40)
        self.assertEqual(self.app.world_place(), '')
        self.app = self.make(clara_world=False)
        self.assertEqual(self.app.world_place(), '')

    def test_the_hike_and_every_holiday_leg_have_a_scene(self):
        def show(**world):
            def put(state):
                state['world'] = dict(W.new(), **world)
            self.app.stores[W.KEY].update_state(put)
            return self.app.world_place()

        now = self.app.clock()
        stops = []
        for minutes in (0, 20, 40, 160, 179):
            stops.append(show(hike={'started': now - minutes * 60, 'ends': now - minutes * 60 + W.HIKE_MINUTES * 60}))
        self.assertEqual(stops, ['old-stile', 'old-stile', 'bluebell-wood', 'old-oak', 'old-oak'])
        hour = 3600
        for flies, lands, back, want in ((1, 4, 200, 'train-ride'), (-1, 2, 200, 'flying'), (-9, -6, 100, 'lantern-bay'),
                                         (-200, -197, 3, 'flying'), (-200, -197, .5, 'train-ride')):
            got = show(holiday={'to': 'Lantern Bay', 'leaves': now - 250 * hour, 'flies': now + flies * hour,
                                'lands': now + lands * hour, 'back': now + back * hour})
            self.assertEqual(got, want, (flies, lands, back))
        for name in [W.slug(s) for s, _, _ in W.HIKE] + list(W.WAYS) + [W.slug(h.lower()) for h in W.HOLIDAYS]:
            self.assertIn(name, place_picture.SCENES)


class TravelInTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def test_her_screen_can_ask_how_she_is_travelling(self):
        self.assertEqual(self.app.world_travel(), '')
        text, err = self.world(action='go', to='town', by='bike')
        self.assertFalse(err, text)
        self.assertIn('on your bike to Bramble Bottom, arriving at 12:20', text)
        self.assertEqual(self.app.world_travel(), 'bike|town|20')
        self.at(2027, 1, 13, 12, 20)
        self.assertEqual(self.app.world_travel(), '')
        self.assertIn('lessons_done', self.world()[0])
        text, err = self.world(action='lesson')
        self.assertFalse(err, text)
        self.assertIn('driving lesson until 13:20', self.app.behaviour('clara')['prompt'])
        self.at(2027, 1, 13, 13, 20)
        self.assertFalse(self.world(action='go', to='home')[1])
        self.assertEqual(self.app.world_travel(), 'bike|home|20')
        self.app = self.make(clara_world=False)
        self.assertEqual(self.app.world_travel(), '')


class HolidayRules(unittest.TestCase):
    def in_town(self, coins=2000):
        s = {}
        w = W.load(s, NOON)
        w.update(place='town', coins=coins)
        return s, w

    def test_three_calendar_months(self):
        self.assertEqual(W.months_later(NOON), ts(2027, 4, 13, 12))
        self.assertEqual(W.months_later(ts(2027, 11, 30, 9)), ts(2028, 2, 29, 9))

    def test_a_passport_takes_six_weeks_and_90_buttons(self):
        s, w = self.in_town()
        with self.assertRaisesRegex(W.WorldError, 'need a passport'):
            W.buy_ticket(w, NOON, 'Snowcap Peak')
        self.assertEqual((W.get_passport(w, NOON), W.get_passport(w, NOON), w['coins']), ('applied', 'waiting', 1910))
        with self.assertRaisesRegex(W.WorldError, 'not arrived'):
            W.buy_ticket(w, NOON + 42 * DAY - 1, 'Snowcap Peak')
        W.buy_ticket(w, NOON + 42 * DAY, 'Snowcap Peak')
        self.assertEqual(w['coins'], 1910 - 300)

    def test_abroad_fare_hotel_holiday_money_flight_and_home(self):
        s, w = self.in_town()
        w['passport'] = {'at': 0}                                        # one bought before this has no waiting date
        with self.assertRaisesRegex(W.WorldError, 'ticket first'):
            W.book_hotel(w, NOON, 7)
        start = W.buy_ticket(w, NOON, 'Sunny Sprocket Land')
        for bad in (0, 8, None, '3'):
            with self.assertRaisesRegex(W.WorldError, 'how many nights'):
                W.book_hotel(w, NOON, bad)
        with self.assertRaisesRegex(W.WorldError, 'hotel first'):
            W.take_train(w, start)
        self.assertEqual(W.book_hotel(w, NOON, 3), 300)
        with self.assertRaisesRegex(W.WorldError, 'booked already'):
            W.book_hotel(w, NOON, 3)
        with self.assertRaisesRegex(W.WorldError, 'not until'):
            W.take_train(w, start - 1)
        w['coins'] = 149
        with self.assertRaisesRegex(W.WorldError, '150 buttons of holiday money'):
            W.take_train(w, start)
        w['coins'] = 150
        W.take_train(w, start)
        self.assertEqual(w['coins'], 0)
        with self.assertRaisesRegex(W.WorldError, 'holiday'):
            W.set_off(w, start + 1, 'home')
        back = start + 3 * DAY + 8 * HOUR
        self.assertEqual(w['holiday']['back'], back)
        self.assertTrue(W.load(s, back - 1)['holiday'])
        w = W.load(s, back)
        self.assertEqual((w['holiday'], w['ticket'], w['place'], w['holidays']), (None, None, 'home', ['Sunny Sprocket Land']))

    def test_lantern_bay_is_by_train_without_a_passport(self):
        s, w = self.in_town(600)
        start = W.buy_ticket(w, NOON, 'Lantern Bay')
        W.book_hotel(w, NOON, 2)
        W.take_train(w, start)
        self.assertEqual((w['coins'], w['holiday']['by'], w['holiday']['back'] - start), (600 - 30 - 200 - 100, 'train', 2 * DAY + 4 * HOUR))

    def test_a_ticket_bought_before_hotels_still_covers_the_whole_week(self):
        s, w = self.in_town(0)
        w['ticket'] = {'to': 'Snowcap Peak', 'bought': NOON, 'from': NOON + DAY}
        with self.assertRaisesRegex(W.WorldError, 'already includes'):
            W.book_hotel(w, NOON, 2)
        W.take_train(w, NOON + DAY)
        self.assertEqual((w['coins'], w['holiday']['back'] - NOON - DAY), (0, 7 * DAY + 8 * HOUR))

    def test_a_day_trip_by_train(self):
        s, w = self.in_town(40)
        with self.assertRaisesRegex(W.WorldError, 'by train to: Lantern Bay'):
            W.day_trip(w, ts(2027, 1, 13, 9), 'Snowcap Peak')
        with self.assertRaisesRegex(W.WorldError, 'between'):
            W.day_trip(w, NOON, 'Lantern Bay')
        t = ts(2027, 1, 13, 9)
        W.day_trip(w, t, 'Lantern Bay')
        self.assertEqual((w['coins'], w['holiday']['back']), (10, ts(2027, 1, 13, 20)))
        with self.assertRaisesRegex(W.WorldError, 'on the train'):
            W.buy(w, t + HOUR, 'ice cream')
        self.assertEqual((W.buy(w, t + 3 * HOUR, 'ice cream'), w['coins']), ('bought', 7))
        with self.assertRaisesRegex(W.WorldError, 'day trip'):
            W.buy(w, t + 3 * HOUR, 'coffee')
        w = W.load(s, ts(2027, 1, 13, 20))
        self.assertEqual((w['holiday'], w['place'], w.get('holidays', [])), (None, 'home', []))


class Shops(unittest.TestCase):
    def test_opening_times(self):
        for spot, open_at, shut_at in (('pub', (11, 0), (23, 0)), ('cafe', (8, 0), (17, 0)), ('travel agent', (9, 0), (17, 30))):
            self.assertTrue(W.is_open(spot, ts(2027, 1, 13, *open_at)))
            self.assertTrue(W.is_open(spot, ts(2027, 1, 13, *shut_at) - 60))
            self.assertFalse(W.is_open(spot, ts(2027, 1, 13, *shut_at)))
            self.assertFalse(W.is_open(spot, ts(2027, 1, 13, *open_at) - 60))
        self.assertTrue(W.is_open('train station', ts(2027, 1, 13, 3)))
        self.assertEqual(sorted(W.HOURS), sorted(W.TOWN))

    def test_a_shut_shop_cannot_be_visited_and_she_is_not_left_inside_one(self):
        s = {}
        w = W.load(s, NOON)
        w['place'] = 'town'
        with self.assertRaisesRegex(W.WorldError, 'shut'):
            W.visit(w, 'bank', ts(2027, 1, 13, 18))
        W.visit(w, 'pub', ts(2027, 1, 13, 22, 59))
        self.assertIsNone(W.load(s, ts(2027, 1, 13, 23))['spot'])

    def test_food_and_drink_cost_every_time_and_things_once(self):
        w = dict(W.new(), place='town', coins=30)
        W.buy(w, NOON, 'coffee'), W.buy(w, NOON, 'coffee')
        W.buy(w, NOON, 'cushion'), W.buy(w, NOON, 'cushion')
        self.assertEqual((w['coins'], sorted(w['things'])), (14, ['cushion']))
        with self.assertRaisesRegex(W.WorldError, 'costs 25'):
            W.buy(w, NOON, 'spa hour')
        with self.assertRaisesRegex(W.WorldError, 'for sale'):
            W.buy(w, NOON, 'a yacht')
        self.assertEqual(w['coins'], 14)
        self.assertEqual(len(W.ITEMS), len(set(W.ITEMS)))


class Jobs(unittest.TestCase):
    def employed(self, job='garden shop'):
        s = {}
        W.load(s, NOON)['job'] = job
        W.load(s, NOON)['checked'] = '2027-01-13'
        return s

    def test_an_application_takes_two_days(self):
        s = {}
        w = W.load(s, NOON)
        with self.assertRaisesRegex(W.WorldError, 'apply for it first'):
            W.work(dict(w, place='town'), NOON, 'cafe')
        with self.assertRaisesRegex(W.WorldError, 'go there first'):
            W.apply_for(w, NOON, 'cafe')
        w['place'] = 'town'
        with self.assertRaisesRegex(W.WorldError, 'you can apply at'):
            W.apply_for(w, NOON, 'drawing')
        self.assertEqual(W.apply_for(w, NOON, 'cafe'), NOON + 2 * DAY)
        with self.assertRaisesRegex(W.WorldError, 'waiting to hear'):
            W.apply_for(w, NOON, 'bar')
        self.assertIsNone(W.load(s, NOON + 2 * DAY - 1)['job'])
        self.assertEqual(W.load(s, NOON + 2 * DAY)['job'], 'cafe')

    def test_four_missed_shift_days_and_she_is_sacked(self):
        s = self.employed()                                                        # garden shop: Tue, Wed, Thu, Sat
        self.assertEqual(len(W.load(s, ts(2027, 1, 18, 12))['missed']), 2)        # Thursday 14th, Saturday 16th
        self.assertEqual(W.load(s, ts(2027, 1, 20, 23))['job'], 'garden shop')    # Wednesday not over yet
        w = W.load(s, ts(2027, 1, 21, 0))
        self.assertEqual((w['job'], w['sacked']), (None, {'job': 'garden shop', 'on': '2027-01-20'}))
        w['place'] = 'town'
        with self.assertRaisesRegex(W.WorldError, 'let you go'):
            W.apply_for(w, ts(2027, 1, 25, 10), 'garden shop')
        W.apply_for(w, ts(2027, 1, 25, 10), 'cafe')
        self.assertEqual(W.load(s, ts(2027, 1, 27, 10))['job'], 'cafe')
        w['application'] = None
        W.apply_for(w, ts(2027, 2, 5, 10), 'garden shop')                        # 14 days on

    def test_a_worked_day_and_a_holiday_are_not_missed_and_old_misses_fade(self):
        s = self.employed()
        w = s['world']
        w['leave'] = [['2027-01-16', '2027-01-23']]
        w['place'] = 'town'
        W.work(w, ts(2027, 1, 14, 10), 'garden shop')
        self.assertEqual(W.load(s, ts(2027, 1, 26, 12)).get('missed', []), [])
        w['missed'], w['checked'] = ['2027-01-27'], '2027-02-24'
        self.assertEqual(W.load(s, ts(2027, 2, 26, 12))['missed'], ['2027-02-25'])

    def test_a_shift_has_to_start_in_its_window(self):
        w = dict(W.new(), place='town', job='garden shop')
        for hour, minute in ((8, 59), (10, 1), (14, 0)):
            with self.assertRaisesRegex(W.WorldError, 'starts at 9:00: you may clock on from then until 10:00'):
                W.work(w, ts(2027, 1, 13, hour, minute), 'garden shop')
        W.work(w, ts(2027, 1, 13, 10), 'garden shop')
        self.assertEqual(w['shift']['ends'], ts(2027, 1, 13, 13))
        self.assertEqual(w['worked'], ['2027-01-13'])

    def test_a_saved_world_keeps_everything_and_the_garden_shop_job_mid_shift(self):
        old = {'v': 1, 'place': 'town', 'spot': 'garden shop', 'trip': None, 'coins': 77, 'things': {'walking boots': {'at': 1}}, 'ledger': [],
               'shift': {'job': 'garden shop', 'ends': NOON + HOUR, 'pay': 16}}
        s = {'world': json.loads(json.dumps(old))}
        w = W.load(s, NOON)
        self.assertEqual(s['world_backup'], old)
        self.assertEqual((w['v'], w['job'], w['coins'], w['things'], w['spot'], w['shift']),
                         (1, 'garden shop', 77, old['things'], 'garden shop', old['shift']))
        w = W.load(s, NOON + HOUR)
        self.assertEqual((w['coins'], w['job'], w.get('missed', [])), (93, 'garden shop', []))


class JobsInTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def put(self, **keys):
        self.world(action='look')
        self.app.stores['clara'].update_state(lambda s: s.setdefault('world', W.new()).update(keys))

    def test_apply_then_work_and_the_prompt_speaks_of_shift_days(self):
        self.put(place='town')
        self.assertTrue(self.world(action='work', job='cafe')[1])
        text, err = self.world(action='apply', job='cafe')
        self.assertFalse(err, text)
        self.assertIn('15 January 2027', text)
        self.put(place='home')
        self.at(2027, 1, 16, 8, 30)
        prompt = self.app.behaviour('clara')['prompt']
        self.assertIn('shift days at the cafe', prompt)
        self.assertIn('at 8:00 (later than that is LATE: your boss is cross and docks your pay, and after 9:00 the shift is missed)', prompt)
        self.assertEqual(self.app.remind_add('clara', {'when': '2027-01-16 08:40', 'text': 'bins'})[0], 200)
        self.at(2027, 1, 16, 8, 40)
        self.assertEqual(self.app.tick_reminders('clara'), 1)
        self.at(2027, 1, 30, 12)                                           # a Saturday, weeks later
        self.assertIn('"works_at":null', self.world()[0])

    def test_the_screen_look_keeps_the_job_for_an_old_world(self):
        old = {'v': 1, 'place': 'home', 'trip': None, 'coins': 5, 'things': {}, 'ledger': []}
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('world', old))
        self.assertEqual(self.app.world_place(), '')
        self.assertEqual(self.state()['world']['job'], 'garden shop')

    def test_news_of_the_sack_is_in_the_prompt_for_a_few_days(self):
        self.put(sacked={'job': 'bar', 'on': '2027-01-12'})
        self.assertIn('the bar has let you go', self.app.behaviour('clara')['prompt'])
        self.at(2027, 1, 16, 12)
        self.assertNotIn('YOUR WORLD', self.app.behaviour('clara')['prompt'])

    def test_a_day_trip_shows_on_the_screen_and_only_known_pictures(self):
        self.put(place='town')
        self.at(2027, 1, 14, 9)
        text, err = self.world(action='daytrip', holiday='Lantern Bay')
        self.assertTrue(err)                                               # 20 buttons is not 30
        self.put(coins=40)
        text, err = self.world(action='daytrip', holiday='Lantern Bay')
        self.assertFalse(err, text)
        self.assertIn('on the train to Lantern Bay, home Thursday 14 January at 20:00', text)
        shown = []
        for hour in (9, 12, 18, 20):
            self.at(2027, 1, 14, hour)
            shown.append(self.app.world_place())
        self.assertEqual(shown, ['train-ride', 'lantern-bay', 'train-ride', ''])
        self.assertTrue(set(shown[:-1]) <= set(place_picture.NAMES))


class Bedtime(Base):
    def put(self, **world):
        self.app.stores[W.KEY].update_state(lambda s: s.__setitem__('world', dict(W.new(), **world)))

    def bed(self):
        how, text = self.app.world_bedtime()
        return how, self.app.world_place()

    def test_from_home_town_and_the_road(self):
        self.put()
        self.assertEqual(self.bed(), ('home', ''))
        self.put(place='town', spot='bar', came_by='bike')
        self.assertEqual(self.bed(), ('going', 'bike'))
        self.put(trip={'from': 'home', 'to': 'town', 'by': 'bus', 'leaves': self.app.clock() - 600, 'arrives': self.app.clock() + 1200})
        self.assertEqual(self.bed(), ('going', 'bus'))
        self.assertEqual(self.app.stores[W.KEY].state()['world']['trip']['to'], 'home')

    def test_on_holiday_it_is_the_hotel_room_and_not_while_travelling(self):
        now = self.app.clock()
        away = {'to': 'Lantern Bay', 'leaves': now - 36000, 'flies': now - 30000, 'lands': now - 20000, 'back': now + 200000}
        self.put(holiday=away)
        self.assertEqual(self.bed(), ('hotel', 'hotel-room'))
        self.assertIsNotNone(place_picture.png('hotel-room.png'))
        self.app.world_get_up()
        self.assertEqual(self.app.world_place(), 'lantern-bay')
        self.put(holiday=dict(away, lands=now + 600))
        self.assertRaises(W.WorldError, self.app.world_bedtime)

    def test_not_in_the_middle_of_a_shift(self):
        self.put(place='town', shift={'job': 'cafe', 'ends': self.app.clock() + 600, 'pay': 1})
        self.assertRaises(W.WorldError, self.app.world_bedtime)


class HolidayInTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def test_a_holiday_from_start_to_finish_and_reminders_still_fire(self):
        self.world()
        self.app.stores['clara'].update_state(lambda s: s['world'].update(place='town', coins=1100, passport={'at': 0}))
        text, err = self.world(action='ticket', holiday='Snowcap Peak')
        self.assertFalse(err, text)
        self.assertIn('13 April 2027', text)
        self.assertTrue(self.world(action='train')[1])
        text, err = self.world(action='hotel', nights=5)
        self.assertFalse(err, text)
        self.assertIn('"hotel_nights":5', self.world()[0])
        self.at(2027, 4, 14, 10)
        text, err = self.world(action='train')
        self.assertFalse(err, text)
        self.assertIn('on the train to the airport, off to Snowcap Peak', text)
        self.at(2027, 4, 16, 10)
        prompt = self.app.behaviour('clara')['prompt']
        self.assertIn('on holiday at Snowcap Peak, home Monday 19 April at 18:00', prompt)
        self.assertNotIn('Phone signal', prompt)
        self.assertEqual(self.app.remind_add('clara', {'when': '2027-04-16 10:05', 'text': 'bins'})[0], 200)
        self.assertEqual(self.call('screen_gerald'), ('Gerald is safe at home in his new enclosure while you are away on holiday', False))
        self.at(2027, 4, 16, 10, 5)
        self.assertEqual(self.app.tick_reminders('clara'), 1)
        self.at(2027, 4, 19, 18)
        self.assertNotIn('on holiday', self.app.behaviour('clara')['prompt'])


class Map(Base):
    def test_her_names_and_where_she_is(self):
        m = self.app.world_map()
        self.assertEqual((m['name'], m['town']['name'], m['buttons'], m['here']), ('The Nook', 'Bramble Bottom', 20, 'home'))
        self.assertEqual((len(m['town']['places']), len(m['hike']['stops'])), (31, 8))
        self.assertEqual([h['name'] for h in m['holidays']], ['Lantern Bay', 'Snowcap Peak', 'Sunny Sprocket Land'])
        self.assertNotIn('world', self.state())          # looking saves nothing
        self.call('clara_world', {'action': 'go', 'to': 'town'})
        m = self.app.world_map()
        self.assertEqual((m['here'], m['journey']), ('road', {'to': 'Bramble Bottom', 'by': 'bus', 'arrives': '12:30'}))
        self.at(2027, 1, 13, 12, 30)
        self.call('clara_world', {'action': 'visit', 'place': 'library'})
        self.assertEqual([p['name'] for p in self.app.world_map()['town']['places'] if p['here']], ['library'])
        self.assertEqual(self.state()['world']['coins'], 16)          # saved keys are unchanged

    def test_off_or_unreadable(self):
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('world', {'v': 99}))
        self.assertFalse(self.app.world_map()['ok'])
        self.app = self.make(clara_world=False)
        self.assertEqual(self.app.world_map(), {'ok': True, 'on': False, 'name': 'The Nook'})


if __name__ == '__main__':
    unittest.main()

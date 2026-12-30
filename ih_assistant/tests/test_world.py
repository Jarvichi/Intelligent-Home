"""Task 914: Clara's world core. Where she is, travel time, pretend coins, belongings, the off switch, and that nothing real waits."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import mcp_toolbox as M
import place_picture
import world as W
from test_character import dot
from test_outfit import Base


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
        self.assertIn('"buttons": 20', self.world()[0])
        self.assertNotIn('YOUR WORLD', self.prompt())
        text, err = self.world(action='go', to='town', by='bus')
        self.assertFalse(err, text)
        self.assertIn('arriving at 12:30 (30 minutes)', text)
        self.assertIn('on the bus to Bramble Bottom', self.prompt())
        self.at(2027, 1, 13, 12, 30)
        self.assertIn('"where": "in Bramble Bottom"', self.world()[0])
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
        s = {}
        w = W.load(s, 0)
        with self.assertRaises(W.WorldError):
            W.work(w, 0, 'cafe')                                   # not in town
        W.set_off(w, 0, 'town', 'bus')
        w = W.load(s, 1800)
        self.assertEqual(W.work(w, 1800, 'cafe'), (180, 12))
        self.assertEqual(w['spot'], 'cafe')
        for blocked in (lambda: W.set_off(w, 1900, 'home', 'bus'), lambda: W.visit(w, 'bank'), lambda: W.work(w, 1900, 'bar')):
            with self.assertRaises(W.WorldError):
                blocked()
        self.assertEqual(W.load(s, 1800 + 180 * 60 - 1)['coins'], 16)
        self.assertEqual(W.load(s, 1800 + 180 * 60)['coins'], 28)
        self.assertEqual(W.load(s, 10 ** 6)['coins'], 28)
        W.set_off(w, 10 ** 6, 'home', 'bus')
        self.assertIsNone(w['spot'])

    def test_drawing_is_at_home_and_shoes_are_bought_once(self):
        w = W.new()
        self.assertEqual(W.work(w, 0, 'drawing'), (120, 6))
        W.settle(w, 7200)
        self.assertEqual(w['coins'], 26)
        with self.assertRaises(W.WorldError):
            W.buy_shoes(w, 7200, 'walking boots')                   # not in town
        w['place'] = 'town'
        with self.assertRaises(W.WorldError):
            W.work(w, 7200, 'drawing')
        self.assertEqual(W.buy_shoes(w, 7200, 'walking boots'), 'bought')
        self.assertEqual(W.buy_shoes(w, 7201, 'walking boots'), 'owned')
        self.assertEqual((w['coins'], w['spot']), (11, 'clothes shop'))
        w['coins'] = 0
        with self.assertRaises(W.WorldError):
            W.buy_shoes(w, 7202, 'wellies')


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
        self.at(2027, 1, 13, 12, 30)
        self.assertIn('books', self.world(action='visit', place='library')[0])
        text, err = self.world(action='work', job='garden shop')
        self.assertFalse(err, text)
        self.assertIn('until 16:30', text)
        self.assertIn('working a shift', self.app.behaviour('clara')['prompt'])
        self.assertTrue(self.world(action='go', to='home')[1])
        self.at(2027, 1, 13, 16, 30)
        self.assertIn('"buttons": 32', self.world()[0])

    def test_drawing_at_home_shows_in_her_prompt(self):
        self.assertFalse(self.world(action='work', job='drawing')[1])
        self.assertIn('drawing for pay until 14:00', self.app.behaviour('clara')['prompt'])

    def test_new_clothes_cost_coins_and_old_ones_are_free(self):
        self.call('character_wear', {'torso': 'crate'})
        text, err = self.draw('moon jumper')
        self.assertFalse(err, text)
        self.assertIn('You paid 12 buttons and have 8 left', text)
        self.assertIn('paid 6', self.draw('moon pin', 'accessory', 'c02')[0])
        text, err = self.draw('moon hat', 'accessory', 'c03')
        self.assertTrue(err)
        self.assertIn('costs 6 buttons and you have 2', text)
        self.assertNotIn('moon hat', self.doc()['slots']['accessory'])
        self.assertEqual(self.coins(), 2)
        self.assertFalse(self.call('character_wear', {'torso': 'moon jumper'})[1])
        self.assertEqual(self.coins(), 2)

    def test_dropping_a_preview_costs_nothing(self):
        self.call('character_new', {'slot': 'torso', 'name': 'plan', 'layers': {'main': dot('c01')}})
        self.call('character_keep', {'id': self.doc()['pending']['id'], 'keep': False})
        self.assertIn('"buttons": 20', self.world()[0])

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
                        lambda: W.hike(w, 60), lambda: W.visit(w, 'cafe')):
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
        self.assertNotIn('YOUR WORLD', self.app.behaviour('clara')['prompt'])
        self.assertIn('"finished": 1', self.world()[0])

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
        with self.assertRaisesRegex(W.WorldError, 'go there first'):
            W.driving_lesson(w, 0)
        w['place'] = 'town'
        with self.assertRaisesRegex(W.WorldError, 'learn to drive'):
            W.repair_car(w, 0)
        t = 0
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
        with self.assertRaises(W.WorldError):
            W.driving_lesson(w, 0)
        self.assertEqual(w['coins'], 7)


class PlaceForTheScreen(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def test_the_picture_follows_her_and_goes_when_she_is_home(self):
        self.assertEqual(self.app.world_place(), '')
        self.assertFalse(self.world(action='go', to='town', by='bike')[1])
        self.assertEqual(self.app.world_place(), 'bike')
        self.at(2027, 1, 13, 12, 20)
        self.assertEqual(self.app.world_place(), '')              # in town, not at a place
        self.assertFalse(self.world(action='visit', place='travel agent')[1])
        self.assertEqual(self.app.world_place(), 'travel-agent')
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
    def in_town(self):
        s = {}
        w = W.load(s, 0)
        w.update(place='town', coins=100)
        return s, w

    def test_three_calendar_months(self):
        import datetime
        at = lambda *d: datetime.datetime(*d, tzinfo=datetime.timezone.utc).timestamp()
        self.assertEqual(W.months_later(at(2027, 1, 13, 12)), at(2027, 4, 13, 12))
        self.assertEqual(W.months_later(at(2027, 11, 30, 9)), at(2028, 2, 29, 9))

    def test_passport_ticket_wait_train_and_home(self):
        s, w = self.in_town()
        with self.assertRaisesRegex(W.WorldError, 'passport first'):
            W.buy_ticket(w, 0, 'Lantern Bay')
        self.assertEqual((W.get_passport(w, 0), W.get_passport(w, 0)), ('bought', 'owned'))
        with self.assertRaisesRegex(W.WorldError, 'travel agent has'):
            W.buy_ticket(w, 0, 'the moon')
        with self.assertRaisesRegex(W.WorldError, 'get a ticket'):
            W.take_train(w, 0)
        start = W.buy_ticket(w, 0, 'Lantern Bay')
        self.assertEqual(w['coins'], 100 - 15 - 30)
        with self.assertRaisesRegex(W.WorldError, 'already have a ticket'):
            W.buy_ticket(w, 0, 'Snowcap Peak')
        with self.assertRaisesRegex(W.WorldError, 'not until'):
            W.take_train(w, start - 1)
        W.take_train(w, start)
        with self.assertRaisesRegex(W.WorldError, 'holiday'):
            W.set_off(w, start + 1, 'home')
        back = start + W.HOLIDAY_DAYS * 86400 + 8 * 3600
        self.assertEqual(w['holiday']['back'], back)
        self.assertTrue(W.load(s, back - 1)['holiday'])
        w = W.load(s, back)
        self.assertEqual((w['holiday'], w['ticket'], w['place'], w['holidays'], bool(w['passport'])), (None, None, 'home', ['Lantern Bay'], True))

    def test_too_poor(self):
        _, w = self.in_town()
        w['coins'] = 14
        with self.assertRaises(W.WorldError):
            W.get_passport(w, 0)
        self.assertEqual(w['coins'], 14)


class HolidayInTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def test_a_holiday_from_start_to_finish_and_reminders_still_fire(self):
        self.world()
        self.app.stores['clara'].update_state(lambda s: s['world'].update(place='town', coins=100))
        self.assertFalse(self.world(action='passport')[1])
        text, err = self.world(action='ticket', holiday='Snowcap Peak')
        self.assertFalse(err, text)
        self.assertIn('13 April 2027', text)
        self.assertIn('"can_leave_from": "13 April 2027"', self.world()[0])
        self.assertTrue(self.world(action='train')[1])
        self.at(2027, 4, 14, 10)
        text, err = self.world(action='train')
        self.assertFalse(err, text)
        self.assertIn('on the train to the airport, off to Snowcap Peak', text)
        self.at(2027, 4, 16, 10)
        prompt = self.app.behaviour('clara')['prompt']
        self.assertIn('on holiday at Snowcap Peak, home Wednesday 21 April at 18:00', prompt)
        self.assertNotIn('Phone signal', prompt)
        self.assertEqual(self.app.remind_add('clara', {'when': '2027-04-16 10:05', 'text': 'bins'})[0], 200)
        self.assertEqual(self.call('screen_gerald'), ('Gerald is safe at home in his new enclosure while you are away on holiday', False))
        self.at(2027, 4, 16, 10, 5)
        self.assertEqual(self.app.tick_reminders('clara'), 1)
        self.at(2027, 4, 21, 18)
        self.assertNotIn('YOUR WORLD', self.app.behaviour('clara')['prompt'])


class Map(Base):
    def test_her_names_and_where_she_is(self):
        m = self.app.world_map()
        self.assertEqual((m['name'], m['town']['name'], m['buttons'], m['here']), ('The Nook', 'Bramble Bottom', 20, 'home'))
        self.assertEqual((len(m['town']['places']), len(m['hike']['stops'])), (16, 8))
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

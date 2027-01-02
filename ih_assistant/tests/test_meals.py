"""Clara's food: the grocery shop, her cupboard and shopping list, breakfast, the packed lunch, dinner, the errand to the shop, the
toast that means nothing is ever blocked, and the optional read-only IH Cooking recipes."""
import datetime, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import cooking
import customers as C
import meals
import place_picture
import workrules
import world as W
from test_outfit import Base, ts

SHOP = meals.SHOP
MONDAY, THURSDAY = datetime.date(2027, 1, 11), datetime.date(2027, 1, 14)


def saved(**keys):
    return {'world': dict(W.new(), checked='2027-01-13', rota_from='2027-01-01', **keys)}


class Cupboard(unittest.TestCase):
    def test_every_ingredient_has_a_price_and_a_week_is_within_the_lowest_wage(self):
        for slot, book in meals.BUILT_IN.items():
            for need in book.values():
                self.assertTrue(set(need) <= set(meals.PRICES))
        lowest = min(W.JOBS[j][1] * len(workrules.JOBS[j]['days']) for j in workrules.JOBS)
        for job in workrules.JOBS:                       # from an empty cupboard, the dearest case
            for start in range(7):
                buy = meals.plan({'job': job, 'pantry': {}}, MONDAY + datetime.timedelta(days=start), 7)[1]
                self.assertLessEqual(meals.cost(buy), lowest, job)

    def test_the_list_covers_the_days_asked_for_and_packed_lunches_only_on_shift_days(self):
        w = {'job': 'garden shop', 'pantry': {}}
        planned, buy = meals.plan(w, MONDAY, 7)
        self.assertEqual(sum(s == 'lunch' for _, s, _ in planned), 4)
        self.assertEqual(sum(s == 'dinner' for _, s, _ in planned), 7)
        self.assertEqual(w['pantry'], {})                                    # looking changes nothing
        w['pantry'] = {i: n * meals.PACK for i, n in buy.items()}
        self.assertEqual(meals.plan(w, MONDAY, 7)[1], {})
        self.assertLess(meals.cost(meals.plan({'pantry': {}}, MONDAY, 1)[1]), meals.cost(buy))

    def test_toast_when_there_is_nothing(self):
        w = {'pantry': {}}
        for slot in ('breakfast', 'lunch', 'dinner'):
            self.assertEqual(meals.take(w, slot, MONDAY), meals.TOAST[slot])
        self.assertEqual(w['pantry'], {})


class Days(unittest.TestCase):
    def test_breakfast_packed_lunch_before_leaving_eaten_on_the_break_and_dinner(self):
        s = saved(job='garden shop')
        s['world']['routine'] = {'to': 'day', 'at': int(ts(2027, 1, 14, 7)), 'room': 'bed'}
        w = W.load(s, ts(2027, 1, 14, 7, 10))                                  # in the shower: nothing eaten yet
        self.assertNotIn('breakfast', w['meals'])
        w = W.load(s, ts(2027, 1, 14, 7, 35))                                  # the tea step
        self.assertIn('breakfast', w['meals'])
        box = w['meals']['box']
        w = W.load(s, ts(2027, 1, 14, 8, 10))
        self.assertEqual((w['trip']['to'], w['meals']['box']), ('town', box))
        w = W.load(s, ts(2027, 1, 14, 9))
        self.assertEqual(w['shift']['job'], 'garden shop')
        self.assertNotIn('lunch', w['meals'])
        w = W.load(s, ts(2027, 1, 14, 11, 1))
        self.assertEqual((w['meals']['lunch'], 'box' in w['meals']), (box, False))
        W.load(s, ts(2027, 1, 14, 13, 1))
        w = s['world']
        w['place'], w['spot'] = 'home', None
        w = W.load(s, ts(2027, 1, 14, 19))
        self.assertIn('dinner', w['meals'])
        had = dict(w['meals'])
        self.assertEqual(W.load(s, ts(2027, 1, 14, 20))['meals'], had)          # once each

    def test_no_food_and_no_buttons_never_blocks_the_job(self):
        s = saved(job='cafe', pantry={}, coins=0)
        s['world']['coins'] = 0
        s['world']['routine'] = {'to': 'day', 'at': int(ts(2027, 1, 13, 6)), 'room': 'bed'}
        w = W.load(s, ts(2027, 1, 13, 7, 0))
        self.assertEqual((w['meals']['breakfast'], w['meals']['box']), (meals.TOAST['breakfast'], meals.TOAST['lunch']))
        self.assertEqual(w['trip']['by'], 'bike')
        w = W.load(s, ts(2027, 1, 13, 8))
        self.assertEqual(w['shift']['job'], 'cafe')

    def test_a_day_with_no_shift_she_cycles_to_the_shop_and_home(self):
        s = saved(job=None, pantry={})
        w = W.load(s, ts(2027, 1, 13, 10))
        self.assertEqual((w['trip']['to'], w['trip']['by']), ('town', 'bike'))
        w = W.load(s, ts(2027, 1, 13, 10, 20))
        self.assertEqual(w['spot'], SHOP)
        self.assertLess(w['coins'], W.START_COINS)
        self.assertEqual(meals.plan(w, datetime.date(2027, 1, 13), 2)[1], {})
        w = W.load(s, ts(2027, 1, 13, 10, 41))
        self.assertEqual(w['trip']['to'], 'home')
        w = W.load(s, ts(2027, 1, 13, 11, 5))
        self.assertEqual((w['place'], w.get('trip'), w.get('errand')), ('home', None, None))

    def test_no_errand_without_buttons_on_a_sick_day_or_before_a_shift(self):
        for extra in ({'coins': 0}, {'sick': ['2027-01-13']}, {'job': 'bar'}):
            s = saved(pantry={})
            s['world'].update(dict({'job': None}, **extra))
            self.assertIsNone(W.load(s, ts(2027, 1, 13 if extra.get('job') is None else 14, 11)).get('trip'), extra)

    def test_in_town_she_buys_what_she_is_short_of(self):
        s = saved(job=None, place='town', pantry={})
        w = W.load(s, ts(2027, 1, 13, 14))
        self.assertLess(w['coins'], W.START_COINS)
        self.assertTrue(w['pantry'])
        self.assertIsNone(w.get('spot'))                                      # wherever she was, she stays


class Tool(Base):
    def setUp(self):
        super().setUp()
        self.world()

    def world(self, **args):
        return self.call('clara_world', args)

    def put(self, **keys):
        self.app.stores['clara'].update_state(lambda s: s['world'].update(keys))

    def test_list_shop_cook_and_look(self):
        self.put(pantry={}, coins=60, meals=None, job=None, errand_day='2027-01-13')
        text, err = self.world(action='shopping_list', days=7)
        self.assertFalse(err, text)
        self.assertIn('7 day(s)', text)
        self.put(place='town')
        text, err = self.world(action='shop')
        self.assertFalse(err, text)
        self.assertEqual(self.state()['world']['spot'], SHOP)
        self.assertIn('food', self.world()[0])
        self.assertTrue(self.world(action='cook')[1])                           # not at home
        self.put(place='home', spot=None, pantry={'pasta': 1, 'tomatoes': 1, 'onions': 1}, meals=None)
        self.assertTrue(self.world(action='cook', dish='vegetable rice')[1])
        text, err = self.world(action='cook', dish='tomato pasta')
        self.assertFalse(err, text)
        self.assertIn('had your dinner', self.world(action='cook')[0])
        self.put(place='town', coins=20, pantry={i: 9 for i in meals.PRICES if i != 'eggs'} | {'eggs': 9})
        before = self.state()['world']['coins']
        self.assertFalse(self.world(action='buy', item='eggs')[1])
        self.assertEqual(self.state()['world']['coins'], before - meals.PRICES['eggs'])
        self.assertEqual(self.state()['world']['pantry']['eggs'], 9 + meals.PACK)

    def test_shop_has_its_picture_and_people(self):
        when = datetime.datetime(2027, 1, 13, 10)
        self.assertEqual(C.name(C.present(SHOP, when, W.HOURS)[0]), 'Tilly Nettlecombe')
        name = C.picture(SHOP, when, W.HOURS)
        for f in (W.slug(SHOP) + '.png', name + '.png', name + '-anim.png'):
            self.assertTrue(place_picture.png(f), f)
        self.assertTrue(set(meals.PRICES) <= set(W.ITEMS))


class IHCooking(Base):
    def test_off_by_default_and_read_only(self):
        self.assertFalse(self.app.opts['cooking_recipes'])
        self.app.opts['cooking_token'] = 'x'
        self.app.world_recipes_refresh(wait=True)
        self.assertEqual(meals.extra_count(), 0)

    def test_dinners_from_the_two_read_routes_only(self):
        asked = []

        def get(url, token, timeout):
            asked.append(url)
            if url.endswith('/recipes'):
                return {'recipes': [{'slug': 'test-pie'}, {'slug': '../plan'}]}
            return {'title': 'Test pie', 'shopping': ['600 g potatoes', '1 lemon', 'olive oil', 'handful of parsley',
                                                      'cheddar for the others only (a note)', '350 ml oat milk (plain)']}
        got = cooking.dinners('http://host:8809/', 'x', get=get)
        self.assertEqual(got, {'Test pie': ('potatoes', 'lemon', 'parsley', 'cheddar', 'oat milk')})
        self.assertEqual(asked, ['http://host:8809/recipes', 'http://host:8809/recipes/test-pie'])
        self.addCleanup(meals.add_recipes, {})
        meals.add_recipes(got)
        planned, buy = meals.plan({'pantry': {}}, MONDAY, 1)
        self.assertIn('Test pie', [d for _, _, d in planned])
        self.assertEqual(meals.price('lemon'), meals.DEFAULT_PRICE)


if __name__ == '__main__':
    unittest.main()

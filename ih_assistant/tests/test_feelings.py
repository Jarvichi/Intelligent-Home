"""Task 909: rained on, catching a cold and getting over it, the coat she puts on, and what a cold may never affect."""
import datetime, json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import character as C
import feelings as F
from test_character import part
from test_outfit import Base, ts, wardrobe

DAY = datetime.date(2027, 1, 13)
BARE, COAT = {'torso': 't-shirt'}, {'torso': 'raincoat'}


def run(state, minutes, place='garden', combo=BARE, rain=True, chilly=False, asleep=False, start=1000.0, day=DAY):
    for i in range(minutes + 1):
        F.step(state, start + 60 * i, day, place, asleep, rain, chilly, combo, lambda: 0.0)
    return state


class Rules(unittest.TestCase):
    def test_rain_without_a_coat_gives_a_cold_in_a_quarter_of_an_hour(self):
        s = run({}, 14)
        self.assertNotIn('since', s)
        self.assertGreater(s['wet_until'], 1000 + 14 * 60)
        run(s, 2, start=1000 + 15 * 60)
        self.assertEqual((s['since'], s['days']), ('2027-01-13', 3))

    def test_dressed_indoors_or_asleep_nothing_happens(self):
        for kw in ({'combo': COAT}, {'place': 'kitchen'}, {'asleep': True}, {'rain': False}):
            s = run({}, 60, **kw)
            self.assertNotIn('since', s, kw)
            self.assertNotIn('wet_until', s, kw)

    def test_cold_outdoors_takes_warm_clothes(self):
        self.assertIn('since', run({}, 31, rain=False, chilly=True))
        self.assertNotIn('since', run({}, 60, rain=False, chilly=True, combo={'torso': 'festive jumper'}))

    def test_a_gap_is_not_counted_and_she_dries_out(self):
        s = run({}, 5)
        F.step(s, s['at'] + 3600, DAY, 'garden', False, True, False, BARE, lambda: 0.0)
        self.assertEqual(s['exposure'], 7.0)
        run(s, 30, place='snug', start=s['at'] + 60)
        self.assertEqual(s['exposure'], 0.0)

    def test_three_or_four_days_then_a_week_of_immunity(self):
        s = {'since': '2027-01-13', 'days': 3}
        self.assertEqual([F.cold_of(s, DAY + datetime.timedelta(days=i))[0] for i in range(4)], [2, 2, 1, 0])
        self.assertEqual(F.cold_of(json.loads(json.dumps(s)), DAY), (2, 1, 3))
        run(s, 60, day=DAY + datetime.timedelta(days=3))
        self.assertEqual(s['immune_until'], '2027-01-23')
        self.assertNotIn('since', s)
        run(s, 30, day=DAY + datetime.timedelta(days=10), start=99999.0)
        self.assertIn('since', s)

    def test_what_she_puts_on(self):
        doc = {'slots': {'torso': {n: {} for n in ('t-shirt', 'raincoat', 'winter coat and scarf', 'hoodie')}, 'accessory': {'umbrella': {}}}}
        self.assertEqual(F.dress(doc, BARE, True, False)['torso'], 'raincoat')
        self.assertEqual(F.dress(doc, BARE, False, True)['torso'], 'winter coat and scarf')
        self.assertEqual(F.dress(doc, {'torso': 'hoodie'}, False, True)['torso'], 'hoodie')
        self.assertEqual(F.dress(doc, BARE, False, False), BARE)
        del doc['slots']['torso']['raincoat']
        self.assertEqual(F.dress(doc, BARE, True, False)['accessories'], ['umbrella'])


class InTheAddOn(Base):
    def setUp(self):
        super().setUp()
        b = wardrobe()
        b['slots']['torso']['raincoat'] = part('c09')
        self.app.character.import_bundle('clara', b)
        self.weather = {'state': 'rainy', 'attributes': {'temperature': 12, 'temperature_unit': '°C'}}
        self.app.ha = type('HA', (), {'get': lambda _, p: self.weather, 'state': lambda _, e: None})()

    def look(self, place, minutes=1):
        for _ in range(minutes):
            got = self.app.feelings_look(place, False)
            self.t[0] += 60
        return got

    def wear(self, torso, today):
        doc = self.app.character.load('clara')
        doc['current'] = dict(C.current(doc), torso=torso)
        doc['worn_day'] = self.app._day() if today else '2000-01-01'
        self.app.character.save('clara', doc)

    def test_she_puts_her_raincoat_on_and_keeps_her_saved_outfit(self):
        self.wear('t-shirt', False)
        got = self.look('garden', 30)
        self.assertEqual((got['cold'], got['wet']), (0, False))
        self.assertTrue(got['wear'].startswith('raincoat|'))
        doc = self.app.character.load('clara')
        self.assertEqual(self.app.screen_dress(doc, C.current(doc))['torso'], 'raincoat')
        self.assertEqual(C.current(doc)['torso'], 't-shirt')
        self.assertEqual(self.look('kitchen')['wear'], '')

    def test_an_outfit_chosen_today_stays_so_she_gets_wet_then_ill(self):
        self.wear('t-shirt', True)
        got = self.look('garden', 20)
        self.assertEqual((got['cold'], got['wet'], got['wear']), (2, True, ''))
        self.assertEqual(self.make().feelings_look('snug', False)['cold'], 2)       # survives a restart

    def test_a_cold_never_touches_anything_important(self):
        self.app.feelings_set({'cold_days': 3})
        text = self.app.behaviour('clara')['prompt']
        self.assertIn('YOU HAVE A COLD', text)
        for must in ('optional favours', 'ONLY', 'NEVER changes reminders, alarms, timers', 'house control', 'health or safety', 'anything important or urgent',
                     'exactly as when you are well'):
            self.assertIn(must.lower(), text.lower())
        self.assertNotIn('YOU HAVE A COLD', self.app.behaviour('rob')['prompt'])
        self.app.feelings_set({'cold_days': 0})
        self.assertNotIn('YOU HAVE A COLD', self.app.behaviour('clara')['prompt'])
        self.assertEqual(self.app.feelings_set({'cold_days': 9})[0], 400)

    def test_a_coat_on_a_walk_in_rain_or_snow_although_the_screen_names_a_room(self):
        for sky, temp, away, coat in (('rainy', 12, 'bike', True), ('snowy', 12, 'old-oak', True),
                                      ('rainy', 12, 'train-station-c120000', True), ('rainy', 12, 'car', False),
                                      ('rainy', 12, '', False), ('sunny', 20, 'bike', False)):
            self.weather = {'state': sky, 'attributes': {'temperature': temp, 'temperature_unit': '°C'}}
            self.app.world_place = lambda: away
            self.assertEqual(bool(self.look('snug')['wear']), coat, (sky, away))

    def test_an_unknown_room_or_no_weather(self):
        self.assertIsNone(self.app.feelings_look('dungeon', False))
        self.weather = None
        self.assertEqual(self.look('garden', 3), {'cold': 0, 'wet': False, 'wear': ''})


if __name__ == '__main__':
    unittest.main()

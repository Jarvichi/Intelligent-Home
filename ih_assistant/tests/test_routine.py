"""Task 937: the steps of getting up and going to bed, going to work by herself, pyjamas on the screen and the clothes shop rule."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import routine as R
import world as W
from test_outfit import Base, ts

PLACE = 'select.clara_screen_clara_place'


class HA:
    def __init__(self):
        self.rooms, self.moves, self.showers, self.states = [], [], [], {}

    def call_service(self, domain, service, data):
        if service == 'clara_screen_gesture':
            self.moves.append((data['name'], self.rooms[-1]))
        if service == 'clara_screen_shower':
            self.showers.append((data['sound'], self.rooms[-1]))
        if data.get('entity_id') == PLACE:
            self.rooms.append(data['option'])

    def get(self, path):
        return {}

    def state(self, entity):
        return self.states.get(entity)


class Steps(unittest.TestCase):
    def test_in_order_by_the_clock(self):
        r = {'to': 'day', 'at': 1000}
        self.assertEqual([R.step(r, 1000 + m * 60)[0] for m in (0, 19, 20, 29, 30, 44, 45)], ['wash', 'wash', 'dress', 'dress', 'tea', 'tea', 'up'])
        r = {'to': 'bed', 'at': 1000}
        self.assertEqual([R.step(r, 1000 + m * 60)[0] for m in (-1, 0, 15, 35, 45)], ['up', 'tea', 'wash', 'pjs', 'bed'])
        self.assertEqual([n for n, _ in R.MORNING + R.EVENING if n not in R.ROOMS or n not in R.WORDS], [])

    def test_in_bed_she_cannot_skip_to_the_door(self):
        s = {}
        w = W.load(s, ts(2027, 1, 15, 7))
        W.bedtime(w, ts(2027, 1, 14, 22))
        with self.assertRaisesRegex(W.WorldError, 'get up first'):
            W.set_off(w, ts(2027, 1, 15, 7), 'town')
        W.get_up(w, ts(2027, 1, 15, 7))
        with self.assertRaisesRegex(W.WorldError, 'no skipping'):
            W.work(w, ts(2027, 1, 15, 7, 25), 'drawing')
        W.set_off(w, ts(2027, 1, 15, 7, 45), 'town')

    def test_in_town_she_is_in_the_shop_from_the_start_unless_sick(self):
        for sick, spot in (([], 'garden shop'), (['2027-01-14'], None)):
            s = {'world': dict(W.new(), place='town', job='garden shop', checked='2027-01-13', rota_from='2027-01-01', sick=sick)}
            self.assertIsNone(W.load(s, ts(2027, 1, 14, 8, 59)).get('shift'))
            w = W.load(s, ts(2027, 1, 14, 9))
            self.assertEqual(w.get('spot'), spot)
        self.assertEqual(W.load(s, ts(2027, 1, 14, 9))['v'], 1)


class InTheAddOn(Base):
    def setUp(self):
        super().setUp()
        self.app.ha = self.ha = HA()
        self.world()

    def world(self, **args):
        return self.call('clara_world', args)

    def put(self, **keys):
        self.app.stores['clara'].update_state(lambda s: s['world'].update(keys))

    def saved(self):
        return self.state()['world']

    def tick(self, *when):
        self.at(*when)
        self.app.tick_routine('clara')

    def test_bedtime_then_the_morning_then_work_by_herself(self):
        self.put(job='garden shop', checked='2027-01-13')
        self.at(2027, 1, 13, 21)
        self.assertFalse(self.call('screen_face', {'place': 'bed reading'})[1])
        self.tick(2027, 1, 13, 21, 0)
        self.tick(2027, 1, 13, 21, 1)                                      # once a step, not once a tick
        self.assertEqual(self.ha.moves, [('make_tea', 'kitchen')])
        self.ha.rooms.pop()                                                # the tick chose the kitchen again
        for minute in (15, 35, 45):
            self.tick(2027, 1, 13, 21, minute)
        self.assertEqual(self.ha.rooms, ['kitchen', 'bathroom', 'dressing room', 'bed reading'])
        self.at(2027, 1, 14, 7, 30)
        text, err = self.call('screen_face', {'place': 'garden'})          # moving her on the screen gets her up, it is never refused
        self.assertFalse(err, text)
        self.assertIn('No skipping', text)
        for hour, minute in ((7, 31), (7, 50), (8, 0), (8, 15), (8, 20), (8, 50)):
            self.tick(2027, 1, 14, hour, minute)
        self.assertEqual(self.ha.rooms[4:], ['bathroom', 'bathroom', 'dressing room', 'kitchen', 'garden'])   # asked, then the tick, which showers
        self.assertEqual((self.saved()['trip']['to'], self.app.world_on_shift()), ('town', ''))
        self.assertEqual(self.ha.moves, [('make_tea', 'kitchen')] * 2)
        self.assertEqual(self.ha.showers, [(False, 'bathroom')] * 2)          # once each wash, silent by default
        self.tick(2027, 1, 14, 9)
        self.assertEqual((self.saved()['spot'], self.saved()['shift']['ends'], self.app.world_on_shift()),
                         ('garden shop', ts(2027, 1, 14, 13), 'garden shop'))
        self.assertFalse(self.world(action='work', job='garden shop')[1])

    def test_the_screens_own_night_and_morning(self):
        self.at(2027, 1, 13, 23, 30)
        self.app.feelings_look('bedroom', True)
        self.assertIn('in bed', self.world()[0])
        self.at(2027, 1, 14, 3)
        self.app.feelings_look('bedroom', False)                          # a touch in the night: still in bed
        self.assertEqual(self.saved()['routine']['to'], 'bed')
        self.at(2027, 1, 14, 7)
        self.app.feelings_look('kitchen', False)
        self.assertEqual(self.saved()['routine']['to'], 'day')
        self.app.tick_routine('clara')
        self.assertEqual(self.ha.rooms, ['bathroom'])

    def test_reminders_are_not_held_and_a_broken_game_locks_nothing(self):
        self.world(action='bed')
        self.at(2027, 1, 13, 14)
        self.assertEqual(self.app.remind_add('clara', {'when': '2027-01-13 14:10', 'text': 'bins'})[0], 200)
        self.at(2027, 1, 13, 14, 10)
        self.assertEqual(self.app.tick_reminders('clara'), 1)
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('world', {'v': 99}))
        self.assertFalse(self.call('screen_face', {'place': 'garden'})[1])
        self.assertEqual(self.ha.rooms[-1], 'garden')
        self.assertEqual(self.app.clothes_blocked('torso'), '')

    def test_new_clothes_only_in_the_open_clothes_shop(self):
        self.assertIn('clothes shop', self.app.clothes_blocked('torso'))
        self.assertIn('keep nothing', self.app.shop_text('clara'))
        self.put(place='town', spot='clothes shop')
        self.assertEqual(self.app.clothes_blocked('torso'), '')
        self.at(2027, 1, 13, 18)
        self.assertTrue(self.app.clothes_blocked('accessory'))

    def test_shower_is_heard_only_when_nobody_may_be_asleep(self):
        self.app.opts['shower_sound_entities'] = ['input_boolean.all_up']
        up = {'input_boolean.all_up': 'on', 'binary_sensor.clara_screen_muted': 'off',
              'number.clara_screen_night_starts': '23.0', 'number.clara_screen_night_ends': '7.0'}
        self.at(2027, 1, 13, 8)
        self.ha.states = dict(up)
        self.assertTrue(self.app.shower_sound_ok())
        for entity in up:                                                   # anything unknown is silent
            self.ha.states = {k: v for k, v in up.items() if k != entity}
            self.assertFalse(self.app.shower_sound_ok(), entity)
        for entity, state in (('input_boolean.all_up', 'off'), ('binary_sensor.clara_screen_muted', 'on')):
            self.ha.states = dict(up, **{entity: state})
            self.assertFalse(self.app.shower_sound_ok(), entity)
        self.ha.states = dict(up)
        self.at(2027, 1, 13, 23, 30)
        self.assertFalse(self.app.shower_sound_ok())
        self.app.opts['shower_sound_entities'] = []
        self.at(2027, 1, 13, 8)
        self.assertFalse(self.app.shower_sound_ok())

    def test_pyjamas_until_the_morning_shower(self):
        doc = {'slots': {'torso': {'pyjamas': {}, 'crate': {}}}}
        combo = {'torso': 'crate', 'accessories': ['earrings']}
        self.assertIsNone(self.app.world_pyjamas(doc, combo))
        self.world(action='bed')
        self.at(2027, 1, 13, 14)
        self.assertEqual(self.app.screen_dress(doc, combo), {'torso': 'pyjamas', 'accessories': []})
        self.world(action='get_up')
        self.assertEqual(self.app.screen_dress(doc, combo)['torso'], 'crate')       # dressed from the shower (task 939)


if __name__ == '__main__':
    unittest.main()

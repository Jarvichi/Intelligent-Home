"""Task 941: the other assistants live in the town: R1 a house each, R2 where they are, R3 phones, R4 diaries, R5 they tell their
own person, R6 houses get messy and are tidied. No model calls anywhere."""
import datetime, json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import journey; journey.INSTANT = True     # this file is about something else: no walking, waiting or busy time (test_journey.py)
sys.path.insert(0, os.path.dirname(__file__))
import mcp_toolbox as M
import neighbours as N
import place_picture as pic
import town
import world as W
from main import Assistant, load_options
from test_character import PNG
from test_outfit import Base, Fake, UTC, ts, wardrobe

CHATS = ('clara', 'claire', 'rob', 'hearth_andrew', 'hearth_rob')
NAMES = {'claire': 'Pip', 'rob': 'Sprocket', 'hearth_andrew': 'Hearth'}


class Chat(Fake):
    def __init__(self):
        super().__init__()
        self.sent, self.down = [], False

    def send(self, channel, text, reply_to=None):
        if self.down:
            raise OSError('down')
        self.sent.append(text)
        return True


class Town(Base):
    def make(self, **extra):
        path = os.path.join(self.tmp.name, 'options.json')
        pers = [{'key': k, 'bot_token': 't', 'user_id': str(i), 'live': True} for i, k in enumerate(CHATS, 1)]
        with open(path, 'w') as f:
            json.dump(dict({'mode': 'live', 'timezone': 'UTC', 'api_token': 'api', 'screen_token': 'scr', 'personas': pers}, **extra), f)
        opts, _ = load_options(path)
        a = Assistant(opts, self.tmp.name, lambda *x: None, clock=lambda: self.t[0], tz=UTC, rng=lambda: 0.0)
        a.discord = {k: Chat() for k in CHATS}
        a.usage_out = lambda: (False, None)
        a.character.renderer = lambda **kw: PNG
        a.toolbox = M.Toolbox(a, 0)
        for k, name in NAMES.items():
            a.stores[k].merge_profile({'name': name})
        return a

    def setUp(self):
        super().setUp()
        self.at(2027, 1, 13, 12, 30)                       # a Wednesday, after the standing entries

    def sent(self, key):
        return self.app.discord[key].sent

    def clara(self, **args):
        return self.call('clara_world', args)[0]

    def tool(self, key, **args):
        r = self.app.toolbox.call(key, 'town_phone', args)
        return ' '.join(c.get('text', '') for c in r['content']), r['isError']

    def diary(self, key):
        return N.entries(key, self.app.town_diary()['plans'], self.app.her_plans())

    def now_at(self, key):
        return self.app.whereabouts()[key]['place']

    def in_town(self):
        self.app._world(lambda w, now: w.update(place='town', job=None, spot=None))

    def pass_time(self, minutes):
        self.t[0] += minutes * 60
        self.app.tick_neighbours('claire')


class Houses(Town):
    """R1."""

    def test_each_has_a_house_with_pictures_that_can_be_visited(self):
        self.assertEqual(self.app.neighbours_here(), ['hearth', 'claire', 'rob'])
        self.assertEqual(len(set(N.HOUSES.values())), 3)
        for key, house in N.HOUSES.items():
            slug = house.replace(' ', '-')
            for end in N.MESS_ENDS:
                self.assertTrue(pic.png(slug + end + '.png'), slug + end)
                self.assertTrue(pic.png('%s%s-w21-c%02d0000.png' % (slug, end, N.NUMBERS[key])), slug + end)
        self.in_town()
        said = self.clara(action='visit', place='rose cottage')
        self.assertIn('Pip lives here', said)
        self.assertTrue(self.app.world_place().startswith('rose-cottage'))
        self.clara()                                      # still there: her own tidying of places leaves it
        self.assertEqual(self.state()['world']['spot'], 'rose cottage')

    def test_who_is_in_is_drawn_and_named(self):
        self.in_town()
        self.at(2027, 1, 13, 23, 0)                       # asleep at home
        said = self.clara(action='visit', place='mill cottage')
        self.assertIn('Sprocket is in', said)
        self.assertIn('-c%02d' % N.NUMBERS['rob'], self.app.world_place())
        self.assertIn('Here with you (your game): Sprocket', self.app.world_line('clara'))

    def test_switched_off(self):
        self.app = self.make(town_neighbours=False)
        self.assertEqual(self.app.neighbours_here(), [])
        self.in_town()
        self.assertIn('there is', self.clara(action='visit', place='rose cottage'))
        self.assertNotIn('neighbours', json.loads(self.clara()))


class Where(Town):
    """R2."""

    def test_it_changes_with_the_clock_and_is_saved(self):
        seen = {k: set() for k in N.KEYS}
        for _ in range(14 * 24):
            self.pass_time(60)
            saved = self.app.adb.read_doc('town', N.WHERE)
            for k, v in self.app.whereabouts().items():
                seen[k].add(v['place'])
                self.assertEqual(saved[k]['place'], v['place'])
        for k in N.KEYS:
            self.assertGreater(len(seen[k]), 3, k)
            self.assertIn(N.HOUSES[k], seen[k])
        self.at(2027, 2, 1, 3, 0)
        self.assertEqual({k: v['place'] for k, v in self.app.whereabouts().items()}, N.HOUSES)

    def test_clara_sees_where_they_are(self):
        self.at(2027, 1, 13, 10, 30)                      # Hearth's reading hour, Rob's assistant at the garage
        rows = json.loads(self.clara())['neighbours']
        self.assertIn('at the library', rows['Hearth'])
        self.assertIn('Lantern Cottage', rows['Hearth'])
        self.assertIn('at the garage', rows['Sprocket'])
        self.assertIn('now at the library', self.clara(action='phone_book'))
        self.assertLess(len(json.dumps(rows)), 300)


class Calls(Town):
    """R3."""

    def test_one_neighbour_rings_another_and_it_is_in_both_diaries(self):
        self.assertIn('They say:', self.app.ring('rob', 'Pip'))
        said = self.app.ring('rob', 'pip', 'tea', '15:00')
        self.assertIn('both diaries', said)
        for k in ('rob', 'claire'):
            self.assertEqual([(e['what'], e['place']) for e in self.diary(k)], [('tea', 'mill cottage')])
        self.assertEqual(self.diary('hearth'), [])
        self.assertEqual([(c['by'], c['to'], c['invited']) for c in self.app.town_diary()['calls']], [('rob', 'claire', False), ('rob', 'claire', True)])

    def test_all_of_them_can_ring_all_of_them(self):
        for a in N.KEYS:
            for b in N.KEYS + ('clara',):
                if a != b:
                    self.assertIn('They say:', self.app.ring(a, b))
        for k, name in (('hearth', 'Hearth'), ('claire', 'Pip'), ('rob', 'Sprocket')):
            self.assertIn(name, self.clara(action='call', who=name))

    def test_a_neighbour_rings_clara(self):
        self.app._world(lambda w, now: w.update(job=None))
        self.assertIn('both diaries', self.app.ring('claire', 'Clara', 'coffee', '16:00'))
        plan = self.state()['world']['plans'][-1]
        self.assertEqual((plan['place'], plan['who']), ('rose cottage', [[N.NUMBERS['claire'], 'Pip']]))

    def test_the_tool_only_for_chats_that_share_the_town(self):
        names = lambda key: [t['name'] for t in M.tools_for(key, self.app.opts)]
        for key in CHATS:
            self.assertNotIn('town_phone', names(key), key)
        self.assertIn('not available', self.tool('rob')[0])
        self.app = self.make(town_share=['clara', 'claire', 'hearth_rob'])
        self.assertIn('town_phone', names('claire'))
        self.assertIn('town_phone', names('hearth_rob'))
        for key in ('clara', 'rob', 'hearth_andrew'):
            self.assertNotIn('town_phone', names(key), key)
        got = json.loads(self.tool('claire')[0])
        self.assertEqual(got['you live at'], 'Rose Cottage')
        said, err = self.tool('claire', action='call', who='Sprocket', invite='drinks', at='18:00', place='pub')
        self.assertFalse(err, said)
        self.assertIn('called it off', self.tool('claire', action='cancel', who='Sprocket')[0])


class Diaries(Town):
    """R4."""

    def test_clashes_are_refused_both_ways(self):
        self.app._world(lambda w, now: w.update(job=None))
        self.app.ring('rob', 'Pip', 'tea', '15:00')
        said = self.clara(action='call', who='Pip', invite='coffee', at='15:30')
        self.assertIn('Nothing is arranged', said)
        self.assertIn('I have something arranged', said)
        said, err = '', None
        with self.assertRaises(N.CallError):
            self.app.ring('claire', 'Hearth', 'tea', '15:30')          # her own diary is full
        self.assertIn('Nothing is arranged', self.app.ring('hearth', 'Sprocket', 'tea', '15:30'))

    def test_the_weekly_entry_is_kept(self):
        self.app._world(lambda w, now: w.update(job=None))
        said = self.clara(action='call', who='Hearth', invite='coffee', at='2027-01-15 11:00', place='cafe')       # a Friday
        self.assertIn('reading hour', said)
        self.assertIn('Arranged', self.clara(action='call', who='Hearth', invite='meet', at='2027-01-15 11:00', place='library'))

    def test_they_are_where_the_diary_says_at_that_time(self):
        self.app._world(lambda w, now: w.update(job=None))
        self.app.ring('rob', 'Pip', 'tea', '15:00')
        self.assertIn('Arranged', self.clara(action='call', who='Hearth', invite='meet', at='19:00', place='lantern cottage'))
        self.at(2027, 1, 13, 15, 10)
        self.assertEqual((self.now_at('claire'), self.now_at('rob')), ('mill cottage', 'mill cottage'))
        self.at(2027, 1, 13, 19, 10)
        self.assertEqual(self.now_at('hearth'), 'lantern cottage')

    def test_she_goes_to_their_house_and_they_are_there(self):
        self.app._world(lambda w, now: w.update(job=None))
        self.assertIn('Arranged', self.clara(action='call', who='Pip', invite='tea', at='14:00', place='rose cottage'))
        for minute in range(0, 120, 5):
            self.at(2027, 1, 13, 13, 0)
            self.t[0] += minute * 60
            self.app._world(lambda w, now: None)
        self.at(2027, 1, 13, 14, 5)
        w = self.state()['world']
        self.assertEqual((w['spot'], w['plans'][-1]['state'], self.now_at('claire')), ('rose cottage', 'on', 'rose cottage'))
        self.assertIn('-c%02d' % N.NUMBERS['claire'], self.app.world_place())

    def test_some_mornings_one_rings_another_by_itself_once(self):
        arranged = []
        for day in range(1, 29):
            self.at(2027, 2, day, 9, 30)
            self.app.tick_neighbours('claire')
            before = len(self.app.town_diary()['plans'])
            self.app.tick_neighbours('rob')
            self.assertEqual(len(self.app.town_diary()['plans']), before)
            arranged += [p for p in self.app.town_diary()['plans'] if p not in arranged]
        self.assertGreater(len(arranged), 3)
        self.assertLess(len(arranged), 20)


class Telling(Town):
    """R5."""

    def arrange(self):
        self.app.ring('rob', 'Pip', 'tea', '18:00')

    def test_each_tells_only_its_own_person_once_and_in_one_message(self):
        self.app._world(lambda w, now: w.update(job=None))
        self.arrange()
        self.clara(action='call', who='Pip', invite='coffee', at='2027-01-14 16:00')
        self.app.tick_neighbours('claire')
        self.assertEqual(self.sent('claire'), [])           # waits, so that several go together
        self.pass_time(15)
        self.assertEqual(len(self.sent('claire')), 1)
        text = self.sent('claire')[0]
        for word in ('tea with Sprocket', 'coffee with Clara', 'Mill Cottage'):
            self.assertIn(word, text)
        self.assertNotIn("Clara's", text.replace("round at Clara's", ''))
        self.assertEqual([self.sent(k) for k in ('rob', 'hearth_andrew', 'hearth_rob', 'clara')], [[], [], [], []])
        self.app.tick_neighbours('rob')
        self.assertIn('tea with Pip', self.sent('rob')[0])
        self.assertNotIn('coffee', self.sent('rob')[0])
        self.pass_time(180)
        self.assertEqual(len(self.sent('claire')), 1)

    def test_hearth_tells_only_the_owner_and_a_cancellation_is_told(self):
        self.app.ring('hearth', 'Pip', 'drinks', '18:00')
        self.pass_time(15)
        self.app.tick_neighbours('hearth_andrew')
        self.app.tick_neighbours('hearth_rob')
        self.assertEqual((len(self.sent('hearth_andrew')), self.sent('hearth_rob')), (1, []))
        self.app.call_off('hearth', 'Pip')
        self.t[0] += N.GAP_S
        self.app.tick_neighbours('hearth_andrew')
        self.assertIn('Called off', self.sent('hearth_andrew')[-1])

    def test_quiet_hours_cap_off_switch_dry_and_a_failed_send(self):
        self.app.cfg['claire'].update(quiet_start='12:00', quiet_end='14:00')
        self.arrange()
        self.pass_time(15)
        self.assertEqual(self.sent('claire'), [])
        self.at(2027, 1, 13, 14, 5)
        self.app.discord['claire'].down = True
        self.app.tick_neighbours('claire')
        self.app.discord['claire'].down = False
        self.app.tick_neighbours('claire')
        self.assertEqual(self.sent('claire'), [])           # not retried at once
        self.t[0] += N.GAP_S
        self.app.tick_neighbours('claire')
        self.assertEqual(len(self.sent('claire')), 1)
        for option in ({'town_tell': []}, {'mode': 'dry'}, {'clara_world': False}):
            self.app = self.make(**option)
            self.app.adb.write_doc('town', N.TOLD, {})
            self.app.tick_neighbours('claire')
            self.assertEqual(self.sent('claire'), [], option)
        self.app = self.make()
        self.app.adb.write_doc('town', N.TOLD, {'claire': {'day': [self.app._day(), N.A_DAY]}})
        self.app.tick_neighbours('claire')
        self.assertEqual(self.sent('claire'), [])

    def test_the_chat_gets_one_line_and_work_turns_none(self):
        self.assertEqual(self.app.world_line('claire'), '')
        self.arrange()
        self.pass_time(15)
        line = self.app.world_line('claire')
        self.assertIn('tea with Sprocket', line)
        self.assertNotIn('\n', line)
        self.assertLessEqual(len(line), town.LINE_MAX)
        self.assertNotIn('Clara', line)
        self.assertEqual(self.app.world_line('hearth_rob'), '')


class Mess(Town):
    """R6."""

    def test_houses_get_messy_and_are_tidied_when_they_are_in(self):
        self.app.tick_neighbours('claire')
        self.app.adb.write_doc('town', N.MESS, {k: {'since': self.t[0] - N.MESSY_S, 'until': 0} for k in N.KEYS})
        self.assertEqual([self.app.house_mess(k) for k in N.KEYS], [2, 2, 2])
        self.assertIn('(messy)', json.loads(self.clara())['neighbours']['Pip'])
        self.in_town()
        self.assertIn('It is messy in there', self.clara(action='visit', place='rose cottage'))
        self.assertTrue(self.app.world_place().startswith('rose-cottage-messy'))
        tidying = set()
        for _ in range(7 * 24 * 4):
            self.pass_time(15)
            here = self.app.whereabouts()
            for k, v in here.items():
                if v['doing'] == 'tidying up':
                    tidying.add(k)
                    self.assertEqual(v['place'], N.HOUSES[k])
        self.assertEqual(tidying, set(N.KEYS))
        self.assertTrue(all(self.app.house_mess(k) < 2 for k in N.KEYS))

    def test_it_builds_up_by_itself(self):
        now = self.t[0]
        self.assertEqual([N.mess_level({'since': now - d * 86400}, now) for d in (0, 1, 3, 5)], [0, 0, 1, 2])


if __name__ == '__main__':
    unittest.main()

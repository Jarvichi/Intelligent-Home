"""Task 941 stage 1: the town never delays or blocks a reminder, check-in, reply or tool; it fails open; game turns have their own lane."""
import json, os, sys, threading, time, unittest, urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import mcp_toolbox as M
import town
import world as W
from main import make_handler
from test_outfit import Base, ts

SHOWN = ('tick_neighbours', 'whereabouts', 'tick_avatar', 'tick_outfit', 'tick_routine', 'tick_garden', 'tick_parcels', 'tick_decor', 'tick_party', 'world_line', '_world')
OFF = {'town_share': []}


class HA:
    def __init__(self):
        self.calls = []

    def call_service(self, *a):
        self.calls.append(a)

    def state(self, *a):
        return None

    def calendar_events(self, *a, **kw):
        return []


class Town(Base):
    def make(self, **extra):
        a = super().make(**extra)
        a.ha = HA()
        a.usage_out = lambda: (False, None)
        a.discord['clara'].messages_after = lambda *x, **k: []
        a.discord['clara'].send = lambda *x, **k: 'sent-1'
        a.poll_due = lambda key: False
        return a

    def fresh(self, broken=False, **extra):
        self.app = self.make(**extra)
        if broken:
            def boom(*a, **kw):
                raise RuntimeError('town broke')
            for name in SHOWN:
                setattr(self.app, name, boom)
        return self.app

    def events(self, key='clara'):
        return self.app.stores[key].read_inbox(0, 100)

    def claim(self):
        return self.app.work.claim('clara', {'holder': 'main'})[1].get('work')

    def town_claim(self):
        return self.app.work.town_claim('clara', {'holder': 'lane'})[1].get('work')

    def done(self, work, lane=False):
        fn = self.app.work.town_result if lane else self.app.work.result
        self.assertEqual(fn('clara', {'id': work['id'], 'ok': True})[0], 200)

    def add(self, type='message', **kw):
        return self.app.stores['clara'].append_event(dict({'type': type}, **kw))

    def due(self):
        """A reminder that is due on the next tick."""
        self.t[0] += 60
        when = self.app.now().strftime('%Y-%m-%d %H:%M')
        self.t[0] -= 60
        code, got = self.app.remind_add('clara', {'when': when, 'text': 'bins out'})
        self.assertEqual(code, 200, got)
        self.t[0] += 60

    def reminders(self):
        return [e for e in self.events() if e.get('type') == 'reminder_due' and e.get('source') not in town.GAME_SOURCES]

    def prompt_for(self, *events):
        """The whole prompt of one claimed turn made of these events."""
        self.claim()                                        # starts or skips the cursor
        st = self.app.work.state('clara'); st.pop('inflight', None); self.app.work.save('clara', st)
        for e in events:
            self.add(**e)
        w = self.claim()
        self.done(w)
        return w['prompt'], w['allowed_tools']


class FailOpen(Town):
    def test_reminders_replies_and_tools_are_the_same_with_the_town_off_on_and_broken(self):
        seen = []
        for broken, extra in ((False, {}), (False, OFF), (True, {})):
            self.tmp.cleanup(); os.makedirs(self.av)
            self.at(2027, 1, 13, 12)
            self.app = self.fresh(broken, **extra)
            self.claim()
            self.due()
            self.app.tick('clara')
            self.app.town.wait('clara')
            self.assertEqual(len(self.reminders()), 1)
            code, got = self.app.reply('clara', {'text': 'hello'})
            seen.append((self.reminders()[0]['suggested_text'], code, got.get('sent'), sorted(t['name'] for t in M.tools_for('clara'))))
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(seen[0], seen[2])

    def test_a_corrupt_town_and_a_hanging_tick_do_not_hold_a_reminder(self):
        self.claim()
        self.app.stores['clara'].update_state(lambda s: s.update(world={'v': 1, 'junk': True}, feelings={'cold_from': 'x'}))
        release = threading.Event(); self.addCleanup(release.set)
        self.app.tick_outfit = lambda key: release.wait(60)
        self.app.town.timeout = 0.2
        self.due()
        start = time.time()
        self.app.tick('clara')
        self.assertLess(time.time() - start, 5)
        self.assertEqual(len(self.reminders()), 1)          # on that same tick
        self.assertIn('bins out', self.claim()['prompt'])
        self.app.town.wait('clara')

    def test_three_failures_switch_a_tick_off_for_an_hour_and_a_hung_one_is_not_started_again(self):
        ran, logs = [], []
        self.app.log = lambda *x: logs.append(' '.join(map(str, x)))

        def bad(key):
            ran.append(1)
            raise RuntimeError('x')
        self.app.tick_garden = bad
        for _ in range(5):
            self.app.town.run('clara')
        self.assertEqual(len(ran), 3)
        self.assertEqual(sum('off for an hour' in x for x in logs), 1)
        self.t[0] += town.OFF_S + 1
        self.app.town.run('clara')
        self.assertEqual(len(ran), 4)
        release, hung, after = threading.Event(), [], []
        self.addCleanup(release.set)
        self.app.town.timeout = 0.05
        self.app.tick_outfit = lambda key: (hung.append(1), release.wait(60))
        self.app.tick_decor = lambda key: after.append(1)
        self.app.town.run('clara'); self.app.town.run('clara')
        self.assertEqual((len(hung), len(after)), (1, 2))


class Prompts(Town):
    WORK = ({'type': 'reminder_due', 'source': 'reminder', 'suggested_text': 'bins'}, {'type': 'checkin_due', 'slot': '12:00'},
            {'type': 'reminder_due', 'source': 'jobs', 'suggested_text': 'task'}, {'type': 'from_persona', 'from': 'rob', 'text': 'pass it on'})

    def away(self):
        self.app._world(lambda w, now: W.set_off(w, now, 'town', 'bus'))

    def both(self, *events):
        got = []
        for extra in ({}, OFF):
            self.tmp.cleanup(); os.makedirs(self.av)
            self.app = self.fresh(**extra)
            self.away()
            got.append(self.prompt_for(*events))
        return got

    def test_work_turns_are_byte_identical_with_the_town_on_and_off(self):
        for e in self.WORK:
            on, off = self.both(e)
            self.assertEqual(on, off, e)

    def test_a_chat_turn_grows_by_one_capped_line(self):
        (on, _), (off, _) = self.both({'type': 'message', 'text': 'hi', 'msg_id': '1'})
        extra = [x for x in on.split('\n') if x not in off.split('\n')]
        self.assertEqual(len(extra), 1)
        self.assertIn('YOUR WORLD', extra[0])
        self.assertLessEqual(len(extra[0]), town.LINE_MAX + 2)
        long = town.line('A sentence.\nAnother one. ' * 200)
        self.assertLessEqual(len(long), town.LINE_MAX)
        self.assertNotIn('\n', long)


class Lane(Town):
    def setUp(self):
        super().setUp()
        self.claim()

    def test_a_game_turn_is_never_in_the_reply_queue(self):
        self.assertTrue(self.app.shop_queue('clara'))
        self.add('reminder_due', source='garden', suggested_text='water')
        self.assertIsNone(self.claim())
        self.add(text='hi', msg_id='5')
        w = self.claim()
        self.assertIn('hi', w['prompt'])
        self.assertNotIn('shopping', w['prompt'])
        self.assertNotIn('water', w['prompt'])
        self.done(w)
        self.assertIsNone(self.claim())

    def test_a_message_during_a_town_turn_is_answered_without_waiting(self):
        self.app.shop_queue('clara')
        game = self.town_claim()
        self.assertIn('selfdone', game['prompt'])
        self.assertNotIn('mcp__ih__lights_set', game['allowed_tools'])
        self.assertIsNone(self.town_claim())                 # still running
        self.add(text='are you there', msg_id='6')
        w = self.claim()                                     # not finished, and the reply is claimed all the same
        self.assertIn('are you there', w['prompt'])
        self.done(w)
        self.done(game, lane=True)
        self.assertIsNone(self.town_claim())

    def test_game_turns_run_one_at_a_time_in_order_and_old_or_quiet_ones_do_not(self):
        self.add('reminder_due', source='garden', suggested_text='water')
        self.add('reminder_due', source='decor', suggested_text='tinsel')
        self.at(2027, 1, 13, 23)
        self.assertIsNone(self.town_claim())                 # quiet hours
        self.at(2027, 1, 13, 13)
        for word in ('water', 'tinsel'):
            w = self.town_claim()
            self.assertIn(word, w['prompt'])
            self.done(w, lane=True)
        self.add('reminder_due', source='garden', suggested_text='stale')
        self.t[0] += town.EVENT_MAX_AGE_S + 60
        self.assertIsNone(self.town_claim())

    def test_the_lane_is_served_over_http_under_its_own_key(self):
        srv = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)

        def call(method, path, body=None):
            req = urllib.request.Request('http://127.0.0.1:%d%s' % (srv.server_port, path), method=method,
                                         data=json.dumps(body).encode() if body is not None else None, headers={'Authorization': 'Bearer api'})
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read())
        self.add('reminder_due', source='garden', suggested_text='water')
        self.assertEqual(call('GET', '/persona/clara_town/mcp_config')['path'], '/mcp/clara')
        w = call('POST', '/persona/clara_town/work/claim', {'holder': 'h'})['work']
        self.assertTrue(call('POST', '/persona/clara_town/work/result', {'id': w['id'], 'ok': True})['ok'])


class Switches(Town):
    def test_off_mid_journey_stops_tools_lines_ticks_and_pictures_at_once(self):
        self.app._world(lambda w, now: W.set_off(w, now, 'town', 'bus'))
        saved = self.state()['world']
        self.assertTrue(self.app.world_line('clara'))
        self.app.opts['town_share'] = []
        self.assertFalse(self.app.world_on())
        self.assertIn('switched off', self.call('clara_world', {})[0])
        self.assertEqual(self.app.world_line('clara'), '')
        self.assertFalse(self.app.world_place())
        self.app.tick_routine('clara'); self.app.tick_parcels('clara')
        self.assertEqual((self.app.ha.calls, self.state()['world']), ([], saved))

    def test_defaults_and_empty_lists(self):
        self.assertEqual((self.app.opts['town_residents'], self.app.opts['town_share']), (['clara'], ['clara']))
        self.assertFalse(town.shared(self.app.opts, 'rob'))
        self.assertFalse(self.fresh(town_residents=[]).world_on())
        self.assertTrue(town.shared({'town_residents': ['hearth'], 'town_share': ['hearth_rob']}, 'hearth_rob'))

    def test_a_neighbour_changes_neither_her_state_nor_any_entity(self):
        with self.assertRaises(W.WorldError):
            self.fresh(town_neighbours=False)._world(lambda w, now: None, who='rob')       # switched off: nobody else lives there
        self.fresh(town_residents=['clara', 'rob'], town_share=['clara', 'rob'])
        self.app._world(lambda w, now: None)
        before = self.state()['world']
        self.app._world(lambda w, now: W.set_off(w, now, 'town', 'bus'), who='rob')
        self.app.tick_routine('rob')
        self.assertEqual(self.state()['world'], before)
        self.assertNotIn('world', self.app.stores['rob'].state())
        self.assertTrue(self.app.adb.read_doc('rob', W.TOWN_DOC)['world']['trip'])
        self.assertEqual(self.app.ha.calls, [])


if __name__ == '__main__':
    unittest.main()

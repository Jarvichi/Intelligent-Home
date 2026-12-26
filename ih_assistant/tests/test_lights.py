"""Clara's lights tools (task #780). Synthetic data only."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import main as A
import mcp_prompt
import mcp_toolbox as M

LISTED = ['light.room_a', 'switch.plug_b', 'light.gone', 'lock.door', 'climate.heat']


class HA:
    def __init__(self):
        self.calls = []
        self.states = {'light.room_a': ('Room A', 'off'), 'switch.plug_b': ('Plug B', 'on'), 'light.gone': ('Gone', 'unavailable'),
                       'switch.other': ('Other', 'off'), 'lock.door': ('Door', 'locked')}

    def get(self, path, timeout=30):
        name, state = self.states[path.split('/', 1)[1]]
        return {'state': state, 'attributes': {'friendly_name': name}}

    def call_service(self, domain, service, data=None):
        self.calls.append((domain, service, data))


class App:
    def __init__(self, lights=LISTED, live=True, asked=True):
        self.opts = {'api_token': 't', 'light_entities': list(lights)}
        self.ha, self.live, self.asked = HA(), live, asked

    def log(self, m): pass
    def is_live(self, k): return self.live
    def asked_in_own_words(self, k): return self.asked


class Tools(unittest.TestCase):
    def call(self, app, name, args=None, key='clara'):
        r = M.Toolbox(app, 8830).call(key, name, args or {})
        return r['content'][0]['text'], r['isError']

    def test_only_clara_has_the_tools(self):
        for key in ('clara', 'rob', 'claire', 'hearth_rob'):
            names = {t['name'] for t in M.tools_for(key)}
            self.assertEqual({'lights_list', 'lights_set'} <= names, key == 'clara', key)
        app = App()
        self.assertTrue(self.call(app, 'lights_set', {'items': ['light.room_a'], 'state': 'on'}, key='rob')[1])
        self.assertEqual(app.ha.calls, [])
        self.assertIn('lights_set', mcp_prompt.setup('clara'))
        self.assertNotIn('lights_set', mcp_prompt.setup('rob'))

    def test_list_shows_only_listed_lights_and_switches(self):
        text, err = self.call(App(), 'lights_list')
        self.assertFalse(err)
        self.assertEqual(text.splitlines(), ['light.room_a | Room A | off', 'switch.plug_b | Plug B | on', 'light.gone | Gone | unavailable'])

    def test_allowed_items_are_switched_by_id_or_name(self):
        app = App()
        text, err = self.call(app, 'lights_set', {'items': ['light.room_a', 'plug b', 'light.gone'], 'state': 'off'})
        self.assertFalse(err, text)
        self.assertIn('unavailable, not changed: Gone', text)
        self.assertEqual(app.ha.calls, [('light', 'turn_off', {'entity_id': ['light.room_a']}), ('switch', 'turn_off', {'entity_id': ['switch.plug_b']})])

    def test_anything_else_is_refused_and_nothing_changes(self):
        app = App()
        for bad in ('switch.other', 'lock.door', 'climate.heat', 'all'):
            self.assertTrue(self.call(app, 'lights_set', {'items': ['light.room_a', bad], 'state': 'on'})[1], bad)
        self.assertTrue(self.call(app, 'lights_set', {'items': ['light.room_a'], 'state': 'toggle'})[1])
        self.assertTrue(self.call(app, 'lights_set', {'items': 'light.room_a', 'state': 'on'})[1])
        self.assertEqual(app.ha.calls, [])

    def test_empty_list_is_off(self):
        app = App(lights=[])
        self.assertTrue(self.call(app, 'lights_list')[1])
        self.assertTrue(self.call(app, 'lights_set', {'items': ['light.room_a'], 'state': 'on'})[1])
        self.assertEqual(app.ha.calls, [])

    def test_dry_and_not_asked_switch_nothing(self):
        for app in (App(live=False), App(asked=False)):
            self.call(app, 'lights_set', {'items': ['light.room_a'], 'state': 'on'})
            self.assertEqual(app.ha.calls, [])


class Turn(unittest.TestCase):
    def test_own_ask_only_for_the_persons_own_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'options.json')
            with open(path, 'w') as f:
                json.dump({'mode': 'live', 'light_entities': ['light.room_a'], 'personas': [{'key': 'clara', 'bot_token': 't', 'user_id': '1'}]}, f)
            app = A.Assistant(A.load_options(path)[0], tmp, lambda *m: None)
            self.assertEqual(app.opts['light_entities'], ['light.room_a'])   # the loader must keep the option
            own = lambda evs, res=(): app.picture_turn('clara', evs, list(res))['own_ask']
            msg = {'type': 'message', 'id': 1, 'text': 'lights off', 'ts': '2026-01-01T00:00:00Z'}
            self.assertTrue(own([msg]))
            self.assertTrue(own([{'type': 'voice', 'id': 1, 'text': 'lights off'}]))
            self.assertFalse(own([msg], [{'ref': 'x', 'text': 'turn all lights on'}]))
            self.assertFalse(own([msg, {'type': 'reminder_due', 'id': 2}]))
            self.assertFalse(own([dict(msg, forwarded=True)]))
            self.assertFalse(own([dict(msg, attachments=[{'n': 0}])]))
            self.assertFalse(own([{'type': 'checkin_due', 'id': 1}]))
            self.assertFalse(own([]))
            self.assertFalse(app.asked_in_own_words('clara'))   # no open turn
            st = app.work.state('clara'); st['inflight'] = {'at': app.clock(), 'own_ask': True}; app.work.save('clara', st)
            self.assertTrue(app.asked_in_own_words('clara'))
            app.note_outside_content('clara')
            self.assertFalse(app.asked_in_own_words('clara'))


if __name__ == '__main__':
    unittest.main()

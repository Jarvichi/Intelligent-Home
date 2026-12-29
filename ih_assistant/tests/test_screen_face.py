"""Clara's screen face tool (task #862). Fake Home Assistant only."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import mcp_prompt
import mcp_toolbox as M


class HA:
    def __init__(self):
        self.calls = []

    def call_service(self, domain, service, data=None):
        self.calls.append((domain, service, data))


class App:
    def __init__(self, live=True):
        self.opts = {'api_token': 't'}
        self.ha, self.live = HA(), live

    def log(self, m): pass
    def is_live(self, k): return self.live


class Face(unittest.TestCase):
    def call(self, app, args, key='clara'):
        r = M.Toolbox(app, 8830).call(key, 'screen_face', args)
        return r['content'][0]['text'], r['isError']

    def test_only_clara_has_the_tool(self):
        for key in ('clara', 'rob', 'claire', 'hearth_rob'):
            self.assertEqual('screen_face' in {t['name'] for t in M.tools_for(key)}, key == 'clara', key)
            self.assertEqual('screen_face' in mcp_prompt.setup(key), key == 'clara', key)
        app = App()
        self.assertTrue(self.call(app, {'gesture': 'nod'}, key='rob')[1])
        self.assertEqual(app.ha.calls, [])

    def test_gesture_and_mood_reach_only_the_screen(self):
        app = App()
        self.assertFalse(self.call(app, {'gesture': 'wink', 'mood': 'happy'})[1])
        self.assertEqual(app.ha.calls, [('select', 'select_option', {'entity_id': 'select.clara_screen_clara_mood', 'option': 'happy'}),
                                        ('esphome', 'clara_screen_gesture', {'name': 'wink'})])

    def test_place_reaches_only_the_place_list(self):
        app = App()
        self.assertFalse(self.call(app, {'place': 'soft lights'})[1])
        self.assertEqual(app.ha.calls, [('select', 'select_option', {'entity_id': 'select.clara_screen_clara_place', 'option': 'soft lights'})])
        self.assertTrue(self.call(app, {'place': 'dungeon'})[1])
        self.assertEqual(len(app.ha.calls), 1)

    def test_anything_else_does_nothing(self):
        app = App()
        for bad in ({}, {'gesture': 'dance'}, {'mood': 'angry'}, {'gesture': 'nod', 'mood': 'angry'}, {'gesture': ['nod']}):
            self.assertTrue(self.call(app, bad)[1], bad)
        self.assertEqual(app.ha.calls, [])

    def test_dry_changes_nothing(self):
        app = App(live=False)
        self.assertFalse(self.call(app, {'gesture': 'nod'})[1])
        self.assertEqual(app.ha.calls, [])


if __name__ == '__main__':
    unittest.main()

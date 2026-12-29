"""Clara's tortoise tool (task #901). Fake Home Assistant only."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import mcp_prompt
import mcp_toolbox as M
from test_screen_garden import App


def call(app, args, key='clara'):
    r = M.Toolbox(app, 8830).call(key, 'screen_gerald', args)
    return r['content'][0]['text'], r['isError']


class Gerald(unittest.TestCase):
    def test_only_clara_has_the_tool(self):
        for key in ('clara', 'rob', 'claire', 'hearth_rob'):
            self.assertEqual('screen_gerald' in {t['name'] for t in M.tools_for(key)}, key == 'clara', key)
            self.assertEqual('screen_gerald' in mcp_prompt.setup(key), key == 'clara', key)
        app = App(growing='here|library')
        self.assertTrue(call(app, {'action': 'pick_up'}, key='rob')[1])
        self.assertEqual(app.ha.calls, [])

    def test_where_reads_the_screen_and_changes_nothing(self):
        app = App(growing='away|garden')
        text, error = call(app, {})
        self.assertFalse(error)
        self.assertIn('garden', text)
        self.assertEqual((app.ha.read, app.ha.calls), (['sensor.clara_screen_clara_gerald'], []))
        for unknown in (None, 'unknown', 'unavailable', 'here', 'here|dungeon', 'lost|garden'):
            self.assertTrue(call(App(growing=unknown), {})[1], unknown)

    def test_pick_up_and_put_down(self):
        app = App(growing='here|soft lights')
        self.assertFalse(call(app, {'action': 'pick_up'})[1])
        app.ha.growing = 'held|soft lights'
        self.assertFalse(call(app, {'action': 'put_down'})[1])
        self.assertEqual(app.ha.calls, [('esphome', 'clara_screen_gerald', {'what': 'hold'}),
                                        ('esphome', 'clara_screen_gerald', {'what': 'down'})])

    def test_not_with_her_is_not_picked_up(self):
        for state in ('away|garden', 'coming|study', 'arriving|study', 'leaving|study', 'held|study'):
            app = App(growing=state)
            self.assertTrue(call(app, {'action': 'pick_up'})[1], state)
            self.assertEqual(app.ha.calls, [], state)

    def test_find_goes_to_his_room_only_when_he_is_away(self):
        app = App(growing='away|conservatory')
        self.assertFalse(call(app, {'action': 'find'})[1])
        self.assertEqual(app.ha.calls, [('select', 'select_option', {'entity_id': 'select.clara_screen_clara_place', 'option': 'conservatory'})])
        app = App(growing='here|snug')
        self.assertFalse(call(app, {'action': 'find'})[1])
        self.assertEqual(app.ha.calls, [])

    def test_dry_and_refusing_screen(self):
        app = App(live=False, growing='here|snug')
        self.assertFalse(call(app, {'action': 'pick_up'})[1])
        self.assertEqual(app.ha.calls, [])
        self.assertTrue(call(App(broken=True, growing='here|snug'), {'action': 'pick_up'})[1])
        self.assertTrue(call(App(growing='here|snug'), {'action': 'throw'})[1])


if __name__ == '__main__':
    unittest.main()

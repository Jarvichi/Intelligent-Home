"""Clara's garden tool (task #886). Fake Home Assistant only."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import mcp_prompt
import mcp_toolbox as M


class HA:
    def __init__(self, growing='1 tulip (bud, day 15); 2 empty; 3 empty; 4 empty', broken=False):
        self.calls, self.read, self.growing, self.broken = [], [], growing, broken

    def state(self, entity):
        self.read.append(entity)
        return self.growing

    def call_service(self, domain, service, data=None):
        if self.broken:
            raise RuntimeError('no such service')
        self.calls.append((domain, service, data))


class App:
    def __init__(self, live=True, **ha):
        self.opts = {'api_token': 't'}
        self.ha, self.live = HA(**ha), live

    def log(self, m): pass
    def is_live(self, k): return self.live


class Garden(unittest.TestCase):
    def call(self, app, args, key='clara'):
        r = M.Toolbox(app, 8830).call(key, 'screen_garden', args)
        return r['content'][0]['text'], r['isError']

    def test_only_clara_has_the_tool(self):
        for key in ('clara', 'rob', 'claire', 'hearth_rob'):
            self.assertEqual('screen_garden' in {t['name'] for t in M.tools_for(key)}, key == 'clara', key)
            self.assertEqual('screen_garden' in mcp_prompt.setup(key), key == 'clara', key)
        app = App()
        self.assertTrue(self.call(app, {'spot': 1, 'plant': 'tulip'}, key='rob')[1])
        self.assertEqual(app.ha.calls, [])

    def test_plant_and_clear_reach_only_the_garden_action(self):
        app = App()
        self.assertFalse(self.call(app, {'spot': 3, 'plant': 'pumpkin'})[1])
        self.assertFalse(self.call(app, {'spot': 3, 'plant': 'none'})[1])
        self.assertEqual(app.ha.calls, [('esphome', 'clara_screen_garden_plant', {'spot': 3, 'plant': 'pumpkin'}),
                                        ('esphome', 'clara_screen_garden_plant', {'spot': 3, 'plant': 'none'})])

    def test_asking_reads_only_the_two_garden_sensors(self):
        app = App()
        text, error = self.call(app, {})
        self.assertFalse(error)
        self.assertIn('1 tulip (bud, day 15)', text)
        self.assertEqual((app.ha.read, app.ha.calls), (['sensor.clara_screen_clara_garden', 'sensor.clara_screen_clara_pantry'], []))
        for gone in (None, 'unknown', 'unavailable'):
            self.assertTrue(self.call(App(growing=gone), {})[1], gone)

    def test_anything_else_does_nothing(self):
        app = App()
        for bad in ({'spot': 1}, {'plant': 'tulip'}, {'spot': 0, 'plant': 'tulip'}, {'spot': 5, 'plant': 'tulip'},
                    {'spot': '1', 'plant': 'tulip'}, {'spot': True, 'plant': 'tulip'}, {'spot': 1, 'plant': 'oak'}):
            self.assertTrue(self.call(app, bad)[1], bad)
        self.assertEqual(app.ha.calls, [])

    def test_dry_changes_nothing_and_a_refusing_screen_is_told(self):
        app = App(live=False)
        self.assertFalse(self.call(app, {'spot': 1, 'plant': 'tulip'})[1])
        self.assertEqual(app.ha.calls, [])
        self.assertTrue(self.call(App(broken=True), {'spot': 1, 'plant': 'tulip'})[1])


if __name__ == '__main__':
    unittest.main()

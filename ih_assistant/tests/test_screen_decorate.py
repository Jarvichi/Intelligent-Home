"""Clara's own decorations (task #907): the tool and the silent daily nudge. Fake Home Assistant only."""
import datetime, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import decor
import mcp_toolbox as M
import persona_work
from main import Assistant
from store import PersonaStore
from test_screen_garden import App

NEW = 'christmas;;tree,lights,stockings;new;2027-01-06'
SOME = 'christmas;tree;lights,stockings;on;2027-01-06'
OVER = 'christmas;tree,lights;stockings;over;2027-01-06'


class Tool(unittest.TestCase):
    def call(self, app, args, key='clara'):
        r = M.Toolbox(app, 8830).call(key, 'screen_decorate', args)
        return r['content'][0]['text'], r['isError']

    def test_only_clara(self):
        for key in ('clara', 'rob', 'claire', 'hearth_rob'):
            self.assertEqual('screen_decorate' in {t['name'] for t in M.tools_for(key)}, key == 'clara', key)
        app = App(growing=NEW)
        self.assertTrue(self.call(app, {'action': 'up', 'item': 'tree'}, key='rob')[1])
        self.assertEqual(app.ha.calls, [])

    def test_look_reads_only_the_decorations_sensor(self):
        app = App(growing=SOME)
        text, err = self.call(app, {})
        self.assertFalse(err)
        self.assertIn('Up: tree. Not up: lights, stockings', text)
        self.assertEqual((app.ha.read, app.ha.calls), ([decor.ENTITY], []))

    def test_up_and_down(self):
        app = App(growing=SOME)
        self.assertFalse(self.call(app, {'action': 'up', 'item': 'lights'})[1])
        self.assertFalse(self.call(app, {'action': 'down', 'item': 'all'})[1])
        self.assertEqual(app.ha.calls, [('esphome', decor.SERVICE, {'what': 'up', 'item': 'lights'}),
                                        ('esphome', decor.SERVICE, {'what': 'down', 'item': 'all'})])

    def test_what_the_screen_would_refuse_is_refused_here(self):
        for state, args in ((SOME, {'action': 'up', 'item': 'tree'}), (SOME, {'action': 'up', 'item': 'bats'}),
                            (NEW, {'action': 'down', 'item': 'all'}), (OVER, {'action': 'up', 'item': 'stockings'}),
                            ('none', {'action': 'up', 'item': 'all'}), (NEW, {'action': 'up'}),
                            ('unavailable', {'action': 'up', 'item': 'all'}), (NEW, {'action': 'burn'})):
            app = App(growing=state)
            self.assertTrue(self.call(app, args)[1], (state, args))
            self.assertEqual(app.ha.calls, [], (state, args))

    def test_dry_and_old_firmware(self):
        app = App(live=False, growing=NEW)
        self.assertIn('dry', self.call(app, {'action': 'up', 'item': 'all'})[0])
        self.assertEqual(app.ha.calls, [])
        self.assertTrue(self.call(App(growing=NEW, broken=True), {'action': 'up', 'item': 'all'})[1])


class Nudge(unittest.TestCase):
    def make(self, h=13, state=NEW, key='clara'):
        a = Assistant.__new__(Assistant)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t, self.state = datetime.datetime(2026, 12, 29, h, 0), state
        a.now = lambda: self.t; a.clock = lambda: 1798538400.0; a.log = lambda *x: None
        a.opts = {'mode': 'live'}
        a.ha = type('H', (), {'state': lambda s, e: self.state})()
        a.cfg = {key: {'live': True, 'quiet_start': '22:00', 'quiet_end': '08:00'}}
        a.stores = {key: PersonaStore(tmp.name, key, a.clock)}
        return a

    def evs(self, a):
        return a.stores['clara'].read_inbox(0, 20)

    def test_once_a_day_while_due(self):
        a = self.make()
        self.assertTrue(a.tick_decor('clara'))
        self.assertFalse(a.tick_decor('clara'))
        self.assertEqual([(e['type'], e['source']) for e in self.evs(a)], [('reminder_due', 'decor')])
        self.assertIn('tree, lights, stockings', self.evs(a)[0]['suggested_text'])
        self.t, self.state = self.t + datetime.timedelta(days=10), OVER
        self.assertTrue(a.tick_decor('clara'))
        self.assertIn('take them down', self.evs(a)[1]['suggested_text'])

    def test_nothing_due_nothing_sent(self):
        for state in (SOME, 'none'):
            a = self.make(state=state)
            self.assertFalse(a.tick_decor('clara'))
            self.assertEqual(self.evs(a), [])
        for case in ({'h': 9}, {'h': 20}, {'state': 'unavailable'}):
            self.assertFalse(self.make(**case).tick_decor('clara'))

    def test_silent(self):
        a = self.make()
        a.tick_decor('clara')
        self.assertFalse(a._auto_reply('clara', {}))
        line = persona_work.Work.__new__(persona_work.Work).render('clara', self.evs(a)[0])
        self.assertIn('SILENT', line)
        self.assertNotIn('write ONE short message', line)


if __name__ == '__main__':
    unittest.main()

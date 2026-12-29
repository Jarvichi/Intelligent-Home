"""The silent daily garden nudge (task #899). Fake Home Assistant only."""
import datetime, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import persona_work
from store import PersonaStore
from main import Assistant

DRY = '1 sunflower (leaves, day 5 of 12, droopy); 2 empty; 3 empty; 4 empty; food: yes'
FINE = '1 sunflower (leaves, day 5 of 12); 2 empty; 3 empty; 4 empty; food: yes'


class Nudge(unittest.TestCase):
    def make(self, h=10, m=0, live=True, state=DRY, key='clara'):
        a = Assistant.__new__(Assistant)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t, self.state = datetime.datetime(2026, 12, 29, h, m), state
        a.now = lambda: self.t; a.clock = lambda: 1798538400.0; a.log = lambda *x: None
        a.opts = {'mode': 'live' if live else 'dry'}
        a.ha = type('H', (), {'state': lambda s, e: self.state})()
        a.cfg = {key: {'live': True, 'quiet_start': '22:00', 'quiet_end': '08:00'}}
        a.stores = {key: PersonaStore(tmp.name, key, a.clock)}
        return a

    def evs(self, a, key='clara'):
        return a.stores[key].read_inbox(0, 20)

    def test_once_a_day_and_only_when_needed(self):
        a = self.make()
        self.assertTrue(a.tick_garden('clara'))
        self.assertFalse(a.tick_garden('clara'))
        ev = self.evs(a)
        self.assertEqual((len(ev), ev[0]['type'], ev[0]['source']), (1, 'reminder_due', 'garden'))
        self.assertIn('spot 1 (sunflower) is drooping', ev[0]['suggested_text'])
        self.t += datetime.timedelta(days=1)
        self.assertTrue(a.tick_garden('clara'))

    def test_a_healthy_garden_is_left_alone(self):
        a = self.make(state=FINE)
        self.assertFalse(a.tick_garden('clara'))
        self.state = DRY
        self.assertFalse(a.tick_garden('clara'))   # looked once today
        self.assertEqual(self.evs(a), [])

    def test_window_dry_mode_and_others(self):
        for case in ({'h': 9, 'm': 59}, {'h': 12, 'm': 1}, {'live': False}):
            a = self.make(**case)
            self.assertFalse(a.tick_garden('clara'))
            self.assertEqual(self.evs(a), [])
        self.assertFalse(self.make(key='rob').tick_garden('rob'))

    def test_a_screen_that_is_off_is_tried_again(self):
        a = self.make(state='unavailable')
        self.assertFalse(a.tick_garden('clara'))
        self.state = DRY
        self.assertTrue(a.tick_garden('clara'))

    def test_the_nudge_never_counts_as_an_automated_reply(self):
        a = self.make()
        a.tick_garden('clara')
        self.assertFalse(a._auto_reply('clara', {}))

    def test_the_turn_is_told_to_send_nothing(self):
        a = self.make()
        a.tick_garden('clara')
        work = persona_work.__dict__['Work'].__new__(persona_work.__dict__['Work'])
        line = work.render('clara', self.evs(a)[0])
        self.assertIn('SILENT', line)
        self.assertNotIn('write ONE short message', line)


if __name__ == '__main__':
    unittest.main()

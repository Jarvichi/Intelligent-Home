"""Task 914: Clara's world core. Where she is, travel time, pretend coins, belongings, the off switch, and that nothing real waits."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import mcp_toolbox as M
import world as W
from test_outfit import Base


class Rules(unittest.TestCase):
    def test_the_bus_takes_half_an_hour_and_the_way_back_is_included(self):
        s = {}
        w = W.load(s, 0)
        self.assertEqual(W.set_off(w, 0, 'town', 'bus'), (4, 30))
        self.assertEqual(W.load(s, 30 * 60 - 1)['place'], 'home')
        self.assertEqual(W.load(s, 30 * 60)['place'], 'town')
        w['coins'] = 0
        self.assertEqual(W.set_off(w, 1800, 'home', 'bus'), (0, 30))
        self.assertEqual(W.load(s, 3600)['place'], 'home')
        with self.assertRaises(W.WorldError):
            W.set_off(w, 3600, 'town', 'bus')

    def test_no_second_journey_and_only_known_places(self):
        w = W.new()
        for to, way in (('moon', 'bus'), ('town', 'rocket'), ('home', 'bus')):
            with self.assertRaises(W.WorldError):
                W.set_off(w, 0, to, way)
        W.set_off(w, 0, 'town', 'bus')
        with self.assertRaises(W.WorldError):
            W.set_off(w, 1, 'home', 'bus')
        self.assertEqual(w['coins'], 16)

    def test_coins_never_go_below_nothing_and_what_is_hers_is_not_charged_again(self):
        w = W.new()
        self.assertEqual(W.acquire(w, 0, 'walking shoes', 15), 'bought')
        self.assertEqual(W.acquire(w, 1, 'walking shoes', 15), 'owned')
        self.assertEqual(W.acquire(w, 2, 'hat', 6), 'short')
        self.assertEqual((w['coins'], sorted(w['things'])), (5, ['walking shoes']))
        W.earn(w, 3, 7, 'a shift')
        self.assertEqual(w['coins'], 12)
        self.assertEqual([x['coins'] for x in w['ledger']], [-15, 7])
        for bad in (-1, 1.5):
            with self.assertRaises(ValueError):
                W.spend(w, 4, bad, 'x')

    def test_a_newer_saved_world_is_left_alone(self):
        for doc in ({'v': W.FORMAT + 1, 'coins': 99}, 'junk', {}):
            s = {'world': doc}
            with self.assertRaises(W.WorldError):
                W.load(s, 0)
            self.assertEqual(s, {'world': doc})

    def test_the_old_format_is_backed_up_before_it_is_changed(self):
        old = W.new()
        W.FORMAT, W.MIGRATIONS[1] = 2, lambda w: dict(w, extra=True)
        try:
            s = {'world': dict(old)}
            w = W.load(s, 0)
        finally:
            W.FORMAT = 1
            del W.MIGRATIONS[1]
        self.assertEqual((w['v'], w['extra'], s['world_backup']), (2, True, old))


class InTheAddOn(Base):
    def world(self, **args):
        return self.call('clara_world', args)

    def prompt(self):
        return self.app.behaviour('clara')['prompt']

    def test_she_goes_to_town_and_arrives_by_the_clock(self):
        self.assertIn('"coins": 20', self.world()[0])
        self.assertNotIn('YOUR WORLD', self.prompt())
        text, err = self.world(action='go', to='town', by='bus')
        self.assertFalse(err, text)
        self.assertIn('arriving at 12:30 (30 minutes)', text)
        self.assertIn('on the bus to town', self.prompt())
        self.at(2027, 1, 13, 12, 30)
        self.assertIn('"where": "in town"', self.world()[0])
        self.assertIn('you are in town', self.prompt())
        self.assertEqual(self.state()['world']['coins'], 16)
        self.assertTrue(self.world(action='go', to='town')[1])

    def test_switched_off_everything_is_shut_and_the_world_is_kept(self):
        self.world(action='go', to='town')
        saved = self.state()['world']
        self.app = self.make(clara_world=False)
        self.at(2027, 1, 13, 14)
        self.assertEqual(self.world(), ('your world is switched off', True))
        self.assertTrue(self.world(action='go', to='home')[1])
        self.assertNotIn('YOUR WORLD', self.prompt())
        self.assertEqual(self.state()['world'], saved)

    def test_a_reminder_still_fires_while_she_is_on_the_way(self):
        self.world(action='go', to='town')
        self.assertEqual(self.app.remind_add('clara', {'when': '2027-01-13 12:10', 'text': 'bins'})[0], 200)
        self.at(2027, 1, 13, 12, 10)
        self.assertEqual(self.app.tick_reminders('clara'), 1)

    def test_only_clara_has_it(self):
        self.assertIn('clara_world', {t['name'] for t in M.tools_for('clara')})
        self.assertNotIn('clara_world', {t['name'] for t in M.tools_for('rob')})
        self.assertEqual(self.app.world_line('rob'), '')

    def test_wardrobe_is_untouched_and_a_broken_world_never_stops_the_prompt(self):
        before = self.doc()
        self.world(action='go', to='town')
        self.assertEqual(self.doc(), before)
        self.app.stores['clara'].update_state(lambda s: s.__setitem__('world', {'v': 99}))
        self.assertTrue(self.world()[1])
        self.assertNotIn('YOUR WORLD', self.prompt())


if __name__ == '__main__':
    unittest.main()

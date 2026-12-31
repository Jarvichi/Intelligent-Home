"""Task 941 stage 2: Hearth's look, for the Hearth chats in town_share only. Placeholder shapes, faked renderer and Discord."""
import json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
sys.path.insert(0, os.path.dirname(__file__))
import mcp_toolbox as M
import outfit
import town
from main import Assistant, load_options
from test_character import PNG, part
from test_outfit import Fake, UTC, ts, wardrobe
import tempfile

KEYS = ('clara', 'hearth', 'hearth_andrew', 'hearth_rob')
ON = {'town_residents': ['clara', 'hearth'], 'town_share': ['clara', 'hearth_andrew']}


class Looks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.av = os.path.join(self.tmp.name, 'avatars'); os.mkdir(self.av)
        os.environ['IHP_AVATARS'] = self.av; self.addCleanup(os.environ.pop, 'IHP_AVATARS', None)
        self.t = [ts(2027, 1, 13, 12)]
        self.app = self.make(**ON)
        b = wardrobe()
        b['slots']['accessory']['round glasses'] = part('b09', anchor='head')
        b['default']['accessories'] = ['round glasses']
        self.app.character.import_bundle('hearth', b)

    def make(self, **extra):
        path = os.path.join(self.tmp.name, 'options.json')
        pers = [dict({'key': k, 'user_id': str(i), 'live': True}, **({} if k == 'hearth' else {'bot_token': 't'})) for i, k in enumerate(KEYS, 1)]
        with open(path, 'w') as f:
            json.dump(dict({'mode': 'live', 'timezone': 'UTC', 'api_token': 'api', 'screen_token': 'scr', 'personas': pers}, **extra), f)
        opts, _ = load_options(path)
        a = Assistant(opts, self.tmp.name, lambda *x: None, clock=lambda: self.t[0], tz=UTC, rng=lambda: 0.0)
        a.discord = {k: Fake() for k in KEYS if k != 'hearth'}
        a.character.renderer = lambda **kw: PNG
        a.usage_out = lambda: (False, None)
        a.toolbox = M.Toolbox(a, 0)
        return a

    def events(self, key='hearth_andrew'):
        return self.app.stores[key].read_inbox(0, 100)

    def tools(self, key):
        return [t['name'] for t in self.app.toolbox.offered(key)]

    def call(self, name, args, key='hearth_andrew'):
        return self.app.toolbox.call(key, name, args)

    def town_claim(self):
        self.app.work.claim('hearth_andrew', {'holder': 'main'})             # starts the cursor the town lane reads from
        return self.app.work.town_claim('hearth_andrew', {'holder': 'lane', 'can_lock_tools': True})[1].get('work')

    def sent(self, key='hearth_andrew'):
        return self.app.discord[key].files

    def choose(self):
        self.app.work.claim('hearth_andrew', {'holder': 'main'})
        self.app.tick_look('hearth_andrew')
        w = self.town_claim()
        self.assertEqual(sorted(w['allowed_tools']), sorted('mcp__ih__%s' % n for n in town.LOOK_TOOLS))
        self.assertTrue(w['tools_locked'])
        self.assertFalse(self.call('character_wear', {'torso': 't-shirt'})['isError'])
        self.app.work.town_result('hearth_andrew', {'id': w['id'], 'ok': True})
        return w

    def test_setup_is_a_town_turn_with_only_the_drawing_tools(self):
        before = self.tools('hearth_andrew')
        self.assertIn('show_my_look', before)
        self.assertNotIn('character_wear', before)
        self.app.work.claim('hearth_andrew', {'holder': 'main'})
        self.app.tick_look('hearth_andrew')
        self.app.tick_look('hearth_andrew')
        self.assertEqual([e['prompt_id'] for e in self.events()], ['look_setup'])          # once, not every tick
        self.assertIsNone(self.app.work.claim('hearth_andrew', {'holder': 'main'})[1].get('work'))   # never in the reply queue
        w = self.town_claim()
        self.assertIn('not a butler', w['prompt'])
        self.assertIn('character_wear', self.tools('hearth_andrew'))
        self.app.work.town_result('hearth_andrew', {'id': w['id'], 'ok': True})
        self.assertNotIn('character_wear', self.tools('hearth_andrew'))
        self.assertTrue(self.call('character_wear', {'torso': 'box'})['isError'])

    def test_first_choice_is_shown_once_to_andrew_only(self):
        self.choose()
        self.app.tick_look('hearth_andrew')
        self.app.tick_look('hearth_andrew')
        self.assertEqual(len(self.sent()), 1)
        self.assertEqual(self.sent('hearth_rob'), [])
        self.assertEqual(self.sent('clara'), [])
        self.assertEqual(self.app.character.load('hearth')['current']['torso'], 't-shirt')
        self.assertEqual(self.app.character.load('clara')['current'], {})

    def test_daily_outfit_keeps_the_glasses(self):
        self.choose()
        self.t[0] = ts(2027, 1, 14, 7)
        self.app.tick_look('hearth_andrew')
        now = self.app.character.load('hearth')['current']
        self.assertNotEqual(now['torso'], 't-shirt')
        self.assertEqual(now['accessories'], ['round glasses'])

    def test_profile_picture_only_when_every_hearth_chat_shares_the_town(self):
        calls = lambda: [c for f in self.app.discord.values() for c in f.calls if c[0] == 'PATCH']
        self.choose()
        self.app.tick_look('hearth_andrew')
        self.assertEqual(calls(), [])                       # Rob would see it: one bot for all Hearth chats
        self.app.opts['town_share'] = ['clara', 'hearth_andrew', 'hearth_rob']
        self.app.tick_look('hearth_andrew')
        self.app.tick_look('hearth_andrew')
        self.assertEqual(len(calls()), 1)

    def test_show_my_look_is_limited_and_sends_to_that_chat(self):
        self.assertTrue(self.call('show_my_look', {})['isError'])          # nothing chosen yet
        self.choose()
        self.assertFalse(self.call('show_my_look', {'wear': 'box'})['isError'])
        self.assertTrue(self.call('show_my_look', {'wear': 'no such'})['isError'])
        for _ in range(2):
            self.assertFalse(self.call('show_my_look', {})['isError'])
        self.assertTrue(self.call('show_my_look', {})['isError'])
        self.assertEqual(len(self.sent()), 3)

    def test_off_and_unshared_chats_get_nothing(self):
        self.app.work.claim('hearth_andrew', {'holder': 'main'})
        self.app.tick_look('hearth_andrew')
        self.app.opts['town_share'] = ['clara']             # switched off with the setup still waiting
        self.assertNotIn('show_my_look', self.tools('hearth_andrew'))
        self.assertIsNone(self.town_claim())
        self.app.tick_look('hearth_andrew')
        self.assertTrue(self.call('show_my_look', {})['isError'])
        self.assertEqual(self.sent(), [])
        for opts in ({}, {'town_residents': ['clara'], 'town_share': ['clara', 'hearth_andrew']}):
            for key in ('hearth_andrew', 'hearth_rob', 'hearth'):
                self.assertNotIn('show_my_look', [t['name'] for t in M.tools_for(key, opts)])
        self.assertNotIn('show_my_look', [t['name'] for t in M.tools_for('clara', ON)])
        self.assertNotIn('character_wear', [t['name'] for t in M.tools_for('hearth', ON)])

    def test_no_art_or_a_broken_renderer_changes_nothing_else(self):
        self.app.adb.write_doc('hearth', 'character', None)
        self.app.work.claim('hearth_andrew', {'holder': 'main'})
        self.app.tick_look('hearth_andrew')
        self.assertEqual(self.events(), [])
        self.app.tick_look = lambda key: 1 / 0
        self.app.town.run('hearth_andrew')                  # logged and skipped


if __name__ == '__main__':
    unittest.main()

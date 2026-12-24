"""Dials held by the assistant database (task #636). Synthetic data only."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import levels as L
import tuning


class Store:
    def __init__(self): self.d = {}
    def doc_get(self, n): return self.d.get(n)
    def doc_set(self, n, v): self.d[n] = v


class T(unittest.TestCase):
    def make(self):
        self.s = Store()
        return tuning.Tuning(self.s, clock=lambda: 1800000000, rng=lambda: 0.0)

    def test_database_beats_options_and_default(self):
        t = self.make()
        base = dict(L.GENERIC, voice_level=2)
        self.assertEqual(t.effective('amy', base)[0]['voice_level'], 2)       # option
        self.assertEqual(t.set_level('amy', 'voice_level', 4), 4)
        self.assertEqual(t.effective('amy', base)[0]['voice_level'], 4)       # database wins
        self.assertEqual(t.effective('bob', dict(L.GENERIC))[0]['voice_level'], 0)   # default

    def test_clamp_and_bad_values(self):
        t = self.make()
        self.assertEqual(t.set_level('amy', 'voice_level', 11), 11)
        self.assertEqual(t.set_level('amy', 'voice_level', 4.6), 5)
        for bad in (12, -1, True, 'x', None):
            self.assertIsNone(t.set_level('amy', 'voice_level', bad))
        self.assertIsNone(t.set_level('amy', 'nonsense_level', 3))

    def test_import_keeps_existing_unless_overwrite(self):
        t = self.make()
        t.set_level('amy', 'gif_level', 1)
        done = t.import_levels({'amy': {'gif_level': 8, 'voice_level': 4}, 'Bad Key': {'voice_level': 3}, 'bob': 'x'})
        self.assertEqual(done, {'amy': ['voice_level']})
        self.assertEqual(t.overrides('amy'), {'gif_level': 1, 'voice_level': 4})
        t.import_levels({'amy': {'gif_level': 8}}, overwrite=True)
        self.assertEqual(t.overrides('amy')['gif_level'], 8)

    def test_prompt_shows_voice_text(self):
        t = self.make()
        t.set_level('amy', 'voice_level', 4)
        lv, _ = t.effective('amy', dict(L.GENERIC))
        p = L.prompt_block(lv, 'amy')
        self.assertIn('voice 4/10', p)
        self.assertIn(L.VOICE_RULES, p)

    def test_chat_command_still_works(self):
        t = self.make()
        self.assertIn('set amy voice to 6', t.run_command('set amy voice 6', 'clara', lambda p: dict(L.GENERIC)))


class Api(unittest.TestCase):
    def make(self):
        from main import Assistant
        a = Assistant.__new__(Assistant)
        s = Store()
        a.clock = lambda: 1800000000
        a.tuning = tuning.Tuning(s, clock=a.clock, rng=lambda: 0.0)
        a.cfg = {'aa': {'levels': dict(L.GENERIC, voice_level=0, gif_level=2)}, 'bb': {'levels': dict(L.GENERIC)}}
        return a

    def test_set_and_view(self):
        a = self.make()
        code, v = a.levels_set('aa', {'voice_level': 4})
        self.assertEqual((code, v['levels']['voice_level'], v['database']), (200, 4, {'voice_level': 4}))
        self.assertEqual(a.levels_set('aa', {'voice_level': 12})[0], 400)
        self.assertEqual(a.levels_set('aa', {'bogus': 1})[0], 400)
        self.assertEqual(a.levels_set('aa', {})[0], 400)

    def test_import_from_options_and_explicit(self):
        a = self.make()
        code, r = a.levels_import({'from_options': True, 'personas': {'bb': {'voice_level': 4}, 'zz': {'voice_level': 9}}})
        self.assertEqual(r['written'], {'aa': ['gif_level'], 'bb': ['voice_level']})
        self.assertEqual(a.levels_view('bb')[1]['levels']['voice_level'], 4)


if __name__ == '__main__':
    unittest.main()

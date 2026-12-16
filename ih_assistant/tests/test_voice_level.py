import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import levels


class VoiceLevel(unittest.TestCase):
    def test_default_is_zero(self):
        self.assertEqual(levels.resolve('aa', {})['voice_level'], 0)

    def test_override_and_clamp(self):
        self.assertEqual(levels.resolve('aa', {'voice_level': 4})['voice_level'], 4)
        self.assertEqual(levels.resolve('aa', {'voice_level': 99})['voice_level'], 10)
        self.assertEqual(levels.resolve('aa', {'voice_level': -3})['voice_level'], 0)
        self.assertEqual(levels.resolve('aa', {'voice_level': 'x'})['voice_level'], 0)

    def test_zero_text(self):
        t = levels.prompt_block(levels.resolve('aa', {}), 'aa')
        self.assertIn('voice 0/10: Never send a voice note', t)
        self.assertNotIn('Voice notes: at most 2 sentences', t)

    def test_bands(self):
        self.assertIn('only when they ask', levels.describe('voice_level', 2))
        self.assertIn('1 reply in 8', levels.describe('voice_level', 5))
        self.assertIn('1 reply in 3', levels.describe('voice_level', 8))

    def test_rules_when_on(self):
        t = levels.prompt_block(levels.resolve('aa', {'voice_level': 4}), 'aa')
        self.assertIn('voice 4/10', t)
        self.assertIn('at most 2 sentences', t)
        self.assertIn('no private details', t)
        self.assertIn('send the normal text reply too', t)


if __name__ == '__main__':
    unittest.main()

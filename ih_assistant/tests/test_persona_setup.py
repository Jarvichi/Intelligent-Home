import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import persona_prompt


class Setup(unittest.TestCase):
    def test_fills_placeholders(self):
        t = persona_prompt.setup_text('claire', 'claire', 'python3 X/assistant_bridge.py', 'MAILNOTE-X', 'VOICENOTE-X')
        self.assertIn('You are the claire persona', t)
        self.assertIn('python3 X/assistant_bridge.py send claire', t)
        self.assertNotIn('%(', t)
        self.assertIn('Never show private content', t)

    def test_no_second_brain_first_line(self):
        self.assertNotIn('BRAIN FIRST:', persona_prompt.SETUP)   # the behaviour block carries that rule (0.54.0)


if __name__ == '__main__':
    unittest.main()

import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import levels


class Standing(unittest.TestCase):
    def test_texts(self):
        self.assertIn('search the house brain', levels.BRAIN_FIRST_TEXT)
        self.assertIn('never make', levels.BRAIN_FIRST_TEXT)
        self.assertIn('must_send', levels.SAFETY_NET_TEXT)
        self.assertIn('ask_frequency', levels.SAFETY_NET_TEXT)


if __name__ == '__main__':
    unittest.main()

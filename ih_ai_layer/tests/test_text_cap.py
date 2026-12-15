import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ailayer


class TextCap(unittest.TestCase):
    def test_long_text_allowed(self):
        self.assertGreaterEqual(ailayer.MAX_TEXT, 100000)


if __name__ == '__main__':
    unittest.main()

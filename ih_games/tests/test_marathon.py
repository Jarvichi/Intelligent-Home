import os, sys, tempfile, unittest, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import store as STORE
from tools import ToolCtx, marathon


class T(unittest.TestCase):
    def test_matches(self):
        self.assertTrue(marathon.matches({'title': 'Marathon'}))
        self.assertFalse(marathon.matches({'title': 'Other'}))

    def test_summary_no_data_and_commands(self):
        tc = ToolCtx(tempfile.mkdtemp(), {'players': [{'key': 'player_a'}]})
        self.assertIn('no trophy data', marathon.summary(tc, 'player_a'))
        self.assertIn('help', marathon.commands)
        self.assertIn('not set up', marathon.commands['refresh'](tc, 'player_a', []))

    def test_summary_cached(self):
        tc = ToolCtx(tempfile.mkdtemp(), {})
        STORE.save(marathon._path(tc, 'p'), {'earned': 3, 'total': 14})
        s = marathon.summary(tc, 'p')
        self.assertIn('3 of 14', s)
        self.assertIn('not tracked', s)


if __name__ == '__main__':
    unittest.main()

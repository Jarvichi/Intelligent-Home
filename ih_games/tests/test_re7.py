"""RE7 checklist: matching, counters, persistence."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from tools import ToolCtx, all_tools  # noqa: E402
from tools import re7 as R  # noqa: E402

P = "player_a"


class T(unittest.TestCase):
    def setUp(self):
        self.tc = ToolCtx(tempfile.mkdtemp(), {})

    def test_matches_and_discovery(self):
        self.assertTrue(R.matches({"title": "Resident Evil 7 biohazard"}))
        self.assertFalse(R.matches({"title": "Resident Evil 4"}))
        self.assertIn(R, all_tools())

    def test_data(self):
        self.assertEqual(len(R.items()), 10)
        self.assertEqual(R.progress(self.tc, P)["done"], 0)

    def test_tick_add_undo_persist(self):
        self.assertIn("done", R.commands["done"](self.tc, P, ["guest"]))
        self.assertIn("5 of 20", R.commands["add"](self.tc, P, ["statues", "5"]))
        self.assertEqual(R.progress(self.tc, P)["done"], 1)
        self.assertEqual(R.progress(ToolCtx(self.tc.data_dir, {}), P)["done"], 1)
        R.commands["undone"](self.tc, P, ["guest"])
        self.assertEqual(R.progress(self.tc, P)["done"], 0)
        self.assertIn("Not found", R.commands["done"](self.tc, P, ["zzz"]))

    def test_players_separate_and_no_spoilers(self):
        R.commands["done"](self.tc, P, ["ship"])
        self.assertEqual(R.progress(self.tc, "player_b")["done"], 0)
        self.assertIn("left", R.commands["left"](self.tc, P, []))


if __name__ == "__main__":
    unittest.main()

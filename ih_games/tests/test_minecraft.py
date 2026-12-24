"""Minecraft checklist: matching, ticks, goals, persistence."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from tools import ToolCtx, all_tools  # noqa: E402
from tools import minecraft as R  # noqa: E402

P = "player_a"


class T(unittest.TestCase):
    def setUp(self):
        self.tc = ToolCtx(tempfile.mkdtemp(), {})

    def test_matches_and_discovery(self):
        self.assertTrue(R.matches({"title": "Minecraft Launcher"}))
        self.assertTrue(R.matches({"title": "Minecraft"}))
        self.assertFalse(R.matches({"title": "Minecraft Dungeons"}))
        self.assertIn(R, all_tools())

    def test_data_and_tick_persist(self):
        self.assertEqual(len(R.items()), 8)
        self.assertIn("done", R.commands["done"](self.tc, P, ["nether"]))
        self.assertEqual(R.progress(ToolCtx(self.tc.data_dir, {}), P)["done"], 1)
        R.commands["undone"](self.tc, P, ["nether"])
        self.assertEqual(R.progress(self.tc, P)["done"], 0)
        self.assertIn("Not found", R.commands["done"](self.tc, P, ["zzz"]))

    def test_goals_survive_ticks(self):
        R.commands["goal"](self.tc, P, ["big", "castle"])
        R.commands["done"](self.tc, P, ["end"])
        self.assertIn("big castle", R.commands["goal"](self.tc, P, []))
        R.commands["goal"](self.tc, P, ["done", "1"])
        self.assertIn("(done)", R.commands["goal"](self.tc, P, []))

    def test_players_separate_no_spoilers(self):
        R.commands["done"](self.tc, P, ["dragon"])
        self.assertEqual(R.progress(self.tc, "player_b")["done"], 0)
        txt = R.commands["left"](self.tc, P, []).lower() + R.summary(self.tc, P).lower()
        for w in ("recipe", "coordinates", "seed"):
            self.assertNotIn(w, txt)


if __name__ == "__main__":
    unittest.main()

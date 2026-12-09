"""Monkey Island tool: matching, Steam cache reading, part ticks that survive Steam updates."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from tools import ToolCtx, all_tools  # noqa: E402
from tools import monkey_island as M  # noqa: E402

P = "player_a"


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.tc = ToolCtx(self.d, {})

    def _steam(self, known):
        schema = {"A1": {"display_name": "First", "hidden": False}, "A2": {"display_name": "Secret One", "hidden": True}}
        with open(os.path.join(self.d, "state_steam_achievements_%s.json" % P), "w") as f:
            json.dump({"games": {"32360": {"known": known, "schema": schema}}}, f)

    def test_matches(self):
        self.assertTrue(M.matches({"title": "The Secret of Monkey Island: Special Edition"}))
        self.assertFalse(M.matches({"title": "Monkey Island 2 Special Edition"}))
        self.assertIn(M, all_tools())

    def test_no_steam_data_is_honest(self):
        self.assertIsNone(M.progress(self.tc, P))
        self.assertIn("No Steam", M.summary(self.tc, P))

    def test_steam_and_spoilers(self):
        self._steam(["A1"])
        self.assertEqual(M.progress(self.tc, P), {"done": 1, "total": 2, "label": "Achievements"})
        out = M.commands["achievements"](self.tc, P, [])
        self.assertIn("First", out)
        self.assertNotIn("Secret One", out)

    def test_ticks_survive_steam_update(self):
        self.assertIn("finished", M.commands["done"](self.tc, P, ["2"]))
        self._steam(["A1", "A2"])
        self.assertIn("Part 2: The Journey: finished", M.commands["parts"](self.tc, P, []))
        M.commands["undone"](self.tc, P, ["part", "2"])
        self.assertIn("not yet", M.commands["parts"](self.tc, P, []))
        self.assertIn("Which part", M.commands["done"](self.tc, P, ["9"]))


if __name__ == "__main__":
    unittest.main()

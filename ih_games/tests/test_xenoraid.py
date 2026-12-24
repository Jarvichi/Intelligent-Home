"""Xenoraid tool: matching, Steam cache reading, hand-kept record that survives Steam updates."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from tools import ToolCtx, all_tools  # noqa: E402
from tools import xenoraid as X  # noqa: E402

P = "player_a"


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.tc = ToolCtx(self.d, {})

    def _steam(self, known):
        schema = {"A1": {"display_name": "First", "hidden": False}, "A2": {"display_name": "Secret One", "hidden": True}}
        with open(os.path.join(self.d, "state_steam_achievements_%s.json" % P), "w") as f:
            json.dump({"games": {"460220": {"known": known, "schema": schema}}}, f)

    def test_matches(self):
        self.assertTrue(X.matches({"title": "Xenoraid"}))
        self.assertFalse(X.matches({"title": "Xenon Racer"}))
        self.assertIn(X, all_tools())

    def test_no_steam_data_is_honest(self):
        self.assertIsNone(X.progress(self.tc, P))
        self.assertIn("No Steam", X.summary(self.tc, P))
        self.assertNotIn("0 of", X.summary(self.tc, P).split("Ticked")[0])

    def test_steam_and_spoilers(self):
        self._steam(["A1"])
        self.assertEqual(X.progress(self.tc, P), {"done": 1, "total": 2, "label": "Achievements"})
        out = X.commands["achievements"](self.tc, P, [])
        self.assertIn("First", out)
        self.assertNotIn("Secret One", out)

    def test_record_survives_steam_update_and_players_separate(self):
        self.assertIn("12", X.commands["missions"](self.tc, P, ["12"]))
        self.assertIn("15", X.commands["missions"](self.tc, P, ["add", "3"]))
        self.assertIn("1 of 4", X.commands["boss"](self.tc, P, ["2"]))
        self.assertIn("Which boss", X.commands["boss"](self.tc, P, ["9"]))
        self.assertIn("best: 5000", X.commands["survival"](self.tc, P, ["1", "5000"]))
        self.assertIn("Use:", X.commands["survival"](self.tc, P, ["7", "5"]))
        self._steam(["A1", "A2"])
        s = X.summary(ToolCtx(self.d, {}), P)
        self.assertIn("missions done 15", s)
        self.assertIn("boss fights 1 of 4", s)
        self.assertIn("stage 1: 5000", s)
        self.assertIn("not yet", X.commands["unboss"](self.tc, P, ["2"]))
        self.assertIn("missions done 0", X.summary(self.tc, "player_b"))


if __name__ == "__main__":
    unittest.main()

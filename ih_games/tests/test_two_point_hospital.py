"""Two Point Hospital tool: matching, Steam cache reading, hand-kept stars that survive Steam updates."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from tools import ToolCtx, all_tools  # noqa: E402
from tools import two_point_hospital as M  # noqa: E402

P = "player_a"


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.tc = ToolCtx(self.d, {})

    def _steam(self, known):
        schema = {"A1": {"display_name": "First", "hidden": False}, "A2": {"display_name": "Secret One", "hidden": True}}
        with open(os.path.join(self.d, "state_steam_achievements_%s.json" % P), "w") as f:
            json.dump({"games": {"535930": {"known": known, "schema": schema}}}, f)

    def test_matches(self):
        self.assertTrue(M.matches({"title": "Two Point Hospital"}))
        self.assertFalse(M.matches({"title": "Two Point Campus"}))
        self.assertIn(M, all_tools())

    def test_no_steam_data_is_honest(self):
        self.assertIsNone(M.progress(self.tc, P))
        self.assertIn("No Steam", M.summary(self.tc, P))
        self.assertIn("not read from the game", M.summary(self.tc, P))

    def test_steam_and_spoilers(self):
        self._steam(["A1"])
        self.assertEqual(M.progress(self.tc, P), {"done": 1, "total": 2, "label": "Achievements"})
        out = M.commands["achievements"](self.tc, P, [])
        self.assertIn("First", out)
        self.assertNotIn("Secret One", out)

    def test_stars_survive_steam_update(self):
        self.assertIn("2 of 3", M.commands["stars"](self.tc, P, ["Some", "Place", "2"]))
        self._steam(["A1", "A2"])
        self.assertIn("Some Place: 2 of 3", M.commands["hospitals"](self.tc, P, []))
        M.commands["stars"](self.tc, P, ["some", "place", "3"])
        self.assertEqual(M.hospitals(self.tc, P), [("some place", 3)])
        self.assertIn("Removed", M.commands["remove"](self.tc, P, ["Some", "Place"]))
        self.assertIn("No hospitals", M.commands["hospitals"](self.tc, P, []))

    def test_bad_input(self):
        for a in ([], ["X"], ["X", "4"], ["3"]):
            self.assertIn("Use:", M.commands["stars"](self.tc, P, a))
        self.assertIn("not have", M.commands["remove"](self.tc, P, ["Nope"]))


if __name__ == "__main__":
    unittest.main()

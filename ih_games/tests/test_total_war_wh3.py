"""WARHAMMER III checklist: data, matching, ticks, state safety, Steam achievement counts."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from tools import ToolCtx, all_tools  # noqa: E402
from tools import total_war_wh3 as W  # noqa: E402

P = "player_a"


class T(unittest.TestCase):
    def setUp(self):
        self.tc = ToolCtx(tempfile.mkdtemp(), {})

    def test_matches_and_discovery(self):
        self.assertTrue(W.matches({"title": "Total War: WARHAMMER III"}))
        self.assertFalse(W.matches({"title": "Total War: WARHAMMER II"}))
        self.assertIn(W, all_tools())

    def test_data(self):
        ids = [i["id"] for i in W.items()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 72)
        self.assertFalse(W._load()["verified"])
        self.assertEqual(W.progress(self.tc, P)["done"], 0)

    def test_done_need_have_undone(self):
        self.assertIn("Saved", W.commands["done"](self.tc, P, ["kislev", "won"]))
        self.assertEqual(W.progress(self.tc, P)["done"], 1)
        self.assertIn("Kislev (long, quests)", W.commands["need"](self.tc, P, ["kislev"]))
        self.assertIn("Kislev (won)", W.commands["have"](self.tc, P, []))
        W.commands["done"](self.tc, P, ["grand", "cathay", "all"])
        self.assertEqual(W.progress(self.tc, P)["done"], 4)
        W.commands["undone"](self.tc, P, ["kislev", "won"])
        self.assertEqual(W.progress(self.tc, P)["done"], 3)

    def test_errors(self):
        self.assertIn("Say which", W.commands["done"](self.tc, P, ["kislev"]))
        self.assertIn("not found", W.commands["done"](self.tc, P, ["nobody", "won"]))
        self.assertIn("factions match", W.commands["done"](self.tc, P, ["chaos", "won"]))
        self.assertEqual(W.progress(self.tc, P)["done"], 0)

    def test_achievement_refresh_never_touches_state(self):
        W.commands["done"](self.tc, P, ["khorne", "long"])
        before = open(W.state_path(self.tc, P)).read()
        with open(os.path.join(self.tc.data_dir, "state_steam_achievements_%s.json" % P), "w") as f:
            json.dump({"games": {W.APPID: {"known": ["A", "B", "X"], "schema": {"A": {}, "B": {}, "C": {}}}}}, f)
        self.assertEqual(W.achievements(self.tc, P), (2, 3))
        self.assertIn("2 of 3", W.summary(self.tc, P))
        self.assertEqual(open(W.state_path(self.tc, P)).read(), before)

    def test_no_achievements_seen(self):
        self.assertIsNone(W.achievements(self.tc, P))
        self.assertIn("not seen yet", W.summary(self.tc, P))
        self.assertEqual(W.sensor(self.tc, P)[0], "0 / 72")


if __name__ == "__main__":
    unittest.main()

"""Dawn of War checklist: data, matching, ticks, state safety, Steam achievement counts."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from tools import ToolCtx, all_tools  # noqa: E402
from tools import dawn_of_war as D  # noqa: E402

P = "player_a"


class T(unittest.TestCase):
    def setUp(self):
        self.tc = ToolCtx(tempfile.mkdtemp(), {})

    def test_matches_and_discovery(self):
        self.assertTrue(D.matches({"title": "Warhammer 40,000: Dawn of War - Anniversary Edition"}))
        self.assertFalse(D.matches({"title": "Warhammer 40,000: Dawn of War III"}))
        self.assertIn(D, all_tools())

    def test_data(self):
        ids = [i["id"] for i in D.items()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 13)
        self.assertFalse(D._load()["verified"])

    def test_done_need_have_undone(self):
        self.assertIn("Saved", D.commands["done"](self.tc, P, ["dark", "crusade"]))
        self.assertEqual(D.campaigns_progress(self.tc, P), (1, 4))
        self.assertIn("Dark Crusade (campaign)", D.commands["have"](self.tc, P, []))
        self.assertNotIn("Dark Crusade", D.commands["need"](self.tc, P, []))
        D.commands["done"](self.tc, P, ["eldar"])
        self.assertEqual(D.progress(self.tc, P)["done"], 2)
        D.commands["undone"](self.tc, P, ["dark", "crusade"])
        self.assertEqual(D.progress(self.tc, P)["done"], 1)

    def test_errors(self):
        self.assertIn("Not found", D.commands["done"](self.tc, P, ["nobody"]))
        self.assertIn("rows match", D.commands["done"](self.tc, P, ["dark"]))
        self.assertEqual(D.progress(self.tc, P)["done"], 0)

    def test_achievement_refresh_never_touches_state(self):
        D.commands["done"](self.tc, P, ["orks"])
        before = open(D.state_path(self.tc, P)).read()
        with open(os.path.join(self.tc.data_dir, "state_steam_achievements_%s.json" % P), "w") as f:
            json.dump({"games": {D.APPID: {"known": ["A", "B", "X"], "schema": {"A": {}, "B": {}, "C": {}}}}}, f)
        self.assertEqual(D.achievements(self.tc, P), (2, 3))
        self.assertIn("2 of 3", D.summary(self.tc, P))
        self.assertEqual(open(D.state_path(self.tc, P)).read(), before)

    def test_no_achievements_seen(self):
        self.assertIsNone(D.achievements(self.tc, P))
        self.assertIn("not seen yet", D.summary(self.tc, P))
        self.assertEqual(D.sensor(self.tc, P)[0], "0 of 4 campaigns")


if __name__ == "__main__":
    unittest.main()

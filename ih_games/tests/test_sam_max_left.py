"""Sam & Max 103: one achievements-left event when a session that unlocked something ends."""
import datetime, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from providers import steam_achievements as S  # noqa: E402

TITLE = "Sam & Max 103: The Mole, the Mob, and the Meatball"
SCHEMA = {"A": {"display_name": "Alpha", "hidden": False}, "B": {"display_name": "Beta", "hidden": False},
          "H": {"display_name": "Secret", "hidden": True}, "I": {"display_name": "Secret2", "hidden": True}}


class Ctx:
    def __init__(self, d, playing, unlocked):
        self.data_dir, self.opts, self.playing, self.unlocked = d, {"steam_api_key": "k"}, playing, unlocked

    def log(self, m):
        pass

    def ha(self, path, *a):
        return {"state": TITLE if self.playing else "unknown", "attributes": {"app_id": 1234}}

    def open(self, req, timeout=15):
        raise AssertionError("network not expected")


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.player = {"key": "p", "steam_id": "7" * 17, "steam_prefix": "x"}
        self.t0 = datetime.datetime(2026, 12, 20, 15, 0).astimezone()
        self._orig = (S._player_achievements, S._schema)
        S._schema = lambda *a: (SCHEMA, TITLE)
        self.addCleanup(lambda: (setattr(S, "_player_achievements", self._orig[0]), setattr(S, "_schema", self._orig[1])))

    def poll(self, playing, unlocked, minutes):
        S._player_achievements = lambda *a: {k: 1 for k in unlocked}
        S.run(Ctx(self.d, playing, unlocked), self.player, now=self.t0 + datetime.timedelta(minutes=minutes))

    def events(self):
        with open(os.path.join(self.d, "feeds", "steam_achievements_p.json")) as f:
            return json.load(f)

    def left_events(self):
        return [e for e in self.events()["events"] if e["kind"] == "achievements_left"]

    def test_text(self):
        self.assertEqual(S.left_text("G", SCHEMA, {"A"}), "G: 3 achievements left: Beta, 2 hidden achievements")
        self.assertEqual(S.left_text("G", SCHEMA, {"A", "B", "H"}), "G: 1 achievement left: 1 hidden achievement")
        self.assertIn("All achievements", S.left_text("G", SCHEMA, set(SCHEMA)))
        self.assertNotIn("Secret", S.left_text("G", SCHEMA, set()))

    def test_session_with_unlock_sends_one_note(self):
        self.poll(True, [], 0)            # baseline
        self.poll(True, ["A"], 10)        # unlock during session
        self.assertEqual(self.left_events(), [])
        self.poll(False, ["A"], 20)       # game closed
        ev = self.left_events()
        self.assertEqual(len(ev), 1)
        self.assertIn("Beta", ev[0]["text"])
        self.assertNotIn("Alpha", ev[0]["text"])
        self.assertEqual(self.events()["current"]["now_playing"], "")
        self.poll(False, ["A"], 40)       # still closed: no second note
        self.assertEqual(len(self.left_events()), 1)

    def test_session_without_unlock_is_quiet(self):
        self.poll(True, ["A"], 0)
        self.poll(True, ["A"], 10)
        self.poll(False, ["A"], 20)
        self.assertEqual(self.left_events(), [])

    def test_other_game_gets_no_note(self):
        S._is_left_game_orig = S._is_left_game
        self.addCleanup(lambda: setattr(S, "_is_left_game", S._is_left_game_orig))
        self.assertFalse(S._is_left_game("Some Other Game"))
        self.assertTrue(S._is_left_game("Sam & Max 103: The Mole, the Mob, and the Meatball"))


if __name__ == "__main__":
    unittest.main()

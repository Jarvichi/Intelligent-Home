"""Any Steam game: one achievements-left + hours note when a session of 30+ minutes ends."""
import datetime, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from providers import steam_achievements as S  # noqa: E402

TITLE = "Some Game"
SCHEMA = {"A": {"display_name": "Alpha", "hidden": False}, "B": {"display_name": "Beta", "hidden": False},
          "C": {"display_name": "Gamma", "hidden": False}, "D": {"display_name": "Delta", "hidden": False},
          "H": {"display_name": "Secret", "hidden": True}}
RATES = {"A": 90.0, "B": 10.0, "C": 50.0, "D": 30.0}


class Ctx:
    def __init__(self, d, playing):
        self.data_dir, self.opts, self.playing = d, {"steam_api_key": "k"}, playing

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
        self.schema = SCHEMA
        self._orig = (S._player_achievements, S._schema, S._global_rates)
        S._schema = lambda *a: (self.schema, TITLE)
        S._global_rates = lambda *a: RATES
        self.addCleanup(lambda: (setattr(S, "_player_achievements", self._orig[0]), setattr(S, "_schema", self._orig[1]),
                                 setattr(S, "_global_rates", self._orig[2])))

    def library(self, minutes):
        os.makedirs(os.path.join(self.d, "feeds"), exist_ok=True)
        with open(os.path.join(self.d, "feeds", "steam_library_p.json"), "w") as f:
            json.dump({"owned_games": [{"app_id": "1234", "playtime_min": minutes}]}, f)

    def poll(self, playing, unlocked, minutes, day=0):
        S._player_achievements = lambda *a: {k: 1 for k in unlocked}
        S.run(Ctx(self.d, playing), self.player,
              now=self.t0 + datetime.timedelta(minutes=minutes, days=day))

    def events(self):
        with open(os.path.join(self.d, "feeds", "steam_achievements_p.json")) as f:
            return json.load(f)

    def left_events(self):
        return [e for e in self.events()["events"] if e["kind"] == "achievements_left"]

    def test_text(self):
        self.assertEqual(S.left_text("G", SCHEMA, {"A"}, RATES, 90),
                         "G: 4 of 5 achievements left: Gamma, Delta, Beta, 1 hidden. About 1.5 h played.")
        self.assertEqual(S.left_text("G", SCHEMA, set(), RATES),
                         "G: 5 of 5 achievements left: Alpha, Gamma, Delta, 1 more, 1 hidden.")
        self.assertIn("All 5 achievements", S.left_text("G", SCHEMA, set(SCHEMA), RATES, 60))
        self.assertNotIn("Secret", S.left_text("G", SCHEMA, set(), RATES))

    def test_no_achievements_is_hours_only(self):
        self.assertEqual(S.left_text("Party", {}, set(), {}, 120), "Party: About 2.0 h played.")

    def test_long_session_sends_one_note_with_hours(self):
        self.library(600)
        self.poll(True, ["A"], 0)
        self.poll(True, ["A"], 20)
        self.poll(True, ["A"], 40)
        self.assertEqual(self.left_events(), [])
        self.poll(False, ["A"], 45)
        ev = self.left_events()
        self.assertEqual(len(ev), 1)
        self.assertIn("Gamma", ev[0]["text"])
        self.assertNotIn("Alpha", ev[0]["text"])
        self.assertIn("About 10.7 h played", ev[0]["text"])   # 600 min + 40 min session
        self.assertEqual(self.events()["current"]["now_playing"], "")
        self.poll(False, ["A"], 60)
        self.assertEqual(len(self.left_events()), 1)

    def test_no_unlock_still_gets_a_note(self):
        self.poll(True, ["A"], 0)
        self.poll(True, ["A"], 35)
        self.poll(False, ["A"], 40)
        self.assertEqual(len(self.left_events()), 1)

    def test_short_session_is_quiet(self):
        self.poll(True, ["A"], 0)
        self.poll(True, ["A"], 20)
        self.poll(False, ["A"], 25)
        self.assertEqual(self.left_events(), [])

    def test_once_per_game_per_day(self):
        for start in (0, 120):
            self.poll(True, ["A"], start)
            self.poll(True, ["A"], start + 40)
            self.poll(False, ["A"], start + 45)
        self.assertEqual(len(self.left_events()), 1)
        self.poll(True, ["A"], 0, day=1)
        self.poll(True, ["A"], 40, day=1)
        self.poll(False, ["A"], 45, day=1)
        self.assertEqual(len(self.left_events()), 2)

    def test_game_without_achievements(self):
        self.schema = {}
        self.library(300)

        def boom(*a):
            raise ValueError("no achievements")
        S._player_achievements = boom
        for m, playing in ((0, True), (40, True), (45, False)):
            S.run(Ctx(self.d, playing), self.player, now=self.t0 + datetime.timedelta(minutes=m))
        ev = self.left_events()
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["text"], "Some Game: About 5.7 h played.")


if __name__ == "__main__":
    unittest.main()

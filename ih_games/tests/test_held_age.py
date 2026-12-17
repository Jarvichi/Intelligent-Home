"""Late cut-off for finished sessions and age wording on held reports. No network."""
import datetime, json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import orchestrator as o
from test_orchestrator_trophy_name import Ctx

TZ = datetime.timezone.utc
D = datetime.datetime


def T(h, m, day=1):
    return D(2026, 12, day, h, m, tzinfo=TZ)


def ev(t, kind="session"):
    e = {"time": t.isoformat(), "kind": kind, "game": "G", "text": "Played 40 min"}
    if kind != "session":
        e.update(tier="bronze", text="Earned 1 bronze trophy")
    return e


class T1(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "feeds"))

    def tearDown(self):
        shutil.rmtree(self.d)

    def go(self, events, now, extra=None, player=None):
        with open(os.path.join(self.d, "feeds", "psn_p.json"), "w") as f:
            json.dump({"current": {}, "events": events}, f)
        pl = {"key": "p", "speaker": "bot", "psn_online_id": "X"}
        pl.update(player or {})
        opts = {"timezone": "UTC", "assistant_url": "http://a", "assistant_token": "t",
                "providers_enabled": ["psn_trophies"], "players": [pl]}
        opts.update(extra or {})
        ctx = Ctx(self.d, opts)
        o.run(ctx, now=now)
        return [p for path, p in ctx.sent if path == "assistant"]

    def test_session_sent_before_cutoff(self):
        s = self.go([ev(T(22, 30))], T(22, 59))
        self.assertEqual(len(s), 1)
        self.assertEqual(s[0]["facts"]["when"], "just now")

    def test_session_held_after_cutoff(self):
        self.assertEqual(self.go([ev(T(22, 30))], T(23, 1)), [])

    def test_trophy_still_held(self):
        self.assertEqual(self.go([ev(T(22, 30), "trophy_named")], T(22, 40)), [])

    def test_mixed_still_held(self):
        self.assertEqual(self.go([ev(T(22, 20)), ev(T(22, 30), "trophy_named")], T(22, 40)), [])

    def test_cutoff_option_equal_start_restores_old(self):
        self.assertEqual(self.go([ev(T(22, 30))], T(22, 40), {"session_cutoff": "22:00"}), [])

    def test_player_quiet_override(self):
        s = self.go([ev(T(21, 30))], T(21, 45), player={"quiet_start": "21:00"})
        self.assertEqual(len(s), 1)

    def test_held_overnight_says_last_night(self):
        s = self.go([ev(T(22, 40))], T(8, 5, 2))
        self.assertEqual(len(s), 1)
        f = s[0]["facts"]
        self.assertEqual(f["when"], "last night")
        self.assertEqual(f["age_minutes"], 9 * 60 + 25)
        self.assertTrue(s[0]["suggested_text"].startswith("(last night)"))

    def test_phrases(self):
        self.assertEqual(o._when_phrase(T(15, 0), T(16, 0)), "")
        self.assertEqual(o._when_phrase(T(14, 0), T(16, 0)), "this afternoon")
        self.assertEqual(o._when_phrase(T(18, 0), T(20, 0)), "earlier this evening")
        self.assertEqual(o._when_phrase(T(9, 0), T(11, 0)), "earlier today")
        self.assertEqual(o._when_phrase(T(14, 0), T(9, 0, 2)), "yesterday")


if __name__ == "__main__":
    unittest.main()

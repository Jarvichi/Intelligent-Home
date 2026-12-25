"""Lost Ark and Nosgoth: one note when Steam has a newer official post."""
import datetime, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import orchestrator  # noqa: E402
from providers import steam_library as L  # noqa: E402

OWNED = [{"game": "Lost Ark", "app_id": "11"}, {"game": "Some Other Game", "app_id": "22"}]


class Ctx:
    def __init__(self, d):
        self.data_dir, self.opts, self.dry, self.fired = d, {}, False, []

    def log(self, m):
        pass

    def ha(self, path, payload=None):
        self.fired.append(payload)


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.ctx, self.player, self.state, self.asked = Ctx(self.d), {"key": "p"}, {}, []
        self.post = (100, "Old post")
        self.orig = L._api_json
        self.addCleanup(lambda: setattr(L, "_api_json", self.orig))

        def fake(ctx, interface, method, version, params):
            self.asked.append(params["appid"])
            return {"appnews": {"newsitems": [{"date": self.post[0], "title": self.post[1]}]}}
        L._api_json = fake

    def check(self):
        L._update_notes(self.ctx, self.player, OWNED, self.state, "2026-12-20T12:00:00+00:00")

    def events(self):
        path = os.path.join(self.d, "feeds", "steam_news_p.json")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return json.load(f)["events"]

    def test_baseline_then_one_note_per_new_post(self):
        self.check()
        self.check()
        self.assertEqual(self.events(), [])
        self.post = (200, "Big update.")
        self.check()
        self.check()
        self.assertEqual([e["text"] for e in self.events()], ["New Steam update post for Lost Ark: Big update."])
        self.assertEqual(set(self.asked), {"11"})

    def test_older_post_and_errors_are_quiet(self):
        self.check()
        self.post = (50, "Older")
        self.check()

        def boom(*a):
            raise OSError("down")
        L._api_json = boom
        self.check()
        self.assertEqual(self.events(), [])
        self.assertEqual(self.state["news"], {"11": 100})

    def test_message_is_the_news_line(self):
        self.check()
        self.post = (200, "Big update")
        self.check()
        self.ctx.opts = {"players": [{"key": "p"}], "timezone": "UTC"}
        orchestrator.run(self.ctx, now=datetime.datetime(2026, 12, 20, 12, 5, tzinfo=datetime.timezone.utc))
        self.assertEqual(self.ctx.fired[0]["text"], "New Steam update post for Lost Ark: Big update.")


if __name__ == "__main__":
    unittest.main()

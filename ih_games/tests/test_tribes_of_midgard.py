"""Tribes of Midgard tool: matching, count from a fake Steam response, spoiler hiding, caching, failure."""
import io, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import store as STORE
import card_stat  # noqa: E402
from tools import ToolCtx, all_tools  # noqa: E402
from tools import tribes_of_midgard as T  # noqa: E402

P = "player_a"
OPTS = {"steam_api_key": "k", "players": [{"key": P, "steam_id": "76561198000000000"}]}
RESP = {"playerstats": {"success": True, "achievements": [
    {"apiname": "A", "achieved": 1, "name": "First Blood", "description": "Kill Fenrir"},
    {"apiname": "B", "achieved": 0, "name": "Secret Boss", "description": "Defeat Jormungandr"},
    {"apiname": "C", "achieved": 1, "name": "Builder", "description": "Build"}]}}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): pass


def opener(body, calls):
    def f(req, timeout=20):
        calls.append(req.full_url)
        return Resp(json.dumps(body).encode())
    return f


class Test(unittest.TestCase):
    def tc(self, body=RESP, calls=None):
        return ToolCtx(tempfile.mkdtemp(), dict(OPTS), opener=opener(body, calls if calls is not None else []))

    def test_matches(self):
        self.assertTrue(T.matches({"title": "Tribes of Midgard"}))
        self.assertFalse(T.matches({"title": "Midgard"}))
        self.assertIn(T, all_tools())

    def test_count_and_card(self):
        tc = self.tc()
        self.assertEqual(T.progress(tc, P), {"done": 2, "total": 3, "label": "Achievements"})
        self.assertEqual(card_stat.tool_progress(T, tc, P)["done"], 2)
        self.assertIn("2 of 3", T.summary(tc, P))

    def test_spoilers_hidden(self):
        tc = self.tc()
        T.summary(tc, P)
        raw = json.dumps(STORE.load(T._path(tc, P)))
        self.assertNotIn("Secret Boss", raw)
        self.assertNotIn("Jormungandr", raw)
        self.assertNotIn("Kill Fenrir", raw)
        self.assertNotIn("Secret Boss", T.summary(tc, P))

    def test_cached(self):
        calls = []
        tc = self.tc(calls=calls)
        T.progress(tc, P); T.progress(tc, P); T.summary(tc, P)
        self.assertEqual(len(calls), 1)

    def test_private_profile(self):
        tc = self.tc({"playerstats": {"success": False}})
        self.assertIsNone(T.progress(tc, P))
        self.assertIn("not public", T.summary(tc, P))

    def test_no_key_no_crash(self):
        tc = ToolCtx(tempfile.mkdtemp(), {})
        self.assertIsNone(T.progress(tc, P))

if __name__ == "__main__":
    unittest.main()

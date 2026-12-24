"""Phasmophobia helper: ghost table sanity, evidence parsing, narrowing, ruled-out evidence, state, commands."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from tools import ToolCtx  # noqa: E402
from tools import phasmophobia as P  # noqa: E402

PL = "player_a"


def ctx():
    return ToolCtx(tempfile.mkdtemp(), {"players": [{"key": PL}]})


class T(unittest.TestCase):
    def test_matches(self):
        self.assertTrue(P.matches({"title": "Phasmophobia"}))
        self.assertFalse(P.matches({"title": "Other"}))

    def test_table_sane(self):
        self.assertEqual(len(P.GHOSTS), 24)
        sets = set()
        for g, ev in P.GHOSTS.items():
            self.assertTrue(set(ev) <= set(P.EVIDENCE), g)
            self.assertEqual(len(set(ev)), len(ev), g)
            sets.add(frozenset(ev))
        self.assertEqual(len(sets), 24)   # no two ghosts share the same evidence set

    def test_parse(self):
        self.assertEqual(P.parse_evidence(["spirit", "box", "UV", "ghost", "orbs"]), (["box", "uv", "orb"], []))
        self.assertEqual(P.parse_evidence(["emf", "banana"]), (["emf"], ["banana"]))

    def test_possible(self):
        self.assertEqual(len(P.possible([])), 24)
        self.assertEqual(P.possible(["emf", "box", "write"]), ["Spirit"])
        self.assertIn("The Mimic", P.possible(["orb", "box"]))
        self.assertNotIn("Spirit", P.possible(["emf"], ["write"]))
        self.assertEqual(P.possible(["emf", "uv", "orb", "write"]), [])

    def test_commands_and_state(self):
        tc = ctx()
        r = P.commands["add"](tc, PL, ["emf", "box"])
        self.assertIn("Spirit", r)
        self.assertIn("Wraith", r)
        r = P.commands["not"](tc, PL, ["dots"])
        self.assertNotIn("Wraith", r)
        self.assertIn("Spirit", r)
        self.assertEqual(P.load_state(tc, PL)["found"], ["emf", "box"])
        self.assertIn("It is the Spirit", P.commands["add"](tc, PL, ["write"]))
        self.assertIn("No ghost fits", P.commands["add"](tc, PL, ["uv"]))
        self.assertIn("Cleared", P.commands["clear"](tc, PL, []))
        self.assertIn("24 ghosts", P.commands["ghosts"](tc, PL, []))

    def test_not_overrides_add_and_bad_input(self):
        tc = ctx()
        P.commands["add"](tc, PL, ["uv"])
        P.commands["not"](tc, PL, ["uv"])
        s = P.load_state(tc, PL)
        self.assertEqual((s["found"], s["out"]), ([], ["uv"]))
        self.assertIn("not understood", P.commands["add"](tc, PL, ["xyz"]))
        self.assertIn("not understood", P.commands["add"](tc, PL, []))

    def test_info(self):
        tc = ctx()
        self.assertIn("Ultraviolet", P.commands["info"](tc, PL, ["hantu"]))
        self.assertIn("Spirit Box", P.commands["info"](tc, PL, ["twins"]))
        self.assertIn("not found", P.commands["info"](tc, PL, ["zzz"]))


if __name__ == "__main__":
    unittest.main()

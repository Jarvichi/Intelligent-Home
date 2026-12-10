import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import trophies

EARNED = {"bronze": 2, "silver": 1, "gold": 0, "platinum": 0}


class LineTests(unittest.TestCase):
    def test_counts_only_unchanged(self):
        t = {"earned": EARNED, "progress": 10, "latest": []}
        self.assertEqual(trophies.line(t), "Trophies: 2 bronze, 1 silver, 0 gold, 0 platinum, 10% complete")

    def test_names_appended(self):
        t = {"earned": EARNED, "progress": 10, "latest": [{"name": "Baited my tackle", "tier": "bronze"}, {"name": "X", "tier": None}]}
        self.assertTrue(trophies.line(t).endswith("complete. Latest: Baited my tackle (bronze), X"))

    def test_names_without_counts(self):
        t = {"earned": None, "latest": [{"name": "Baited my tackle", "tier": "bronze"}]}
        self.assertEqual(trophies.line(t), "Trophies: Latest: Baited my tackle (bronze)")

    def test_nothing(self):
        self.assertIsNone(trophies.line(None))
        self.assertIsNone(trophies.line({"earned": None, "latest": []}))


if __name__ == "__main__":
    unittest.main()

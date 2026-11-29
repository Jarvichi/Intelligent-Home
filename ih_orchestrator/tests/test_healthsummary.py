import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import healthsummary


def snap(states, age=20, stale=False):
    return {"age_s": age, "stale": stale, "services": [{"name": n, "state": s} for n, s in states.items()]}


class T(unittest.TestCase):
    def test_all_ok(self):
        r = healthsummary.summarise(snap({"ih_assistant": "OK", "ih_speaker": "OK", "ih_email": "OK", "ai_mailbox": "OK"}))
        self.assertEqual(r["overall"], "OK")
        self.assertIn("Assistant bridge: OK", r["line"])
        self.assertIn("checked 20 s ago", r["line"])

    def test_fail_wins(self):
        r = healthsummary.summarise(snap({"ih_assistant": "OK", "ih_speaker": "FAIL"}))
        self.assertEqual(r["overall"], "FAIL")
        self.assertIn("NOT working", r["line"])

    def test_missing_area_unknown_not_error(self):
        r = healthsummary.summarise(snap({"ih_assistant": "OK"}))
        by = {a["area"]: a["state"] for a in r["areas"]}
        self.assertEqual(by["mailbox"], "UNKNOWN")
        self.assertEqual(r["overall"], "OK")

    def test_stale_snapshot_not_ok(self):
        r = healthsummary.summarise(snap({"ih_assistant": "OK"}, age=4000, stale=True))
        self.assertEqual(r["areas"][0]["state"], "UNKNOWN")

    def test_garbage_input(self):
        self.assertEqual(healthsummary.summarise(None)["overall"], "UNKNOWN")
        self.assertEqual(healthsummary.summarise({"services": [None, 3]})["overall"], "UNKNOWN")

    def test_no_secret_words(self):
        r = healthsummary.summarise(snap({"ih_assistant": "OK"}))
        self.assertNotIn("http", r["line"])


if __name__ == "__main__":
    unittest.main()

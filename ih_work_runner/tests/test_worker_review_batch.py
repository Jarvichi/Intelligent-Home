"""Kind review_batch in queue_worker.py (mocked claude, mocked verdict writers, mocked gate) and needs_you.review_order / record_claude (temp files)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _worker_env   # first: isolates the tests
import json, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
import queue_worker as Q

ITEM = {"id": "i1", "kind": "review_batch", "ref": "review-1-1", "title": "Check outside-AI answers (Claude)", "instruction": "review_batch_size=4. Check the oldest ...", "approved": False}


class FakeNY:
    """Stands in for needs_you: records what the worker would write."""
    S = "/nonexistent/"; SPARE = "/nonexistent"
    def __init__(self, rows): self.rows, self.rec, self.asked = rows, [], []
    def dash_funcs(self): return {}
    def review_order(self, ns, n): self.asked.append(n); return self.rows[:n]
    def record_claude(self, k, i, v, note=""): self.rec.append((k, i, v, note)); return {"ok": True}


def rows(n): return [{"k": "job" if i % 2 == 0 else "rev", "id": "20261101-00000%d" % i if i % 2 == 0 else "stem%d" % i, "title": "Item %d" % i, "ai": "x"} for i in range(n)]


class Batch(unittest.TestCase):
    def setUp(self):
        self.real_text = Q._review_text; Q._review_text = lambda ny, row: "answer text"
        self.real_gate = Q._gate_tripped; Q._gate_tripped = lambda api: (False, "")
        class HB:
            def __init__(s): s.s = []
            def update(s, st, d=""): s.s.append((st, d))
            def touch(s): pass
            def finish(s): pass
        self.hb = HB()
    def tearDown(self): Q._review_text = self.real_text; Q._gate_tripped = self.real_gate
    def run_it(self, ny, claude, item=ITEM): return Q.run_review_batch(item, api=lambda *a, **k: {}, claude=claude, ny=ny, hb=self.hb)

    def test_verdicts_recorded_and_summary(self):
        ny = FakeNY(rows(4)); seq = iter([("good", "ok a"), ("good", "ok b"), ("wrong", "no such file"), ("unsure", "cannot check")])
        r = self.run_it(ny, lambda row, text, ev=None: dict(zip(("verdict", "note"), next(seq))))
        self.assertEqual(r["summary"], "reviewed 4: 2 good, 1 wrong, 1 unsure")
        self.assertEqual([x[2] for x in ny.rec], ["good", "good", "wrong", "unsure"]); self.assertEqual(ny.rec[2][3], "no such file"); self.assertEqual(ny.asked, [4])
        self.assertTrue(any(s == "reviewing" and d.startswith("3 of 4: Item 2") for s, d in self.hb.s))

    def run_fr(self, claude, n=1, **kw):
        ny = FakeNY([dict(r, k="job", id="20261101-00000%d" % i) for i, r in enumerate(rows(n))])
        return ny, Q.run_review_batch(ITEM, api=lambda *a, **k: {}, claude=claude, ny=ny, hb=self.hb, replan=kw.get("replan", lambda j, n: True), poster=lambda j, t: True, fixer=kw.get("fixer"), reviser=kw.get("reviser"))

    def test_fix_attaches_corrections_and_counts_as_good(self):
        got = []
        ny, r = self.run_fr(lambda row, t, ev=None: {"verdict": "fix", "note": "mostly right", "corrections": "1. file is x.py"}, fixer=lambda j, c: got.append((j, c)))
        self.assertEqual(got, [("20261101-000000", "1. file is x.py")]); self.assertEqual(ny.rec[0][2], "good"); self.assertTrue(ny.rec[0][3].startswith("good with corrections"))

    def test_revise_sends_back_once_then_replans(self):
        sent = []; rep = []
        ny, r = self.run_fr(lambda row, t, ev=None: {"verdict": "revise", "note": "needs rework", "corrections": "do y"}, reviser=lambda row, t, c: sent.append(c) or "20261101-9", replan=lambda j, n: rep.append(j))
        self.assertEqual(sent, ["do y"]); self.assertEqual(ny.rec[0][2], "unsure"); self.assertIn("20261101-9", ny.rec[0][3]); self.assertEqual(rep, [])
        ny, r = self.run_fr(lambda row, t, ev=None: {"verdict": "revise", "note": "still bad", "corrections": "do z"}, reviser=lambda row, t, c: None, replan=lambda j, n: rep.append(j))
        self.assertEqual(ny.rec[0][2], "wrong"); self.assertEqual(rep, ["20261101-000000"])

    def test_fix_without_corrections_is_unsure(self):
        ny, r = self.run_fr(lambda row, t, ev=None: {"verdict": "fix", "note": "n"}, fixer=lambda j, c: self.fail("no corrections to attach"))
        self.assertEqual(ny.rec[0][2], "unsure")

    def test_failure_of_one_item_does_not_stop(self):
        ny = FakeNY(rows(3)); calls = []
        def cl(row, text, ev=None):
            calls.append(row["id"])
            if len(calls) == 2: raise RuntimeError("claude broke")
            return {"verdict": "good", "note": "fine"}
        r = self.run_it(ny, cl)
        self.assertEqual(len(calls), 3); self.assertEqual(len(ny.rec), 2); self.assertIn("2 good", r["summary"]); self.assertIn("1 failed", r["summary"])

    def test_grade_without_evidence_becomes_unsure(self):
        ny = FakeNY(rows(1)); self.run_it(ny, lambda row, text, ev=None: {"verdict": "good", "note": " "})
        self.assertEqual(ny.rec[0][2], "unsure")
        ny = FakeNY(rows(1)); self.run_it(ny, lambda row, text, ev=None: {"verdict": "banana", "note": "x"})
        self.assertEqual(ny.rec[0][2], "unsure")

    def test_gate_trip_stops_the_batch(self):
        ny = FakeNY(rows(4)); n = []
        def gate(api): return (len(n) >= 2, "5-hour session at 86%")
        Q._gate_tripped = gate
        r = self.run_it(ny, lambda row, text, ev=None: n.append(1) or {"verdict": "good", "note": "e"})
        self.assertEqual(len(ny.rec), 2); self.assertIn("reviewed 2", r["summary"]); self.assertIn("stopped early: 5-hour session at 86%", r["summary"])

    def test_nothing_to_review_ends_fast(self):
        called = []
        r = self.run_it(FakeNY([]), lambda *a, **k: called.append(1))
        self.assertEqual((r["outcome"], r["summary"], called), ("done", "reviewed 0: nothing to review", []))

    def test_batch_size_from_instruction_and_clamped(self):
        ny = FakeNY(rows(2)); self.run_it(ny, lambda *a, **k: {"verdict": "good", "note": "e"}, dict(ITEM, instruction="review_batch_size=99"))
        self.assertEqual(ny.asked, [30])
        ny = FakeNY(rows(2)); self.run_it(ny, lambda *a, **k: {"verdict": "good", "note": "e"}, dict(ITEM, instruction="no number"))
        self.assertEqual(ny.asked, [10])

    def test_gate_reads_status(self):
        Q._gate_tripped = self.real_gate
        self.assertEqual(Q._gate_tripped(lambda *a: {"session": 90, "week": 10})[0], True)
        self.assertEqual(Q._gate_tripped(lambda *a: {"session": 10, "week": 95})[0], True)
        self.assertEqual(Q._gate_tripped(lambda *a: {"session": 10, "week": 10})[0], False)
        def boom(*a): raise OSError("x")
        self.assertEqual(Q._gate_tripped(boom)[0], False)

    def test_readonly_tools_and_sonnet(self):
        bad = [t for t in Q.REVIEW_TOOLS if t.split("(")[0] in ("Edit", "Write", "WebSearch", "WebFetch", "Bash") and not t.startswith("Bash(git -C")]
        self.assertEqual(bad, []); self.assertFalse([t for t in Q.REVIEW_TOOLS if "brain_write" in t or "brain_append" in t])


class OnePass(unittest.TestCase):
    def test_claimed_review_batch_completes_with_summary(self):
        calls = []
        def api(m, path, body=None, **k):
            calls.append((path, body))
            return {"claimed": True, "item": dict(ITEM)} if path == "/claim" else {}
        Q.W.push_parked = lambda: 0
        res = Q.one_pass(True, api=api, reviewer=lambda it: {"summary": "reviewed 3: 3 good, 0 wrong, 0 unsure"})
        self.assertEqual(res, "ran"); done = [b for p, b in calls if p == "/complete"][0]; self.assertEqual(done["summary"], "reviewed 3: 3 good, 0 wrong, 0 unsure")

    def test_exception_fails_the_job(self):
        calls = []
        def api(m, path, body=None, **k):
            calls.append(path); return {"claimed": True, "item": dict(ITEM)} if path == "/claim" else {}
        Q.W.push_parked = lambda: 0
        def bad(it): raise RuntimeError("x")
        self.assertEqual(Q.one_pass(True, api=api, reviewer=bad), "failed"); self.assertIn("/fail", calls)


if __name__ == "__main__": unittest.main()

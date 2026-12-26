import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _worker_env   # first: isolates the tests
import json, os, sys, tempfile, unittest
import work_queue as W, queue_worker as Q

class Fake:
    def __init__(self, claim=None): self.calls = []; self.claim = claim or {"claimed": False, "reason": "day band: pace +1.0, nothing runs", "dry": False}
    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/claim": return self.claim
        if path == "/status": return {"counts": {"queued": 2}, "worker": {"reason": "queue empty"}}
        return {"ok": True}

class ClientTests(unittest.TestCase):
    def setUp(self): W._tok.clear(); W._base.clear(); os.environ.pop("WORK_TOKEN", None); os.environ.pop("SUPERVISOR_TOKEN", None)
    def test_no_token_parks_enqueue_and_dedupes(self):
        a = W.enqueue("todo", "x1", "Title", "do it"); b = W.enqueue("todo", "x1", "Title", "do it")
        self.assertEqual(a["status"], "parked"); self.assertEqual(a["id"], b["id"])
    def test_no_token_other_calls_raise_plain_error(self):
        with self.assertRaises(W.NoToken): W.list_items()
    def test_unreachable_parks_enqueue(self):
        os.environ["WORK_TOKEN"] = "t"
        try: self.assertEqual(W.enqueue("todo", "u1", "T", "I")["status"], "parked")
        finally: os.environ.pop("WORK_TOKEN", None)
        with self.assertRaises(ValueError): W.cancel("abc")
    def test_status_falls_back_to_cache(self):
        W._write(W.CACHE, {"counts": {"queued": 1}, "worker": {"reason": "queue empty"}, "cached_at": "t"})
        s = W.status_summary(); self.assertIn("cached", s["worker"]["reason"])
    def test_push_parked_moves_items_via_api(self):
        W.enqueue("review", "r9", "T", "I"); calls = []
        orig = W._api; W._api = lambda m, p, b=None: calls.append((m, p, b)) or {"id": "n"}
        try: n = W.push_parked()
        finally: W._api = orig
        self.assertGreaterEqual(n, 1); self.assertTrue(all(c[1] == "/enqueue" for c in calls))
    def test_token_from_secrets_file(self):
        sf = os.path.join(os.environ["WQ_DIR"], "fake_secrets.yaml"); open(sf, "w").write('other: "x"\nih_work_api_token: "sekret-from-file"\n')
        old = W.SECRET_FILES; W.SECRET_FILES = [sf]
        try: self.assertEqual(W._token(), "sekret-from-file")
        finally: W.SECRET_FILES = old
    def test_token_from_env_and_never_on_disk(self):
        os.environ["WORK_TOKEN"] = "abc123"; self.assertEqual(W._token(), "abc123")
        for root, _, files in os.walk(os.environ["WQ_DIR"]):
            for f in files: self.assertNotIn("abc123", open(os.path.join(root, f)).read())

class WorkerTests(unittest.TestCase):
    def test_dry_never_claims(self):
        f = Fake(); self.assertEqual(Q.one_pass(False, api=f), "dry"); self.assertFalse(any(c[1] == "/claim" for c in f.calls))
    def test_live_waits_when_gate_closed(self):
        f = Fake(); self.assertEqual(Q.one_pass(True, api=f), "waiting"); self.assertEqual([c[1] for c in f.calls if c[1] not in ("/enqueue", "/list?status=queued,claimed,running")], ["/claim"])
    # 15 Nov 2026: a claimed item is run as its TASK (fake Tasks add-on; the real flow against a real local add-on is in test_task_flow.py)
    def test_live_runs_and_completes(self):
        from test_worker_task_flow import FakeT
        item = {"id": "i1", "title": "T", "kind": "todo", "ref": "task-1", "instruction": "x", "approved": False}
        T = FakeT([dict(id=1, title="T", stage="implementing", plan="p", verify_by="check")])
        f = Fake({"claimed": True, "item": item}); r = Q.one_pass(True, runner=lambda it, t, mode: {"outcome": "done", "summary": "s", "note": "n", "check_result": "looked: fine"}, api=f, T=T, todo_items=lambda: [])
        self.assertEqual(r, "ran"); self.assertIn("/complete", [c[1] for c in f.calls]); self.assertEqual(T.t[1]["stage"], "done")
    def test_live_failure_reports_fail(self):
        from test_worker_task_flow import FakeT
        item = {"id": "i2", "title": "T", "kind": "todo", "ref": "task-1", "instruction": "x", "approved": False}
        T = FakeT([dict(id=1, title="T", stage="todo")]); f = Fake({"claimed": True, "item": item})
        def boom(it, t, mode): raise RuntimeError("nope")
        self.assertEqual(Q.one_pass(True, runner=boom, api=f, T=T, todo_items=lambda: []), "failed"); self.assertIn("/fail", [c[1] for c in f.calls])
        self.assertTrue(any("failed" in c for c in T.comments(1)))
class PlanDispatchTests(unittest.TestCase):
    item = {"id": "p1", "title": "Plan to-dos", "kind": "plan_todos", "ref": "plan-x-1", "instruction": "x", "approved": False}
    def test_plan_todos_runs_planner_not_claude_and_completes_with_last_line(self):
        os.makedirs(os.path.dirname(Q.PLAN_CMD[1]), exist_ok=True); open(Q.PLAN_CMD[1], "w").close(); self.addCleanup(os.remove, Q.PLAN_CMD[1])
        f = Fake({"claimed": True, "item": self.item}); calls = []
        def claude(it): raise AssertionError("claude must not run for plan_todos")
        import subprocess
        real = Q.subprocess.run
        class P: returncode = 0; stdout = "starting\nplanned 3 items, 2 left\n"; stderr = ""
        def fake_run(cmd, **kw): calls.append((cmd, kw)); return P()
        Q.subprocess.run = fake_run
        try: r = Q.one_pass(True, runner=claude, api=f)
        finally: Q.subprocess.run = real
        self.assertEqual(r, "ran")
        self.assertEqual(calls[0][0], Q.PLAN_CMD)
        self.assertEqual(calls[0][1]["timeout"], 3000)
        done = [c for c in f.calls if c[1] == "/complete"][0][2]
        self.assertEqual(done["summary"], "planned 3 items, 2 left")
    def test_plan_todos_failure_is_failed_not_raised(self):
        f = Fake({"claimed": True, "item": self.item})
        def boom(it): raise RuntimeError("quota")
        self.assertEqual(Q.one_pass(True, runner=None, api=f, planner=boom), "failed"); self.assertIn("/fail", [c[1] for c in f.calls])
    def test_plan_todos_nonzero_exit_fails(self):
        os.makedirs(os.path.dirname(Q.PLAN_CMD[1]), exist_ok=True); open(Q.PLAN_CMD[1], "w").close(); self.addCleanup(os.remove, Q.PLAN_CMD[1])
        class P: returncode = 2; stdout = "bad\n"; stderr = ""
        real = Q.subprocess.run; Q.subprocess.run = lambda *a, **k: P()
        try: f = Fake({"claimed": True, "item": self.item}); self.assertEqual(Q.one_pass(True, api=f), "failed")
        finally: Q.subprocess.run = real
    def test_work_queue_cli_knows_kind(self): self.assertIn("plan_todos", W.KINDS)
class IhBuildTests(unittest.TestCase):
    "13 Nov 2026: to-dos titled IH... are built by the worker and end in a PR; nothing else gets the build tools."
    def test_which_items_are_ih_build(self):
        t = lambda title, kind="todo", approved=False: Q.is_ih_build({"title": title, "kind": kind, "approved": approved})
        self.assertTrue(t("IH: new thing")); self.assertTrue(t("IH Add-ons page: tidy"))
        self.assertFalse(t("IHX other")); self.assertFalse(t("IH: approved one", approved=True)); self.assertFalse(t("IH: x", kind="plan_todos")); self.assertFalse(t("Check: IH thing"))
    def test_tools_are_narrow(self):
        joined = " ".join(Q.IH_BUILD_TOOLS)
        self.assertNotIn("git push", joined); self.assertNotIn("Bash(*)", joined); self.assertNotIn("gh pr merge", joined)
        self.assertTrue(all("/ih/work" in x or x.startswith(("Bash(gh pr", "Bash(python3", "Bash(node")) or "ih_work.sh" in x for x in Q.IH_BUILD_TOOLS))
if __name__ == "__main__": unittest.main()

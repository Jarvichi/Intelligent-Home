"""Option worker_code: the runner runs the image copy, and that copy needs nothing from the host's script folders."""
import os, sys, tempfile, unittest
from types import SimpleNamespace
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _worker_env   # first: isolates the tests
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import runner as R
import queue_worker as Q


def opts(**k):
    o = {"mode": "dry", "stop": False, "work_token": "t" * 10, "claude_oauth_token": "", "work_url": ""}
    o.update(k); return o


class Switch(unittest.TestCase):
    def setUp(self): self.d = tempfile.mkdtemp()

    def passed(self, **k):
        calls = []
        R.run_pass(opts(**k), self.d, lambda args, **kw: (calls.append((args, kw)), SimpleNamespace(returncode=0))[1])
        return calls[0]

    def test_option_defaults_to_host(self):
        f = os.path.join(self.d, "o.json")
        for text, want in (("{}", "host"), ('{"worker_code": "bogus"}', "host"), ('{"worker_code": "image"}', "image")):
            with open(f, "w") as h: h.write(text)
            self.assertEqual(R.read_options(f)["worker_code"], want)

    def test_host_runs_the_mapped_scripts(self):
        args, kw = self.passed(worker_code="host")
        self.assertEqual(args[:2], ["python3", "queue_worker.py"]); self.assertEqual(kw["cwd"], self.d)
        self.assertNotIn("IH_MERGE_ACK_MSG", kw["env"])

    def test_image_runs_the_copy_with_state_in_the_mapped_folder(self):
        args, kw = self.passed(worker_code="image", merge_ack_message_id="123")
        self.assertEqual(args[1], os.path.join(R.IMAGE_CODE, "queue_worker.py")); self.assertTrue(os.path.isfile(args[1]))
        self.assertEqual(kw["cwd"], self.d); self.assertEqual(kw["env"]["WQ_DIR"], self.d)
        self.assertEqual(kw["env"]["TASK_FLOW_STATE"], os.path.join(self.d, "tasks_state.json")); self.assertEqual(kw["env"]["IH_MERGE_ACK_MSG"], "123")

    def test_image_preflight_finds_all_files(self):
        p = R.preflight(opts(worker_code="image"), self.d, which=lambda b: "/bin/" + b)
        self.assertFalse([x for x in p if x.startswith("missing")], p)


class ImageWorker(unittest.TestCase):
    def prompt(self, mode, hour):
        seen = {}
        class Now:
            @staticmethod
            def now(): return SimpleNamespace(hour=hour)
        def stream(cmd, env, cwd, timeout, on_event=None):
            seen["cmd"] = cmd
            return SimpleNamespace(stdout='{"structured_output": {"outcome": "done"}}')
        real = (Q.WS.run_streaming, Q.datetime, Q.W._api)
        Q.WS.run_streaming = stream; Q.datetime = Now; Q.W._api = lambda *a, **k: {}
        try: Q.run_claude({"ref": "task-1", "title": "T"}, {"id": 1, "title": "T", "stage": "implementing" if mode == "build" else "todo", "description": ""}, mode)
        finally: Q.WS.run_streaming, Q.datetime, Q.W._api = real
        return seen["cmd"]

    def test_prompt_uses_the_image_paths(self):
        cmd = self.prompt("plan", 3); text = cmd[2]; tools = " ".join(cmd)
        self.assertIn("OVERNIGHT", text); self.assertIn(os.path.join(Q.CODE, "tasks_api.py"), text); self.assertIn(Q.APP + "/addon_call.py", text)
        for old in ("claude_scripts/work_queue", "ih_addon_call", "{TASKS_API}"):
            self.assertNotIn(old, text); self.assertNotIn(old, tools)
        self.assertIn("--disallowedTools", cmd)

    def test_approved_work_by_day_gets_the_day_rules(self):
        text = self.prompt("build", 12)[2]
        self.assertIn("daytime work-queue Claude", text); self.assertNotIn("OVERNIGHT", text); self.assertIn("OUTSIDE CONTACT IS ALLOWED", text)

    def test_claude_run_does_not_inherit_the_state_paths(self):
        env = Q.child_env()
        for k in ("WQ_DIR", "TASK_FLOW_STATE", "IH_MERGE_ACK_MSG"): self.assertNotIn(k, env)

    def test_missing_extras_are_skipped(self):
        item = {"title": "T", "ref": "r", "instruction": ""}
        self.assertIn("skipped", Q.run_plan(item)["summary"])
        self.assertIn("not on this system", Q.run_review_batch(item)["summary"])

    def test_merge_ack_answers_only_with_the_option(self):
        calls = []; real = Q.subprocess.run
        Q.subprocess.run = lambda args, **kw: (calls.append(args), SimpleNamespace(stdout="", stderr="", returncode=0))[1]
        stamp = os.path.join(Q.D, ".merge_ack_at")
        try:
            for msg in ("", "123"):
                if os.path.exists(stamp): os.remove(stamp)
                os.environ["IH_MERGE_ACK_MSG"] = msg; Q.merge_ack()
        finally: Q.subprocess.run = real; os.environ.pop("IH_MERGE_ACK_MSG", None)
        self.assertNotIn("--answer", calls[0]); self.assertEqual(calls[1][-2:], ["--answer", "123"])


if __name__ == "__main__": unittest.main()

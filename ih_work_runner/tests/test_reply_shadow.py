import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import reply_shadow as R


def fake_call(events, code=200):
    def call(argv, out=print):
        out(code, json.dumps({"ok": True, "events": events})); return 0
    return call


class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        R.STATE.update(seen=0, replied=0, failed=0)

    def test_saves_reply_and_moves_cursor(self):
        evs = [{"id": 5, "type": "message", "text": "hello"}, {"id": 6, "type": "reaction"}]
        out = R.step("alex", self.d, fake_call(evs), ask=lambda k, p: "hi back")
        self.assertEqual(out, "saved"); self.assertEqual(R.read_cursor("alex", self.d), 6)
        p = os.path.join(R.folder("alex", self.d), "5.json")
        self.assertEqual(json.load(open(p))["reply"], "hi back")
        self.assertEqual(oct(os.stat(p).st_mode & 0o777), "0o600")

    def test_failure_keeps_cursor(self):
        out = R.step("alex", self.d, fake_call([{"id": 3, "type": "message", "text": "x"}]), ask=lambda k, p: "")
        self.assertEqual(out, "failed"); self.assertEqual(R.read_cursor("alex", self.d), 0)

    def test_non_message_skipped_without_claude(self):
        def boom(k, p): raise AssertionError("claude must not run")
        out = R.step("alex", self.d, fake_call([{"id": 9, "type": "checkin_due"}]), ask=boom)
        self.assertEqual(out, "skipped"); self.assertEqual(R.read_cursor("alex", self.d), 9)

    def test_http_error_is_idle(self):
        self.assertEqual(R.step("alex", self.d, fake_call([], code=500), ask=lambda k, p: "x"), "idle")

    def test_claude_gets_no_tools(self):
        seen = {}
        class P: returncode = 0; stdout = " ok \n"
        def run(cmd, **kw): seen["cmd"] = cmd; return P()
        self.assertEqual(R.ask_claude("alex", "p", run=run), "ok")
        c = seen["cmd"]; i = c.index("--disallowedTools")
        for t in ("Bash", "Edit", "Write", "Read"): self.assertIn(t, c[i:])
        self.assertNotIn("--allowedTools", c)

    def test_persona_key(self):
        self.assertEqual(R.persona_key("alex"), "alex")
        for bad in (None, "", "off", "../x", "Alex B", "a/b"):
            self.assertEqual(R.persona_key(bad), "off")

    def test_loop_off_does_nothing(self):
        st = R.loop(lambda: {"reply_shadow": "off"}, once=True)
        self.assertFalse(st["on"])

    def test_keeps_only_recent_files(self):
        R.KEEP = 3
        try:
            for i in range(1, 7): R.save("alex", [i], "r", self.d)
        finally:
            R.KEEP = 200
        self.assertEqual(len([n for n in os.listdir(R.folder("alex", self.d)) if n.endswith(".json")]), 3)


if __name__ == "__main__":
    unittest.main()

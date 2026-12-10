"""Provisioner generates api_token, outbox_token and signing_key when empty (mocked Supervisor)."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import provisioner

REPO = "r1"


class FakeSup:
    def __init__(self, options, state="stopped", fail_save=False):
        self.options, self.state, self.fail_save, self.calls = options, state, fail_save, []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path))
        if path == "/addons/self/info":
            return {"slug": "abc_ih_orchestrator", "repository": REPO}
        if path == "/addons":
            return {"addons": [{"slug": "abc_ih_foo", "repository": REPO}]}
        if path == "/addons/abc_ih_foo/info":
            return {"repository": REPO, "state": self.state, "options": dict(self.options),
                    "schema": {"api_token": "password", "outbox_token": "password", "signing_key": "password",
                               "note": "str?"}}
        if path == "/addons/abc_ih_foo/options":
            if self.fail_save:
                raise provisioner.SupError("http_400")
            self.options = dict(body["options"])
            return {}
        return {}


class Gen(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.logs = []

    def prov(self, sup):
        return provisioner.Provisioner(self.d, sup=sup, log=self.logs.append, sleep=lambda s: None)

    def test_fills_empty_and_keeps_existing(self):
        sup = FakeSup({"api_token": "", "outbox_token": "keep", "signing_key": None})
        st = self.prov(sup).run()
        self.assertEqual(st["addons"]["ih_foo"]["filled"], ["api_token", "signing_key"])
        self.assertEqual(sup.options["outbox_token"], "keep")
        self.assertGreaterEqual(len(sup.options["api_token"]), 32)
        self.assertNotEqual(sup.options["api_token"], sup.options["signing_key"])

    def test_stable_and_not_logged(self):
        sup = FakeSup({})
        p = self.prov(sup)
        p.run()
        first = dict(sup.options)
        sup.options = {"api_token": "", "outbox_token": "", "signing_key": ""}   # operator cleared them
        p.run()
        self.assertEqual(sup.options["api_token"], first["api_token"])   # same value from hub.json
        blob = json.dumps(self.logs) + json.dumps(p.get_status())
        for v in first.values():
            self.assertNotIn(v, blob)

    def test_failed_save_stores_nothing(self):
        sup = FakeSup({}, fail_save=True)
        p = self.prov(sup)
        p.run()
        self.assertNotIn("api_token", p.load_hub()["addon"].get("ih_foo", {}))

    def test_restarts_started_addon(self):
        sup = FakeSup({}, state="started")
        self.prov(sup).run()
        self.assertIn(("POST", "/addons/abc_ih_foo/restart"), sup.calls)


if __name__ == "__main__":
    unittest.main()

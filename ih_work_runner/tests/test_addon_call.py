"""addon_call tests with a fake broker and a fake add-on (no network)."""
import io, json, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import addon_call as A
import runner as R

KEY, TOKEN = "k" * 20, "tok-SECRET-123456"
OPTS = {"module_key": KEY, "orchestrator_url": "http://orch:8790"}


class Resp(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data if isinstance(data, bytes) else json.dumps(data).encode()); self.status = status
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Fake:
    """Fake broker + fake add-on. Records requests."""
    def __init__(self, secret=TOKEN, row=None, echo=False, broker_code=None):
        self.secret, self.echo, self.broker_code = secret, echo, broker_code
        self.row = row if row is not None else {"name": "ih_email", "url": "http://addon-host:8845", "port": 8845, "up": True}
        self.seen = []
    def __call__(self, req, timeout=0):
        self.seen.append(req)
        u = req.full_url
        if u.startswith("http://orch:8790/broker/"):
            if self.broker_code: raise urllib.error.HTTPError(u, self.broker_code, "x", {}, io.BytesIO(b""))
            assert req.get_header("X-ih-module") == "ih_work_runner"
            assert req.get_header("Authorization") == "Bearer " + A.bearer(KEY)
            if "/secret/" in u:
                return Resp({"name": "n", "value": self.secret} if self.secret else {"name": "n"})
            return Resp(self.row)
        body = ("echo " + req.headers.get("Authorization", "")) if self.echo else '{"ok": true}'
        return Resp(body.encode())


def call(argv, fake, options=OPTS):
    out = []
    rc = A.run(argv, options=options, opener=fake, out=lambda *a: out.append(" ".join(str(x) for x in a)))
    return rc, "\n".join(out)


class AddonCall(unittest.TestCase):
    def test_get_uses_broker_token_and_address(self):
        f = Fake(); rc, out = call(["ih_email", "GET", "/health"], f)
        self.assertEqual(rc, 0); self.assertEqual(out, '200 {"ok": true}')
        last = f.seen[-1]
        self.assertEqual(last.full_url, "http://addon-host:8845/health")
        self.assertEqual(last.get_header("Authorization"), "Bearer " + TOKEN)
        self.assertEqual(f.seen[0].full_url, "http://orch:8790/broker/secret/ih_email_token")

    def test_token_and_key_never_in_output(self):
        f = Fake(echo=True); rc, out = call(["ih_email", "POST", "/send", '{"confirmed": true}'], f)
        self.assertEqual(rc, 0); self.assertNotIn(TOKEN, out); self.assertNotIn(KEY, out); self.assertIn("***", out)
        self.assertEqual(f.seen[-1].data, b'{"confirmed": true}')

    def test_broker_refusal_is_clean(self):
        rc, out = call(["ih_email", "GET", "/health"], Fake(broker_code=403))
        self.assertEqual(rc, 3); self.assertIn("http 403", out); self.assertNotIn(KEY, out)

    def test_no_token_from_broker(self):
        rc, out = call(["ih_email", "GET", "/health"], Fake(secret=None))
        self.assertEqual(rc, 3); self.assertIn("no token", out)

    def test_missing_key(self):
        rc, out = call(["ih_email", "GET", "/health"], Fake(), options={})
        self.assertEqual(rc, 3); self.assertIn("module_key", out)

    def test_bad_usage(self):
        for argv in ([], ["ih_email"], ["ih_email", "GET", "health"], ["evil", "GET", "/x"], ["ih_email", "TRACE", "/x"], ["ih_../x", "GET", "/x"]):
            self.assertEqual(call(argv, Fake())[0], 2, argv)

    def test_port_override_and_no_auth(self):
        f = Fake(); rc, _ = call(["ih_email", "GET", "/h", "--port", "9000", "--no-auth"], f)
        self.assertEqual(rc, 0); self.assertEqual(f.seen[-1].full_url, "http://addon-host:9000/h")
        self.assertIsNone(f.seen[-1].get_header("Authorization"))
        self.assertEqual(len(f.seen), 2)   # addon lookup + call, no secret request

    def test_no_address(self):
        rc, out = call(["ih_email", "GET", "/h"], Fake(row={"name": "ih_email"}))
        self.assertEqual(rc, 3); self.assertIn("no address", out)

    def test_http_error_from_addon_is_printed(self):
        def op(req, timeout=0):
            if "/broker/" in req.full_url: return Fake()(req)
            raise urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(b"nope " + TOKEN.encode()))
        rc, out = call(["ih_email", "GET", "/h"], op)
        self.assertEqual(rc, 0); self.assertTrue(out.startswith("401 nope ***"))


class RunnerSide(unittest.TestCase):
    def test_module_key_not_in_options_or_env(self):
        f = os.path.join(os.environ.get("TMPDIR", "/tmp"), "wr_opts_test.json")
        json.dump({"module_key": KEY, "ingest_token": "ing" * 5, "work_token": "w" * 10}, open(f, "w"))
        try:
            o = R.read_options(f)
        finally:
            os.remove(f)
        self.assertNotIn("module_key", o); self.assertNotIn(KEY, json.dumps(R.build_env(o, base={})))
        self.assertEqual(o["orchestrator_url"], R.DEFAULT_ORCH)

    def test_push_manifest(self):
        seen = []
        def op(req, timeout=0): seen.append(req); return Resp({}, 200)
        o = {"ingest_token": "ing" * 5, "orchestrator_url": "http://orch:8790", "mode": "dry"}
        self.assertTrue(R.push_manifest(o, opener=op))
        body = json.loads(seen[0].data); m = body["manifests"][0]
        self.assertEqual(m["name"], "ih_work_runner"); self.assertIn("ih_email_token", m["declares_secrets"])
        self.assertEqual(seen[0].full_url, "http://orch:8790/ingest")
        self.assertFalse(R.push_manifest({"ingest_token": "", "orchestrator_url": "x"}, opener=op))   # no token: no push

    def test_push_failure_is_silent_and_token_not_logged(self):
        logs = []
        def op(req, timeout=0): raise OSError("down")
        self.assertFalse(R.push_manifest({"ingest_token": "ingSECRET", "orchestrator_url": "http://o", "mode": "dry"}, opener=op, log=logs.append))
        self.assertNotIn("ingSECRET", " ".join(logs))


if __name__ == "__main__":
    unittest.main()

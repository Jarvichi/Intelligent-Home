import json, os, sys, tempfile, time, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import main


class ParcelCheck(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(main.parse_verdict("Yes, a box"), "yes")
        self.assertEqual(main.parse_verdict(" No."), "no")
        self.assertEqual(main.parse_verdict("maybe"), "unsure")
        self.assertEqual(main.parse_verdict(None), "unsure")

    def test_wanted(self):
        self.assertTrue(main.wanted("front_door_20261113.jpg", ["front_door"]))
        self.assertFalse(main.wanted("back_garden_1.jpg", ["front_door"]))
        self.assertFalse(main.wanted("front_door_1.png", ["front_door"]))

    def test_scan_logs_once_and_skips_fresh_pictures(self):
        d = tempfile.mkdtemp(); log = os.path.join(d, "v.jsonl")
        old, fresh = os.path.join(d, "front_door_1.jpg"), os.path.join(d, "front_door_2.jpg")
        for p in (old, fresh):
            open(p, "wb").write(b"x")
        os.utime(old, (time.time() - 600, time.time() - 600))
        opts = {"snapshot_dir": d, "cameras": "front_door", "recheck_after_seconds": 120, "max_age_seconds": 9999, "ai_layer_url": "http://x", "api_token": "t", "timeout_seconds": 5}
        orig, om = main.ask, main.layer_ready; main.ask = lambda o, b, n="x", q="": "Yes there is a parcel";main.layer_ready = lambda o: True
        try:
            done = set(); main.scan(opts, done, log); main.scan(opts, done, log)
        finally:
            main.ask, main.layer_ready = orig, om
        rows = [json.loads(l) for l in open(log)]
        self.assertEqual([r["file"] for r in rows], ["front_door_1.jpg"]); self.assertEqual(rows[0]["verdict"], "yes")

    def test_nothing_is_checked_until_the_layer_answers(self):
        d = tempfile.mkdtemp(); log = os.path.join(d, "v.jsonl"); p = os.path.join(d, "front_door_1.jpg")
        open(p, "wb").write(b"x"); os.utime(p, (time.time() - 600, time.time() - 600))
        opts = {"snapshot_dir": d, "cameras": "front_door", "recheck_after_seconds": 0, "ai_layer_url": "http://127.0.0.1:9", "api_token": "t", "timeout_seconds": 5}
        called = []; orig = main.ask; main.ask = lambda o, b, n="x", q="": called.append(1) or "yes"
        try:
            main.scan(opts, set(), log)       # layer unreachable: nothing asked, nothing logged
        finally:
            main.ask = orig
        self.assertEqual(called, []); self.assertFalse(os.path.exists(log)); self.assertFalse(main.STATE["ai_layer_ok"]); self.assertIn("not reachable", main.STATE["last_error"])

    def test_ask_sends_vision_request_to_the_layer(self):
        seen = {}
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s, n=-1): return json.dumps({"ok": True, "answer": "No."}).encode()
        orig = main.urllib.request.urlopen
        def fake(req, timeout=None):
            seen["url"], seen["auth"], seen["body"] = req.full_url, req.get_header("Authorization"), json.loads(req.data)
            return R()
        main.urllib.request.urlopen = fake
        try:
            ans = main.ask({"ai_layer_url": "http://x:8801/", "api_token": "tok", "timeout_seconds": 5}, b"\xff\xd8\xff", "front door 1.jpg")
        finally:
            main.urllib.request.urlopen = orig
        self.assertEqual(ans, "No.")
        self.assertEqual(seen["url"], "http://x:8801/request"); self.assertEqual(seen["auth"], "Bearer tok")
        self.assertEqual(seen["body"]["capability"], "vision"); self.assertEqual(seen["body"]["caller"], "ih_parcel_check")
        self.assertRegex(seen["body"]["request_id"], r"^[A-Za-z0-9._:-]{1,64}$")

    def test_get_checks_default_validation_and_dupes(self):
        self.assertEqual([c["name"] for c in main.get_checks({"cameras": "a,b"})], ["parcel"])
        self.assertEqual(main.get_checks({"cameras": "a,b"})[0]["cams"], ["a", "b"])
        good = {"name": "car", "cameras": "drive", "question": "Car?"}
        got = main.get_checks({"cameras": "a", "checks": [good, dict(good), {"name": "", "cameras": "x", "question": "q"}, {"name": "n", "cameras": "x"}]})
        self.assertEqual([c["name"] for c in got], ["car"])
        long = main.get_checks({"cameras": "a", "checks": [{"name": "n" * 99, "cameras": "x", "question": "q" * 999}]})[0]
        self.assertEqual((len(long["name"]), len(long["question"])), (40, 300))

    def test_several_checks_per_picture_logged_separately(self):
        d = tempfile.mkdtemp(); log = os.path.join(d, "v.jsonl"); p = os.path.join(d, "drive_1.jpg")
        open(p, "wb").write(b"x"); os.utime(p, (time.time() - 600, time.time() - 600))
        opts = {"snapshot_dir": d, "cameras": "front_door", "recheck_after_seconds": 120, "max_age_seconds": 9999, "ai_layer_url": "http://x", "api_token": "t", "timeout_seconds": 5,
                "checks": [{"name": "car", "cameras": "drive", "question": "Car?"}, {"name": "bins", "cameras": "drive", "question": "Bins?"},
                           {"name": "person", "cameras": "front_door", "question": "Person?"}]}
        asked = []
        orig, om = main.ask, main.layer_ready
        main.ask = lambda o, b, n="x", q="": asked.append(q) or ("Yes" if q == "Car?" else "No"); main.layer_ready = lambda o: True
        try:
            done = set(); main.scan(opts, done, log); main.scan(opts, done, log)
        finally:
            main.ask, main.layer_ready = orig, om
        rows = [json.loads(l) for l in open(log)]
        self.assertEqual(asked, ["Car?", "Bins?"])
        self.assertEqual([(r["check"], r["verdict"]) for r in rows], [("car", "yes"), ("bins", "no")])
        self.assertEqual(main.STATE["checks"]["car"]["verdict"], "yes")

    def _setup(self, age, **extra):
        d = tempfile.mkdtemp(); log = os.path.join(d, "v.jsonl"); p = os.path.join(d, "front_door_1.jpg")
        open(p, "wb").write(b"x"); os.utime(p, (time.time() - age, time.time() - age))
        opts = {"snapshot_dir": d, "cameras": "front_door", "recheck_after_seconds": 0, "ai_layer_url": "http://x", "api_token": "t",
                "timeout_seconds": 300, "max_age_seconds": 30, "max_calls_per_day": 30, **extra}
        main.STATE.pop("cap_day", None); main.STATE["calls_mem"] = 0; main.DBH["db"] = None
        return opts, log

    def _run(self, opts, log, fn, done=None, times=1):
        orig, om = main.ask, main.layer_ready; main.ask = fn; main.layer_ready = lambda o: True
        done = set() if done is None else done
        try:
            with mock.patch.object(main.time, "sleep"):
                for _ in range(times):
                    main.scan(opts, done, log)
        finally:
            main.ask, main.layer_ready = orig, om
        return done

    def test_old_picture_makes_no_call(self):
        opts, log = self._setup(600); called = []
        done = self._run(opts, log, lambda *a: called.append(1) or "yes")
        self.assertEqual(called, []); self.assertEqual(len(done), 1)

    def test_quick_error_is_tried_three_times_then_left(self):
        opts, log = self._setup(5); called = []
        def boom(*a): called.append(1); raise OSError("down")
        with mock.patch.object(main.time, "sleep"):
            self._run(opts, log, boom, times=3)
        self.assertEqual(len(called), 3)   # 3 tries for the one picture, then it is done; later scans do not repeat it

    def test_cap_error_stops_calls_until_tomorrow(self):
        opts, log = self._setup(5); called = []
        def cap(*a): called.append(1); raise RuntimeError("daily spend cap reached")
        dn = self._run(opts, log, cap)
        p2 = os.path.join(opts["snapshot_dir"], "front_door_2.jpg"); open(p2, "wb").write(b"x")
        self._run(opts, log, cap, done=dn)
        self.assertEqual(len(called), 1); self.assertEqual(main.STATE["cap_day"], main.day_start())
        main.STATE["cap_day"] = main.day_start() - 86400   # yesterday's cap no longer blocks
        p3 = os.path.join(opts["snapshot_dir"], "front_door_3.jpg"); open(p3, "wb").write(b"x")
        self._run(opts, log, lambda *a: called.append(1) or "no", done=dn)
        self.assertEqual(len(called), 2)

    def test_no_agent_for_capability_is_not_a_spend_cap(self):
        msg = "No agent is available for capability 'vision'."   # the AI layer's answer when no vision agent is up
        opts, log = self._setup(5); called = []
        def none(*a): called.append(1); raise RuntimeError(msg)
        dn = self._run(opts, log, none)
        self.assertNotIn("cap_day", main.STATE)
        open(os.path.join(opts["snapshot_dir"], "front_door_2.jpg"), "wb").write(b"x")
        self._run(opts, log, lambda *a: called.append(1) or "no", done=dn)
        self.assertEqual(len(called), 4)   # 3 tries for the first picture, then the next one is still asked

    def test_cap_words_match_whole_words_only(self):
        for text in ("daily spend cap reached", "spend_cap", "cap", "quota exceeded", "rate limit", "usage limits reached",
                     "you are rate limited", "monthly budget used", "HTTP Error 429: Too Many Requests", "tokens exhausted"):
            self.assertTrue(main.is_cap_error(text), text)
        for text in ("no agent for capability 'vision'", "capture failed", "unlimited", "suspended"):
            self.assertFalse(main.is_cap_error(text), text)

    def test_daily_ceiling_stops_calls(self):
        opts, log = self._setup(5, max_calls_per_day=2); called = []
        for i in range(2, 6):
            open(os.path.join(opts["snapshot_dir"], "front_door_%d.jpg" % i), "wb").write(b"x")
        self._run(opts, log, lambda *a: called.append(1) or "no")
        self.assertEqual(len(called), 2)

    def test_fresh_picture_is_asked_once(self):
        opts, log = self._setup(5); called = []
        self._run(opts, log, lambda *a: called.append(1) or "Yes", times=3)
        self.assertEqual(len(called), 1); self.assertEqual(len(open(log).readlines()), 1)

    def test_ask_uses_the_configured_timeout(self):
        seen = {}
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s, n=-1): return json.dumps({"ok": True, "answer": "No"}).encode()
        orig = main.urllib.request.urlopen
        main.urllib.request.urlopen = lambda req, timeout=None: seen.update(t=timeout) or R()
        try:
            main.ask({"ai_layer_url": "http://x", "api_token": "t", "timeout_seconds": 300}, b"x")
        finally:
            main.urllib.request.urlopen = orig
        self.assertEqual(seen["t"], 300)

    def test_ask_uses_the_given_question(self):
        seen = {}
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s, n=-1): return json.dumps({"ok": True, "answer": "Yes"}).encode()
        orig = main.urllib.request.urlopen
        main.urllib.request.urlopen = lambda req, timeout=None: seen.update(b=json.loads(req.data)) or R()
        try:
            main.ask({"ai_layer_url": "http://x", "api_token": "t", "timeout_seconds": 5}, b"x", "a.jpg", "Bins out?")
        finally:
            main.urllib.request.urlopen = orig
        self.assertEqual(seen["b"]["text"], "Bins out?")

    def test_errors_endpoint_on_plain_api(self):
        import threading, urllib.request
        srv = main.QuietServer(("127.0.0.1", 0), main.make_handler(False))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            body = urllib.request.urlopen("http://127.0.0.1:%d/errors" % srv.server_address[1], timeout=5).read()
        finally:
            srv.shutdown()
        self.assertIsInstance(json.loads(body), list)

    def test_verdicts_endpoint_on_plain_api(self):
        import threading, urllib.request
        srv = main.QuietServer(("127.0.0.1", 0), main.make_handler(False))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            body = urllib.request.urlopen("http://127.0.0.1:%d/verdicts" % srv.server_address[1], timeout=5).read()
        finally:
            srv.shutdown()
        self.assertIsInstance(json.loads(body), list)


    def test_timing_stats(self):
        import tempfile, os
        main.open_db(os.path.join(tempfile.mkdtemp(), "t.db"))
        for sec, out in ((4, "ok"), (8, "ok"), (20, "timeout"), (1, "error")):
            main.db_add_timing(sec, out)
        t = main.timing_stats()
        self.assertEqual((t["calls"], t["ok"], t["timeouts"], t["errors"], t["min"], t["max"], t["avg"], t["slowest_timeout"]), (4, 2, 1, 1, 4.0, 8.0, 6.0, 20.0))
        main.DBH["db"] = None


if __name__ == "__main__":
    unittest.main()

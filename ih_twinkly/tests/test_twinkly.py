import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import effects, main, twinkly
from ihlib import db as ihdb


class Resp:
    def __init__(self, obj): self.b = json.dumps(obj).encode()
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False


class FakeTree:
    """Stands in for the tree: records every call; the movie endpoint can answer 404 like older firmware."""
    def __init__(self, mode="off", old_fw=False):
        self.calls, self.mode, self.old_fw, self.uploads = [], mode, old_fw, []
    def __call__(self, req, timeout=0):
        path = req.full_url.split("/xled/v1/")[1]
        body = req.data
        self.calls.append((req.get_method(), path))
        if path == "login":
            return Resp({"authentication_token": "tok", "challenge-response": "00ff", "code": 1000})
        if path == "verify":
            assert json.loads(body)["challenge-response"] == twinkly.response_for(bytes.fromhex("00ff"))
            return Resp({"code": 1000})
        assert req.headers.get("X-auth-token") == "tok"
        if path == "led/mode" and req.get_method() == "GET":
            return Resp({"mode": self.mode, "code": 1000})
        if path == "led/mode":
            self.mode = json.loads(body)["mode"]
            return Resp({"code": 1000})
        if path == "led/movie/full":
            if self.old_fw:
                raise urllib.error.HTTPError(req.full_url, 404, "x", {}, None)
            self.uploads.append(body)
            return Resp({"code": 1000, "frames_number": 1})
        if path == "led/movies/full":
            self.uploads.append(body)
        return Resp({"code": 1000})


class Rc4(unittest.TestCase):
    def test_known_vector(self):   # RFC 6229 style check: key "Key", plaintext "Plaintext"
        self.assertEqual(twinkly.rc4(b"Key", b"Plaintext").hex(), "bbf316e8d940af0ad3")
    def test_response_is_sha1_hex(self):
        self.assertEqual(len(twinkly.response_for(b"abc")), 40)


class Effects(unittest.TestCase):
    def test_every_pattern_has_right_frame_size(self):
        for p in effects.PATTERNS:
            fr = effects.build_frames({"pattern": p, "colours": ["#ff0000", "#00ff00", "#0000ff"], "speed": 5}, 250)
            self.assertTrue(0 < len(fr) <= effects.MAX_FRAMES, p)
            self.assertTrue(all(len(f) == 750 for f in fr), p)
    def test_deterministic(self):
        s = {"pattern": "twinkle", "colours": ["#ffffff"], "speed": 3}
        self.assertEqual(effects.build_frames(s, 50), effects.build_frames(s, 50))
    def test_fade_ends_where_it_starts(self):
        fr = effects.build_frames({"pattern": "fade", "colours": ["#000000", "#ffffff"], "speed": 5}, 2)
        self.assertEqual(fr[0][:3], b"\x00\x00\x00")
    def test_validation(self):
        for bad in ({"pattern": "x", "colours": ["#fff000"]}, {"pattern": "chase", "colours": []},
                    {"pattern": "chase", "colours": ["red"]}, {"pattern": "chase", "colours": ["#ff0000"], "speed": 11}):
            with self.assertRaises(ValueError): effects.clean(bad)
        self.assertEqual(len(effects.clean({"pattern": "chase", "colours": ["#ff0000"] * 5})["colours"]), 3)
    def test_speed_to_delay(self):
        self.assertEqual((effects.delay_ms(1), effects.delay_ms(10)), (500, 50))


class Smooth(unittest.TestCase):
    def fade(self, smooth=None, speed=5, cols=2):
        d = {"pattern": "fade", "colours": ["#ff0000", "#00ff00", "#0000ff"][:cols], "speed": speed}
        if smooth is not None: d["smooth"] = smooth
        return d
    def test_more_steps_at_higher_smooth(self):
        n = [len(effects.build_frames(self.fade(s), 3)) for s in range(1, 11)]
        self.assertEqual(n, sorted(n)); self.assertGreater(n[-1], n[0])
        self.assertGreater(effects.plan(self.fade(9))["ups"], effects.plan(self.fade(2))["ups"])
    def test_duration_constant(self):
        for sp in (1, 5, 10):
            tot = [effects.plan(self.fade(s, sp))["steps"] * effects.plan(self.fade(s, sp))["delay_ms"] for s in (2, 4, 5, 6)]
            self.assertLessEqual(max(tot) - min(tot), 2 * 6, (sp, tot))   # rounding of the delay only
        p = effects.plan(self.fade(5, 5)); self.assertAlmostEqual(p["steps"] * p["delay_ms"], 24 * effects.delay_ms(5), delta=p["steps"])
    def test_frame_cap_and_min_delay(self):
        p = effects.plan(self.fade(10, 1, cols=3))
        self.assertEqual((p["capped"], p["frames"]), ("frames", 240))
        self.assertEqual(len(effects.build_frames(self.fade(10, 1, cols=3), 2)), 240)
        p = effects.plan(self.fade(10, 10, cols=2))
        self.assertEqual(p["capped"], "delay"); self.assertGreaterEqual(p["delay_ms"], effects.MIN_DELAY_MS)
        for sp in (1, 10):
            for sm in range(1, 11):
                for pat in ("fade", "rainbow"):
                    q = effects.plan({**self.fade(sm, sp, 3), "pattern": pat})
                    self.assertLessEqual(q["frames"], effects.MAX_FRAMES); self.assertGreaterEqual(q["delay_ms"], effects.MIN_DELAY_MS)
    def test_rainbow_default_is_unchanged(self):
        self.assertEqual(len(effects.build_frames({"pattern": "rainbow", "colours": [], "speed": 5}, 3)), 60)
        self.assertGreater(len(effects.build_frames({"pattern": "rainbow", "colours": [], "speed": 5, "smooth": 8}, 3)), 60)
    def test_chase_twinkle_ignore(self):
        for p in ("chase", "twinkle"):
            a = {"pattern": p, "colours": ["#ff0000"], "speed": 5}
            self.assertEqual(effects.build_frames(a, 5), effects.build_frames({**a, "smooth": 10}, 5))
            self.assertIsNone(effects.plan(a)["steps"])
    def test_old_spec_defaults_and_validation(self):
        self.assertEqual(effects.clean({"pattern": "fade", "colours": ["#ff0000"]})["smooth"], 5)
        self.assertGreaterEqual(effects.plan(self.fade())["steps"], 24)   # default is at least as smooth as the old 24 steps
        for bad in (0, 11, "x"):
            with self.assertRaises(ValueError): effects.clean({**self.fade(), "smooth": bad})
    def test_migration_keeps_old_rows(self):
        d = tempfile.mkdtemp(); path = os.path.join(d, "ih.db")
        old = ihdb.open_db(path, main.MIGRATIONS[:2])
        old.execute("INSERT INTO effects(name, pattern, colours, speed, created) VALUES('Old','fade','[\"#ff0000\"]',3,1)")
        old.close()
        main.CTX["db"] = ihdb.open_db(path, main.MIGRATIONS)
        e = main.list_effects()[0]; self.assertEqual((e["name"], e["smooth"]), ("Old", 5))
        main.save_effect({"name": "Old", "pattern": "fade", "colours": ["#ff0000"], "speed": 3, "smooth": 8})
        self.assertEqual(main.list_effects()[0]["smooth"], 8)


class Client(unittest.TestCase):
    def test_login_and_upload_new_firmware(self):
        f = FakeTree(); t = twinkly.Tree("tree", opener=f)
        t.upload_movie([b"\x01" * 6, b"\x02" * 6], 2, 100)
        self.assertEqual(f.uploads, [b"\x01" * 6 + b"\x02" * 6])
        self.assertIn(("POST", "led/movie/config"), f.calls)
        self.assertNotIn("timer", [c[1] for c in f.calls])
    def test_old_firmware_fallback(self):
        f = FakeTree(old_fw=True); t = twinkly.Tree("tree", opener=f)
        t.upload_movie([b"\x01" * 6], 2, 100)
        self.assertIn(("POST", "led/movies/new"), f.calls); self.assertEqual(len(f.uploads), 1)
    def test_wrong_size_refused(self):
        with self.assertRaises(twinkly.TwinklyError): twinkly.Tree("t", opener=FakeTree()).upload_movie([b"\x01" * 5], 2, 100)


class App(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        main.CTX.update(db=ihdb.open_db(os.path.join(self.d, "ih.db"), main.MIGRATIONS), leds=4, preview=None, error=None)
    def tree(self, **kw):
        self.f = FakeTree(**kw); main.CTX["tree"] = twinkly.Tree("tree", opener=self.f)
    def tearDown(self):
        main.cancel_preview(restore=False)
    def spec(self, name="Red"):
        return {"name": name, "pattern": "chase", "colours": ["#ff0000", "#00ff00"], "speed": 4}
    def test_save_update_delete(self):
        main.save_effect(self.spec()); main.save_effect({**self.spec(), "speed": 9})
        e = main.list_effects(); self.assertEqual((len(e), e[0]["speed"]), (1, 9))
        main.delete_effect(e[0]["id"]); self.assertEqual(main.list_effects(), [])
    def test_save_needs_name(self):
        with self.assertRaises(ValueError): main.save_effect({**self.spec(), "name": " "})
    def test_apply_when_off_stays_off(self):
        self.tree(mode="off"); main.save_effect(self.spec())
        main.apply_saved(main.list_effects()[0]["id"])
        self.assertEqual(self.f.mode, "off"); self.assertEqual(len(self.f.uploads), 1)
    def test_apply_when_on_selects_movie(self):
        self.tree(mode="effect"); main.save_effect(self.spec())
        main.apply_saved(main.list_effects()[0]["id"]); self.assertEqual(self.f.mode, "movie")
    def test_preview_goes_back(self):
        self.tree(mode="off")
        main.preview(self.spec(), seconds=300)
        self.assertEqual(self.f.mode, "movie")
        main.cancel_preview(True); self.assertEqual(self.f.mode, "off")
    def test_second_preview_keeps_first_state(self):
        self.tree(mode="effect")
        main.preview(self.spec(), 300); main.preview(self.spec("b"), 300)
        main.cancel_preview(True); self.assertEqual(self.f.mode, "effect")
    def test_preview_after_movie_resends_last_applied(self):
        self.tree(mode="movie"); main.save_effect(self.spec())
        main.apply_saved(main.list_effects()[0]["id"])
        main.preview({**self.spec("x"), "pattern": "fade"}, 300)
        n = len(self.f.uploads); main.cancel_preview(True)
        self.assertEqual(len(self.f.uploads), n + 1); self.assertEqual(self.f.mode, "movie")
    def test_no_tree_set(self):
        main.CTX["tree"] = None
        with self.assertRaises(twinkly.TwinklyError): main.preview(self.spec())
        self.assertFalse(main.status()["tree_set"])


class Http(unittest.TestCase):
    def test_api_and_guard(self):
        d = tempfile.mkdtemp()
        main.CTX.update(db=ihdb.open_db(os.path.join(d, "ih.db"), main.MIGRATIONS), tree=None, preview=None, error=None)
        main.INGRESS_PEER = ""
        srv = main.QuietServer(("127.0.0.1", 0), main.make_handler(True))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:%d" % srv.server_address[1]
        def post(p, b):
            r = urllib.request.Request(url + p, data=json.dumps(b).encode(), method="POST")
            try:
                with urllib.request.urlopen(r, timeout=5) as x: return x.status, json.loads(x.read())
            except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
        self.assertEqual(post("/api/save", {"name": "A", "pattern": "fade", "colours": ["#112233"], "speed": 2})[0], 200)
        self.assertEqual(post("/api/save", {"name": "A", "pattern": "nope"})[0], 400)
        self.assertEqual(post("/api/save", {"name": "B", "pattern": "fade", "colours": ["#112233"], "smooth": 99})[0], 400)
        c, pl = post("/api/plan", {"pattern": "fade", "colours": ["#112233", "#445566"], "speed": 5, "smooth": 7})
        self.assertEqual((c, pl["steps"]), (200, 70))
        self.assertEqual(post("/api/preview", {"pattern": "fade", "colours": ["#112233"]})[0], 502)   # no tree host
        with urllib.request.urlopen(url + "/api/data", timeout=5) as r: j = json.loads(r.read())
        self.assertEqual(len(j["effects"]), 1); self.assertEqual(j["effects"][0]["smooth"], 5)
        for a in ("index.html", "ui.js", "ui.css", "ih-ui.js", "ih-ui.css", "ih-patterns.css", "ui.json"):
            self.assertTrue((os.path.join(os.path.dirname(main.__file__), "ui", a)) and os.path.isfile(os.path.join(os.path.dirname(main.__file__), "ui", a)), a)
        main.INGRESS_PEER = "172.30.32.2"
        with self.assertRaises(urllib.error.HTTPError) as c: urllib.request.urlopen(url + "/api/data", timeout=5)
        self.assertEqual(c.exception.code, 403)
        main.INGRESS_PEER = ""
        srv.shutdown()


if __name__ == "__main__":
    unittest.main()

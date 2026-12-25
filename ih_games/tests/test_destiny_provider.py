"""Destiny provider: weekly reset across summer time, option hour, block file, fake Bungie server. Synthetic data only."""
import datetime, json, os, sys, tempfile, threading, unittest, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import store as STORE
from providers import destiny as D  # noqa: E402

UTC = datetime.timezone.utc
LONDON = ZoneInfo("Europe/London")


class FakeBungie(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if "/Account/" in self.path:
            resp = {"activities": [{"period": "2026-07-14T16:00:00Z", "activityDetails": {"mode": 4, "directorActivityHash": 1},
                                    "values": {"kills": {"basic": {"value": 9}}, "deaths": {"basic": {"value": 1}},
                                               "activityDurationSeconds": {"basic": {"value": 600}}}}]}
        elif "/Manifest/" in self.path:
            resp = {"displayProperties": {"name": "Test Raid"}}
        else:
            resp = {"characters": {"data": {"c1": {"classType": 1, "light": 500, "minutesPlayedTotal": 600,
                                                  "dateLastPlayed": "2026-07-14T16:30:00Z"}}}}
        body = json.dumps({"Response": resp}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


class Ctx:
    def __init__(self, data_dir, opts):
        self.data_dir, self.opts = data_dir, opts

    def open(self, req, timeout=20):
        return urllib.request.urlopen(req, timeout=timeout)


class Tests(unittest.TestCase):
    def test_reset_is_17_utc_all_year(self):
        winter = D.last_weekly_reset(datetime.datetime(2026, 12, 3, 12, 0, tzinfo=UTC))
        summer = D.last_weekly_reset(datetime.datetime(2026, 7, 16, 12, 0, tzinfo=UTC))
        self.assertEqual((winter.weekday(), winter.hour, winter.day), (1, 17, 1))
        self.assertEqual((summer.weekday(), summer.hour, summer.day), (1, 17, 14))

    def test_local_time_shows_gmt_and_bst(self):
        self.assertEqual(D.reset_local_hhmm(datetime.datetime(2026, 12, 3, 12, 0, tzinfo=UTC), LONDON), "17:00")
        self.assertEqual(D.reset_local_hhmm(datetime.datetime(2026, 7, 16, 12, 0, tzinfo=UTC), LONDON), "18:00")

    def test_reset_before_17_utc_on_tuesday_is_last_week(self):
        t = D.last_weekly_reset(datetime.datetime(2026, 12, 1, 16, 59, tzinfo=UTC))
        self.assertEqual(t.day, 24)  # 24 Nov
        self.assertEqual(t.month, 11)

    def test_option_hour_is_used(self):
        t = D.last_weekly_reset(datetime.datetime(2026, 12, 3, 12, 0, tzinfo=UTC), 16)
        self.assertEqual(t.hour, 16)

    def test_update_block_only_touches_the_block(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "n.md")
            open(p, "w").write("intro\n<!-- destiny:start (auto) -->\nold\n<!-- destiny:end -->\ntail\n")
            self.assertTrue(D.update_block(p, "## New\nline\n"))
            self.assertEqual(open(p).read(), "intro\n<!-- destiny:start (auto) -->\n## New\nline\n<!-- destiny:end -->\ntail\n")
            self.assertTrue(D.update_block(p, "## New\nline\n"))   # same again: stable
            self.assertEqual(open(p).read().count("## New"), 1)

    def test_update_block_missing_markers_or_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "n.md")
            self.assertFalse(D.update_block(p, "x"))
            open(p, "w").write("no markers\n")
            self.assertFalse(D.update_block(p, "x"))
            self.assertEqual(open(p).read(), "no markers\n")

    def test_run_with_fake_bungie_writes_block_and_feed(self):
        srv = HTTPServer(("127.0.0.1", 0), FakeBungie)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        old = D.BASE
        D.BASE = "http://127.0.0.1:%d" % srv.server_port
        self.addCleanup(setattr, D, "BASE", old)
        with tempfile.TemporaryDirectory() as d:
            note = os.path.join(d, "plays.md")
            open(note, "w").write("hi\n<!-- destiny:start -->\nold\n<!-- destiny:end -->\n")
            ctx = Ctx(d, {"bungie_api_key": "k", "timezone": "Europe/London", "destiny_block_files": {"p1": note}})
            player = {"key": "p1", "destiny_type": 1, "destiny_id": "1", "display_name": "Tester#1", "destiny_reset": True}
            D.run(ctx, player, now=datetime.datetime(2026, 7, 14, 17, 5, tzinfo=UTC))
            text = open(note).read()
            self.assertIn("Hunter: Power 500", text)
            self.assertTrue(text.startswith("hi\n"))
            feed = STORE.load(os.path.join(d, "feeds", "destiny_p1.json"))
            resets = [e for e in feed["events"] if e["kind"] == "reset"]
            self.assertEqual(len(resets), 1)
            self.assertIn("18:00", resets[0]["text"])   # BST: 17:00 UTC


if __name__ == "__main__":
    unittest.main()

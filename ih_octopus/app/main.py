"""ih_octopus: books the Octoplus free electricity hours (replaces the Home Assistant automation). Stdlib only.
DRY by default: it works out what it would book, writes that to its page and the status text, and books nothing."""
import json, os, sys, threading, time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core
from ihlib import ha as iha

VERSION = "0.1.0"
OPTIONS_PATH = os.environ.get("OCT_OPTIONS", "/data/options.json")
DATA_DIR = os.environ.get("OCT_DATA", "/data")
PORT = int(os.environ.get("OCT_PORT", "8826"))
UI_PORT = int(os.environ.get("OCT_UI_PORT", "8099"))
INGRESS_PEER = os.environ.get("OCT_UI_PEER", "172.30.32.2")   # Supervisor ingress gateway ('' = allow all, tests only)
UI_ROOT = Path(HERE) / "ui"
ASSETS = {"/": "index.html", "/index.html": "index.html", "/ui.js": "ui.js", "/ui.css": "ui.css", "/ih-ui.js": "ih-ui.js",
          "/ih-ui.css": "ih-ui.css", "/ih-patterns.css": "ih-patterns.css"}
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
KEEP_LOG = 100
TOKEN_SUFFIX = "_octoplus_weekend_happy_hour_tokens"
EVENT_SUFFIX = "_octoplus_power_up_events"
LIVE_COOLDOWN = 6 * 3600     # after a live booking attempt, never try again for this long (a booking cannot be undone)
DEFAULTS = {"dry": True, "poll_seconds": 300, "history_weeks": 8, "max_pairs": 2, "token_entity": "", "event_entity": "",
            "usage_statistic": "", "pause_entity": "input_boolean.auto_book_free_electricity",
            "status_entity": "input_text.free_electricity_auto_book_status",
            "old_automation": "automation.octopus_auto_book_free_hours"}


def load_options(path=OPTIONS_PATH):
    try:
        raw = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        raw = {}
    return {**DEFAULTS, **{k: v for k, v in raw.items() if v is not None}}


def num(text):
    try:
        return int(float(text))
    except (TypeError, ValueError):
        return None


def ms_to_s(v):
    """HA statistics report start as epoch milliseconds (older versions: seconds or ISO text)."""
    return v / 1000.0 if isinstance(v, (int, float)) and v > 1e11 else v


class Service:
    def __init__(self, opts, ha=None, now=None, sleep=time.sleep, data_dir=DATA_DIR):
        self.o, self.ha = opts, ha or iha.HA()
        self.now, self.sleep = now or (lambda: datetime.now(timezone.utc)), sleep
        self.lock = threading.Lock()
        self.path = Path(data_dir) / "state.json"
        self.state = {"log": [], "last": None, "last_attempt": 0, "usage_ok": None, "profile_hours": 0, "last_error": ""}
        try:
            self.state.update(json.loads(self.path.read_text()))
        except (OSError, ValueError):
            pass
        self.profile, self.profile_at, self.tz, self.entities = {}, 0.0, timezone.utc, {}

    # ---- storage ----
    def save(self):
        try:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            tmp = str(self.path) + ".tmp"
            Path(tmp).write_text(json.dumps(self.state))
            os.replace(tmp, self.path)
        except OSError:
            pass

    def note(self, text):
        t = self.now().isoformat(timespec="seconds")
        with self.lock:
            self.state["log"] = ([{"time": t, "text": text}] + self.state["log"])[:KEEP_LOG]
        self.save()

    # ---- Home Assistant reads ----
    def discover(self):
        """Entity ids are found by name, so no account number is stored in the add-on (options can still force them)."""
        found = {"token": self.o["token_entity"], "event": self.o["event_entity"]}
        if not (found["token"] and found["event"]):
            for s in self.ha.get("states") or []:
                eid = s.get("entity_id", "")
                if not found["token"] and eid.startswith("sensor.octopus_energy_") and eid.endswith(TOKEN_SUFFIX):
                    found["token"] = eid
                if not found["event"] and eid.startswith("event.octopus_energy_") and eid.endswith(EVENT_SUFFIX):
                    found["event"] = eid
        self.entities = found
        return found

    def load_tz(self):
        try:
            self.tz = ZoneInfo((self.ha.get("config") or {}).get("time_zone") or "UTC")
        except Exception:
            self.tz = timezone.utc

    def refresh_profile(self, force=False):
        """Hourly kWh from the last weeks (Home Assistant long-term statistics), averaged per weekday and hour. Refreshed hourly."""
        if not force and self.profile_at and time.time() - self.profile_at < 3600:
            return
        try:
            sid = self.o["usage_statistic"]
            if not sid:
                ids = self.ha.ws({"type": "recorder/list_statistic_ids", "statistic_type": "sum"}) or []
                cands = sorted(i["statistic_id"] for i in ids if i.get("statistic_id", "").startswith("octopus_energy:electricity_")
                               and i["statistic_id"].endswith("_previous_accumulative_consumption"))
                sid = cands[0] if cands else ""
            if not sid:
                raise ValueError("no Octopus electricity usage statistic found")
            now = self.now()
            res = self.ha.ws({"type": "recorder/statistics_during_period", "start_time": (now - timedelta(weeks=int(self.o["history_weeks"]))).isoformat(),
                              "end_time": now.isoformat(), "statistic_ids": [sid], "period": "hour", "types": ["change"]}) or {}
            rows = [{"start": ms_to_s(r.get("start")), "change": r.get("change")} for r in res.get(sid, [])]
            self.profile = core.usage_profile(rows, now, self.tz, int(self.o["history_weeks"]))
            self.state["usage_ok"], self.state["profile_hours"] = bool(self.profile), len(self.profile)
            self.profile_at = time.time()
        except Exception as e:
            self.state["usage_ok"] = False
            self.state["last_error"] = "usage history: %s" % e
            self.profile_at = time.time() - 3000   # try again in about 10 minutes; the score then falls back to a flat guess

    def read(self):
        e = self.entities
        tok = self.ha.get("states/" + e["token"]) if e.get("token") else None
        ev = self.ha.get("states/" + e["event"]) if e.get("event") else None
        pause = self.ha.state(self.o["pause_entity"]) if self.o["pause_entity"] else "on"
        attrs = (ev or {}).get("attributes") or {}
        return {"tokens": num((tok or {}).get("state")), "available": attrs.get("available_events") or [],
                "booked": attrs.get("events") or [], "paused": pause == "off"}

    # ---- the decision and the (live only) booking ----
    def tick(self):
        try:
            if not self.entities.get("token") or not self.entities.get("event"):
                self.discover()
            if not self.entities.get("token") or not self.entities.get("event"):
                raise ValueError("Octopus token sensor or power-up event entity not found")
            self.load_tz()
            self.refresh_profile()
            r = self.read()
            d = core.decide(self.now(), self.tz, r["tokens"], r["available"], r["booked"], self.profile, int(self.o["max_pairs"]), r["paused"])
            d["time"], d["mode"], d["flat_scores"] = self.now().isoformat(timespec="seconds"), "dry" if self.o["dry"] else "live", not self.profile
            self.state["last_error"] = "" if self.state["usage_ok"] is not False else self.state["last_error"]
        except Exception as e:
            self.state["last_error"] = str(e)[:200]
            self.save()
            return None
        changed = (self.state["last"] or {}).get("reason") != d["reason"] or [p["codes"] for p in (self.state["last"] or {}).get("pairs", [])] != [p["codes"] for p in d["pairs"]]
        self.state["last"] = d
        if changed:
            self.note(("would book: " if self.o["dry"] and d["action"] == "book" else "") + (d["reason"] if d["action"] != "book" else d["reason"] + ": " + ", ".join(p["text"] for p in d["pairs"])))
        self.save()
        if d["action"] == "book":
            if self.o["dry"]:
                self.write_status(core.status_text(d, False), keep_booked=True)
            else:
                self.book_live(d)
        return d

    def write_status(self, text, keep_booked=False):
        ent = self.o["status_entity"]
        if not (ent and text):
            return
        cur = self.ha.state(ent) or ""
        if cur == text[:255] or (keep_booked and cur.startswith("booked ")):
            return    # never overwrite the record of a real booking with a dry-run note
        try:
            self.ha.call_service("input_text", "set_value", {"entity_id": ent, "value": text[:255]})
        except Exception as e:
            self.note("could not write the status text: %s" % e)

    def book_live(self, d):
        old = self.o["old_automation"]
        if old and self.ha.state(old) == "on":
            self.note("live booking blocked: the old automation (%s) is still on, turn it off first" % old)
            return
        if time.time() - self.state.get("last_attempt", 0) < LIVE_COOLDOWN:
            return
        self.state["last_attempt"] = time.time()    # saved before booking: a crash must never lead to a second attempt
        self.save()
        codes = [c for p in d["pairs"] for c in p["codes"]]
        for c in codes:
            try:
                self.ha.call_service("octopus_energy", "join_octoplus_weekend_happy_hour_event", {"entity_id": self.entities["event"], "event_code": c})
            except Exception as e:
                self.note("booking call failed for %s: %s" % (c, e))
        self.sleep(120)
        try:
            self.ha.call_service("homeassistant", "update_entity", {"entity_id": self.entities["event"]})
        except Exception:
            pass
        self.sleep(30)
        n = core.future_booked(self.read()["booked"], self.now())
        if n:
            self.write_status("booked " + ",".join(codes))
            self.note("booked %s" % ", ".join(p["text"] for p in d["pairs"]))
        else:
            self.write_status("failed " + self.now().astimezone(self.tz).strftime("%a %H:%M"))
            self.note("booking failed: no booked free hour appeared afterwards")

    # ---- page data ----
    def snapshot(self):
        with self.lock:
            return {"version": VERSION, "mode": "dry" if self.o["dry"] else "live", "now": self.now().isoformat(timespec="seconds"),
                    "last": self.state["last"], "log": self.state["log"][:30], "usage_ok": self.state["usage_ok"],
                    "profile_hours": self.state["profile_hours"], "last_error": self.state["last_error"],
                    "entities_found": bool(self.entities.get("token") and self.entities.get("event")), "max_pairs": int(self.o["max_pairs"])}


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def make_handler(svc, ingress):
    class H(BaseHTTPRequestHandler):
        def reply(self, code, body, typ):
            self.send_response(code)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/healthz":
                return self.reply(200, b"ok", "text/plain; charset=utf-8")
            if ingress and INGRESS_PEER and self.client_address[0] != INGRESS_PEER:
                return self.send_error(403)
            if path in ("/api/data", "/status"):
                return self.reply(200, json.dumps(svc.snapshot()).encode(), "application/json; charset=utf-8")
            name = ASSETS.get(path) if ingress else None
            if not name or not (UI_ROOT / name).is_file():
                return self.send_error(404)
            return self.reply(200, (UI_ROOT / name).read_bytes(), TYPES[Path(name).suffix])

        def log_message(self, *a):
            pass
    return H


def serve(svc, port, ingress):
    srv = QuietServer(("0.0.0.0", port), make_handler(svc, ingress))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    svc = Service(load_options())
    serve(svc, PORT, False)
    serve(svc, UI_PORT, True)
    svc.note("started %s in %s mode" % (VERSION, "DRY" if svc.o["dry"] else "LIVE"))
    while True:
        svc.tick()
        time.sleep(max(30, int(svc.o["poll_seconds"])))


if __name__ == "__main__":
    main()

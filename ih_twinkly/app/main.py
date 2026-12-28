"""ih_twinkly: make your own Twinkly tree effects (colours, speed, patterns), save them, apply or preview them. Stdlib only.
Never touches the tree's own timer: Home Assistant automations switch the tree on and off."""
import json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ihlib import db as ihdb
import effects, twinkly

VERSION = "0.2.2"
PORT = int(os.environ.get("TW_PORT", "8825"))
UI_PORT = int(os.environ.get("TW_UI_PORT", "8099"))
INGRESS_PEER = os.environ.get("TW_UI_PEER", "172.30.32.2")  # Supervisor ingress gateway ('' = allow all, tests only)
UI_ROOT = Path(HERE) / "ui"
ASSETS = {"/": "index.html", "/index.html": "index.html", "/ui.js": "ui.js", "/ui.css": "ui.css", "/ih-ui.js": "ih-ui.js",
          "/ih-ui.css": "ih-ui.css", "/ih-patterns.css": "ih-patterns.css",
          "/ih-elements.js": "ih-elements.js", "/ih-elements.css": "ih-elements.css"}
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
MAX_SAVED = 50
MAX_BODY = 4096
MIGRATIONS = [
    (1, "CREATE TABLE effects(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, pattern TEXT NOT NULL, colours TEXT NOT NULL, "
        "speed INTEGER NOT NULL, created INTEGER NOT NULL)"),
    (2, "CREATE TABLE kv(k TEXT PRIMARY KEY, v TEXT NOT NULL)"),
    (3, "ALTER TABLE effects ADD COLUMN smooth INTEGER NOT NULL DEFAULT 5"),
]
CTX = {"db": None, "tree": None, "opts": {}, "leds": 250, "lock": threading.RLock(), "preview": None, "error": None}


def set_kv(k, v):
    CTX["db"].execute("INSERT INTO kv(k, v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


def get_kv(k, default=None):
    r = CTX["db"].query("SELECT v FROM kv WHERE k=?", (k,))
    return r[0][0] if r else default


def row(r):
    return {"id": r[0], "name": r[1], "pattern": r[2], "colours": json.loads(r[3]), "speed": r[4], "created": r[5], "smooth": r[6]}


def list_effects():
    return [row(r) for r in CTX["db"].query("SELECT id, name, pattern, colours, speed, created, smooth FROM effects ORDER BY name")]


def get_effect(eid):
    r = CTX["db"].query("SELECT id, name, pattern, colours, speed, created, smooth FROM effects WHERE id=?", (eid,))
    return row(r[0]) if r else None


def save_effect(spec):
    s = effects.clean(spec)
    if not s["name"]:
        raise ValueError("give the effect a name")
    if CTX["db"].query("SELECT COUNT(*) FROM effects")[0][0] >= MAX_SAVED and not CTX["db"].query("SELECT 1 FROM effects WHERE name=?", (s["name"],)):
        raise ValueError("too many saved effects (%d); delete one first" % MAX_SAVED)
    CTX["db"].execute(
        "INSERT INTO effects(name, pattern, colours, speed, created, smooth) VALUES(?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET "
        "pattern=excluded.pattern, colours=excluded.colours, speed=excluded.speed, smooth=excluded.smooth",
        (s["name"], s["pattern"], json.dumps(s["colours"]), s["speed"], int(time.time()), s["smooth"]))
    return s


def delete_effect(eid):
    CTX["db"].execute("DELETE FROM effects WHERE id=?", (eid,))
    if get_kv("last_applied") == str(eid):
        set_kv("last_applied", "")


def tree():
    t = CTX["tree"]
    if t is None:
        raise twinkly.TwinklyError("set tree_host in the add-on options")
    return t


def push(spec, turn_on=False):
    """Build the frames and upload them. Selects the movie unless the tree is off (and turn_on is False)."""
    t = tree()
    spec = effects.clean(spec)
    frames = effects.build_frames(spec, CTX["leds"])
    mode = t.mode()
    t.upload_movie(frames, CTX["leds"], effects.plan(spec)["delay_ms"])
    if mode != "off" or turn_on:
        t.set_mode("movie")
    return mode


def apply_saved(eid, turn_on=False):
    with CTX["lock"]:
        e = get_effect(eid)
        if not e:
            raise ValueError("no such effect")
        cancel_preview(restore=False)
        push(e, turn_on)
        set_kv("last_applied", e["id"])
        return e["name"]


def preview(spec, seconds=60):
    """Show an effect for a minute, then go back to what the tree was doing before."""
    s = effects.clean(spec)
    with CTX["lock"]:
        pv = CTX["preview"]
        before = pv["before"] if pv else tree().mode()
        if pv:
            pv["timer"].cancel()
        push(s, turn_on=True)
        timer = threading.Timer(seconds, end_preview)
        timer.daemon = True
        CTX["preview"] = {"before": before, "ends": time.time() + seconds, "timer": timer}
        timer.start()


def cancel_preview(restore=True):
    with CTX["lock"]:
        pv = CTX["preview"]
        if not pv:
            return
        pv["timer"].cancel()
        CTX["preview"] = None
        if restore:
            restore_after(pv["before"])


def end_preview():
    try:
        cancel_preview(restore=True)
    except Exception as e:  # the tree went away: nothing more to do, the page shows the error
        CTX["error"] = "could not restore after preview: " + str(e)[:80]


def restore_after(before):
    """Put the tree back. A preview overwrote the movie, so if the tree was playing a movie, send the last applied one again."""
    last = get_kv("last_applied")
    if before == "movie" and last and get_effect(int(last)):
        push(get_effect(int(last)), turn_on=True)
    elif before:
        tree().set_mode(before)


def status():
    out = {"version": VERSION, "tree_set": CTX["tree"] is not None, "leds": CTX["leds"], "reachable": None, "mode": None,
           "error": CTX["error"], "preview_ends": None}
    pv = CTX["preview"]
    if pv:
        out["preview_ends"] = int(pv["ends"])
    if CTX["tree"] is not None:
        try:
            out["mode"] = CTX["tree"].mode()
            out["reachable"] = True
        except twinkly.TwinklyError as e:
            out["reachable"], out["error"] = False, str(e)[:100]
    return out


def data_snapshot():
    last = get_kv("last_applied")
    return {"status": status(), "effects": list_effects(), "last_applied": int(last) if last else None,
            "patterns": list(effects.PATTERNS)}


def load_options(path="/data/options.json"):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def make_handler(ui):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, body, typ="application/json; charset=utf-8"):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", typ)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _guard(self):
            if INGRESS_PEER and self.client_address[0] != INGRESS_PEER:
                self.send_error(403)
                return False
            return True

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if not ui:
                if path == "/healthz":
                    return self._send(200, b"ok", "text/plain")
                return self._send(200, {"version": VERSION, "tree_set": CTX["tree"] is not None})
            if not self._guard():
                return
            if path == "/api/data":
                return self._send(200, data_snapshot())
            if path == "/ui.json":
                try:
                    info = json.loads((UI_ROOT / "ui.json").read_text())
                except (OSError, ValueError):
                    info = {}
                return self._send(200, {k: info.get(k) for k in ("title", "purpose", "description", "navigation", "access")})
            name = ASSETS.get(path)
            if not name:
                return self.send_error(404)
            try:
                body = (UI_ROOT / name).read_bytes()
            except OSError:
                return self.send_error(404)
            self._send(200, body, TYPES[Path(name).suffix])

        def do_POST(self):
            if not ui or not self._guard():
                return self.send_error(403)
            path = self.path.split("?", 1)[0]
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    return self._send(413, {"error": "too big"})
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("bad request")
                if path == "/api/save":
                    return self._send(200, {"ok": True, "saved": save_effect(body)["name"]})
                if path == "/api/delete":
                    delete_effect(int(body["id"]))
                    return self._send(200, {"ok": True})
                if path == "/api/apply":
                    return self._send(200, {"ok": True, "applied": apply_saved(int(body["id"]), bool(body.get("turn_on")))})
                if path == "/api/plan":
                    return self._send(200, effects.plan(body))
                if path == "/api/preview":
                    preview(body)
                    return self._send(200, {"ok": True, "seconds": 60})
                if path == "/api/stop-preview":
                    cancel_preview(True)
                    return self._send(200, {"ok": True})
                return self.send_error(404)
            except (ValueError, KeyError, TypeError) as e:
                return self._send(400, {"error": str(e)[:120] or "bad request"})
            except twinkly.TwinklyError as e:
                CTX["error"] = str(e)[:100]
                return self._send(502, {"error": str(e)[:100]})
    return H


def main():
    opts = {"tree_host": "", **load_options()}
    CTX["opts"] = opts
    CTX["db"] = ihdb.open_db("/data/ih.db", MIGRATIONS)
    if opts["tree_host"]:
        CTX["tree"] = twinkly.Tree(opts["tree_host"])
        try:
            CTX["leds"] = int(CTX["tree"].gestalt().get("number_of_led") or 250)
        except (twinkly.TwinklyError, ValueError):
            CTX["error"] = "tree not reachable at start; using 250 LEDs"
    for port, ui in ((PORT, False), (UI_PORT, True)):
        threading.Thread(target=QuietServer(("0.0.0.0", port), make_handler(ui)).serve_forever, daemon=True).start()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()

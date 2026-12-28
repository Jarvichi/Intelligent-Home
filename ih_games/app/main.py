
#!/usr/bin/env python3
"""ih_games: game activity facts feeds and orchestrator add-on."""
import hmac, json, os, sys, threading, time, traceback, logging, collections, urllib.request, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ihlib import trace
import discord_presence as discord_presence_listener, schedule_client, orchestrator, npsso_expiry, npsso_sync, sensors as sensors_mod, library as library_mod, played, trophies as trophies_mod, card_stat, todos, tools as tools_mod, artwork
from jobs import common
from providers import psn_trophies, psn_trophy_names, psn_trophy_titles, psn_sessions, xbox_gamerscore, destiny, steam_presence, steam_achievements, steam_library, discord_presence
import store
import brokerlookup

VERSION = "0.37.0"
DEFAULT_INGEST_URL = "http://172.30.32.1:8790"
SOURCE = "ih_games"
JOBS = ("providers", "orchestrate")
STOP_FILE = "STOP_LIVE"
OPTIONS = os.environ.get("IHG_OPTIONS", "/data/options.json")
DATA = os.environ.get("IHG_DATA", "/data")
PORT = int(os.environ.get("IHG_PORT", "8794"))
PUSH_EVERY = 30
UPLOAD_ROUTE = "art-upload"       # POST /games/<id>/art-upload with the raw image as the body
WINDOWS = {"providers": 60, "orchestrate": 120}   # = manifest window_s
START_DELAY_S = 60
# PSN play-time tracking rides along with these providers: it needs no option of its own
SESSION_TRACKING_WITH = ("psn_trophies",)

PROVIDERS = {
    "psn_trophies": psn_trophies,
    "psn_trophy_names": psn_trophy_names,
    "psn_trophy_titles": psn_trophy_titles,
    "psn_sessions": psn_sessions,
    "xbox_gamerscore": xbox_gamerscore,
    "destiny": destiny,
    "steam_presence": steam_presence,
    "discord_presence": discord_presence,
    "steam_achievements": steam_achievements,
    "steam_library": steam_library,
}

def load_options(path=None):
    try:
        o = json.load(open(path or OPTIONS))
    except (OSError, ValueError):
        o = {}
    return {
        "mode": "live" if str(o.get("mode") or "dry").strip() == "live" else "dry",
        "players": o.get("players", []),
        "providers_enabled": o.get("providers_enabled", ["psn_trophies", "steam_achievements", "steam_library"]),
        "quiet_start": str(o.get("quiet_start") or "22:00").strip(),
        "quiet_end": str(o.get("quiet_end") or "08:00").strip(),
        "timezone": str(o.get("timezone") or "Europe/London").strip(),
        "ingest_url": str(o.get("ingest_url") or DEFAULT_INGEST_URL).rstrip("/"),
        "ingest_token": str(o.get("ingest_token") or "").strip(),
        "mqtt_host": str(o.get("mqtt_host") or "core-mosquitto").strip(),
        "mqtt_port": int(o.get("mqtt_port") or 1883),
        "mqtt_user": str(o.get("mqtt_user") or "ih_games").strip(),
        "mqtt_password": str(o.get("mqtt_password") or ""),
        "enable_scheduler": bool(o.get("enable_scheduler", False)),
        "signing_key": str(o.get("signing_key") or "").strip(),
        "outbox_token": str(o.get("outbox_token") or "").strip(),
        "assistant_url": str(o.get("assistant_url") or "").strip().rstrip("/"),
        "assistant_token": str(o.get("assistant_token") or "").strip(),
        "ai_layer_url": str(o.get("ai_layer_url") or "http://172.30.32.1:8801").strip().rstrip("/"),
        "ai_layer_art_token": str(o.get("ai_layer_art_token") or "").strip(),
        "bungie_api_key": str(o.get("bungie_api_key") or "").strip(),
        "psn_npsso": str(o.get("psn_npsso") or "").strip(),
        "psn_npsso_expires": str(o.get("psn_npsso_expires") or "").strip(),
        "steam_api_key": str(o.get("steam_api_key") or "").strip(),
        "discord_presence_token": str(o.get("discord_presence_token") or "").strip(),
        "destiny_poll_s": int(o.get("destiny_poll_s") or 900),
        "log_payloads": o.get("log_payloads") is True,
        "admin_token": str(o.get("admin_token") or "").strip(),
        "read_token": str(o.get("read_token") or "").strip(),
        "arc_data_dir": str(o.get("arc_data_dir") or "").strip(),
        "destiny_block_files": {str(x.get("player")): str(x.get("path")) for x in (o.get("destiny_block_files") or []) if isinstance(x, dict) and x.get("player") and x.get("path")},
        "destiny_reset_utc_hour": int(o.get("destiny_reset_utc_hour") if o.get("destiny_reset_utc_hour") is not None else 17),
        "todo_entity": str(o.get("todo_entity") or "todo.claude_to_do").strip(),
        "todo_sync": o.get("todo_sync") is not False,
        "tasks_api_url": str(o.get("tasks_api_url") or "").strip().rstrip("/"),
        "tasks_api_token": str(o.get("tasks_api_token") or "").strip(),
        "broker_url": str(o.get("broker_url") or "").strip(),
        "broker_key": str(o.get("broker_key") or "").strip(),
        "address_unset": [k for k in brokerlookup.ADDRESS_OPTIONS if not str(o.get(k) or "").strip()],
    }

def _snip(s, n=200):
    """First n chars as ONE line: backslash, quote and newlines escaped. Only used when option log_payloads is true."""
    s = str(s or '')[:n]
    return s.replace('\\', '\\\\').replace('"', '\\"').replace('\r', '\\r').replace('\n', '\\n')


def _tag(v, default='-'):
    """A short safe token for a log line (letters, digits and . _ : - only)."""
    t = ''.join(c if (c.isalnum() and c.isascii()) or c in '._:-' else '_' for c in str(v if v is not None else default))[:64]
    return t or default


class Module:
    def __init__(self, opts, data=None, log=None, token=None, opener=None):
        self.opts, self.started = opts, time.time()
        self.tracer = trace.from_options('ih_games', opts)   # metadata-only spans; off without an ingest token
        self.data = data or DATA
        self.log = log or (lambda m: logging.getLogger("ihgames").info(m))
        self._token, self._opener = token, opener
        self.locks = {n: threading.Lock() for n in JOBS}
        self.runs, self.errors, self.last, self.last_ok = collections.Counter(), collections.Counter(), {}, {}
        self.err_last, self.last_mode, self.last_trigger = {}, {}, {}
        self.sched, self.sched_reason = None, ""
        self.tool_mods = tools_mod.all_tools()
        self.library = library_mod.Library(self.data, self.tool_mods, opts.get("players", []))

    def tool_ctx(self):
        return tools_mod.ToolCtx(self.data, self.opts, opener=self._opener, log=self.log)

    def tool_for(self, entry_or_name):
        for t in self.tool_mods:
            if t.NAME == entry_or_name or (isinstance(entry_or_name, dict) and t.matches(entry_or_name)):
                return t
        return None

    def providers_to_run(self):
        """The enabled providers, plus the PSN session tracker when a provider it rides along with is enabled."""
        enabled = list(self.opts.get("providers_enabled", []))
        if psn_sessions.NAME not in enabled and any(p in enabled for p in SESSION_TRACKING_WITH):
            enabled.append(psn_sessions.NAME)
        return enabled

    def trophy_fetcher(self, pk):
        """fetch(title) for trophies.tier_list, or None when the player has no PSN token + Online ID."""
        token = str(self.opts.get("psn_npsso") or "").strip()
        online_id = next((str(p.get("psn_online_id") or "").strip() for p in self.opts.get("players", []) if p.get("key") == pk), "")
        if not token or not online_id:
            return None
        return lambda title: psn_trophy_names.title_trophies(token, online_id, title)

    def api_authorised(self, header):
        t = self.opts.get("admin_token", "")
        return bool(t) and hmac.compare_digest(str(header or ""), "Bearer " + t)

    def read_authorised(self, header, method, path):
        """The read_token opens GET /games/<id>/summary and /games/<id>/trophies, nothing else."""
        t = self.opts.get("read_token", "")
        parts = [urllib.parse.unquote(x) for x in path.strip("/").split("/") if x]
        if not t or method != "GET" or len(parts) != 3 or parts[0] != "games" or parts[2] not in ("summary", "trophies"):
            return False
        return hmac.compare_digest(str(header or "").encode("utf-8", "replace"), ("Bearer " + t).encode())

    def todo_sync(self):
        """Create the 'research a tracker' to-dos for games without a tool (live only; dry logs)."""
        if not self.opts.get("todo_sync"):
            return [], []
        live, _ = self.live_mode()
        ctx = common.Ctx(dry=not live, log=self.log, token=self._token, opener=self._opener, data_dir=self.data, opts=self.opts)
        ctx.opts = dict(self.opts)
        return todos.sync(self.library, ctx)

    def npsso_sync(self):
        """Hourly: copy HA's PlayStation token into our own database (read-only source). Logs only the outcome, never the value."""
        try:
            kv = npsso_expiry._kv(self.data)
            r = npsso_sync.sync(kv, self.data)
            npsso_sync.apply(self.opts, kv)
            self.log({"synced": "npsso synced from HA", "unchanged": "npsso unchanged"}.get(r, "npsso not found in HA; using the option"))
            return r
        except Exception as ex:
            self.log("npsso sync failed (%s)" % type(ex).__name__)
            return None

    def npsso_check(self):
        """Alert once, 12 h before the PSN token expires (and once when it has). Never raises."""
        try:
            live, _ = self.live_mode()
            ctx = common.Ctx(dry=not live, log=self.log, token=self._token, opener=self._opener, data_dir=self.data, opts=dict(self.opts))
            players = self.opts.get("players") or [{}]
            persona = str(players[0].get("speaker") or "")
            url, tok = str(self.opts.get("assistant_url") or ""), str(self.opts.get("assistant_token") or "")

            def notify(text):
                if not (url and persona):
                    return False
                return orchestrator.send_event(ctx, url, tok, persona, {"type": "npsso_expiry", "source": "ih_games", "facts": {"kind": "npsso_expiry"}, "suggested_text": text})

            def make_task(title, desc, due):
                todos._create(ctx, title, desc, "high", due, "npsso:" + due.isoformat())
            return npsso_expiry.run(self.opts.get("psn_npsso_expires"), ctx, npsso_expiry._kv(self.data), notify, make_task)
        except Exception as ex:
            self.log("npsso check failed (%s)" % type(ex).__name__)
            return None

    def api(self, method, path, query, body):
        """The library API. Returns (code, object). Bearer admin_token is checked by the caller."""
        lib, parts = self.library, [urllib.parse.unquote(x) for x in path.strip("/").split("/") if x]
        who = lambda: lib.resolve_player((body or {}).get("player") or query.get("player"))
        if parts == ["library"] and method == "GET":
            pk = who()
            if not pk:
                return 400, {"ok": False, "why": "unknown player"}
            lib.refresh()
            games = card_stat.annotate(lib.list(pk, query.get("hidden") == "1"), self.data, pk, self.tool_for, self.tool_ctx())
            return 200, {"ok": True, "player": pk, "games": games}
        if parts == ["library", "new-games-without-todo"] and method == "GET":
            lib.refresh()
            return 200, {"ok": True, "games": lib.games_without_todo()}
        if parts == ["library", "sync-todos"] and method == "POST":
            lib.refresh()
            made, skipped = self.todo_sync()
            return 200, {"ok": True, "created": made, "skipped": skipped, "mode": self.mode()}
        if parts == ["library", "requeue"] and method == "POST":
            pk = who()
            titles = (body or {}).get("titles")
            if not pk or not isinstance(titles, list) or not titles:
                return 400, {"ok": False, "why": "player and a titles list required"}
            cleared = lib.requeue_todo(pk, [str(t) for t in titles])
            return 200, {"ok": True, "cleared": cleared, "not_found": sorted(t for t in map(str, titles) if t not in cleared)}
        if parts == ["library", "recheck"] and method == "POST":
            pk = who()
            title = str((body or {}).get("title") or "").strip()
            if not pk or not title:
                return 400, {"ok": False, "why": "player and title required"}
            ctx = common.Ctx(dry=not self.live_mode()[0], log=self.log, token=self._token, opener=self._opener, data_dir=self.data, opts=dict(self.opts))
            if ctx.dry:
                return 200, {"ok": True, "dry": True}
            try:
                tid = todos.recheck_now(lib, ctx, pk, title)
            except RuntimeError as ex:
                return 409, {"ok": False, "why": str(ex)}
            return 200, {"ok": True, "task": tid}
        if parts == ["library", "add"] and method == "POST":
            pk = who()
            if not pk or not (body or {}).get("title"):
                return 400, {"ok": False, "why": "player and title required"}
            e = lib.add(pk, body["title"], body.get("platform"), body.get("tools"))
            made, _ = [], []
            try:
                made, _ = self.todo_sync()
            except Exception as ex:
                self.log("todo sync failed: " + type(ex).__name__)
            return 200, {"ok": True, "game": lib.get(pk, e["id"]), "todo_created": made}
        if parts == ["library", "hide"] and method == "POST":
            pk = who()
            e = pk and lib.hide(pk, str((body or {}).get("id") or (body or {}).get("title") or ""), (body or {}).get("hidden", True) is not False)
            return (200, {"ok": True, "game": e}) if e else (404, {"ok": False, "why": "not found"})
        if len(parts) == 3 and parts[0] == "games":
            pk = who()
            if not pk:
                return 400, {"ok": False, "why": "unknown player"}
            lib.refresh()
            entry = lib.find(pk, parts[1])
            tool = self.tool_for(entry or parts[1])
            if not entry and not tool:
                return 404, {"ok": False, "why": "game not in library"}
            if not entry:
                entry = {"title": parts[1], "platform": None, "tools": [tool.NAME]}
            tc, what = self.tool_ctx(), parts[2]
            if what == "summary" and method == "GET":
                pl = played.played(self.data, pk, entry)
                text = played.text(entry, pl)
                if tool:
                    text += " " + tool.summary(tc, pk)
                return 200, {"ok": True, "game": entry["title"], "played": pl, "text": text, "tool": tool.NAME if tool else None}
            if what == "details" and method == "GET":
                details = getattr(tool, "details", None) if tool else None
                if details:
                    data = details(tc, pk)
                else:
                    data = {"summary": tool.summary(tc, pk) if tool else "", "upcoming": tool.upcoming(tc, pk) if tool else []}
                data = dict(data, trophies=trophies_mod.for_game(self.data, pk, entry["title"]))
                return 200, {"ok": True, "game": entry["title"], "game_id": parts[1], "tool": tool.NAME if tool else None,
                             "ui_component": getattr(tool, "UI_COMPONENT", None) if tool else None, "details": data}
            if what == "trophies" and method == "GET":
                listing = trophies_mod.tier_list(self.data, pk, entry["title"], fetch=self.trophy_fetcher(pk))
                if listing["missing"] == trophies_mod.MISSING_LOOKUP_FAILED:
                    self.log("trophy list: PSN lookup failed for " + pk)
                return 200, dict(listing, ok=True, game=entry["title"], game_id=parts[1])
            if what == "art" and method == "POST":
                try:
                    art = artwork.find_and_store(self.opts, self.data, entry, opener=self._opener, require_portrait=query.get("refresh") == "1")
                    return 200, {"ok": True, "artwork": art}
                except artwork.ArtError as ex:
                    return 404, {"ok": False, "why": str(ex)}
            if what == UPLOAD_ROUTE and method == "POST":
                try:
                    art = artwork.store_uploaded(self.data, entry, (body or {}).get("raw") or b"")
                    return 200, {"ok": True, "artwork": art}
                except artwork.ArtError as ex:
                    return 400, {"ok": False, "why": str(ex)}
            if what == "upcoming" and method == "GET":
                return 200, {"ok": True, "game": entry["title"], "upcoming": tool.upcoming(tc, pk) if tool else []}
            if what == "cmd" and method == "POST":
                if not tool:
                    return 404, {"ok": False, "why": "no tool for this game yet"}
                name = str((body or {}).get("cmd") or "").strip().lower()
                fn = tool.commands.get(name)
                if not fn:
                    return 404, {"ok": False, "why": "unknown command", "commands": sorted(tool.commands)}
                args = [str(a) for a in ((body or {}).get("args") or [])]
                return 200, {"ok": True, "text": fn(tc, pk, args)}
        return 404, {"ok": False, "why": "no such endpoint"}

    def live_mode(self):
        if self.opts.get("mode") != "live":
            return False, "mode option is dry"
        if os.path.exists(os.path.join(self.data, STOP_FILE)):
            return False, "kill switch file STOP_LIVE exists"
        return True, "live"

    def mode(self):
        return "live" if self.live_mode()[0] else "dry"

    def run_job(self, name, trigger="manual"):
        if name not in JOBS:
            return False
        with self.tracer.span(name) as sp:
            ok = self._run_job(name, trigger)
            if ok is False:
                sp.fail("job_failed")
            return ok

    def _run_job(self, name, trigger="manual"):
        if name not in JOBS:
            return False
        with self.locks[name]:
            live, why = self.live_mode()
            t0, seen = time.time(), []
            self.inv_seq = getattr(self, "inv_seq", 0) + 1
            rid = self.inv_seq

            def jlog(m):
                seen.append(str(m)); self.log(m)
            ctx = common.Ctx(dry=not live, log=jlog, token=self._token, opener=self._opener, data_dir=self.data, opts=self.opts)
            self.last_mode[name] = "live" if live else "dry"
            self.last_trigger[name] = trigger
            ok, ewhy = False, "-"
            try:
                if name == "providers":
                    for p_name in self.providers_to_run():
                        if p_name in PROVIDERS:
                            for player in self.opts.get("players", []):
                                PROVIDERS[p_name].run(ctx, player)
                    self.library.refresh()
                    try:
                        self.todo_sync()
                    except Exception as ex:
                        self.log('IH Tasks research sync failed: ' + type(ex).__name__)
                    try:
                        sensors_mod.publish(self, ctx)
                    except Exception as ex:
                        self.log("sensor publish failed: " + type(ex).__name__)
                elif name == "orchestrate":
                    orchestrator.run(ctx)
                
                self.last_ok[name] = True
                self.last[name] = time.time()
                self.runs[name] += 1
                self.err_last.pop(name, None)
                ok = True
                return True
            except Exception as e:
                self.last[name] = time.time()
                self.last_ok[name] = False
                self.errors[name] += 1
                ewhy = type(e).__name__
                self.err_last[name] = traceback.format_exc(limit=3).strip().splitlines()[-1][:200]
                self.log(f"{name} error: {self.err_last[name]}")
                return False
            finally:
                self.invoke_line("run%d" % rid, trigger, name, 0, sum(len(x) for x in seen), t0, ok, ewhy, "%s %s" % (trigger, name), seen[-1] if seen else "")

    def invoke_line(self, rid, src, what, n_in, n_out, t0, ok, why, req="", ans=""):
        """ONE line per invocation (job run, /outbox read, /ack): id, source, what, chars in/out, ms, ok, why. Text only when log_payloads is on."""
        try:
            f = ["invoke", "id=" + _tag(rid), "src=" + _tag(src), "what=" + _tag(what), "in=%d" % n_in, "out=%d" % n_out,
                 "ms=%d" % int((time.time() - t0) * 1000), "ok=%s" % bool(ok), "why=" + _tag(why)]
            if self.opts.get("log_payloads"):
                f += ['req="%s"' % _snip(req), 'ans="%s"' % _snip(ans)]
            self.log(" ".join(f))
        except Exception:
            pass

    def start_run_all(self, delay=START_DELAY_S):
        def go():
            time.sleep(delay)
            for n in JOBS:
                self.run_job(n, "startup")
        t = threading.Thread(target=go, daemon=True, name="startup")
        t.start()
        return t

    def start_scheduler(self, bus=None):
        o = self.opts
        if not o.get("enable_scheduler"):
            return False
        if not o.get("signing_key"):
            self.sched_reason = "no signing key"
            return False
        if bus is None:
            if not o.get("mqtt_password"):
                self.sched_reason = "no mqtt password"
                return False
            bus = schedule_client.PahoBus(o["mqtt_host"], o["mqtt_port"], o["mqtt_user"], o["mqtt_password"], SOURCE, log=lambda m: self.log("schedule: " + m))
        self.sched = schedule_client.ScheduleClient(SOURCE, bus, log=self.log, signing_key=o["signing_key"])
        for n in JOBS:
            self.sched.on(n, lambda payload, n=n: self.run_job(n, "scheduler"), window_s=WINDOWS[n])
        return self.sched.start() is not False

    def outbox_pending(self, limit=20):
        """Unacknowledged messages, oldest first. The sender on the host delivers them and then acks."""
        acked = self._acked()
        return [m for m in store.rows(os.path.join(self.data, "outbox.jsonl")) if m.get("id") not in acked][:limit]

    def _acked(self):
        return set(store.load(os.path.join(self.data, "outbox_acked.json"), []))

    def ack(self, mid):
        acked = self._acked()
        acked.add(mid)
        store.save(os.path.join(self.data, "outbox_acked.json"), sorted(acked)[-1000:])

    def authorised(self, header):
        t = self.opts.get("outbox_token", "")
        return bool(t) and hmac.compare_digest(str(header or ""), "Bearer " + t)

    def start_fallback_timer(self, tick=5):
        """No signed scheduler (needs MQTT login + key, not set up): run the jobs on our own clock at the manifest intervals.
        Off automatically when the scheduler is active."""
        every = {"providers": 120, "orchestrate": 300}
        last = {n: time.time() for n in JOBS}
        npsso_last = [0.0]
        sync_last = [0.0]

        def loop():
            while True:
                time.sleep(tick)
                self.maintain()
                if time.time() - sync_last[0] >= npsso_sync.SYNC_EVERY_S:
                    sync_last[0] = time.time()
                    self.npsso_sync()
                if time.time() - npsso_last[0] >= npsso_expiry.CHECK_EVERY_S:
                    npsso_last[0] = time.time()
                    self.npsso_check()
                if self.sched is not None:
                    continue
                for n in JOBS:
                    if time.time() - last[n] >= every[n]:
                        last[n] = time.time()
                        self.run_job(n, "timer")
        t = threading.Thread(target=loop, daemon=True, name="fallback-timer")
        t.start()
        return t

    def feeds(self):
        """Per feed: when it was last written and how many events it holds (no content)."""
        out = {}
        try:
            for fn in store.names(self.data, "feeds"):
                f = store.load(os.path.join(self.data, "feeds", fn), {})
                out[fn[:-5]] = {"updated": f.get("updated"), "events": len(f.get("events", []))}
        except Exception:
            pass   # the db block in /status says what is wrong
        return out

    def messages_sent(self):
        try:
            return sum(1 for m in store.rows(os.path.join(self.data, "messages.jsonl")) if m.get("sent") is True)
        except Exception:
            return 0

    def maintain(self):
        """Daily snapshot and trash purge. Never raises."""
        try:
            if store.maintain(self.data):
                self.log("database snapshot made")
        except Exception as ex:
            self.log("database maintenance failed (%s)" % type(ex).__name__)

    def healthy(self):
        return True

    def status(self):
        now = time.time()
        return {
            "name": SOURCE,
            "version": VERSION,
            "mode": self.mode(),
            "kill_switch": os.path.exists(os.path.join(self.data, STOP_FILE)),
            "uptime_s": int(now - self.started),
            "healthy": self.healthy(),
            "npsso_expires_in_h": npsso_expiry.hours_left(self.opts.get("psn_npsso_expires")),
            "messages_sent": self.messages_sent(),
            "feeds": self.feeds(),
            "db": store.status(self.data),
            "scheduler": {"enabled": bool(self.opts.get("enable_scheduler")), "active": self.sched is not None,
                          "reason": self.sched_reason if self.sched is None and self.opts.get("enable_scheduler") else "",
                          "rejected": self.sched.rejected if self.sched else 0},
            "jobs": {n: {"mode": self.mode(), "runs": self.runs[n], "errors": self.errors[n],
                         "last_ok": self.last_ok.get(n), "last_run_s": None if n not in self.last else int(now - self.last[n]),
                         "last_mode": self.last_mode.get(n), "last_trigger": self.last_trigger.get(n), "last_error": self.err_last.get(n)} for n in JOBS}
        }

def push(mod, manifest, now=None, opener=None, log=print):
    """POST this module's manifest and status to the Intelligent Home add-on. Never raises. The token is never printed."""
    o = mod.opts
    if not o["ingest_token"]:
        return False
    now = time.time() if now is None else now
    st = mod.status()
    body = json.dumps({"source": SOURCE, "manifests": [manifest],
                       "status": [{"name": SOURCE, "probed_at": now,
                                   "checks": [{"type": "http", "ok": st["healthy"], "detail": "%s, %d message(s) sent" % (st["mode"], st["messages_sent"])}]}]}).encode()
    try:
        r = urllib.request.Request(o["ingest_url"] + "/ingest", data=body, method="POST",
                                   headers={"Authorization": "Bearer " + o["ingest_token"], "Content-Type": "application/json"})
        with (opener or urllib.request.urlopen)(r, timeout=5) as x:
            return x.status == 200
    except Exception as e:
        log("ih push: failed (%s)" % type(e).__name__)
        return False


def make_handler(mod):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            p = self.path.split("?")[0]
            if p == "/healthz":
                code, body = 200, b"ok"
            elif p == "/status":
                code, body = 200, json.dumps(mod.status()).encode()
            elif p == "/outbox":
                t0 = time.time()
                if not mod.opts.get("outbox_token"):
                    code, body = 503, b"outbox off"
                elif not mod.authorised(self.headers.get("Authorization")):
                    code, body = 401, b"no"
                else:
                    code, body = 200, json.dumps(mod.outbox_pending()).encode()
                mod.invoke_line("-", "outbox_client", "outbox", 0, len(body), t0, code == 200, "-" if code == 200 else ("outbox_off" if code == 503 else "unauthorized"), "GET /outbox", body.decode("utf-8", "replace"))
            elif p.startswith("/library") or p.startswith("/games"):
                code, body = self.library_call("GET")
            else:
                self.send_error(404)
                return
            self.send_response(code)
            self.send_header("Content-Type", "application/json" if (p == "/status" or p.startswith(("/library", "/games"))) else "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def library_call(self, method):
            import urllib.parse
            u = urllib.parse.urlparse(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if not (mod.opts.get("admin_token") or mod.opts.get("read_token")):
                return 503, b'{"ok": false, "why": "api off: set admin_token"}'
            auth = self.headers.get("Authorization")
            if not (mod.api_authorised(auth) or mod.read_authorised(auth, method, u.path)):
                return 401, b'{"ok": false, "why": "bearer admin_token required"}'
            body = {}
            if method == "POST" and u.path.rstrip("/").endswith("/" + UPLOAD_ROUTE):
                n = int(self.headers.get("Content-Length") or 0)
                if n > artwork.MAX_IMAGE_BYTES:
                    return 413, b'{"ok": false, "why": "image too large"}'
                body = {"raw": self.rfile.read(n)}
            elif method == "POST":
                try:
                    n = min(int(self.headers.get("Content-Length") or 0), 65536)
                    body = json.loads(self.rfile.read(n) or b"{}")
                except Exception:
                    return 400, b'{"ok": false, "why": "bad body"}'
            try:
                code, obj = mod.api(method, u.path, q, body)
            except Exception as e:
                mod.log("api error: " + type(e).__name__)
                code, obj = 500, {"ok": False, "why": "error"}
            return code, json.dumps(obj).encode()

        def do_POST(self):
            if self.path.split("?")[0].startswith("/library") or self.path.split("?")[0].startswith("/games"):
                code, body = self.library_call("POST")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path.split("?")[0] != "/ack":
                self.send_error(404)
                return
            t0, mid = time.time(), ""
            if not mod.opts.get("outbox_token"):
                code, body = 503, b"outbox off"
            elif not mod.authorised(self.headers.get("Authorization")):
                code, body = 401, b"no"
            else:
                try:
                    n = min(int(self.headers.get("Content-Length") or 0), 4096)
                    mid = str(json.loads(self.rfile.read(n))["id"])
                    mod.ack(mid)
                    code, body = 200, b"ok"
                except Exception:
                    code, body = 400, b"bad"
            mod.invoke_line(mid or "-", "outbox_client", "ack", len(mid), len(body), t0, code == 200, "-" if code == 200 else ("outbox_off" if code == 503 else "unauthorized" if code == 401 else "bad_request"), "POST /ack " + mid, body.decode())
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    return H

def main():
    lg = logging.getLogger("ihgames")
    lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__)
    sh.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    lg.addHandler(sh)
    
    opts = load_options()
    link = brokerlookup.Lookup(opts, lg.info)
    link.refresh()      # updates opts in place before anything is built: broker first, own options as fallback
    mod = Module(opts, log=lg.info)
    db_state = store.status(mod.data)   # opens the database and imports the old files before any job runs
    lg.info("database: %s" % ("DEGRADED (%s)" % db_state["error"] if db_state["degraded"] else "ok, %d import error(s)" % len(db_state["import_errors"])))
    try:
        mod.start_scheduler()
    except Exception as e:
        lg.info(f"scheduler not started ({type(e).__name__})")
    
    mod.start_run_all()
    mod.start_fallback_timer()
    if link.configured:
        threading.Thread(target=link.follow, daemon=True, name="broker").start()
    try:    # Discord "Playing X" for players with discord_user_id (needs the bot's Presence Intent; see DOCS)
        lis = discord_presence_listener.start(mod.data, mod.opts.get("players", []), mod.opts.get("discord_presence_token"), log=lg.info)
        lg.info("discord presence: %s" % ("listening" if lis else "off (no token or no player with discord_user_id)"))
    except Exception as e:
        lg.info("discord presence not started (%s)" % type(e).__name__)
    lg.info(f"ih_games {VERSION} starting: mode={mod.mode()}")
    manifest = json.load(open(os.path.join(HERE, "manifest.json")))

    def pusher():
        while True:
            push(mod, manifest, log=lg.info)
            time.sleep(PUSH_EVERY)
    threading.Thread(target=pusher, daemon=True).start()
    
    ThreadingHTTPServer(("0.0.0.0", PORT), make_handler(mod)).serve_forever()

if __name__ == "__main__":
    main()



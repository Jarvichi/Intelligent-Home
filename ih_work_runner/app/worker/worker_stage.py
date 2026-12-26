#!/usr/bin/env python3
"""Worker stage tracking (13 Nov 2026), shared by queue_worker.py and overnight.py.
Both runners start `claude -p ... --output-format stream-json --verbose` (works together with --json-schema; the final `result` event
carries the same fields as the old --output-format json output, incl. structured_output). While streaming, tool calls give the stage:
  assessing = reading/searching, planning = writing brain/plan notes, implementing = editing files or changing commands, reporting = the final structured result.
Pure parts (tested in test_worker_stage.py): classify(), StageTracker, safe_detail(), parse_stream(). I/O parts: run_streaming(), Heartbeat.
A heartbeat never raises and never blocks the run (background sender thread, short timeout). Detail text is short and key-free: never a full command line."""
import json, os, re, subprocess, threading, time
from datetime import datetime, timezone

STAGES = ("starting", "assessing", "planning", "implementing", "reporting", "reviewing", "idle")   # reviewing: the review_batch job (13 Nov 2026)
THROTTLE_S = 5          # at most one status message per 5 s
KEEPALIVE_S = 60        # same stage resent at least this often so the page never shows 'stalled' for a busy worker
DETAIL_MAX = 80

READ_TOOLS = {"Read", "Grep", "Glob", "WebSearch", "WebFetch", "LS", "ToolSearch", "TaskGet", "TaskList", "BashOutput"}
IMPLEMENT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit"}
PLAN_TOOLS = {"TodoWrite", "TaskCreate", "TaskUpdate", "ExitPlanMode"}
BRAIN_READ = {"brain_help", "brain_index", "brain_search", "brain_read", "brain_list", "brain_links", "brain_recent", "brain_files", "brain_file", "brain_graph", "brain_text", "brain_image"}
BRAIN_WRITE = {"brain_write", "brain_append"}
HA_READ_RE = re.compile(r"^(get_|list_|search_|domain_summary|system_overview)")
# Bash: first word read-only -> assessing. Anything else (or any redirect/pipe into a writer) -> implementing.
BASH_READ = {"ls", "cat", "head", "tail", "wc", "grep", "egrep", "rg", "find", "stat", "file", "du", "df", "pwd", "echo", "date", "which", "tree", "diff", "sort", "uniq", "cut",
             "jq", "awk", "sed", "basename", "dirname", "readlink", "realpath", "env", "id", "whoami", "ps", "uptime", "curl", "ping", "true", "test", "["}
BASH_READ_SUB = {"git": {"log", "status", "diff", "show", "ls-files", "blame", "branch", "rev-parse", "grep", "describe", "shortlog", "remote"},
                 "ha": {"core", "info", "logs", "addons", "supervisor", "host", "os"}, "claude_budget": set()}
BASH_WRITE_WORDS = {"rm", "mv", "cp", "mkdir", "rmdir", "touch", "chmod", "chown", "tee", "ln", "pip", "pip3", "apk", "systemctl", "kill", "pkill", "tar", "unzip", "patch", "install", "dd"}
BASH_CHANGING_RE = re.compile(r"(^|[^<>=!\-])>{1,2}[^&=]|\bsed\b[^|;]*\s-i|\b(git\s+(commit|add|push|merge|rebase|restore|apply|reset|checkout|stash)|ha\s+\w+\s+(restart|reload|update|rebuild|stop|start|reboot)|ha\s+core\s+(restart|stop|start|rebuild)|restart|deploy)\b")
READONLY_SCRIPT_RE = re.compile(r"(claude_budget\.py\s+status|ai_mailbox\.py\s+(read|list)|ha\s+core\s+check)")

KEYLIKE = [re.compile(p, re.I) for p in (
    r"bearer\s+\S+", r"\b(sk|pk|ghp|gho|xox[bapr]|eyJ)[-_A-Za-z0-9]{8,}", r"(token|secret|password|passwd|apikey|api_key|key|auth)[\w-]*\s*[=:]\s*\S+",
    r"\b[A-Za-z0-9+/_-]{24,}={0,2}", r"\b[0-9a-f]{16,}\b")]


def safe_detail(text, limit=DETAIL_MAX):
    """One line, key-like strings replaced, at most `limit` characters."""
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    for rx in KEYLIKE:
        s = rx.sub("[hidden]", s)
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def _tail_path(p, parts=2):
    p = str(p or "").strip()
    bits = [b for b in re.split(r"[\\/]+", p) if b]
    return "/".join(bits[-parts:]) if bits else ""


def bash_kind(cmd):
    """'assessing' for read-only commands, 'implementing' otherwise. Looks at every segment of a pipeline/list, so `ls; rm x` is implementing."""
    cmd = str(cmd or "").strip()
    if not cmd:
        return "assessing"
    if READONLY_SCRIPT_RE.search(cmd) and not BASH_CHANGING_RE.search(cmd.replace("2>&1", "").replace("2>/dev/null", "").replace(">/dev/null", "")):
        return "assessing"
    flat = cmd.replace("2>&1", "").replace("2>/dev/null", "").replace(">/dev/null", "").replace("&>/dev/null", "")
    if BASH_CHANGING_RE.search(flat):
        return "implementing"
    for seg in re.split(r"&&|\|\||;|\||\n", flat):
        w = seg.strip().split()
        while w and re.match(r"^\w+=\S*$", w[0]):   # leading VAR=value
            w = w[1:]
        if not w:
            continue
        first = os.path.basename(w[0])
        if first in BASH_WRITE_WORDS:
            return "implementing"
        if first in BASH_READ_SUB:
            subs = BASH_READ_SUB[first]
            if subs and (len(w) < 2 or w[1] not in subs):
                return "implementing"
            continue
        if first not in BASH_READ:
            return "implementing"
    return "assessing"


def bash_label(cmd):
    """Program (and git/ha subcommand) only: never arguments, so no secrets and no full command line."""
    w = [x for x in str(cmd or "").strip().split() if not re.match(r"^\w+=\S*$", x)]
    if not w:
        return "Bash"
    first = os.path.basename(w[0])
    if first in ("git", "ha") and len(w) > 1:
        return "Bash %s %s" % (first, re.sub(r"[^\w-]", "", w[1])[:20])
    if first in ("python3", "python", "bash", "sh") and len(w) > 1:
        return "Bash %s %s" % (first, os.path.basename(w[1])[:40])
    return "Bash " + re.sub(r"[^\w.+-]", "", first)[:30]


def classify(name, inp=None):
    """(stage or None, detail) for one tool call. None = tool says nothing about the stage (keep the current one)."""
    inp = inp if isinstance(inp, dict) else {}
    name = str(name or "")
    short = name.split("__")[-1] if name.startswith("mcp__") else name
    if name == "StructuredOutput":
        return "reporting", "final result"
    if short in BRAIN_WRITE:
        return "planning", safe_detail("%s %s" % (short, inp.get("path") or inp.get("note") or inp.get("title") or ""))
    if short in BRAIN_READ:
        return "assessing", safe_detail("%s %s" % (short, inp.get("query") or inp.get("path") or inp.get("note") or ""))
    if name.startswith("mcp__homeassistant__"):
        return ("assessing" if HA_READ_RE.match(short) else "implementing"), safe_detail("HA " + short + " " + str(inp.get("entity_id") or inp.get("domain") or ""))
    if name in PLAN_TOOLS:
        return "planning", safe_detail(name)
    if name in IMPLEMENT_TOOLS:
        return "implementing", safe_detail("%s %s" % (name, _tail_path(inp.get("file_path") or inp.get("notebook_path"))))
    if name in READ_TOOLS:
        tgt = _tail_path(inp.get("file_path")) or inp.get("pattern") or inp.get("query") or _tail_path(inp.get("path")) or ""
        if name == "WebFetch":
            tgt = re.sub(r"^https?://", "", str(inp.get("url") or "")).split("/")[0]
        return "assessing", safe_detail("%s %s" % (name, tgt))
    if name == "Bash":
        cmd = inp.get("command")
        return bash_kind(cmd), safe_detail(bash_label(cmd))
    if name in ("Agent", "Task"):
        return "implementing", safe_detail("subagent " + str(inp.get("description") or ""))
    return None, safe_detail(short)


class StageTracker:
    """Feed stream-json events; each feed() returns {'stage','detail'} when either changed, else None."""
    def __init__(self):
        self.stage, self.detail, self.result = "starting", "", None

    def feed(self, ev):
        if not isinstance(ev, dict):
            return None
        t = ev.get("type")
        if t == "result":
            self.result = ev
            return self._set("reporting", "final result")
        if t == "system" and ev.get("subtype") == "init":
            return self._set("starting", "claude started")
        if t != "assistant":
            return None
        msg = ev.get("message")
        blocks = msg.get("content") if isinstance(msg, dict) else None
        out = None
        for b in blocks if isinstance(blocks, list) else []:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                st, det = classify(b.get("name"), b.get("input"))
                out = self._set(st or self.stage, det) or out
        return out

    def _set(self, stage, detail):
        if (stage, detail) == (self.stage, self.detail):
            return None
        self.stage, self.detail = stage, detail
        return {"stage": stage, "detail": detail}


def parse_stream(lines):
    """Stream lines (str, bytes or iterable of lines) -> (result_event or None, final StageTracker). Bad lines are skipped."""
    if isinstance(lines, (str, bytes)):
        lines = (lines.decode("utf-8", "replace") if isinstance(lines, bytes) else lines).splitlines()
    tr = StageTracker()
    last = None
    for ln in lines:
        try:
            ev = json.loads(ln)
        except (ValueError, TypeError):
            continue
        tr.feed(ev)
        if isinstance(ev, dict) and ev.get("type") == "result":
            last = ev
    return last, tr


def result_stdout(ev):
    """The old `--output-format json` stdout for a result event, so the callers' parsing stays unchanged."""
    return json.dumps(ev) if ev is not None else ""


def run_streaming(cmd, env, cwd, timeout, on_event=None):
    """Like subprocess.run(cmd, capture_output=True, text=True, cwd, timeout, env) for a stream-json claude call.
    Returns subprocess.CompletedProcess whose stdout is the final result event as JSON (empty if none came) and stderr the process's stderr.
    Raises subprocess.TimeoutExpired after `timeout` seconds (the process is killed), like subprocess.run. on_event(ev) errors are swallowed."""
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd, env=env)
    timed_out = []
    errbuf = []
    def kill():
        timed_out.append(1)
        try: p.kill()
        except Exception: pass
    timer = threading.Timer(timeout, kill); timer.daemon = True; timer.start()
    t = threading.Thread(target=lambda: errbuf.append(p.stderr.read()), daemon=True); t.start()
    result = None
    try:
        for ln in p.stdout:
            try:
                ev = json.loads(ln)
            except ValueError:
                continue
            if isinstance(ev, dict) and ev.get("type") == "result":
                result = ev
            if on_event:
                try: on_event(ev)
                except Exception: pass
        p.wait()
    finally:
        timer.cancel()
        if p.poll() is None:
            try: p.kill()
            except Exception: pass
    t.join(5)
    if timed_out:
        raise subprocess.TimeoutExpired(cmd, timeout)
    return subprocess.CompletedProcess(cmd, p.returncode, result_stdout(result), "".join(errbuf))


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Heartbeat:
    """Sends worker status. update(stage, detail) when it changes (<= 1 message / THROTTLE_S); touch() on every event resends after KEEPALIVE_S; finish() sends 'idle'.
    send(payload) is called on a background thread; its errors are swallowed. local_dir (optional) also gets workers/<worker>.json for the Agents dashboard sensor."""
    def __init__(self, worker, title, ref, send=None, local_dir=None, clock=time.monotonic, now_iso=_now_iso, throttle=THROTTLE_S, keepalive=KEEPALIVE_S):
        self.worker, self.title, self.ref = worker, safe_detail(title, 120), safe_detail(ref, 60)
        self.send, self.local_dir, self.clock, self.now_iso, self.throttle, self.keepalive = send, local_dir, clock, now_iso, throttle, keepalive
        self.started_at = now_iso(); self.stage, self.detail, self.progress = "starting", "", ""
        self.sent_at = None; self.dirty = True; self.sent = []   # sent: payloads handed to the sender (for tests)
        self._lock = threading.Lock(); self._cv = threading.Condition(self._lock); self._pending = None; self._thread = None; self._closed = False

    def payload(self, stage=None):
        pl = {"worker": self.worker, "title": self.title, "ref": self.ref, "started_at": self.started_at,
              "stage": stage or self.stage, "detail": self.detail, "updated_at": self.now_iso()}
        if self.progress: pl["progress"] = self.progress   # optional: old files and old add-ons have none
        return pl

    def _emit(self, payload):
        self.sent_at = self.clock(); self.dirty = False
        self.sent.append(payload)
        self._write_local(payload)
        if self.send is None:
            return
        with self._cv:
            self._pending = payload
            if self._thread is None:
                self._thread = threading.Thread(target=self._loop, daemon=True); self._thread.start()
            self._cv.notify()

    def _loop(self):
        while True:
            with self._cv:
                while self._pending is None and not self._closed:
                    self._cv.wait()
                if self._pending is None:
                    return
                pl, self._pending = self._pending, None
            try: self.send(pl)
            except Exception: pass

    def _write_local(self, payload):
        if not self.local_dir:
            return
        try:
            d = os.path.join(self.local_dir, "workers"); os.makedirs(d, exist_ok=True)
            f = os.path.join(d, self.worker + ".json")
            if payload["stage"] == "idle":
                try: os.remove(f)
                except OSError: pass
                return
            tmp = f + ".tmp"
            with open(tmp, "w") as fh: json.dump(payload, fh)
            os.replace(tmp, f)
        except Exception:
            pass

    def update(self, stage, detail="", progress=None):
        """Record the stage; send when changed and not within the throttle window (a throttled change goes out with the next event).
        progress (optional, e.g. 'planned 3 of 12'): None keeps the last value, '' clears it."""
        try:
            prog = self.progress if progress is None else safe_detail(progress, 60)
            if (stage, detail, prog) != (self.stage, self.detail, self.progress):
                self.stage, self.detail, self.progress, self.dirty = stage, detail, prog, True
            self._maybe()
        except Exception:
            pass

    def touch(self):
        try: self._maybe()
        except Exception: pass

    def _maybe(self):
        t = self.clock()
        if self.sent_at is None or (self.dirty and t - self.sent_at >= self.throttle) or t - self.sent_at >= self.keepalive:
            self._emit(self.payload())

    def on_event(self, tracker):
        """Callback for run_streaming: feeds the tracker and the heartbeat."""
        def cb(ev):
            ch = tracker.feed(ev)
            if ch: self.update(ch["stage"], ch["detail"])
            else: self.touch()
        return cb

    def finish(self, wait=3.0):
        """Final 'idle' message (always sent, ignores the throttle); waits briefly for the sender, never raises."""
        try:
            self._emit(self.payload("idle"))
            with self._cv:
                self._closed = True; self._cv.notify()
            th = self._thread
            if th: th.join(wait)
        except Exception:
            pass


LABELS = {"starting": "Starting", "assessing": "Assessing", "planning": "Planning", "implementing": "Implementing", "reporting": "Reporting", "reviewing": "Reviewing"}
NAMES = {"queue": "Work queue", "overnight": "Overnight worker"}


STALL_S = {"planning": 900}   # per-stage stall limits, same as the add-on (ih_work 0.12.0): a planning request may wait 10 min on a slow AI
STALL_DEFAULT_S = 300


def working_rows(local_dir, now=None):
    """Active workers from the local copies the heartbeat writes (workers/<name>.json). Same rules as the add-on: 5 min = stalled (planning 15 min), 30 min = dropped."""
    now = now or datetime.now(timezone.utc); rows = []
    d = os.path.join(local_dir, "workers")
    try: names = sorted(os.listdir(d))
    except OSError: return rows
    for n in names:
        try:
            v = json.load(open(os.path.join(d, n)))
            upd = datetime.fromisoformat(v["updated_at"]); st = datetime.fromisoformat(v["started_at"])
            age = (now - upd).total_seconds()
            if age >= 1800: continue
            rows.append(dict(worker=v["worker"], title=safe_detail(v.get("title"), 120), stage=v["stage"], detail=safe_detail(v.get("detail")), elapsed_s=int((now - st).total_seconds()), stalled=age >= STALL_S.get(v["stage"], STALL_DEFAULT_S), progress=safe_detail(v.get("progress"), 60)))
        except Exception:
            continue
    return rows


def working_md(rows):
    """Compact markdown for the Agents tab 'Working now' card."""
    if not rows: return "No worker is running."
    out = []
    for r in rows:
        m = max(0, r["elapsed_s"] // 60)
        stage = "**Stalled** (last: %s)" % LABELS.get(r["stage"], r["stage"]) if r["stalled"] else "**%s**" % LABELS.get(r["stage"], r["stage"])
        extra = " - ".join(x for x in (r["detail"], r.get("progress")) if x)
        out.append("- %s: %s, %s, %d min%s" % (NAMES.get(r["worker"], r["worker"]), r["title"] or "(no title)", stage, m, (" (" + extra + ")") if extra else ""))
    return "\n".join(out)

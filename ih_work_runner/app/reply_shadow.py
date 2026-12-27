#!/usr/bin/env python3
"""Reply job, SHADOW mode (slice 1). For one persona (the option value is its key) it peeks at the ih_assistant inbox, asks Claude for the reply the persona would write
and saves it to a private work file. It NEVER posts, never consumes the inbox, never gives Claude any tool (no send, no brain, no files).
The host persona_runner keeps answering; the saved files are only for comparing. Option reply_shadow: off (default) or a persona key.
Privacy: logs and status hold ids, counts and outcomes only. Message and reply text live only in <data>/reply_shadow/<key>/<event id>.json (mode 0600)."""
import json, os, re, subprocess, time, uuid

import addon_call

DATA = os.environ.get("IHWR_DATA", "/data")
KEY_RE = re.compile(r"[a-z][a-z0-9_-]{0,30}")   # a persona key; it goes into file and URL paths
PERSONA_FILE = "/homeassistant/claude_scripts/house_bot/persona_sessions/%s.persona.txt"   # built by the host runner every 6 h; read only here
MODEL = "sonnet"
KEEP = 200
STATE = {"on": False, "key": "", "seen": 0, "replied": 0, "failed": 0, "last_id": 0, "last_at": None}
SYSTEM_RULES = ("SHADOW TEST: you are writing the reply you would send, as plain text only. You have no tools and cannot send anything. "
                "Output ONLY the reply message text, nothing else. Never mention this test.")


def persona_key(value):
    """-> the persona key in the option value, or "off" when it is off, empty or not a safe key."""
    v = str(value or "").strip()
    return v if KEY_RE.fullmatch(v) else "off"


def folder(key, data=None):
    return os.path.join(data or DATA, "reply_shadow", key)


def read_cursor(key, data=None):
    try:
        return int(open(os.path.join(folder(key, data), "cursor")).read().strip() or 0)
    except (OSError, ValueError):
        return 0


def write_cursor(key, n, data=None):
    os.makedirs(folder(key, data), mode=0o700, exist_ok=True)
    with open(os.path.join(folder(key, data), "cursor"), "w") as f:
        f.write(str(int(n)))


def fetch_events(key, after, call=None):
    """Read-only peek at the inbox through the broker. -> list of events ([] on any problem)."""
    lines = []
    rc = (call or addon_call.run)(["ih_assistant", "GET", "/persona/%s/inbox?after=%d&limit=20" % (key, int(after))], out=lambda *a: lines.append(a))
    if rc != 0 or not lines or lines[-1][0] != 200:
        return []
    try:
        evs = json.loads(lines[-1][1]).get("events") or []
    except (ValueError, AttributeError):
        return []
    return [e for e in evs if isinstance(e, dict) and isinstance(e.get("id"), int)]


def build_prompt(events):
    """Only real chat messages count; other event types (reactions, check-ins, reminders) are left to the host runner in slice 1."""
    msgs = [e for e in events if e.get("type") == "message" and str(e.get("text") or "").strip()]
    if not msgs:
        return ""
    return "The person wrote:\n" + "\n".join("- " + str(e["text"])[:2000] for e in msgs) + "\n\nWrite your reply now."


def persona_text(key):
    try:
        return open(PERSONA_FILE % key).read()[:30000]
    except OSError:
        return ""


def ask_claude(key, prompt, run=subprocess.run, home=None):
    cmd = ["claude", "-p", "--model", MODEL, "--strict-mcp-config", "--session-id", str(uuid.uuid4()),
           "--disallowedTools", "Bash", "Edit", "Write", "Read", "WebFetch", "WebSearch", "NotebookEdit"]
    persona = persona_text(key)
    cmd += ["--append-system-prompt", SYSTEM_RULES + ("\n\n" + persona if persona else "")]
    env = dict(os.environ)
    if home: env["HOME"] = home
    try:   # same token source as the work runner: the token file first (never logged)
        t = open("/homeassistant/.claudecode/oauth_token").read().strip()
        if t: env["CLAUDE_CODE_OAUTH_TOKEN"] = t
    except OSError:
        pass
    r = run(cmd, input=prompt, capture_output=True, text=True, timeout=300, cwd="/tmp", env=env)
    return (r.stdout or "").strip() if r.returncode == 0 else ""


def save(key, ev_ids, reply, data=None):
    d = folder(key, data); os.makedirs(d, mode=0o700, exist_ok=True)
    p = os.path.join(d, "%d.json" % max(ev_ids))
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"event_ids": ev_ids, "reply": reply, "at": time.strftime("%F %T")}, f)
    names = sorted((n for n in os.listdir(d) if re.fullmatch(r"\d+\.json", n)), key=lambda n: int(n[:-5]))
    for n in names[:-KEEP]:
        os.remove(os.path.join(d, n))
    return p


def step(key, data=None, call=None, ask=None, home=None):
    """One poll. Returns a short outcome word. The cursor moves only after the reply is saved or there was nothing to answer; a Claude failure retries next poll."""
    after = read_cursor(key, data)
    evs = fetch_events(key, after, call)
    STATE["on"], STATE["key"] = True, key
    if not evs:
        return "idle"
    top = max(e["id"] for e in evs)
    prompt = build_prompt(evs)
    STATE["seen"] += len(evs)
    if not prompt:
        write_cursor(key, top, data); return "skipped"
    try:
        reply = ask(key, prompt) if ask else ask_claude(key, prompt, home=home)
    except Exception:
        reply = ""
    if not reply:
        STATE["failed"] += 1; return "failed"
    save(key, [e["id"] for e in evs if e.get("type") == "message"], reply, data)
    write_cursor(key, top, data)
    STATE.update(replied=STATE["replied"] + 1, last_id=top, last_at=time.strftime("%F %T"))
    return "saved"


def loop(read_options, sleep=time.sleep, once=False, **kw):
    """Own thread. Waits quietly when the option is off. Never raises."""
    while True:
        try:
            key = persona_key(read_options().get("reply_shadow"))
            if key != "off":
                out = step(key, **kw)
                if out == "failed": sleep(60)
            else:
                STATE["on"] = False
        except Exception:
            STATE["failed"] += 1
        if once: return dict(STATE)
        sleep(10)

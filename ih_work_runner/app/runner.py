#!/usr/bin/env python3
"""IH Work Runner: the loop that used to start from the host (tmux session workq running queue_worker_loop.sh).
One cycle = one worker pass (queue_worker.py claims a job from the Work add-on, runs it with the Claude CLI, reports on the task),
then a wait that ends early when a job is queued and nothing runs. Option worker_code picks which worker scripts run: host (default, the ones in
the mapped folder) or image (the copy in app/worker). State, log and locks stay in the mapped folder either way. This file only supervises: options -> environment, STOP/LIVE switches, one-at-a-time, health page.
Safe by default: mode dry = the worker only looks (no claim). Live needs mode=live AND work_queue/LIVE AND no stop switch."""
import json, os, shutil, subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

DATA = os.environ.get("IHWR_DATA", "/data")
PORT = int(os.environ.get("IHWR_PORT", "8847"))
UI_PORT = int(os.environ.get("IHWR_UI_PORT", "8099"))
WQ = os.environ.get("IHWR_WQ", "/homeassistant/claude_scripts/work_queue")
HOME = os.path.join(DATA, "claude-home")
IMAGE_CODE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worker")   # the worker copy shipped in the image
WORKER_FILES = ("queue_worker.py", "task_flow.py", "tasks_api.py", "work_queue.py", "wait_for_work.py")
DEFAULT_ORCH = "http://172.30.32.1:8790"   # the Supervisor gateway seen from an add-on; the orchestrator listens there
STATE = {"started": time.time(), "last_pass": None, "last_result": "none yet", "mode": "dry", "paused": "", "problems": [], "pr_guard": None}
PRGUARD_EVERY_S = int(os.environ.get("IHWR_PRGUARD_EVERY_S", "3600"))


def read_options(path=None):
    try:
        with open(path or os.path.join(DATA, "options.json")) as f:
            o = json.load(f)
    except (OSError, ValueError):
        o = {}
    return {"mode": "live" if o.get("mode") == "live" else "dry", "stop": bool(o.get("stop")), "work_token": str(o.get("work_token") or ""),
            "claude_oauth_token": str(o.get("claude_oauth_token") or ""), "mcp_config_file": str(o.get("mcp_config_file") or ""),
            "work_url": str(o.get("work_url") or ""), "idle_max_s": int(o.get("idle_max_s") or 300), "idle_check_s": int(o.get("idle_check_s") or 15),
            "ingest_token": str(o.get("ingest_token") or "").strip(),
            "pr_guard": o.get("pr_guard") if o.get("pr_guard") in ("off", "live") else "dry", "github_token": str(o.get("github_token") or "").strip(),
            "orchestrator_url": str(o.get("orchestrator_url") or DEFAULT_ORCH).rstrip("/"),
            "reply_shadow": str(o.get("reply_shadow") or "off"),   # reply_shadow.persona_key() checks it
            "worker_code": "image" if o.get("worker_code") == "image" else "host",
            "merge_ack_message_id": str(o.get("merge_ack_message_id") or "").strip()}
    # module_key is deliberately NOT read here: only app/addon_call.py reads it from the options file, so it never reaches the worker's environment.


def push_manifest(opts, now=None, opener=None, log=print):
    """Tell the orchestrator this add-on exists and which secret names it declares (the broker needs that). Never raises; the token is never printed."""
    if not opts.get("ingest_token"): return False
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifest.json")) as f: manifest = json.load(f)
        now = time.time() if now is None else now
        body = json.dumps({"source": "ih_work_runner", "manifests": [manifest], "status": [{"name": "ih_work_runner", "probed_at": now,
                           "checks": [{"type": "http", "ok": True, "detail": "mode " + str(opts.get("mode"))}]}]}).encode()
        r = urllib.request.Request(opts["orchestrator_url"] + "/ingest", data=body, method="POST",
                                   headers={"Authorization": "Bearer " + opts["ingest_token"], "Content-Type": "application/json"})
        with (opener or urllib.request.urlopen)(r, timeout=5) as x: return x.status == 200
    except Exception as e:
        log("ih push: failed (%s)" % type(e).__name__); return False


def code_dir(opts, wq=None):
    """Folder the worker scripts are run from."""
    return IMAGE_CODE if opts.get("worker_code") == "image" else (wq or WQ)


def build_env(opts, base=None, wq=None):
    """Environment for the worker. Tokens come only from the add-on options and are never written to a file or a log."""
    env = dict(base if base is not None else os.environ)
    env["HOME"] = HOME
    if opts["work_token"]: env["WORK_TOKEN"] = opts["work_token"]
    if opts["work_url"]: env["WORK_URL"] = opts["work_url"]
    # queue_worker reads /homeassistant/.claudecode/oauth_token itself when that file exists; the option is the fallback
    if opts["claude_oauth_token"]: env["CLAUDE_CODE_OAUTH_TOKEN"] = opts["claude_oauth_token"]
    if opts.get("worker_code") == "image":   # the image copy must keep state, log and locks in the mapped folder, not next to its code
        env["WQ_DIR"] = wq or WQ
        env["TASK_FLOW_STATE"] = os.path.join(wq or WQ, "tasks_state.json")
        env["IH_MERGE_ACK_MSG"] = opts.get("merge_ack_message_id", "")
    return env


def pause_reason(opts, wq=None):
    """Why this cycle must not claim anything ('' = fine). Dry is not a pause: the worker runs in its own dry mode."""
    wq = wq or WQ
    if opts["stop"]: return "stop option is on"
    if os.path.exists(os.path.join(wq, "STOP")): return "STOP file present"
    return ""


def is_live(opts, wq=None):
    return opts["mode"] == "live" and os.path.exists(os.path.join(wq or WQ, "LIVE")) and not pause_reason(opts, wq)


def install_mcp_config(opts, home=None):
    """Copy the MCP settings (House Brain, Home Assistant) the owner prepared into the add-on's own HOME. Returns '' or a problem text. Content is never read into logs."""
    home = home or HOME; src = opts["mcp_config_file"]
    if not src: return "no mcp_config_file set: Claude has no House Brain or Home Assistant tools"
    if not os.path.isfile(src): return "mcp_config_file not found"
    os.makedirs(home, exist_ok=True); shutil.copyfile(src, os.path.join(home, ".claude.json")); os.chmod(os.path.join(home, ".claude.json"), 0o600)
    return ""


def preflight(opts, wq=None, which=shutil.which):
    """List of plain problems found at start (none = ready)."""
    wq = wq or WQ; p = []
    code = code_dir(opts, wq); where = "image" if opts.get("worker_code") == "image" else "mapped work_queue folder"
    for f in WORKER_FILES:
        if not os.path.isfile(os.path.join(code, f)): p.append(f"missing {f} in the {where}")
    if not os.path.isdir(wq): p.append("missing the mapped work_queue folder (state and log)")
    for b in ("claude", "git", "gh", "python3"):
        if not which(b): p.append(f"{b} not found in the image")
    if not opts["work_token"]: p.append("work_token is empty: the Work add-on API cannot be reached")
    if not (os.path.isfile("/homeassistant/.claudecode/oauth_token") or opts["claude_oauth_token"]): p.append("no Claude token (file or option)")
    return p


def run_pass(opts, wq=None, run=subprocess.run):
    """One worker pass. Returns a short result text. The worker keeps its own lock (.worker.lock), so a second runner (e.g. the old tmux loop) is refused there."""
    wq = wq or WQ; live = is_live(opts, wq)
    # always --once: without it a live worker keeps claiming jobs, and stop, STOP, mode and LIVE are only checked between passes
    script = os.path.join(IMAGE_CODE, "queue_worker.py") if opts.get("worker_code") == "image" else "queue_worker.py"
    args = ["python3", script] + (["--live"] if live else []) + ["--once"]
    with open(os.path.join(wq, "loop.out"), "a") as out:
        r = run(args, cwd=wq, env=build_env(opts, wq=wq), stdout=out, stderr=subprocess.STDOUT)
    return f"{'live' if live else 'dry'} pass exit {r.returncode}"


def wait(opts, wq=None, run=subprocess.run, sleep=time.sleep, waiting=None):
    """Same as wait_for_work.py but with the options' limits; returns early when a job waits and none runs."""
    end = time.time() + opts["idle_max_s"]
    while time.time() < end:
        sleep(opts["idle_check_s"])
        if (waiting or _waiting)(opts, wq): return True
    return False


def _waiting(opts, wq=None):
    wq = wq or WQ
    try:
        r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import work_queue as W; c = (W.status_summary() or {}).get('counts', {}); print(int(c.get('queued', 0) > 0 and c.get('running', 0) == 0))" % code_dir(opts, wq)],
                           capture_output=True, text=True, timeout=30, env=build_env(opts, wq=wq), cwd=wq)
        return r.stdout.strip() == "1"
    except Exception:
        return False


def reply_shadow_status():
    """Counts only, never text (private chats)."""
    try:
        import reply_shadow
        return {k: reply_shadow.STATE[k] for k in ("on", "key", "seen", "replied", "failed", "last_id", "last_at")}
    except Exception:
        return None


def start_reply_shadow():
    """Slice 1 of the reply job: silent copy of the persona reply, nothing posted. A failure here must never stop the runner."""
    try:
        import reply_shadow
        threading.Thread(target=reply_shadow.loop, args=(read_options,), kwargs={"home": HOME}, daemon=True).start()
    except Exception as e:
        STATE["problems"] = STATE["problems"] + [f"reply shadow not started: {type(e).__name__}"]


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.path.startswith("/healthz") or self.path.startswith("/status")
        body = json.dumps({"ok": True, "mode": STATE["mode"], "worker_code": STATE.get("worker_code", "host"), "paused": STATE["paused"], "last_pass": STATE["last_pass"], "last_result": STATE["last_result"],
                           "problems": STATE["problems"], "pr_guard": STATE["pr_guard"], "reply_shadow": reply_shadow_status()} if ok else {"error": "not found"}).encode()
        self.send_response(200 if ok else 404); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(body)

    def log_message(self, *a): pass


def start_ui():
    """Read-only status page (ingress, own port). A failure here must never stop the runner."""
    try:
        import ui_server
        srv = ui_server.make_server(UI_PORT, lambda: ui_server.build_status(read_options(), STATE, WQ))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    except Exception as e:
        STATE["problems"] = STATE["problems"] + [f"status page not started: {type(e).__name__}"]


def guard_loop(every=None, sleep=time.sleep, once=False):
    """Hourly PR guard (prguard.py). Its own thread: a slow git or gh call must never delay the worker loop. The token never enters STATE."""
    import prguard
    while True:
        opts = read_options()
        try:
            r = prguard.scan(opts["pr_guard"], opts["github_token"])
            r["at"] = time.strftime("%F %T"); STATE["pr_guard"] = r
        except Exception as e:
            STATE["pr_guard"] = {"mode": opts["pr_guard"], "error": type(e).__name__, "at": time.strftime("%F %T"), "actions": [], "attention": [], "checked": 0}
        if once: return STATE["pr_guard"]
        sleep(every or PRGUARD_EVERY_S)


def main():
    threading.Thread(target=lambda: HTTPServer(("0.0.0.0", PORT), Health).serve_forever(), daemon=True).start()
    threading.Thread(target=guard_loop, daemon=True).start()
    start_ui()
    start_reply_shadow()
    while True:
        opts = read_options()
        mcp = install_mcp_config(opts)
        push_manifest(opts)
        STATE["problems"] = preflight(opts) + ([mcp] if mcp else []); STATE["mode"] = opts["mode"]; STATE["worker_code"] = opts["worker_code"]; STATE["paused"] = pause_reason(opts)
        try:
            if STATE["paused"]: STATE["last_result"] = "paused: " + STATE["paused"]
            elif any(x.startswith(("missing", "claude not", "python3 not")) for x in STATE["problems"]): STATE["last_result"] = "not ready: " + STATE["problems"][0]
            else: STATE["last_result"] = run_pass(opts)
        except Exception as e:
            STATE["last_result"] = f"pass failed: {type(e).__name__}: {str(e)[:120]}"
        STATE["last_pass"] = time.strftime("%F %T")
        wait(opts)


if __name__ == "__main__":
    main()

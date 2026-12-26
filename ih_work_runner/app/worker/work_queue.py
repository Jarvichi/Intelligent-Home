#!/usr/bin/env python3
"""Work queue CLI: a thin client of the IH Work add-on (ih_work), 5 Nov 2026 (the owner: the queue and task list belong in an IH add-on).
CONTRACT (other tools rely on these names; unchanged from the prototype):
  work_queue.py enqueue --kind approved_request|ai_flag|todo|review|other|plan_todos|review_batch --ref ID --title T --instruction TXT [--approved] [--by owner|claude]
  work_queue.py list [--status queued,running,done,failed,cancelled] [--json] | show ID | cancel ID | retry ID | requeue ID | status --json
The queue, the pace gate, leases and the page live in the add-on. The API token is read at run time from the Supervisor (SUPERVISOR_TOKEN
env var) or from the WORK_TOKEN env var; it is never written to disk. Where neither exists (e.g. HA shell_command), `enqueue` parks the item in
a local folder (items/) that the worker moves into the add-on, and `status` shows the last cached status. Prototype backup: proto_backup_20261105/."""
import argparse, fcntl, glob, json, os, sys, tempfile, urllib.error, urllib.parse, urllib.request, uuid
from datetime import datetime, timezone
D = os.environ.get("WQ_DIR", os.path.dirname(os.path.abspath(__file__)))
ITEMS = os.path.join(D, "items"); COUNTER = os.path.join(D, "seq.counter"); LOCKF = os.path.join(D, ".lock"); CACHE = os.path.join(D, "status_cache.json")
KINDS = ("approved_request", "ai_flag", "todo", "review", "other", "plan_todos", "review_batch")
ADDON_URLS = [os.environ["WORK_URL"]] if os.environ.get("WORK_URL") else ["http://172.30.32.1:8802", "http://127.0.0.1:8802", "http://32c8114c-ih-work:8802"]   # add-on containers, HA core (host network), hassio DNS
SECRET_FILES = [os.environ["WQ_SECRETS"]] if os.environ.get("WQ_SECRETS") else ["/config/secrets.yaml", "/homeassistant/secrets.yaml"]   # HA secret `ih_work_api_token` (the owner OK 5 Nov 2026)
SLUG = "32c8114c_ih_work"; _base = []
corrupt = []
class ApiError(ValueError): pass
class NoToken(ApiError): pass
class Unreachable(ApiError): pass
_tok = []
def _token():
    if not _tok:
        t = os.environ.get("WORK_TOKEN", "").strip()
        if not t and os.environ.get("SUPERVISOR_TOKEN"):
            r = urllib.request.Request(f"http://supervisor/addons/{SLUG}/info", headers={"Authorization": "Bearer " + os.environ["SUPERVISOR_TOKEN"]})
            try: t = str(json.load(urllib.request.urlopen(r, timeout=10))["data"]["options"].get("api_token") or "")
            except Exception: t = ""
        if not t:
            import re
            for sf in SECRET_FILES:
                try: m = re.search(r'^ih_work_api_token:\s*"?([^"\n#]+)"?', open(sf).read(), re.M)
                except OSError: continue
                if m: t = m.group(1).strip(); break
        if not t: raise NoToken("no token for the Work add-on here (needs SUPERVISOR_TOKEN or WORK_TOKEN)")
        _tok.append(t)
    return _tok[0]
def _url():
    if not _base:
        for u in ADDON_URLS:
            try: urllib.request.urlopen(u + "/healthz", timeout=3).read(); _base.append(u); break
            except Exception: continue
        if not _base: raise Unreachable("cannot reach the Work add-on (tried " + ", ".join(ADDON_URLS) + ")")
    return _base[0]
def _api(method, path, body=None, timeout=15):
    tok = _token()
    r = urllib.request.Request(_url() + path, method=method, data=None if body is None else json.dumps(body).encode(),
                               headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(r, timeout=timeout))
    except urllib.error.HTTPError as e:
        try: msg = json.load(e).get("error", f"HTTP {e.code}")
        except Exception: msg = f"HTTP {e.code}"
        raise ApiError(msg)
    except (urllib.error.URLError, OSError) as e: raise ApiError(f"cannot reach the Work add-on ({type(e).__name__})")
def now_s(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _write(path, obj):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path)); os.write(fd, json.dumps(obj, indent=1).encode()); os.close(fd); os.replace(tmp, path)
# --- local parking (only when no token is available) ---
def _park(kind, ref, title, instruction, approved, by):
    os.makedirs(ITEMS, exist_ok=True)
    with open(LOCKF, "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        for f in glob.glob(os.path.join(ITEMS, "*.json")):
            try: it = json.load(open(f))
            except Exception: continue
            if it.get("kind") == kind and str(it.get("ref")) == str(ref) and it.get("status") == "parked": return it
        it = dict(id=uuid.uuid4().hex[:8], kind=kind, ref=str(ref), title=title[:200], instruction=instruction[:4000], approved=bool(approved), by=by, status="parked", queued_at=now_s())
        _write(os.path.join(ITEMS, f"parked-{it['id']}.json"), it); return it
def push_parked():
    """Move locally parked items (and prototype-format queued items from before 5 Nov 12:00) into the add-on (needs a token). Returns how many moved."""
    n = 0
    for f in sorted(glob.glob(os.path.join(ITEMS, "parked-*.json")) + glob.glob(os.path.join(ITEMS, "[0-9]*-*.json"))):
        try: it = json.load(open(f))
        except Exception: continue
        if it.get("status") not in ("parked", "queued"): continue
        _api("POST", "/enqueue", dict(kind=it["kind"], ref=it["ref"], title=it["title"], instruction=it["instruction"], approved=bool(it.get("approved")), by=it.get("by", "claude")))
        os.replace(f, os.path.join(os.path.dirname(f), "migrated-" + os.path.basename(f))); n += 1
    return n
# --- library ---
def enqueue(kind, ref, title, instruction, approved=False, by="claude"):
    try: return _api("POST", "/enqueue", dict(kind=kind, ref=str(ref), title=title, instruction=instruction, approved=bool(approved), by=by))
    except (NoToken, Unreachable): return dict(_park(kind, ref, title, instruction, approved, by), note="parked locally; moves into the Work add-on when the worker next runs")
def list_items(statuses=None):
    d = _api("GET", "/list" + ("?status=" + ",".join(statuses) if statuses else "")); corrupt[:] = d.get("corrupt_files", []); return d["items"]
def get(iid):
    try: return _api("GET", "/item/" + urllib.parse.quote(iid))
    except NoToken: raise
    except ApiError: return None
def cancel(iid): return _api("POST", "/cancel", {"id": iid})
def retry(iid): return _api("POST", "/retry", {"id": iid})
def requeue(iid): return _api("POST", "/requeue", {"id": iid})
def head():
    q = list_items(("queued",)); return q[0] if q else None
def status_summary():
    try:
        s = _api("GET", "/status"); _write(CACHE, dict(s, cached_at=now_s())); return s
    except (NoToken, Unreachable):
        try: s = json.load(open(CACHE))
        except Exception: raise ApiError("cannot read the queue here (no token) and no cached status yet")
        s["worker"] = dict(s.get("worker") or {}, reason=f"(cached {s.get('cached_at', '?')}) " + str((s.get("worker") or {}).get("reason") or "")); return s

def main(argv=None):
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("enqueue"); e.add_argument("--kind", required=True, choices=KINDS); e.add_argument("--ref", required=True); e.add_argument("--title", required=True)
    e.add_argument("--instruction", required=True); e.add_argument("--approved", action="store_true"); e.add_argument("--by", default="claude", choices=("owner", "claude"))
    l = sp.add_parser("list"); l.add_argument("--status"); l.add_argument("--json", action="store_true")
    for n in ("show", "cancel", "retry", "requeue"): sp.add_parser(n).add_argument("id")
    s = sp.add_parser("status"); s.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "enqueue": print(json.dumps(enqueue(a.kind, a.ref, a.title, a.instruction, a.approved, a.by), indent=1))
        elif a.cmd == "list":
            its = list_items(a.status.split(",") if a.status else None)
            if a.json: print(json.dumps(its, indent=1))
            else:
                for i in its: print(f"{i['seq']:>4} {i['id']} {i['status']:<9} {i['kind']:<16} {'OK ' if i['approved'] else '   '}{i['title'][:60]}")
                if corrupt: print("skipped corrupt files:", ", ".join(corrupt))
        elif a.cmd == "show":
            i = get(a.id)
            if not i: print("no such item"); return 1
            print(json.dumps(i, indent=1))
        elif a.cmd == "cancel": print(json.dumps(cancel(a.id), indent=1))
        elif a.cmd == "requeue": print(json.dumps(requeue(a.id), indent=1))
        elif a.cmd == "retry": print(json.dumps(retry(a.id), indent=1))
        elif a.cmd == "status":
            s = status_summary()
            if a.json: print(json.dumps(s, indent=1))
            else: print(f"queued {s['counts']['queued']}, running {s['counts']['running']}, done {s['counts']['done']}, failed {s['counts']['failed']}; worker: {s['worker']['state']} - {s['worker']['reason'] or ''}; gate: {s.get('gate')}")
    except ValueError as ex: print("error:", ex, file=sys.stderr); return 1
    return 0
if __name__ == "__main__": sys.exit(main())

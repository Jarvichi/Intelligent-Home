"""Add-on manager page (v0.10.0: trace explorer; consumer outcome progress). Ingress only: the server on IH_MANAGER_PORT answers the Supervisor ingress gateway (172.30.32.2) and nobody else.
Lists the add-ons of this repository (Supervisor store + each add-on's ih_meta file + registrations) merged with Supervisor data, runs install/start/stop/restart/update in background jobs, shows needs / needed by.
Acts ONLY on catalogue slugs of our own repository (same scope rule as the provisioner). stdlib only. Never logs or returns option values."""
import hashlib, json, os, re, tempfile, threading, time, urllib.request, urllib.error
import orchstore
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
import provisioner
import wizard
import logfail

INGRESS_IP = "172.30.32.2"   # the Supervisor ingress gateway; host_network means the port is open to the LAN, so every other client is refused
ACTIONS = ("install", "start", "stop", "restart", "update")
EXTERNAL = {"mqtt": "core_mosquitto"}   # requires that are not ours: only checked, never acted on
LOG_LINES = 50
JOB_KEEP = 50
USAGE_EVERY = 300   # seconds between usage counts (done by the cache warmer, never on a page load)
SLOW = 900   # seconds: install and update can take minutes (local build)
READ_TIMEOUT = 10   # ordinary Supervisor reads should not wait for install/build jobs


def client_allowed(ip):
    return ip == INGRESS_IP


def sup_slow(method, path, body=None):
    return provisioner.supervisor(method, path, body, timeout=READ_TIMEOUT if method.upper() == "GET" else SLOW)


def sup_text(path, timeout=20):
    """GET a plain-text Supervisor endpoint (logs); returns text. Raises SupError."""
    tok = os.environ.get("SUPERVISOR_TOKEN", "") or provisioner._s6_token()
    req = urllib.request.Request(provisioner.SUP + path, headers={"Authorization": "Bearer " + tok, "Accept": "text/plain"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise provisioner.SupError("http_%d" % e.code)
    except Exception as e:
        raise provisioner.SupError(type(e).__name__)


def http_json(url, timeout=4):
    """GET a small JSON document from a sibling add-on; None when unreachable or not JSON."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read(1_000_000))
    except Exception:
        return None


def load_catalogue(path):
    """[{name, slug, description, kind, requires, version}] from catalogue.json; [] if missing or bad."""
    try:
        d = json.load(open(path))
        return [x for x in d if isinstance(x, dict) and isinstance(x.get("slug"), str)] if isinstance(d, list) else []
    except Exception:
        return []


SHORT_RE = re.compile(r"^ih_[a-z0-9_]{1,40}$")
STORE_TTL_S = 60
INFO_TTL_S = 600           # how long an add-on's /info answer is reused while its state and version in the /addons list stay the same
LIST_FRESH_S = 90          # an /addons list older than this is not used to vouch for a cached /info answer
META_TTL_S = 3600          # how long an add-on's ih_meta file is trusted before it is read again
META_WORKERS = 8
META_DIR = "ih_meta/"      # repository folder holding <slug>.json per add-on (outside the add-on folders: a metadata change must not need an add-on version bump)


def merge_catalogue(static, store, registered, prefix, repo=None, meta=None):
    """Dynamic list of this repository's add-ons (13 Nov 2026). Sources, lowest priority first:
    the Supervisor store (name, description, version of every add-on in OUR repository, installed or not),
    `static` (tests only; catalogue.json was removed 13 Nov 2026), each add-on's `ih_meta/<slug>.json` in the repository (requires, ui title and purpose),
    add-ons that registered themselves while running (same fields).
    -> [catalogue entry]. Static entries keep their order; new ones follow, sorted by slug."""
    out = {c["slug"]: dict(c) for c in static}
    order = [c["slug"] for c in static]
    for x in store or []:
        if not isinstance(x, dict) or not isinstance(x.get("slug"), str) or not x["slug"].startswith(prefix + "_ih_"):
            continue
        if repo and x.get("repository") not in (None, repo):
            continue
        short = x["slug"][len(prefix) + 1:]
        if not SHORT_RE.match(short):
            continue
        if short not in out:
            out[short] = {"name": str(x.get("name") or short), "slug": short, "description": str(x.get("description") or ""), "kind": "addon",
                          "requires": [], "version": str(x.get("version") or ""), "image": True,
                          "ui": {"title": str(x.get("name") or short).replace("Intelligent Home - ", ""), "purpose": str(x.get("description") or "")[:160]}}
            order.append(short)
    for src in (meta or {}, registered or {}):
        for short, r in src.items():
            if short not in out or not isinstance(r, dict):
                continue
            if isinstance(r.get("requires"), list):
                out[short]["requires"] = [q for q in r["requires"] if isinstance(q, str)][:12]
            if isinstance(r.get("ui"), dict):
                cur = out[short].get("ui", {})
                out[short]["ui"] = {"title": str(r["ui"].get("title") or cur.get("title") or short)[:40],
                                    "purpose": str(r["ui"].get("purpose") or cur.get("purpose") or "")[:160]}
    static_slugs = [c["slug"] for c in static]
    return [out[k] for k in static_slugs] + [out[k] for k in sorted(k for k in order if k not in static_slugs)]


def raw_base(source):
    """'https://github.com/owner/repo' -> raw file base on main. None for anything else (never fetches from a host we do not know)."""
    m = re.match(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$", str(source or ""))
    return "https://raw.githubusercontent.com/%s/%s/main/" % (m.group(1), m.group(2)) if m else None


def clean_meta(d):
    """Only the two fields an ih_meta file may carry, bounded. None when it is not a usable document."""
    if not isinstance(d, dict):
        return None
    out = {}
    if isinstance(d.get("requires"), list):
        out["requires"] = [q for q in d["requires"] if isinstance(q, str) and len(q) <= 40][:12]
    if isinstance(d.get("ui"), dict):
        out["ui"] = {"title": str(d["ui"].get("title") or "")[:40], "purpose": str(d["ui"].get("purpose") or "")[:160]}
    return out or None


def needs_map(cat):
    """{slug: [required slug]} and the reverse {slug: [slugs that need it]}. Unknown names are kept (e.g. mqtt)."""
    needs = {c["slug"]: [r for r in c.get("requires") or [] if isinstance(r, str)] for c in cat}
    by = {}
    for s, rs in needs.items():
        for r in rs:
            by.setdefault(r, []).append(s)
    return needs, {k: sorted(v) for k, v in by.items()}


def dep_status(req, installed):
    """'ok' | 'stopped' | 'not installed' for one required name. installed: {short: state}."""
    st = installed.get(req)
    return "not installed" if st is None else ("ok" if st == "started" else "stopped")


def install_order(short, needs, installed, seen=None):
    """Required own add-ons that are not installed, dependencies first, then short itself. External names (mqtt) skipped."""
    seen = seen if seen is not None else set()
    out = []
    for r in needs.get(short, []):
        if r in EXTERNAL or r in seen or r in installed or r not in needs:
            continue
        seen.add(r)
        out += install_order(r, needs, installed, seen)
        out.append(r)
    return out


# ---- usage counting (0.8.0). Counts and times ONLY: log text is parsed in memory and never stored, returned or logged.
# Every IH add-on logs ONE metadata line per real invocation, starting with HH:MM:SS (no date). Add a row to USAGE_FORMATS for a new
# line format: (label, regex matching the SHORT slug, regex for the line). The line regex needs the groups t (HH:MM:SS) and ok (True|False);
# an optional group id is used to dedupe. The first row whose slug regex matches is used; USAGE_GENERIC is the fallback for every other add-on.
_T = r"^(?P<t>\d\d:\d\d:\d\d) "
_OK = r".*?\bok=(?P<ok>True|False)\b"
_WHY = r"(?:.*?\bwhy=(?P<why>\S+))?"   # optional reason tag after ok= (cooking logs `ok=False why=no_such_recipe http=404`)
BENIGN_WHY = {"no_such_recipe", "not_found"}   # a lookup that found nothing is a normal answer, not a failed call
USAGE_FORMATS = [
    ("ai_layer request line", r"^ih_ai_layer$", re.compile(_T + r"request id=(?P<id>\S*)" + _OK)),       # `12:27:07 request id=.. caller=.. cap=.. ok=True`
    ("provider ask line", r"^ih_ai_layer_", re.compile(_T + r"ask id=(?P<id>\S*)" + _OK)),                # `.. ask id=.. agent=.. ok=True`
    ("invoke line", r"^ih_(jobs|games|cooking|orchestrator|orchestration_inbox|discord)", re.compile(_T + r"invoke id=(?P<id>\S*)" + _OK + _WHY)),   # `.. invoke id=run1 src=startup what=trust .. ok=True`
]
USAGE_GENERIC = re.compile(_T + r"(?:.*?\bid=(?P<id>\S*))?" + _OK)   # fallback: any timestamped line holding ok=True / ok=False
_ANSI = re.compile(r"\x1b\[[0-9;]*m")
USAGE_DAYS = 14        # days of counts kept in /data/ih.db
USAGE_KEY_DAYS = 3     # days of dedupe keys kept
USAGE_KEY_MAX = 6000   # dedupe keys per add-on and day


def usage_regex(short):
    for _label, slug_rx, rx in USAGE_FORMATS:
        if re.search(slug_rx, short):
            return rx
    return USAGE_GENERIC


def parse_usage(short, text, now):
    """-> [(day 'YYYY-MM-DD', seconds_of_day, ok, key)] for the invocation lines of one log. Text is not kept.
    Lines carry only a time of day: walking back from the newest line, a time later than the next line's means we crossed midnight.
    Quiet spells of more than a day cannot be seen, so very old lines in a long log may be dated a day or more late (known limit)."""
    rx = usage_regex(short)
    found, seen = [], {}
    for line in text.splitlines():
        m = rx.match(_ANSI.sub("", line).strip())
        if not m:
            continue
        h, mi, se = (int(x) for x in m.group("t").split(":"))
        if h > 23 or mi > 59 or se > 59:
            continue
        gd = m.groupdict()
        base = hashlib.sha1((short + "|" + m.group("t") + "|" + (gd.get("id") or line)).encode()).hexdigest()[:10]
        seen[base] = seen.get(base, 0) + 1
        found.append((h * 3600 + mi * 60 + se, m.group("ok") == "True" or gd.get("why") in BENIGN_WHY, "%s#%d" % (base, seen[base])))
    out = []
    if not found:
        return out
    lt = time.localtime(now)
    day = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    nowsec = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec
    off = 1 if found[-1][0] > nowsec + 120 else 0    # newest line is later than now: it was yesterday
    prev = None
    for sec, ok, key in reversed(found):
        if prev is not None and sec > prev:
            off += 1
        prev = sec
        d = time.localtime(day - off * 86400 + 43200)
        out.append(("%04d-%02d-%02d" % (d.tm_year, d.tm_mon, d.tm_mday), sec, ok, key))
    out.reverse()
    return out


def day_str(ts):
    d = time.localtime(ts)
    return "%04d-%02d-%02d" % (d.tm_year, d.tm_mon, d.tm_mday)


class Jobs:
    """Background runner. States: queued, running, done, error. Keeps the last JOB_KEEP jobs."""
    def __init__(self):
        self.lock, self.jobs, self.n, self.events = threading.Lock(), {}, 0, {}

    def submit(self, label, fn):
        with self.lock:
            self.n += 1
            jid = "j%d" % self.n
            self.jobs[jid] = {"id": jid, "label": label, "state": "queued", "steps": [], "error": None, "started": time.time(), "finished": None}
            self.events[jid] = threading.Event()
            for old in sorted(self.jobs, key=lambda k: int(k[1:]))[:-JOB_KEEP]:
                self.jobs.pop(old, None); self.events.pop(old, None)
        threading.Thread(target=self._run, args=(jid, fn), daemon=True).start()
        return jid

    def _run(self, jid, fn):
        j = self.jobs[jid]
        j["state"] = "running"
        try:
            fn(lambda s: j["steps"].append(str(s)[:120]))
            j["state"] = "done"
        except Exception as e:
            j["state"], j["error"] = "error", str(e) if isinstance(e, provisioner.SupError) else type(e).__name__
        j["finished"] = time.time()
        self.events[jid].set()

    def get(self, jid):
        with self.lock:
            j = self.jobs.get(jid)
            return dict(j, steps=list(j["steps"])) if j else None

    def wait(self, jid, timeout=5):
        ev = self.events.get(jid)
        return bool(ev and ev.wait(timeout))


class Manager:
    def __init__(self, catalogue, sup=sup_slow, text=sup_text, prov=lambda: None, seen=lambda: {}, log=print, ttl=60,
                 health=lambda: None, http=None, usage_path=None, clock=time.time, traces=lambda: None, registered=lambda: {}, theme_path=None, wd=lambda: None):
        self.wd = wd
        self.static, self.sup, self.text, self.prov, self.seen, self.log, self.ttl = catalogue, sup, text, prov, seen, log, ttl
        self.registered, self._cat = registered, (0, None)
        self._meta, self._meta_file = {}, os.environ.get("IH_META_CACHE", "/data/meta_cache.json")
        try:
            with open(self._meta_file) as f:
                self._meta = {k: (0, v) for k, v in json.load(f).items() if isinstance(v, dict)}
        except Exception:
            pass
        self.health_src, self.http = health, http or http_json
        self.jobs, self.busy, self.lock = Jobs(), set(), threading.Lock()
        self.cache = (0, None)
        self._info, self._list, self.info_lock = {}, (0, {}), threading.Lock()
        self.usage_path, self.clock, self.ulock = usage_path or os.environ.get("IH_USAGE", "/data/usage.json"), clock, threading.Lock()
        self.usage, self.usage_t, self.usage_err = self._usage_load(), 0, {}
        self.trace_src = traces
        self.theme_path = theme_path or os.environ.get('IH_THEME_FILE', '/data/theme.json')
        self.theme_lock = threading.Lock()

    def theme(self):
        try:
            with open(self.theme_path, encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get('palette') in ('neutral', 'coastal', 'woodland', 'terracotta', 'slate', 'lavender', 'rose', 'midnight', 'sunshine') and data.get('mode') in ('system', 'light', 'dark'):
                return 200, {'palette': data['palette'], 'mode': data['mode']}
        except (OSError, ValueError):
            pass
        return 200, {'palette': 'neutral', 'mode': 'system'}

    def set_theme(self, data):
        if not isinstance(data, dict) or set(data) != {'palette', 'mode'} or data.get('palette') not in ('neutral', 'coastal', 'woodland', 'terracotta', 'slate', 'lavender', 'rose', 'midnight', 'sunshine') or data.get('mode') not in ('system', 'light', 'dark'):
            return 400, {'error': 'Choose an available palette and appearance.'}
        with self.theme_lock:
            name = None
            try:
                folder = os.path.dirname(os.path.abspath(self.theme_path))
                os.makedirs(folder, exist_ok=True)
                fd, name = tempfile.mkstemp(prefix='.theme-', dir=folder)
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump({'palette': data['palette'], 'mode': data['mode']}, f)
                    f.flush(); os.fsync(f.fileno())
                os.replace(name, self.theme_path)
            except OSError as e:
                if name and os.path.exists(name):
                    os.unlink(name)
                logfail.report(self.log, 'theme save', e)
                return 500, {'error': 'Could not save the theme.'}
        return 200, {'palette': data['palette'], 'mode': data['mode']}

    def metas(self, shorts, base):
        """{short: {requires, ui}} from each add-on's own ih_meta file in the repository (read at most once an hour, 8 at a time). A failed read keeps the last good copy
        (also kept on disk), so GitHub being unreachable never empties the page."""
        now = time.time()
        stale = [x for x in shorts if x not in self._meta or now - self._meta[x][0] > META_TTL_S]
        if stale and base:
            from concurrent.futures import ThreadPoolExecutor
            def one(x):
                return x, clean_meta(self.http(base + META_DIR + x + ".json"))
            with ThreadPoolExecutor(max_workers=META_WORKERS) as ex:
                for x, m in ex.map(one, stale):
                    if m is not None:
                        self._meta[x] = (now, m)
                    elif x in self._meta:
                        self._meta[x] = (now - META_TTL_S + 300, self._meta[x][1])   # try again in 5 minutes
            try:
                tmp = self._meta_file + ".tmp"
                with open(tmp, "w") as f:
                    json.dump({k: v[1] for k, v in self._meta.items()}, f)
                os.replace(tmp, self._meta_file)
            except Exception:
                pass
        return {x: self._meta[x][1] for x in shorts if x in self._meta}

    @property
    def catalogue(self):
        """The add-on list: store + each add-on's ih_meta file + registrations (see merge_catalogue). Falls back to `static` plus cached ih_meta file copies when the store cannot be read."""
        t, cached = self._cat
        if cached is not None and time.time() - t < STORE_TTL_S:
            return cached
        try:
            prefix, repo = self.context()
            lst = self.sup("GET", "/store/addons")
            items = lst.get("addons") if isinstance(lst, dict) else lst
            items = items if isinstance(items, list) else []
            base = None
            try:
                repos = self.sup("GET", "/store/repositories")
                repos = repos.get("repositories") if isinstance(repos, dict) else repos
                base = next((raw_base(r.get("source")) for r in repos if isinstance(r, dict) and r.get("slug") == repo), None)
            except Exception:
                pass
            shorts = [x["slug"][len(prefix) + 1:] for x in items if isinstance(x, dict) and isinstance(x.get("slug"), str) and x["slug"].startswith(prefix + "_ih_")]
            merged = merge_catalogue(self.static, items, self.registered(), prefix, repo, self.metas(shorts, base))
        except Exception:
            merged = cached if cached is not None else merge_catalogue(self.static, [], self.registered() if callable(self.registered) else {}, "", None, {k: v[1] for k, v in self._meta.items()})
        self._cat = (time.time(), merged)
        return merged

    # ---- scope
    def context(self):
        """(prefix, repo) of this add-on. Raises SupError."""
        me = self.sup("GET", "/addons/self/info")
        prefix = provisioner.prefix_from(me.get("slug") if isinstance(me, dict) else "")
        repo = me.get("repository") if isinstance(me, dict) else None
        if not prefix or provisioner.empty(repo):
            raise provisioner.SupError("no_self_slug")
        return prefix, repo

    def scope(self, short):
        """-> (full slug, repo) or raises ValueError. Only catalogue slugs, never the orchestrator itself, and the repository must be ours."""
        names = {c["slug"] for c in self.catalogue}
        if short not in names or short == "ih_orchestrator" or not short.startswith("ih_"):
            raise ValueError("not an add-on of this repository")
        prefix, repo = self.context()
        full = prefix + "_" + short
        try:
            info = self.sup("GET", "/addons/%s/info" % full)
        except provisioner.SupError:
            info = self.sup("GET", "/store/addons/%s" % full)
        if not isinstance(info, dict) or info.get("repository") != repo:
            raise ValueError("not an add-on of this repository")
        return full, repo

    # ---- table
    def installed_map(self, prefix):
        """{short: {state, version, latest, update, repository}} for installed add-ons (+ external names like mqtt)."""
        lst = self.sup("GET", "/addons")
        items = lst.get("addons") if isinstance(lst, dict) else lst
        self._list = (self.clock(), {x["slug"]: (x.get("state"), x.get("version")) for x in items if isinstance(x, dict) and isinstance(x.get("slug"), str)}
                      if isinstance(items, list) else {})
        out = {}
        for x in items if isinstance(items, list) else []:
            if not isinstance(x, dict) or not isinstance(x.get("slug"), str):
                continue
            s = x["slug"]
            short = s[len(prefix) + 1:] if s.startswith(prefix + "_ih_") else next((k for k, v in EXTERNAL.items() if v == s), None)
            if short:
                out[short] = {"state": x.get("state"), "version": x.get("version"), "latest": x.get("version_latest"),
                              "update": bool(x.get("update_available")), "slug": s}
        return out

    def addon_info(self, full, fresh=False):
        """/addons/<full>/info, reused for up to INFO_TTL_S while the add-on's state and version in a recent /addons list are unchanged.
        SSD wear (27 Dec 2026): the Supervisor logs one line per API call into the system journal, and asking every add-on for its
        /info every 20 s was about 60% of all Supervisor log lines (~290k a day). fresh=True always asks the Supervisor."""
        now = self.clock()
        t, lst = self._list
        key = lst.get(full) if now - t < LIST_FRESH_S else None
        with self.info_lock:
            hit = self._info.get(full)
        if not fresh and hit and key is not None and hit[1] == key and now - hit[0] < INFO_TTL_S:
            return dict(hit[2])
        info = self.sup("GET", "/addons/%s/info" % full) or {}
        if isinstance(info, dict):
            with self.info_lock:
                self._info[full] = (now, (info.get("state"), info.get("version")), info)
            return dict(info)
        return info

    def rows(self, force=False):
        t, cached = self.cache
        if cached is not None and not force and time.time() - t < self.ttl:
            return cached
        data = self._rows()
        self.cache = (time.time(), data)
        return data

    def warm(self, every=60, stop=lambda: False, sleep=time.sleep):
        """Background refresher (28 Oct): ~24 sequential stats calls take longer than the page waits,
        so a cold request left the table empty. Keeps the cache fresh; page requests then answer at once."""
        while not stop():
            try:
                self.rows(force=True)
            except Exception as e:
                logfail.report(self.log, 'manager warm', e)
            if self.clock() - self.usage_t >= USAGE_EVERY:
                try:
                    self.collect_usage()
                except Exception as e:
                    logfail.report(self.log, 'manager usage', e)
            sleep(every)

    def _rows(self):
        prefix, _ = self.context()
        inst = self.installed_map(prefix)
        states = {k: v["state"] for k, v in inst.items()}
        needs, by = needs_map(self.catalogue)
        seen = self.seen() or {}
        settings = ((self.prov().get_status() if self.prov() else None) or {}).get("addons") or {}
        out = []
        for c in self.catalogue:
            s = c["slug"]
            i = inst.get(s)
            r = {"slug": s, "name": c.get("name") or s, "description": str(c.get("description") or "")[:200], "kind": c.get("kind"),
                 "ui": {k: v[:240] for k, v in (c.get("ui") if isinstance(c.get("ui"), dict) else {}).items() if k in ("title", "purpose") and isinstance(v, str)},
                 "installed": bool(i), "version": i["version"] if i else None, "latest": (i or {}).get("latest") or c.get("version"),
                 "state": i["state"] if i else None, "update": bool(i and i["update"]), "boot": None, "cpu": None, "mem_mb": None,
                 "mem_pct": None, "full": (prefix + "_" + s) if i else None, "seen": seen.get(s), "missing_settings": len(settings[s].get("missing") or []) if s in settings else None,
                 "needs": [{"slug": n, "status": dep_status(n, states)} for n in needs.get(s, [])],
                 "needed_by": [{"slug": n, "status": dep_status(n, states)} for n in by.get(s, [])],
                 "image": bool(c.get("image")), "can_act": s != "ih_orchestrator", "used": self.used(s) if i else None}
            out.append(r)
        # A slow add-on should not serially delay every other stats lookup.
        # Each worker only updates its own row; preserve catalogue order.
        from concurrent.futures import ThreadPoolExecutor
        installed = [(r["full"], r) for r in out if r["installed"]]
        if installed:
            with ThreadPoolExecutor(max_workers=6) as pool:
                list(pool.map(lambda pair: self._live(*pair), installed))
        return out

    def _live(self, full, r):
        try:
            info = self.addon_info(full)
            r["boot"] = info.get("boot")
            # Keep the ingress token/URL inside Supervisor. The UI only needs to know
            # whether Home Assistant's authenticated /app/<slug> route is available.
            r["ingress"] = bool(info.get("ingress_url") or info.get("ingress_entry"))
            if r["state"] == "started":
                st = self.sup("GET", "/addons/%s/stats" % full) or {}
                r["cpu"] = st.get("cpu_percent")
                r["mem_mb"] = round(float(st.get("memory_usage") or 0) / 1048576, 1)
                r["mem_pct"] = st.get("memory_percent")
        except (provisioner.SupError, ValueError, TypeError):
            pass

    # ---- actions
    def warn_missing(self, short):
        """List of required names not installed (own ones, plus external like mqtt)."""
        prefix, _ = self.context()
        inst = self.installed_map(prefix)
        needs, _by = needs_map(self.catalogue)
        return [r for r in needs.get(short, []) if r not in inst]

    def act(self, action, short, with_requires=False):
        """-> (http code, object). Starts a background job; install of an add-on with missing requires warns first."""
        if action not in ACTIONS:
            return 400, {"error": "unknown action"}
        try:
            full, _repo = self.scope(short)
        except ValueError as e:
            return 403, {"error": str(e)}
        except provisioner.SupError as e:
            return 502, {"error": str(e)}
        order = []
        if action == "install":
            try:
                missing = self.warn_missing(short)
            except provisioner.SupError as e:
                return 502, {"error": str(e)}
            needs, _ = needs_map(self.catalogue)
            own = [m for m in missing if m not in EXTERNAL]
            if missing and not with_requires:
                return 409, {"warning": "Needs first: " + ", ".join(missing), "missing": missing, "installable": own,
                             "external": [m for m in missing if m in EXTERNAL]}
            order = install_order(short, needs, {k: 1 for k in needs if k not in own})
        with self.lock:
            if short in self.busy:
                return 409, {"error": "busy: another action is running for this add-on"}
            self.busy.add(short)
        jid = self.jobs.submit("%s %s" % (action, short), lambda step: self._job(action, short, full, order, step))
        return 202, {"job": jid}

    def _job(self, action, short, full, order, step):
        try:
            prefix, _ = self.context()
            for dep in order:
                step("install " + dep)
                self.sup("POST", "/store/addons/%s_%s/install" % (prefix, dep))
            step("%s %s" % (action, short))
            path = "/store/addons/%s/install" % full if action == "install" else "/addons/%s/%s" % (full, action)
            self.sup("POST", path)
            if action == "install" or order:
                self._provision(step)
        finally:
            with self.lock:
                self.busy.discard(short)
            self.cache = (0, None)

    def _provision(self, step):
        p = self.prov()
        if not p:
            step("provisioner is off: fill the settings by hand"); return
        step("provisioner run")
        p.run()

    def logs(self, short):
        """-> (code, obj) with the last LOG_LINES lines."""
        try:
            full, _ = self.scope(short)
            text = self.text("/addons/%s/logs" % full)
        except ValueError as e:
            return 403, {"error": str(e)}
        except provisioner.SupError as e:
            return 502, {"error": str(e)}
        return 200, {"slug": short, "lines": text.splitlines()[-LOG_LINES:]}

    # ---- usage (counts only; see parse_usage)
    def _usage_table(self):
        return orchstore.get(os.path.dirname(self.usage_path) or ".").table("usage")   # usage_path is the old JSON file, imported once

    def _usage_load(self):
        days = {}
        try:
            for key, bucket in self._usage_table().load().items():
                day, _, addon = key.partition("/")
                days.setdefault(day, {})[addon] = bucket
        except Exception:
            pass
        return {"v": 1, "days": days}

    def _usage_save(self):
        try:
            self._usage_table().save(orchstore.usage_rows(self.usage["days"]))
        except Exception as e:
            logfail.report(self.log, 'manager usage save', e)

    def collect_usage(self):
        """Read each installed catalogue add-on's log tail once, add NEW invocation lines to the day buckets, save. Returns lines added."""
        prefix, _ = self.context()
        inst = self.installed_map(prefix)
        now, added, err = self.clock(), 0, {}
        with self.ulock:
            days = self.usage["days"]
            for c in self.catalogue:
                s = c["slug"]
                if s not in inst or not s.startswith("ih_"):
                    continue
                try:
                    text = self.text("/addons/%s/logs" % inst[s]["slug"])
                except provisioner.SupError as e:
                    err[s] = str(e); continue
                known = set()
                for dd in days.values():
                    known.update((dd.get(s) or {}).get("k") or [])
                for day, sec, ok, key in parse_usage(s, text, now):
                    if key in known:
                        continue
                    known.add(key)
                    b = days.setdefault(day, {}).setdefault(s, {"ok": 0, "fail": 0, "last": -1, "h": [0] * 24, "hf": [0] * 24, "k": []})
                    b["ok" if ok else "fail"] += 1
                    b["h" if ok else "hf"][sec // 3600] += 1
                    b["last"] = max(b["last"], sec)
                    if len(b["k"]) < USAGE_KEY_MAX:
                        b["k"].append(key)
                    added += 1
            keep = sorted(days)[-USAGE_DAYS:]
            for d in [d for d in days if d not in keep]:
                del days[d]
            for d in sorted(days)[:-USAGE_KEY_DAYS]:
                for b in days[d].values():
                    b.pop("k", None)
            self.usage_t, self.usage_err = now, err
            self._usage_save()
        return added

    def used(self, short):
        """{today, failed_today, h24, failed_24h, last (HH:MM or None), last_day} or None when nothing was ever counted/read yet."""
        now = self.clock()
        with self.ulock:
            if not self.usage_t and not self.usage["days"]:
                return None
            days = self.usage["days"]
            today, yest = day_str(now), day_str(now - 86400)
            t = (days.get(today) or {}).get(short) or {}
            y = (days.get(yest) or {}).get(short) or {}
            hr = time.localtime(now).tm_hour
            h24 = sum(sum(b.get(k, [0] * 24)[hr + 1:]) for b, k in ((y, "h"), (y, "hf"))) + sum(sum(t.get(k, [0] * 24)[:hr + 1]) for k in ("h", "hf"))
            f24 = sum(y.get("hf", [0] * 24)[hr + 1:]) + sum(t.get("hf", [0] * 24)[:hr + 1])
            last, last_day = None, None
            for d in sorted(days, reverse=True):
                b = days[d].get(short)
                if b and b.get("last", -1) >= 0:
                    last, last_day = "%02d:%02d" % (b["last"] // 3600, b["last"] % 3600 // 60), d
                    break
            return {"today": t.get("ok", 0) + t.get("fail", 0), "failed_today": t.get("fail", 0), "h24": h24, "failed_24h": f24, "last": last, "last_day": last_day, "today_day": today}

    def usage_report(self):
        """-> (200, obj): per installed add-on, counts for the last 7 days. Counts and times only."""
        now = self.clock()
        dates = [day_str(now - 86400 * i) for i in range(6, -1, -1)]
        try:
            prefix, _ = self.context()
            inst = self.installed_map(prefix)
        except provisioner.SupError as e:
            return 502, {"error": str(e)}
        rows = []
        with self.ulock:
            for c in self.catalogue:
                s = c["slug"]
                if s not in inst or not s.startswith("ih_"):
                    continue
                per, fl = [], 0
                for d in dates:
                    b = (self.usage["days"].get(d) or {}).get(s) or {}
                    per.append(b.get("ok", 0) + b.get("fail", 0)); fl += b.get("fail", 0)
                rows.append({"slug": s, "state": inst[s]["state"], "per_day": per, "total": sum(per), "failed": fl, "unreadable": s in self.usage_err})
        for r in rows:
            u = self.used(r["slug"]); r["last"], r["last_day"] = (u or {}).get("last"), (u or {}).get("last_day")
        rows.sort(key=lambda r: (-r["total"], r["slug"]))
        return 200, {"days": dates, "addons": rows, "counted_at": self.usage_t or None,
                     "note": "Counted from the recent log of each add-on (a limited tail), saved every 5 minutes, so older days survive log rotation. Counts start when this version first ran."}

    def trace_list(self):
        store = self.trace_src()
        return (200, store.list()) if store else (200, {"traces": [], "retention_days": 7})

    def trace_detail(self, trace_id):
        store = self.trace_src()
        row = store.get(trace_id) if store else None
        return (200, row) if row else (404, {"error": "trace not found"})

    def job(self, jid):
        j = self.jobs.get(jid)
        return (200, j) if j else (404, {"error": "unknown job"})

    # ---- plugins (ih_jobs). The `settings` text of a plugin holds private data: only its key names ever leave this class.
    JOBS = "ih_jobs"

    def _jobs_full(self):
        prefix, _ = self.context()
        return prefix + "_" + self.JOBS

    @staticmethod
    def _setting_keys(text):
        try:
            d = json.loads(text) if str(text or "").strip() else {}
        except ValueError:
            return []
        return sorted(str(k)[:60] for k in d) if isinstance(d, dict) else []

    def plugins(self):
        """-> (code, obj). obj: {installed, running, plugins:[{name, live, settings_keys, mode, schedule, next_run, last_run, last_error, runs}]}."""
        try:
            full = self._jobs_full()
            try:
                info = self.sup("GET", "/addons/%s/info" % full)
            except provisioner.SupError as e:
                # A timed-out or unreachable Supervisor does not mean Jobs is absent.
                if str(e) in ("TimeoutError", "timeout", "URLError", "ConnectionError"):
                    return 502, {"error": "Could not read the Jobs add-on status."}
                return 200, {"installed": False, "running": False, "plugins": []}
        except provisioner.SupError as e:
            return 502, {"error": str(e)}
        opts = info.get("options") if isinstance(info, dict) and isinstance(info.get("options"), dict) else {}
        listed = [r for r in (opts.get("plugins") or []) if isinstance(r, dict) and str(r.get("name") or "").strip()]
        live = self.http("http://%s:8792/status" % full.replace("_", "-"))
        pm = live.get("plugins") if isinstance(live, dict) and isinstance(live.get("plugins"), dict) else {}
        out = []
        for r in listed:
            n = str(r["name"]).strip()
            st = pm.get(n) if isinstance(pm.get(n), dict) else {}
            out.append({"name": n, "live": r.get("live") is True, "settings_keys": self._setting_keys(r.get("settings")),
                        "mode": st.get("mode"), "schedule": st.get("schedule"), "next_run": st.get("next_run"),
                        "last_run": st.get("last_run"), "last_error": str(st["last_error"])[:200] if st.get("last_error") else None,
                        "runs": st.get("runs"), "errors": st.get("errors"), "last_ok": st.get("last_ok"),
                        "last_success": st.get("last_success"), "last_success_mode": st.get("last_success_mode")})
        return 200, {"installed": True, "running": isinstance(live, dict), "plugins": out}

    # ---- settings and health
    def settings(self):
        """{addons:[{slug, missing:[names]}], provisioner, config_slug}. Names only, never values."""
        try:
            rows = self.rows()
            own = self.context()[0] + "_ih_orchestrator"
        except provisioner.SupError as e:
            return 502, {"error": str(e)}
        p = self.prov()
        st = ((p.get_status() if p else None) or {}).get("addons") or {}
        out = [{"slug": r["slug"], "full": r.get("full"), "missing": [str(m)[:80] for m in (st.get(r["slug"]) or {}).get("missing") or []],
                "optional_empty": [str(m)[:80] for m in (st.get(r["slug"]) or {}).get("optional_empty") or []],
                "error": (st.get(r["slug"]) or {}).get("error")} for r in rows if r["installed"] and r["slug"] in st]
        return 200, {"addons": out, "provisioner": bool(p), "config_slug": own}

    # ---- setup wizards (Andrew OK #101, 14 Nov 2026: pilot ih_games, saves automatically, restarts the add-on)
    def wizards(self):
        """{wizards:[{slug, installed, first_run}]} for add-ons that ship a definition. Names and flags only."""
        out = []
        for short in wizard.available():
            try:
                full, _ = self.scope(short)
                info = self.sup("GET", "/addons/%s/info" % full)
                inst = isinstance(info, dict) and "version" in info and info.get("state") is not None
                first = bool(inst and wizard.state(wizard.load(short), info)["first_run"])
            except (provisioner.SupError, ValueError):
                inst, first = False, False
            out.append({"slug": short, "installed": inst, "first_run": first})
        return 200, {"wizards": out}

    def wizard_state(self, short):
        try:
            defn = wizard.load(short)
        except (ValueError, OSError):
            return 500, {"error": "bad wizard definition"}
        if defn is None:
            return 404, {"error": "no wizard for this add-on"}
        try:
            full, _ = self.scope(short)
            info = self.sup("GET", "/addons/%s/info" % full)
        except ValueError:
            return 404, {"error": "not an add-on of this repository"}
        except provisioner.SupError as e:
            return 502, {"error": str(e)}
        if not isinstance(info, dict):
            return 502, {"error": "no info"}
        return 200, dict(wizard.state(defn, info), slug=short, restarts=info.get("state") == "started")

    def wizard_save(self, short, answers):
        """Write ONLY the options named in the definition, then restart if the add-on is running. Never returns values."""
        try:
            defn = wizard.load(short)
        except (ValueError, OSError):
            return 500, {"error": "bad wizard definition"}
        if defn is None:
            return 404, {"error": "no wizard for this add-on"}
        try:
            full, _ = self.scope(short)
            info = self.sup("GET", "/addons/%s/info" % full)
            if not isinstance(info, dict):
                return 502, {"error": "no info"}
            try:
                opts, changed = wizard.apply(defn, info, answers)
            except ValueError as e:
                return 400, {"error": str(e)}
            if not changed:
                return 200, {"ok": True, "changed": [], "restarted": False}
            self.sup("POST", "/addons/%s/options" % full, {"options": opts})
            restarted = False
            if info.get("state") == "started":
                self.sup("POST", "/addons/%s/restart" % full)
                restarted = True
        except ValueError:
            return 404, {"error": "not an add-on of this repository"}
        except provisioner.SupError as e:
            return 502, {"error": str(e)}
        self.log("wizard: %s saved %s%s" % (short, ",".join(changed), " (restarted)" if restarted else ""))
        return 200, {"ok": True, "changed": changed, "restarted": restarted}

    def fill_now(self):
        if not self.prov():
            return 409, {"error": "the settings hub is off (turn on 'provision' in the orchestrator configuration)"}
        return 202, {"job": self.jobs.submit("provision", lambda step: self._provision(step))}

    def health(self):
        snap = self.health_src()
        if not isinstance(snap, dict):
            return 200, {"services": [], "counts": {}, "total": 0, "stale": True, "age_s": None}
        svc = [{"name": r.get("name"), "state": r.get("state"), "kind": r.get("kind"), "version": r.get("version"),
                "checks": [str(c.get("detail") or "")[:200] for c in r.get("checks") or [] if isinstance(c, dict)]}
               for r in snap.get("services") or []]
        counts = dict(snap.get("counts") or {})
        total = snap.get("total")
        wd = getattr(self, "wd", lambda: None)()
        report = wd.report() if wd else None
        if report and report["enabled"]:       # the watchdog's per-add-on result feeds the same cards (names already reported by a manifest win)
            have = {s["name"] for s in svc}
            for r in report["rows"]:
                if r["slug"] in have:
                    continue
                svc.append({"name": r["slug"], "state": r["state"], "kind": "addon", "version": None,
                            "checks": [str(c.get("detail") or "")[:200] for c in r.get("checks") or []] or [str(r.get("probe") or "")[:200]]})
                counts[r["state"]] = counts.get(r["state"], 0) + 1
                total = (total or 0) + 1
        return 200, {"services": svc, "counts": counts, "total": total, "stale": snap.get("stale"), "age_s": snap.get("age_s"),
                     "consumer_progress": snap.get("consumer_progress") or [],
                     "ui_contributions": snap.get("ui_contributions") or [],
                     "watchdog": report}

    def watchdog_mode(self, mode):
        wd = self.wd()
        if not wd or mode not in ("dry", "live"):
            return 400, {"error": "watchdog is off or the mode is unknown"}
        wd.set_mode(mode)
        self.log("watchdog: mode set to %s from the page" % mode)
        return 200, {"mode": mode}

    def watchdog_toggle(self, short, on):
        wd = self.wd()
        if not wd:
            return 400, {"error": "watchdog is off"}
        try:
            wd.set_enabled(short, on)
        except ValueError as e:
            return 404, {"error": str(e)}
        return 200, {"slug": short, "enabled": on}


PAGE = (Path(__file__).parent / "ui" / "index.html").read_text(encoding="utf-8")


def make_handler(mgr):
    class MH(BaseHTTPRequestHandler):
        def _send(self, code, body, ct):
            self.send_response(code); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def _gate(self):
            if not client_allowed(self.client_address[0]):
                self._json(403, {"error": "ingress only"}); return False
            return True

        def do_GET(self):
            if not self._gate():
                return
            p = urlparse(self.path).path.rstrip("/") or "/"
            try:
                if p == "/":
                    return self._send(200, PAGE.encode(), "text/html; charset=utf-8")
                if p in ("/theme-preview.html", "/theme-preview.css", "/theme-preview.js"):
                    name = p[1:]
                    body = (Path(__file__).parent / "ui" / name).read_bytes()
                    return self._send(200, body, "text/html; charset=utf-8" if name.endswith('.html') else "text/css; charset=utf-8" if name.endswith('.css') else "text/javascript; charset=utf-8")
                if p == '/api/theme':
                    return self._json(*mgr.theme())
                if p in ("/ih-ui.css", "/ih-ui.js", "/ih-patterns.css", "/manager-logic.js", "/wizard-ui.js"):
                    name = p[1:]
                    body = (Path(__file__).parent / "ui" / name).read_bytes()
                    return self._send(200, body, "text/css; charset=utf-8" if name.endswith(".css") else "text/javascript; charset=utf-8")
                if p == "/api/plugins":
                    return self._json(*mgr.plugins())
                if p == "/api/settings":
                    return self._json(*mgr.settings())
                if p == "/api/usage":
                    return self._json(*mgr.usage_report())
                if p == "/api/traces":
                    return self._json(*mgr.trace_list())
                if p.startswith("/api/trace/"):
                    return self._json(*mgr.trace_detail(p[len("/api/trace/"):]))
                if p == "/api/wizards":
                    return self._json(*mgr.wizards())
                if p.startswith("/api/wizard/"):
                    return self._json(*mgr.wizard_state(p[len("/api/wizard/"):]))
                if p == "/api/health":
                    return self._json(*mgr.health())
                if p == "/api/addons":
                    return self._json(200, {"addons": mgr.rows()})
                if p.startswith("/api/job/"):
                    return self._json(*mgr.job(p[9:]))
                if p.startswith("/api/logs/"):
                    return self._json(*mgr.logs(p[10:]))
            except provisioner.SupError as e:
                return self._json(502, {"error": str(e)})
            self._json(404, {"error": "not found"})

        def do_POST(self):
            if not self._gate():
                return
            u = urlparse(self.path)
            parts = u.path.strip("/").split("/")
            if parts == ['api', 'theme']:
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    if not 0 < n <= 1024:
                        raise ValueError('bad length')
                    data = json.loads(self.rfile.read(n))
                except (ValueError, UnicodeDecodeError):
                    return self._json(400, {'error': 'Invalid theme selection.'})
                return self._json(*mgr.set_theme(data))
            if len(parts) == 4 and parts[:2] == ["api", "action"]:
                wr = parse_qs(u.query).get("with_requires", [""])[0] == "1"
                return self._json(*mgr.act(parts[2], parts[3], wr))
            if len(parts) == 3 and parts[:2] == ["api", "wizard"]:
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) if 0 < n <= 65536 else b"{}")
                except (ValueError, UnicodeDecodeError):
                    return self._json(400, {"error": "bad json"})
                return self._json(*mgr.wizard_save(parts[2], body))
            if len(parts) == 4 and parts[:3] == ["api", "watchdog", "mode"]:
                return self._json(*mgr.watchdog_mode(parts[3]))
            if len(parts) == 5 and parts[:3] == ["api", "watchdog", "toggle"] and parts[4] in ("on", "off"):
                return self._json(*mgr.watchdog_toggle(unquote(parts[3]), parts[4] == "on"))
            if parts == ["api", "provision"]:
                return self._json(*mgr.fill_now())
            self._json(404, {"error": "not found"})

        def log_message(self, *a):
            pass
    return MH


def serve(mgr, port):
    ThreadingHTTPServer(("0.0.0.0", port), make_handler(mgr)).serve_forever()

"""Secrets, settings and add-on lookup broker (v0.17.0). stdlib only. OFF unless option enable_broker_api is true.

An add-on cannot read another add-on's options from the Supervisor. The orchestrator can (it has the manager role), so it hands out
exactly what the owner allowed, over the add-on's own authentication:

  GET /broker/secret/<name>   a named secret. Needs ALL of: the module declared <name> in the manifest it pushed (declares_secrets),
                              the owner listed the secret in option broker_secrets, and the owner put the module in that entry's allow list.
  GET /broker/setting/<name>  a shared, NON-secret setting (option broker_settings). Any authenticated module may read it.
  GET /broker/addon/<name>    another IH add-on: name, slug, internal URL/port, up/down. Names and addresses only, no options.

Authentication: header X-IH-Module: <module> and Authorization: Bearer <token>, where token = HMAC-SHA256(module key, "ih-broker|<module>") in
hex. The module key is that module's entry in option module_keys, so the signing key itself never crosses the network. Constant-time compare.

Safety: refusals are uniform (403 "not allowed") so a caller cannot probe which secret names exist; the reason goes to the audit line only.
Values are NEVER logged, audited or put in the status page: audit lines hold time, module, kind, name, result. Rate limit per module and a
limit on failed authentication per client address. Values come from the Supervisor on demand (read-only, cached 30 s in memory) or from the
option itself; nothing is written to disk except the names-only audit log."""
import hashlib, hmac, ipaddress, os, re, threading, time

NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
RATE_MAX, RATE_WINDOW = 30, 60          # per module: requests per window
FAIL_MAX, FAIL_WINDOW = 10, 60          # per client address: failed authentications per window
CACHE_S = 30                            # Supervisor reads (secret options, add-on info, add-on list)
AUDIT_MAX_BYTES = 256 * 1024


def is_local(ip):
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
    except ValueError:
        return False
    return a.is_loopback or a.is_private


def token_for(module, key):
    """What a module sends as its bearer token. Same function is used by ihlib.broker."""
    return hmac.new(str(key).encode(), ("ih-broker|%s" % module).encode(), hashlib.sha256).hexdigest()


def parse_keys(raw):
    out = {}
    for e in raw if isinstance(raw, list) else []:
        if isinstance(e, dict) and isinstance(e.get("module"), str) and NAME_RE.match(e["module"]) and isinstance(e.get("key"), str) and e["key"].strip():
            out[e["module"]] = e["key"].strip()
    return out


def parse_secrets(raw):
    """broker_secrets [{name, from, allow}] -> {name: {"from": (short slug, option), "allow": set(modules)}}. Bad entries are skipped."""
    out = {}
    for e in raw if isinstance(raw, list) else []:
        if not isinstance(e, dict) or not isinstance(e.get("name"), str) or not NAME_RE.match(e["name"]):
            continue
        src = str(e.get("from") or "").strip()
        slug, _, opt = src.partition(".")
        if not (re.match(r"^ih_[a-z0-9_]{1,40}$", slug) and NAME_RE.match(opt or "")):
            continue
        allow = {m.strip() for m in str(e.get("allow") or "").split(",") if NAME_RE.match(m.strip())}
        out[e["name"]] = {"from": (slug, opt), "allow": allow}
    return out


def parse_settings(raw):
    out = {}
    for e in raw if isinstance(raw, list) else []:
        if isinstance(e, dict) and isinstance(e.get("name"), str) and NAME_RE.match(e["name"]) and isinstance(e.get("value"), str) and e["value"] != "":
            out[e["name"]] = e["value"]
    return out


class Service:
    def __init__(self, options, sup, manifests, health=lambda name: None, audit_path=None, log=print, clock=time.time):
        """options: the add-on options dict. sup(method, path): Supervisor call returning data (raises on failure).
        manifests(): list of manifest dicts pushed so far. health(name): 'OK'/'FAIL'/'UNKNOWN' or None."""
        o = options if isinstance(options, dict) else {}
        self.on = o.get("enable_broker_api") is True
        self.keys, self.secrets, self.settings = parse_keys(o.get("module_keys")), parse_secrets(o.get("broker_secrets")), parse_settings(o.get("broker_settings"))
        self.sup, self.manifests, self.health, self.log, self.clock = sup, manifests, health, log, clock
        self.audit_path = audit_path
        self.lock = threading.Lock()
        self.hits, self.fails, self.cache = {}, {}, {}

    # ---- audit: names only, never values
    def _audit(self, module, kind, name, result):
        safe = lambda s: re.sub(r"[^A-Za-z0-9_.\-]", "?", str(s))[:64]
        line = "%s\t%s\t%s\t%s\t%s" % (time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self.clock())), safe(module), safe(kind), safe(name), safe(result))
        if result != "ok":
            self.log("broker: " + line.replace("\t", " "))
        if not self.audit_path:
            return
        try:
            if os.path.exists(self.audit_path) and os.path.getsize(self.audit_path) > AUDIT_MAX_BYTES:
                os.replace(self.audit_path, self.audit_path + ".1")
            with open(self.audit_path, "a") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def audit_tail(self, n=100):
        try:
            with open(self.audit_path) as f:
                return f.read().splitlines()[-n:]
        except (OSError, TypeError):
            return []

    # ---- limits
    def _window(self, table, key, limit, window, add):
        now = self.clock()
        if key not in table and len(table) > 500:
            table.clear()
        h = [t for t in table.get(key, []) if now - t < window]
        ok = len(h) < limit
        if ok and add:
            h.append(now)
        table[key] = h
        return ok

    def authenticate(self, client_ip, module, bearer):
        """-> module name or None. Counts failures per client address."""
        with self.lock:
            if not self._window(self.fails, client_ip, FAIL_MAX, FAIL_WINDOW, False):
                return None, 429
            key = self.keys.get(module) if isinstance(module, str) else None
            ok = bool(key) and isinstance(bearer, str) and hmac.compare_digest(bearer.encode(), token_for(module, key).encode())
            if not ok:
                self._window(self.fails, client_ip, FAIL_MAX, FAIL_WINDOW, True)
                return None, 401
            if not self._window(self.hits, module, RATE_MAX, RATE_WINDOW, True):
                return None, 429
            return module, 200

    # ---- sources
    def _cached(self, key, fn):
        now = self.clock()
        with self.lock:
            hit = self.cache.get(key)
            if hit and now - hit[0] < CACHE_S:
                return hit[1]
        val = fn()   # may raise: the caller turns it into 503
        with self.lock:
            self.cache[key] = (now, val)
            if len(self.cache) > 200:
                self.cache.clear()
        return val

    def _prefix(self):
        me = self._cached("self", lambda: self.sup("GET", "/addons/self/info"))
        slug = me.get("slug") if isinstance(me, dict) else ""
        if not (isinstance(slug, str) and slug.endswith("_ih_orchestrator") and len(slug) > len("_ih_orchestrator")):
            raise ValueError("no_self_slug")
        return slug[:-len("_ih_orchestrator")], me.get("repository")

    def _installed(self):
        """{short slug: {full, state}} of the IH add-ons of our repository (installed ones)."""
        def load():
            prefix, repo = self._prefix()
            lst = self.sup("GET", "/addons")
            items = lst.get("addons") if isinstance(lst, dict) else lst
            out = {}
            for x in items if isinstance(items, list) else []:
                s = x.get("slug") if isinstance(x, dict) else None
                if isinstance(s, str) and s.startswith(prefix + "_ih_") and x.get("repository") == repo:
                    out[s[len(prefix) + 1:]] = {"full": s, "state": x.get("state"), "version": x.get("version")}
            return out
        return self._cached("installed", load)

    # ---- the three answers. Each returns (http status, body); the body never holds more than the one answer.
    def secret(self, module, name):
        if not NAME_RE.match(name or ""):
            self._audit(module, "secret", "?", "bad_name")
            return 400, {"error": "bad name"}
        entry = self.secrets.get(name)
        declared = any(isinstance(m, dict) and m.get("name") == module and isinstance(m.get("declares_secrets"), list) and name in m["declares_secrets"] for m in self._manifests())
        if entry is None or module not in entry["allow"] or not declared:
            why = "unknown_secret" if entry is None else "not_allowed" if module not in entry["allow"] else "not_declared"
            self._audit(module, "secret", name, why)
            return 403, {"error": "not allowed"}
        slug, opt = entry["from"]
        try:
            full = self._installed().get(slug, {}).get("full")
            if not full:
                self._audit(module, "secret", name, "source_not_installed")
                return 503, {"error": "unavailable"}
            info = self._cached("info:" + full, lambda: self.sup("GET", "/addons/%s/info" % full))
            val = (info.get("options") or {}).get(opt) if isinstance(info, dict) and isinstance(info.get("options"), dict) else None
        except Exception:
            self._audit(module, "secret", name, "supervisor_error")
            return 503, {"error": "unavailable"}
        if not isinstance(val, str) or not val.strip():
            self._audit(module, "secret", name, "source_empty")
            return 503, {"error": "unavailable"}
        self._audit(module, "secret", name, "ok")
        return 200, {"name": name, "value": val}

    def setting(self, module, name):
        if not NAME_RE.match(name or ""):
            self._audit(module, "setting", "?", "bad_name")
            return 400, {"error": "bad name"}
        if name not in self.settings:
            self._audit(module, "setting", name, "unknown_setting")
            return 404, {"error": "not found"}
        self._audit(module, "setting", name, "ok")
        return 200, {"name": name, "value": self.settings[name]}

    def addon(self, module, name):
        if not NAME_RE.match(name or ""):
            self._audit(module, "addon", "?", "bad_name")
            return 400, {"error": "bad name"}
        short = name if name.startswith("ih_") else "ih_" + name
        try:
            row = self._installed().get(short)
        except Exception:
            self._audit(module, "addon", short, "supervisor_error")
            return 503, {"error": "unavailable"}
        if not row:
            self._audit(module, "addon", short, "not_installed")
            return 404, {"error": "not found"}
        port, host = None, row["full"].replace("_", "-")
        try:
            info = self._cached("info:" + row["full"], lambda: self.sup("GET", "/addons/%s/info" % row["full"]))
        except Exception:
            info = {}
        info = info if isinstance(info, dict) else {}
        for m in self._manifests():
            if isinstance(m, dict) and m.get("name") == short and isinstance(m.get("port"), int) and not isinstance(m.get("port"), bool):
                port = m["port"]
        if port is None and isinstance(info.get("network"), dict):
            ports = [v for v in info["network"].values() if isinstance(v, int) and not isinstance(v, bool)]
            port = ports[0] if ports else None
        if port is None and isinstance(info.get("ingress_port"), int):
            port = info["ingress_port"]
        up = row.get("state") == "started"
        self._audit(module, "addon", short, "ok")
        return 200, {"name": str(info.get("name") or short)[:80], "slug": short, "version": row.get("version"), "state": row.get("state"), "up": up,
                     "health": self.health(short), "port": port, "url": "http://%s:%d" % (host, port) if port else None}

    def _manifests(self):
        try:
            return self.manifests()
        except Exception:
            return []

    def status(self):
        """For the status page: names only."""
        return {"on": self.on, "clients": sorted(self.keys), "secrets": {n: sorted(e["allow"]) for n, e in sorted(self.secrets.items())}, "settings": sorted(self.settings)}

    def handle(self, client_ip, module, bearer, path):
        """path: /broker/<kind>/<name>. -> (status, body)."""
        if not self.on:
            return 404, {"error": "not found"}
        if not is_local(client_ip):
            self._audit("?", "auth", "-", "not_local")
            return 403, {"error": "local only"}
        m, code = self.authenticate(client_ip, module, bearer)
        if m is None:
            self._audit(module if isinstance(module, str) and NAME_RE.match(module) else "?", "auth", "-", "denied" if code == 401 else "limited")
            return code, {"error": "unauthorized" if code == 401 else "rate limited"}
        parts = path.strip("/").split("/")
        fn = {"secret": self.secret, "setting": self.setting, "addon": self.addon}.get(parts[1] if len(parts) == 3 else "")
        if parts[0] != "broker" or not fn:
            return 404, {"error": "not found"}
        return fn(m, parts[2])

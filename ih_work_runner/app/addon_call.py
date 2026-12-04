#!/usr/bin/env python3
"""Call an IH add-on's API from inside the Work Runner, using the orchestrator broker (stdlib only).
Usage: addon_call.py <ih_addon> <GET|POST|PUT|DELETE> </path> [json-body] [--port N] [--no-auth]

How it works: it reads module_key (and orchestrator_url) from the add-on options file, signs HMAC-SHA256(module_key, "ih-broker|ih_work_runner"),
asks the orchestrator for the secret "<ih_addon>_token" and for the add-on's address, then makes the call. It prints the status and the reply only.
The token and the module key are never printed: any copy of them in the reply is replaced with ***.
Exit codes: 0 reply printed (also for HTTP errors from the add-on), 2 bad usage, 3 broker refused or unreachable."""
import hashlib, hmac, json, os, re, sys, urllib.error, urllib.parse, urllib.request

MODULE = "ih_work_runner"
DATA = os.environ.get("IHWR_DATA", "/data")
DEFAULT_ORCH = "http://172.30.32.1:8790"
NAME_RE = re.compile(r"^[a-z0-9_]{3,40}$")
METHODS = ("GET", "POST", "PUT", "DELETE")
MAX_OUT = 400000


def read_options(path=None):
    try:
        with open(path or os.path.join(DATA, "options.json")) as f:
            o = json.load(f)
        return o if isinstance(o, dict) else {}
    except (OSError, ValueError):
        return {}


def bearer(key):
    return hmac.new(str(key).encode(), ("ih-broker|%s" % MODULE).encode(), hashlib.sha256).hexdigest()


def broker_get(base, key, kind, name, opener=None, timeout=10):
    """-> decoded dict. Raises RuntimeError('broker <kind> <code or reason>') with no value in the message."""
    if not re.match(r"^[A-Za-z0-9_.\-]{1,64}$", name):
        raise RuntimeError("bad name")
    req = urllib.request.Request("%s/broker/%s/%s" % (base.rstrip("/"), kind, urllib.parse.quote(name, safe="")),
                                 headers={"X-IH-Module": MODULE, "Authorization": "Bearer " + bearer(key), "User-Agent": "ih-work-runner/addon_call"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            d = json.loads(r.read(65536))
    except urllib.error.HTTPError as e:
        raise RuntimeError("broker %s refused (http %d)" % (kind, e.code))
    except Exception as e:
        raise RuntimeError("broker %s unreachable (%s)" % (kind, type(e).__name__))
    if not isinstance(d, dict):
        raise RuntimeError("broker %s gave a bad answer" % kind)
    return d


def target_url(row, port=None):
    """Base URL of the add-on from the broker's row (url, or host from url plus port)."""
    url = str(row.get("url") or "")
    if port:
        p = urllib.parse.urlsplit(url)
        if not p.hostname:
            raise RuntimeError("broker gave no address for the add-on")
        return "http://%s:%d" % (p.hostname, port)
    if not url.startswith(("http://", "https://")):
        raise RuntimeError("broker gave no address for the add-on (no port published?); pass --port N")
    return url.rstrip("/")


def scrub(text, *secrets):
    for s in secrets:
        if s and len(s) >= 6:
            text = text.replace(s, "***")
    return text


def run(argv, options=None, opener=None, out=print):
    a = list(argv)
    port, auth = None, True
    if "--port" in a:
        i = a.index("--port")
        try:
            port = int(a[i + 1])
        except (IndexError, ValueError):
            out("usage: --port needs a number"); return 2
        del a[i:i + 2]
    if "--no-auth" in a:
        a.remove("--no-auth"); auth = False
    if len(a) < 3 or a[1].upper() not in METHODS or not a[2].startswith("/"):
        out(__doc__.split("\n")[1]); return 2
    addon, method, path = a[0], a[1].upper(), a[2]
    body = a[3] if len(a) > 3 else None
    if not addon.startswith("ih_") or not NAME_RE.match(addon):
        out("addon must look like ih_xxx"); return 2
    o = options if options is not None else read_options()
    key, base = str(o.get("module_key") or ""), str(o.get("orchestrator_url") or DEFAULT_ORCH)
    if not key:
        out("module_key is not set in the Work Runner options"); return 3
    token = ""
    try:
        if auth:
            token = broker_get(base, key, "secret", addon + "_token", opener).get("value") or ""
            if not isinstance(token, str) or not token:
                raise RuntimeError("broker gave no token for " + addon)
        url = target_url(broker_get(base, key, "addon", addon, opener), port)
    except RuntimeError as e:
        out("addon_call: " + scrub(str(e), key, token)); return 3
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url + path, data=body.encode() if body else None, headers=h, method=method)
    try:
        with (opener or urllib.request.urlopen)(req, timeout=60) as r:
            out(r.status, scrub(r.read(MAX_OUT).decode("utf-8", "replace"), token, key))
    except urllib.error.HTTPError as e:
        out(e.code, scrub(e.read(MAX_OUT).decode("utf-8", "replace"), token, key))
    except Exception as e:
        out("addon_call: call failed (%s)" % type(e).__name__); return 3
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))

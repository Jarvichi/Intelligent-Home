"""Ask the ih_data hub for game data (GET /data/games/<item>). ih_games used to call Steam, Bungie and PlayStation itself (task #640, part of #579).

Options: `data_url` (the hub address, for example http://<host>:8870) and `data_token` (this add-on's own hub token). Empty = off, and the old direct path is used.
Returns the answer's `data` dict, or None when the hub is off, unreachable, refuses, or has nothing (the caller then uses its own fetch path).
The token goes only to data_url and is never logged; failures are logged by class name only.
"""
import json
import re
import urllib.parse
import urllib.request

URL = re.compile(r"^https?://[A-Za-z0-9._:\-\[\]]+$")
MAX_BODY = 8_000_000


def enabled(ctx):
    url = str(ctx.opts.get("data_url") or "").strip().rstrip("/")
    return bool(URL.match(url) and str(ctx.opts.get("data_token") or "").strip())


def get(ctx, item, player_key, **params):
    if not enabled(ctx):
        return None
    url = str(ctx.opts.get("data_url")).strip().rstrip("/")
    q = urllib.parse.urlencode(dict(params, player=player_key))
    req = urllib.request.Request(f"{url}/data/games/{item}?{q}", headers={"Authorization": "Bearer " + str(ctx.opts.get("data_token")).strip(), "Accept": "application/json"})
    try:
        with ctx.open(req, timeout=60) as r:
            raw = r.read(MAX_BODY + 1)
        body = json.loads(raw) if len(raw) <= MAX_BODY else None
    except Exception as exc:
        ctx.log(f"data hub: games/{item} failed ({type(exc).__name__})")
        return None
    if not isinstance(body, dict) or not body.get("ok") or not isinstance(body.get("data"), dict):
        return None
    if body.get("stale"):
        ctx.log(f"data hub: games/{item} answered stale")
    return body["data"]

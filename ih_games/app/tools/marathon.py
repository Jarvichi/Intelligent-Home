"""Marathon (PSN): trophies earned out of the total. Read-only.
Only verified data source is the PSN trophy list. There is no quest/contract tracking and no automatic tracking of it.
Locked trophy names are never shown (spoilers). Never touches Bungie account linking."""
import json, os
import library as L

NAME = "marathon"
TITLES = ("marathon",)
TIERS = ("bronze", "silver", "gold", "platinum")
NOTE = "Trophies only. Quest and contract progress is not tracked."


def matches(entry):
    return L.norm(entry.get("title")) in TITLES


def _path(tc, player):
    return os.path.join(tc.data_dir, "state_marathon_%s.json" % player)


def _load(tc, player):
    try:
        return json.load(open(_path(tc, player)))
    except (OSError, ValueError):
        return None


def _total(ts):
    if ts is None:
        return 0
    if isinstance(ts, dict):
        return sum(int(ts.get(t, 0) or 0) for t in TIERS)
    return sum(int(getattr(ts, t, 0) or 0) for t in TIERS)


def fetch(tc, player):
    """Live PSN call (only from the 'refresh' command). Writes the cache. Returns short text."""
    p = next((x for x in tc.opts.get("players", []) if x.get("key") == player), None) or {}
    token = str(tc.opts.get("psn_npsso") or "").strip()
    oid = str(p.get("psn_online_id") or "").strip()
    if not token or not oid:
        return "PSN is not set up for this player."
    try:
        from psnawp_api import PSNAWP
        user = PSNAWP(npsso_cookie=token).user(online_id=oid)
        hit = [t for t in user.trophy_titles(limit=500) if L.norm(getattr(t, "title_name", "")) in TITLES]
    except Exception as exc:
        tc.log("marathon: lookup failed (%s)" % type(exc).__name__)
        return "PSN lookup failed."
    if not hit:
        return "No Marathon trophy list found yet."
    t = hit[0]
    data = {"earned": _total(getattr(t, "earned_trophies", None)), "total": _total(getattr(t, "defined_trophies", None)),
            "checked_at": tc.now().isoformat(timespec="seconds")}
    tmp = _path(tc, player) + ".tmp"
    json.dump(data, open(tmp, "w"))
    os.replace(tmp, _path(tc, player))
    return summary(tc, player)


def summary(tc, player):
    d = _load(tc, player)
    if not d or not d.get("total"):
        return "Marathon: no trophy data yet. " + NOTE
    return "Marathon: %d of %d trophies earned. %s" % (d["earned"], d["total"], NOTE)


def upcoming(tc, player):
    return []


def cmd_help(tc, player, args):
    return "Commands: " + ", ".join(sorted(commands))


def cmd_refresh(tc, player, args):
    return fetch(tc, player)


commands = {"help": cmd_help, "trophies": lambda tc, p, a: summary(tc, p), "refresh": cmd_refresh}

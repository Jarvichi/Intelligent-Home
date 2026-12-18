"""Tool: Tribes of Midgard. Shows Steam achievements earned out of the game's total on the game card.
Read-only: the numbers come from Steam (GetPlayerAchievements) and nothing the player owns is stored or changed.
The game has no quest list and no public game-data set, so there is no checklist and no save-file reading.
Spoilers: only the names of EARNED achievements are kept or shown; descriptions and unearned names are never stored.
Needs the add-on option steam_api_key, the player's steam_id or steam_profile_url, and public Steam game details."""
import json
import os
import urllib.parse
import urllib.request

import library as L
from providers.steam_achievements import _api_json, _steam_id

NAME = "tribes_of_midgard"
TITLES = ("tribes of midgard",)
APPID = 858820
PROGRESS_LABEL = "Achievements"
TTL_S = 3600          # fresh data is reused for an hour
RETRY_S = 900         # after a failed lookup wait 15 minutes
LOOKUP_TIMEOUT_S = 8


def matches(entry):
    return L.norm(entry.get("title")) in TITLES


def _path(tc, player):
    return os.path.join(tc.data_dir, NAME, "state_%s.json" % player)


def _load(tc, player):
    try:
        with open(_path(tc, player), encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(tc, player, s):
    p = _path(tc, player)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, p)


class _Ctx:
    """The small context the Steam provider helpers expect (open + options)."""
    def __init__(self, tc):
        self.opts, self.data_dir, self.open = tc.opts, tc.data_dir, lambda r, timeout=20: tc.open(r, timeout=min(timeout, LOOKUP_TIMEOUT_S))


def _player(tc, player):
    for p in tc.opts.get("players", []) or []:
        if p.get("key") == player:
            return p
    return {}


def _fetch(tc, player, s, now):
    key = str(tc.opts.get("steam_api_key") or "").strip()
    if not key:
        return {"error": "no Steam key set"}
    ctx = _Ctx(tc)
    steam_id = _steam_id(ctx, key, _player(tc, player), s, now)
    if not steam_id:
        return {"error": "no Steam profile set for this player"}
    r = _api_json(ctx, "ISteamUserStats", "GetPlayerAchievements", "1", {"key": key, "steamid": steam_id, "appid": APPID, "l": "english"})
    st = r.get("playerstats") or {}
    if st.get("success") not in (True, 1, "1"):
        return {"error": "Steam game details are not public"}
    rows = [a for a in st.get("achievements") or [] if isinstance(a, dict)]
    earned = [a for a in rows if str(a.get("achieved")) == "1"]
    names = [str(a.get("name") or a.get("apiname") or "").strip() for a in earned]
    return {"earned": len(earned), "total": len(rows), "earned_names": [n for n in names if n][:100]}


def _data(tc, player):
    """Cached result; refreshes at most once per TTL. Never raises."""
    now = tc.now().timestamp()
    s = _load(tc, player)
    if now - float(s.get("checked_at") or 0) < (TTL_S if not s.get("error") else RETRY_S):
        return s
    try:
        res = _fetch(tc, player, s, now)
    except Exception as ex:
        tc.log("tribes_of_midgard: lookup failed (%s)" % type(ex).__name__)   # class only: errors can contain the key
        res = {"error": "Steam lookup failed"}
    if res.get("error") and s.get("total"):
        s.update(error=res["error"])           # keep the last good numbers
    else:
        for k in ("earned", "total", "earned_names", "error"):
            s.pop(k, None)
        s.update(res)
    s["checked_at"] = now
    try:
        _save(tc, player, s)
    except OSError:
        pass
    return s


def progress(tc, player):
    s = _data(tc, player)
    if not s.get("total"):
        return None
    return {"done": s.get("earned", 0), "total": s["total"], "label": PROGRESS_LABEL}


def summary(tc, player):
    s = _data(tc, player)
    if not s.get("total"):
        return "Tribes of Midgard: no achievement data (%s)." % (s.get("error") or "not read yet")
    names = s.get("earned_names") or []
    tail = " Earned: %s." % ", ".join(names[:8]) if names else ""
    return "Tribes of Midgard: %d of %d Steam achievements earned.%s" % (s["earned"], s["total"], tail)


def sensor(tc, player):
    s = _data(tc, player)
    if not s.get("total"):
        return "no data", {"error": s.get("error") or "not read yet"}
    return "%d / %d achievements" % (s["earned"], s["total"]), {"done": s["earned"], "total": s["total"], "error": s.get("error") or ""}


def upcoming(tc, player):
    return []


def cmd_status(tc, player, args):
    return summary(tc, player)


commands = {"status": cmd_status}

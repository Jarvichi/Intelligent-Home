"""Tool: Warhammer 40,000: Dawn of War - Anniversary Edition. A short hand-ticked checklist (four campaigns finished, "won a game
as <faction>") plus Steam achievement counts. The game has no player API or save reader, so progress is NEVER automatic:
it is "ticked by you" by chat (done / undone). The list is the static file dawn_of_war_checklist.json (hand-written, not
verified in game, names only, no story text). Ticks are kept per player in /data/dow/state_<player>.json; the Steam
achievement refresh never writes that file. Achievement counts come from the Steam provider state and exist only after the
game was seen running in Steam. Achievement names are never shown (spoilers)."""
import json, os
import library as L

NAME = "dawn_of_war"
TITLES = ("warhammer 40 000 dawn of war anniversary edition", "warhammer 40000 dawn of war anniversary edition",
          "warhammer 40 000 dawn of war", "dawn of war anniversary edition")
APPID = "4570"
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dawn_of_war_checklist.json")
STATE_DIR = "dow"
PROGRESS_LABEL = "campaigns and factions"
MAX_LISTED = 9
_cache = {}


def matches(entry):
    return L.norm(entry.get("title")) in TITLES


def _load(path=None):
    path = path or DATA_FILE
    if path not in _cache:
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        groups = {g["id"]: g["label"] for g in d.get("groups", []) if isinstance(g, dict) and g.get("id")}
        items = [dict(i, id=str(i["id"])) for i in d.get("items", []) if isinstance(i, dict) and i.get("id") and i.get("group") in groups]
        _cache[path] = {"groups": groups, "items": items, "verified": d.get("verified") is True, "source": d.get("source", "")}
    return _cache[path]


def items():
    return _load()["items"]


def state_path(tc, player):
    return os.path.join(tc.data_dir, STATE_DIR, "state_%s.json" % player)


def load_state(tc, player):
    try:
        with open(state_path(tc, player), encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    if not isinstance(s, dict):
        s = {}
    if not isinstance(s.get("done"), dict):
        s["done"] = {}
    return s


def save_state(tc, player, s):
    p = state_path(tc, player)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, p)


def rows(tc, player):
    s = load_state(tc, player)
    return [dict(i, done=bool(s["done"].get(i["id"]))) for i in items()]


def progress(tc, player):
    rs = rows(tc, player)
    return {"done": sum(1 for r in rs if r["done"]), "total": len(rs), "label": PROGRESS_LABEL}


def campaigns_progress(tc, player):
    rs = [r for r in rows(tc, player) if r["group"] == "campaigns"]
    return sum(1 for r in rs if r["done"]), len(rs)


def achievements(tc, player):
    """(unlocked, total) from the Steam provider state, or None when the game was never seen running."""
    try:
        with open(os.path.join(tc.data_dir, "state_steam_achievements_%s.json" % player), encoding="utf-8") as f:
            g = (json.load(f).get("games") or {}).get(APPID) or {}
    except (OSError, ValueError, AttributeError):
        return None
    known, schema = g.get("known"), g.get("schema")
    if not isinstance(known, list) or not isinstance(schema, dict) or not schema:
        return None
    return len(set(known) & set(schema)), len(schema)


def _ach_text(tc, player):
    a = achievements(tc, player)
    return "Steam achievements: %d of %d (counted only when the game was seen running)." % a if a else "Steam achievements: not seen yet."


def _nodata():
    return "The Dawn of War checklist is missing from the add-on."


def summary(tc, player):
    if not items():
        return _nodata()
    c, ct = campaigns_progress(tc, player)
    p = progress(tc, player)
    return "Dawn of War checklist (ticked by you, not automatic): %d of %d campaigns done, %d of %d rows in all. %s" % (c, ct, p["done"], p["total"], _ach_text(tc, player))


def sensor(tc, player):
    if not items():
        return "no checklist", {"done": 0, "total": 0, "error": _nodata()}
    c, ct = campaigns_progress(tc, player)
    p = progress(tc, player)
    a = achievements(tc, player)
    return "%d of %d campaigns" % (c, ct), {"done": p["done"], "total": p["total"], "campaigns_done": c, "campaigns_total": ct,
                                             "achievements": a[0] if a else None, "achievements_total": a[1] if a else None,
                                             "verified": _load()["verified"], "error": ""}


def details(tc, player):
    if not items():
        return {"error": _nodata()}
    d = _load()
    rs = rows(tc, player)
    a = achievements(tc, player)
    return {"verified": d["verified"], "source": d["source"], "labels": {"checklist": "ticked by you", "achievements": "automatic (Steam)"},
            "done": sum(1 for r in rs if r["done"]), "total": len(rs),
            "groups": [{"id": g, "label": l, "items": [r for r in rs if r["group"] == g]} for g, l in d["groups"].items()],
            "achievements": {"unlocked": a[0], "total": a[1]} if a else None}


def upcoming(tc, player):
    return []


def _find(words):
    """Rows matching the words (exact alias or id first, then substring)."""
    t = L.norm(" ".join(words))
    if not t:
        return [], None
    its = items()
    exact = [i for i in its if t in (L.norm(i.get("alias", "")), L.norm(i["id"].replace("_", " ")), L.norm(i["name"]))]
    return (exact or [i for i in its if t in L.norm(i["name"]) or t in L.norm(i.get("alias", ""))]), t


def _set(tc, player, args, value):
    if not items():
        return _nodata()
    hits, t = _find(args)
    if not t:
        return "Use: %s <campaign or faction>" % ("done" if value else "undone")
    if len(hits) != 1:
        if not hits:
            return "Not found. Try a campaign (dark crusade) or a faction (eldar)."
        return "%d rows match: %s. Use a longer name." % (len(hits), ", ".join(h["name"] for h in hits[:4]))
    s = load_state(tc, player)
    if value:
        s["done"][hits[0]["id"]] = True
    else:
        s["done"].pop(hits[0]["id"], None)
    save_state(tc, player, s)
    p = progress(tc, player)
    return "Saved. %s: %s. %d of %d done." % (hits[0]["name"], "done" if value else "not done", p["done"], p["total"])


def cmd_done(tc, player, args):
    """done <campaign or faction>"""
    return _set(tc, player, args, True)


def cmd_undone(tc, player, args):
    return _set(tc, player, args, False)


def _list(tc, player, args, want_done):
    if not items():
        return _nodata()
    hits, t = _find(args)
    if t and not hits:
        return "Not found."
    ids = {h["id"] for h in hits}
    rs = [r for r in rows(tc, player) if r["done"] == want_done and (not t or r["id"] in ids)]
    if not rs:
        return "Nothing here yet." if want_done else "Nothing left on that list."
    names = [r["name"].split(":")[0] + (" (campaign)" if r["group"] == "campaigns" else " (won)") for r in rs]
    return "%d %s: %s%s" % (len(rs), "done" if want_done else "left", "; ".join(names[:MAX_LISTED]), ", ..." if len(names) > MAX_LISTED else ".")


def cmd_need(tc, player, args):
    """need [name]: what is still open."""
    return _list(tc, player, args, False)


def cmd_have(tc, player, args):
    """have [name]: what is ticked."""
    return _list(tc, player, args, True)


def cmd_status(tc, player, args):
    return summary(tc, player)


commands = {"done": cmd_done, "undone": cmd_undone, "need": cmd_need, "left": cmd_need, "have": cmd_have, "status": cmd_status}

"""Tool: Total War: WARHAMMER III. A hand-ticked faction checklist (campaign won, long victory, lord quests per faction) plus
Steam achievement counts. The game has no player API and no machine-readable quest list, so campaign progress is NEVER automatic:
it is "ticked by you". The list is the static file total_war_wh3_checklist.json (written by hand, not verified in game).
Ticks are kept per player in /data/total_war_wh3/state_<player>.json; the Steam achievement refresh never writes that file.
Achievement counts come from the Steam provider state and exist only after the game was seen running in Steam. Spoilers: only
faction names and victory types are listed; no lord, quest or achievement names."""
import json, os
import library as L

NAME = "total_war_wh3"
TITLES = ("total war warhammer iii", "total war warhammer 3")
APPID = "1142710"
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "total_war_wh3_checklist.json")
STATE_DIR = "total_war_wh3"
PROGRESS_LABEL = "campaign checklist"
KINDS = {"won": "won", "win": "won", "long": "long", "quests": "quests", "quest": "quests"}
MAX_LISTED = 8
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
        items = [dict(i, id=str(i["id"])) for i in d.get("items", []) if isinstance(i, dict) and i.get("id") and i.get("group") in groups and i.get("kind") in ("won", "long", "quests")]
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
    return "The WARHAMMER III checklist is missing from the add-on."


def summary(tc, player):
    if not items():
        return _nodata()
    p = progress(tc, player)
    return "WARHAMMER III checklist (ticked by you, not automatic): %d of %d done. %s" % (p["done"], p["total"], _ach_text(tc, player))


def sensor(tc, player):
    if not items():
        return "no checklist", {"done": 0, "total": 0, "error": _nodata()}
    p = progress(tc, player)
    a = achievements(tc, player)
    return "%d / %d" % (p["done"], p["total"]), {"done": p["done"], "total": p["total"], "achievements": a[0] if a else None,
                                                  "achievements_total": a[1] if a else None, "verified": _load()["verified"], "error": ""}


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


def _faction(words):
    t = L.norm(" ".join(words))
    if not t:
        return [], None
    gs = _load()["groups"]
    exact = [g for g, l in gs.items() if t in (L.norm(l), L.norm(g))]
    return (exact or [g for g, l in gs.items() if t in L.norm(l)]), t


def _parse(args):
    """(group ids, kinds or None). A last word of won/long/quests/all picks the kind."""
    words = list(args)
    kinds = None
    if words and words[-1].lower() == "all":
        words.pop()
        kinds = ["won", "long", "quests"]
    elif words and words[-1].lower() in KINDS:
        kinds = [KINDS[words.pop().lower()]]
    return words, kinds


def _set(tc, player, args, value):
    if not items():
        return _nodata()
    words, kinds = _parse(args)
    gs, t = _faction(words)
    if not t:
        return "Use: %s <faction> <won|long|quests|all>" % ("done" if value else "undone")
    if len(gs) != 1:
        names = ", ".join(_load()["groups"][g] for g in gs[:5])
        return ("%d factions match: %s. Use a longer name." % (len(gs), names)) if gs else "Faction not found."
    if not kinds:
        return "Say which: won, long, quests or all (for example: done %s won)." % t
    s = load_state(tc, player)
    for i in items():
        if i["group"] == gs[0] and i["kind"] in kinds:
            if value:
                s["done"][i["id"]] = True
            else:
                s["done"].pop(i["id"], None)
    save_state(tc, player, s)
    p = progress(tc, player)
    return "Saved. %s: %s. %d of %d done." % (_load()["groups"][gs[0]], ", ".join(kinds), p["done"], p["total"])


def cmd_done(tc, player, args):
    """done <faction> <won|long|quests|all>"""
    return _set(tc, player, args, True)


def cmd_undone(tc, player, args):
    return _set(tc, player, args, False)


def _list(tc, player, args, want_done):
    if not items():
        return _nodata()
    words, kinds = _parse(args)
    gs, t = _faction(words)
    if t and not gs:
        return "Faction not found."
    rs = [r for r in rows(tc, player) if r["done"] == want_done and (not gs or r["group"] in gs) and (not kinds or r["kind"] in kinds)]
    if not rs:
        return "Nothing here yet." if want_done else "Nothing left on that list."
    by = {}
    for r in rs:
        by.setdefault(r["group"], []).append(r["kind"])
    gl = _load()["groups"]
    parts = ["%s (%s)" % (gl[g], ", ".join(k)) for g, k in by.items()]
    shown = "; ".join(parts[:MAX_LISTED])
    return "%d %s: %s%s" % (len(rs), "done" if want_done else "left", shown, ", ..." if len(parts) > MAX_LISTED else ".")


def cmd_need(tc, player, args):
    """need [faction] [won|long|quests]: what is still open."""
    return _list(tc, player, args, False)


def cmd_have(tc, player, args):
    """have [faction] [won|long|quests]: what is ticked."""
    return _list(tc, player, args, True)


def cmd_status(tc, player, args):
    return summary(tc, player)


commands = {"done": cmd_done, "undone": cmd_undone, "need": cmd_need, "left": cmd_need, "have": cmd_have, "status": cmd_status}

"""Tool: Two Point Hospital (Steam app 535930).
Two honest sources:
1. Steam achievements (automatic, read-only): the cached state the steam_achievements provider keeps in
   /data/state_steam_achievements_<player>.json. It only has data once the game has been seen running while a poll ran.
   Names of achievements not yet earned are never shown (spoilers); only the count is.
2. A star checklist (0-3 stars per hospital) kept BY HAND: the game has no player API and no known save parser.
   Hospitals are added by the player in chat (no fixed list is assumed). Stars are kept in
   /data/two_point_hospital/state_<player>.json, a separate file that Steam updates never touch."""
import json, os
import library as L

NAME = "two_point_hospital"
TITLES = ("two point hospital",)
APP_ID = "535930"
EXPECTED_ACHIEVEMENTS = 61   # third-party guides (base game plus DLC); the Steam schema count wins when it is known
PROGRESS_LABEL = "Achievements"
MAX_STARS = 3


def matches(entry):
    return L.norm(entry.get("title")) in TITLES


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def steam(tc, player):
    """{"known": bool, "earned": [display names], "earned_n", "total"} from the provider's cache. Read-only."""
    app = (_read(os.path.join(tc.data_dir, "state_steam_achievements_%s.json" % player)).get("games") or {}).get(APP_ID)
    if not isinstance(app, dict) or "known" not in app:
        return {"known": False, "earned": [], "earned_n": 0, "total": EXPECTED_ACHIEVEMENTS}
    schema = app.get("schema") if isinstance(app.get("schema"), dict) else {}
    known = [k for k in app.get("known") or [] if isinstance(k, str)]
    names = [str((schema.get(k) or {}).get("display_name") or "").strip() or "an achievement" for k in known]
    return {"known": True, "earned": names, "earned_n": len(known), "total": len(schema) or EXPECTED_ACHIEVEMENTS}


def state_path(tc, player):
    return os.path.join(tc.data_dir, "two_point_hospital", "state_%s.json" % player)


def load_state(tc, player):
    s = _read(state_path(tc, player))
    if not isinstance(s.get("hospitals"), dict):
        s["hospitals"] = {}
    return s


def save_state(tc, player, s):
    p = state_path(tc, player)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, p)


def _key(name):
    return L.norm(name)


def hospitals(tc, player):
    """[(display name, stars 0-3)] in the order they were added."""
    out = []
    for v in load_state(tc, player)["hospitals"].values():
        if isinstance(v, dict):
            try:
                st = max(0, min(MAX_STARS, int(v.get("stars", 0))))
            except (TypeError, ValueError):
                st = 0
            out.append((str(v.get("name") or ""), st))
    return [h for h in out if h[0]]


def progress(tc, player):
    """Stat box on the game card: achievements earned out of the total. None until Steam data exists (no fake 0 of 61)."""
    st = steam(tc, player)
    if not st["known"]:
        return None
    return {"done": st["earned_n"], "total": st["total"], "label": PROGRESS_LABEL}


def summary(tc, player):
    st, hs = steam(tc, player), hospitals(tc, player)
    a = ("Steam achievements: %d of %d." % (st["earned_n"], st["total"])) if st["known"] else "No Steam achievement data yet (needs a public profile and one poll while the game runs)."
    s = sum(h[1] for h in hs)
    return "%s Hospitals you listed: %d, stars noted by you: %d of %d. Stars are kept by hand; they are not read from the game." % (
        a, len(hs), s, MAX_STARS * len(hs))


def upcoming(tc, player):
    return []


def _split(args):
    """('Hospital Name', stars or None). A trailing number 0-3 is the stars."""
    words = [w for w in args if w]
    if words and words[-1].isdigit():
        return " ".join(words[:-1]).strip(), int(words[-1])
    return " ".join(words).strip(), None


def cmd_stars(tc, player, args):
    """stars <hospital name> <0-3>: set the stars for a hospital (adds it if new)."""
    name, n = _split(args)
    if not name or n is None or not 0 <= n <= MAX_STARS:
        return "Use: stars <hospital name> <0-3>."
    s = load_state(tc, player)
    s["hospitals"][_key(name)] = {"name": name, "stars": n}
    save_state(tc, player, s)
    return "Saved. %s: %d of %d stars." % (name, n, MAX_STARS)


def cmd_remove(tc, player, args):
    """remove <hospital name>: take a hospital off the list."""
    name = " ".join(args).strip()
    s = load_state(tc, player)
    if not name or _key(name) not in s["hospitals"]:
        return "I do not have that hospital on the list."
    del s["hospitals"][_key(name)]
    save_state(tc, player, s)
    return "Removed %s." % name


def cmd_hospitals(tc, player, args):
    hs = hospitals(tc, player)
    if not hs:
        return "No hospitals listed yet. Use: stars <hospital name> <0-3>."
    return "; ".join("%s: %d of %d" % (n, st, MAX_STARS) for n, st in hs) + "."


def cmd_status(tc, player, args):
    return summary(tc, player)


def cmd_achievements(tc, player, args):
    """Earned achievements by name. Unearned ones are only counted, never named (spoilers)."""
    st = steam(tc, player)
    if not st["known"]:
        return "No Steam achievement data yet."
    left = st["total"] - st["earned_n"]
    got = ", ".join(st["earned"]) if st["earned"] else "none yet"
    return "Earned %d of %d: %s. %d still hidden." % (st["earned_n"], st["total"], got, max(0, left))


commands = {"stars": cmd_stars, "remove": cmd_remove, "hospitals": cmd_hospitals, "status": cmd_status, "achievements": cmd_achievements}

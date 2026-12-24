"""Tool: Xenoraid: The First Space War (Steam app 460220).
Two honest sources:
1. Steam achievements (automatic, read-only): the cached state the steam_achievements provider keeps in
   /data/state_steam_achievements_<player>.json. It only has data once the game has been seen running while a poll ran.
   Names of achievements not yet earned are never shown (spoilers); only the count is. The total is whatever the Steam
   schema reports; it is not assumed.
2. A hand-kept campaign record: missions done (a counter, because missions are procedurally generated and there is no
   fixed list), the 4 boss fights ticked by number only, and a best score for each of the 3 Survival stages (the
   leaderboards are online-only). The game has no progress API and saves stay on the PC.
Hand-kept values live in /data/xenoraid/state_<player>.json, a separate file that Steam updates never touch."""
import json, os
import library as L

NAME = "xenoraid"
TITLES = ("xenoraid", "xenoraid the first space war")
APP_ID = "460220"
PROGRESS_LABEL = "Achievements"
BOSSES = 4
STAGES = 3
MISSIONS_GOAL = 40   # "40+" per the store page; a loose goal, not a verified count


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
        return {"known": False, "earned": [], "earned_n": 0, "total": 0}
    schema = app.get("schema") if isinstance(app.get("schema"), dict) else {}
    known = [k for k in app.get("known") or [] if isinstance(k, str)]
    names = [str((schema.get(k) or {}).get("display_name") or "").strip() or "an achievement" for k in known]
    return {"known": True, "earned": names, "earned_n": len(known), "total": len(schema)}


def state_path(tc, player):
    return os.path.join(tc.data_dir, "xenoraid", "state_%s.json" % player)


def _int(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def load_state(tc, player):
    s = _read(state_path(tc, player))
    s["missions"] = _int(s.get("missions"))
    s["bosses"] = sorted({_int(x) for x in s["bosses"] if 1 <= _int(x) <= BOSSES}) if isinstance(s.get("bosses"), list) else []
    s["survival"] = {str(k): _int(v) for k, v in s["survival"].items()} if isinstance(s.get("survival"), dict) else {}
    return s


def save_state(tc, player, s):
    p = state_path(tc, player)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, p)


def progress(tc, player):
    """Stat box on the game card: achievements earned out of the total. None until Steam data exists (no fake 0 of N)."""
    st = steam(tc, player)
    if not st["known"] or not st["total"]:
        return None
    return {"done": st["earned_n"], "total": st["total"], "label": PROGRESS_LABEL}


def summary(tc, player):
    st, s = steam(tc, player), load_state(tc, player)
    if st["known"] and st["total"]:
        a = "Steam achievements: %d of %d." % (st["earned_n"], st["total"])
    elif st["known"]:
        a = "Steam achievements earned: %d." % st["earned_n"]
    else:
        a = "No Steam achievement data yet (needs a public profile and one poll while the game runs)."
    best = ", ".join("stage %s: %d" % (k, v) for k, v in sorted(s["survival"].items()) if v) or "none noted"
    return ("%s Ticked by you: missions done %d (the campaign has 40 or more), boss fights %d of %d, Survival best scores: %s. "
            "Campaign progress is not read from the game." % (a, s["missions"], len(s["bosses"]), BOSSES, best))


def upcoming(tc, player):
    return []


def _num(args):
    return int(args[-1]) if args and args[-1].isdigit() else None


def cmd_missions(tc, player, args):
    """missions <number>: set missions done. missions add <number>: add to it."""
    args = [a.lower() for a in args]
    add = bool(args) and args[0] == "add"
    n = _num(args)
    s = load_state(tc, player)
    if n is None:
        return "Missions done: %d." % s["missions"]
    s["missions"] = s["missions"] + n if add else n
    save_state(tc, player, s)
    return "Saved. Missions done: %d." % s["missions"]


def _boss(tc, player, args, on):
    n = _num(args)
    if n is None or not 1 <= n <= BOSSES:
        return "Which boss fight? Use a number from 1 to %d." % BOSSES
    s = load_state(tc, player)
    b = set(s["bosses"])
    b = b | {n} if on else b - {n}
    s["bosses"] = sorted(b)
    save_state(tc, player, s)
    return "Saved. Boss fight %d: %s. %d of %d done." % (n, "done" if on else "not yet", len(b), BOSSES)


def cmd_boss(tc, player, args):
    """boss <1-4>: tick a boss fight (by number, no names)."""
    return _boss(tc, player, args, True)


def cmd_unboss(tc, player, args):
    return _boss(tc, player, args, False)


def cmd_survival(tc, player, args):
    """survival <1-3> <score>: note your best score for a Survival stage."""
    if len(args) != 2 or not args[0].isdigit() or not args[1].isdigit() or not 1 <= int(args[0]) <= STAGES:
        return "Use: survival <stage 1-%d> <your best score>" % STAGES
    s = load_state(tc, player)
    s["survival"][args[0]] = int(args[1])
    save_state(tc, player, s)
    return "Saved. Survival stage %s best: %s." % (args[0], args[1])


def cmd_status(tc, player, args):
    return summary(tc, player)


def cmd_achievements(tc, player, args):
    """Earned achievements by name. Unearned ones are only counted, never named (spoilers)."""
    st = steam(tc, player)
    if not st["known"]:
        return "No Steam achievement data yet."
    got = ", ".join(st["earned"]) if st["earned"] else "none yet"
    if not st["total"]:
        return "Earned %d: %s." % (st["earned_n"], got)
    return "Earned %d of %d: %s. %d still hidden." % (st["earned_n"], st["total"], got, max(0, st["total"] - st["earned_n"]))


commands = {"missions": cmd_missions, "boss": cmd_boss, "unboss": cmd_unboss, "survival": cmd_survival,
            "status": cmd_status, "achievements": cmd_achievements}

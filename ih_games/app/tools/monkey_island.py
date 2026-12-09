"""Tool: The Secret of Monkey Island: Special Edition (Steam app 32360).
Two honest sources:
1. Steam achievements (automatic, read-only): the cached state the steam_achievements provider keeps in
   /data/state_steam_achievements_<player>.json. It only has data once the game has been seen running while a poll ran.
   Names of achievements not yet earned are never shown (spoilers); only the count is.
2. A "where am I" checklist by game part (ticked by the player): the game has no quest log and no API for puzzle progress.
Part ticks are kept in /data/monkey_island/state_<player>.json, a separate file that Steam updates never touch."""
import json, os
import library as L

NAME = "monkey_island"
TITLES = ("the secret of monkey island special edition", "secret of monkey island special edition",
          "the secret of monkey island", "monkey island special edition")
APP_ID = "32360"
EXPECTED_ACHIEVEMENTS = 12   # third-party guides; the Steam schema count wins when it is known
PROGRESS_LABEL = "Achievements"
PARTS = (("1", "Part 1: The Three Trials"), ("2", "Part 2: The Journey"),
         ("3", "Part 3: Under Monkey Island"), ("4", "Part 4: Guybrush Kicks Butt"))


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
    return os.path.join(tc.data_dir, "monkey_island", "state_%s.json" % player)


def load_state(tc, player):
    s = _read(state_path(tc, player))
    if not isinstance(s.get("parts"), list):
        s["parts"] = []
    return s


def save_state(tc, player, s):
    p = state_path(tc, player)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, p)


def parts_done(tc, player):
    d = set(str(x) for x in load_state(tc, player)["parts"])
    return [(pid, label, pid in d) for pid, label in PARTS]


def progress(tc, player):
    """Stat box on the game card: achievements earned out of the total. None until Steam data exists (no fake 0 of 12)."""
    st = steam(tc, player)
    if not st["known"]:
        return None
    return {"done": st["earned_n"], "total": st["total"], "label": PROGRESS_LABEL}


def summary(tc, player):
    st, ps = steam(tc, player), parts_done(tc, player)
    n = sum(1 for p in ps if p[2])
    a = ("Steam achievements: %d of %d." % (st["earned_n"], st["total"])) if st["known"] else "No Steam achievement data yet (needs a public profile and one poll while the game runs)."
    return "%s Parts ticked by you: %d of %d. Puzzle progress is not tracked automatically." % (a, n, len(PARTS))


def upcoming(tc, player):
    return []


def _part(args):
    w = " ".join(args).strip().lower().replace("part", "").strip()
    for pid, label in PARTS:
        if w == pid or (w and w in label.lower()):
            return pid, label
    return None, None


def _set(tc, player, args, on):
    pid, label = _part(args)
    if not pid:
        return "Which part? Use 1, 2, 3 or 4."
    s = load_state(tc, player)
    cur = [str(x) for x in s["parts"]]
    new = sorted(set(cur) | {pid}) if on else [x for x in cur if x != pid]
    s["parts"] = new
    save_state(tc, player, s)
    return "Saved. %s: %s." % (label, "finished" if on else "not finished")


def cmd_done(tc, player, args):
    """done <1-4>: tick a part as finished."""
    return _set(tc, player, args, True)


def cmd_undone(tc, player, args):
    return _set(tc, player, args, False)


def cmd_status(tc, player, args):
    return summary(tc, player)


def cmd_parts(tc, player, args):
    return "; ".join("%s: %s" % (label, "finished" if d else "not yet") for _, label, d in parts_done(tc, player)) + "."


def cmd_achievements(tc, player, args):
    """Earned achievements by name. Unearned ones are only counted, never named (spoilers)."""
    st = steam(tc, player)
    if not st["known"]:
        return "No Steam achievement data yet."
    left = st["total"] - st["earned_n"]
    got = ", ".join(st["earned"]) if st["earned"] else "none yet"
    return "Earned %d of %d: %s. %d still hidden." % (st["earned_n"], st["total"], got, max(0, left))


commands = {"done": cmd_done, "undone": cmd_undone, "status": cmd_status, "parts": cmd_parts, "achievements": cmd_achievements}

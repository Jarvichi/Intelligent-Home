"""Tool: Minecraft (Launcher). A hand-ticked checklist of broad stage milestones; no API exposes Minecraft progress or
achievements, so NOTHING here is automatic except play time from the shared library (Xbox feed). Names are vague on purpose
(no recipes, no how-to). Static list: minecraft_checklist.json. Players can add their own goals/builds ('goal'). Progress is
kept per player in /data/minecraft/state_<player>.json (updates do not reset it)."""
import json, os
import library as L

NAME = "minecraft"
TITLES = ("minecraft", "minecraft launcher", "minecraft for windows", "minecraft windows", "minecraft xbox", "minecraft bedrock edition", "minecraft java edition")
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "minecraft_checklist.json")
STATE_DIR = "minecraft"
PROGRESS_LABEL = "stages"
_cache = {}


def matches(entry):
    return L.norm(entry.get("title")) in TITLES


def items():
    if DATA_FILE not in _cache:
        try:
            with open(DATA_FILE, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        out = []
        for i in d.get("items", []):
            try:
                if int(i["target"]) > 0:
                    out.append({"id": str(i["id"]), "name": str(i["name"]), "target": int(i["target"]),
                                "unit": i.get("unit") or "count", "alias": str(i.get("alias") or "")})
            except (KeyError, TypeError, ValueError):
                continue
        _cache[DATA_FILE] = out
    return _cache[DATA_FILE]


def _path(tc, player):
    return os.path.join(tc.data_dir, STATE_DIR, "state_%s.json" % player)


def load_state(tc, player):
    try:
        with open(_path(tc, player), encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    if not isinstance(s, dict):
        s = {}
    for k in ("counts", "targets"):
        if not isinstance(s.get(k), dict):
            s[k] = {}
    return s


def save_state(tc, player, s):
    p = _path(tc, player)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)
    os.replace(tmp, p)


def _int(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def rows(tc, player):
    s = load_state(tc, player)
    out = []
    for i in items():
        target = _int(s["targets"].get(i["id"])) or i["target"]
        count = _int(s["counts"].get(i["id"]))
        out.append(dict(i, count=count, target=target, done=count >= target))
    return out


def _row_text(r):
    if r["unit"] == "flag":
        return "%s: %s" % (r["name"], "done" if r["done"] else "not yet")
    return "%s: %d of %d" % (r["name"], r["count"], r["target"])


def progress(tc, player):
    rs = rows(tc, player)
    return {"done": sum(1 for r in rs if r["done"]), "total": len(rs), "label": PROGRESS_LABEL}


def summary(tc, player):
    p = progress(tc, player)
    return ("Minecraft checklist (ticked by you; nothing is read from the game): %d of %d done. "
            "Play time comes from your Xbox automatically." % (p["done"], p["total"]))


def sensor(tc, player):
    p = progress(tc, player)
    return "%d / %d" % (p["done"], p["total"]), {"done": p["done"], "total": p["total"], "verified": False, "error": ""}


def upcoming(tc, player):
    return []


def _find(words):
    raw = " ".join(words).strip().lower()
    t = L.norm(raw)
    if not t:
        return []
    exact = [i for i in items() if raw in (i["id"], i["alias"]) or t == L.norm(i["name"])]
    return exact or [i for i in items() if t in L.norm(i["name"])]


def _change(tc, player, args, mode):
    args = list(args)
    n = int(args.pop()) if args and args[-1].isdigit() else None
    m = _find(args)
    if len(m) != 1:
        return "Not found. Use a stage name or short word (basics, nether, end, dragon, elytra, wither, monument, mansion)." if not m \
            else "More than one match: %s. Use a longer name." % ", ".join(i["name"] for i in m[:5])
    it = m[0]
    s = load_state(tc, player)
    cur = _int(s["counts"].get(it["id"]))
    target = _int(s["targets"].get(it["id"])) or it["target"]
    if mode == "done":
        s["counts"][it["id"]] = target if n is None else n
    elif mode == "add":
        if n is None:
            return "Use: add <name> <number>"
        s["counts"][it["id"]] = cur + n
    elif mode == "undone":
        s["counts"][it["id"]] = 0
    else:
        if not n:
            return "Use: target <name> <number>"
        s["targets"][it["id"]] = n
    save_state(tc, player, s)
    return "Saved. " + _row_text([r for r in rows(tc, player) if r["id"] == it["id"]][0]) + "."


def cmd_done(tc, player, args):
    """done <name>: tick a stage."""
    return _change(tc, player, args, "done")


def cmd_add(tc, player, args):
    return _change(tc, player, args, "add")


def cmd_undone(tc, player, args):
    return _change(tc, player, args, "undone")


def cmd_target(tc, player, args):
    return _change(tc, player, args, "target")


def cmd_goal(tc, player, args):
    """goal <text>: add your own goal or build; goal done <n>; goal remove <n>; goal (alone) lists them."""
    s = load_state(tc, player)
    g = s.setdefault("goals", [])
    if not isinstance(g, list):
        g = s["goals"] = []
    args = list(args)
    if args and args[0] in ("done", "remove") and len(args) == 2 and args[1].isdigit():
        k = int(args[1]) - 1
        if not 0 <= k < len(g):
            return "No goal with that number."
        if args[0] == "done":
            g[k]["done"] = True
        else:
            g.pop(k)
        save_state(tc, player, s)
        return "Saved."
    text = " ".join(args).strip()[:120]
    if text:
        g.append({"text": text, "done": False})
        save_state(tc, player, s)
        return "Added goal %d: %s." % (len(g), text)
    if not g:
        return "No goals yet. Use: goal <your goal or build>"
    return "; ".join("%d. %s%s" % (n + 1, x.get("text", ""), " (done)" if x.get("done") else "") for n, x in enumerate(g)) + "."


def cmd_status(tc, player, args):
    return summary(tc, player)


def cmd_left(tc, player, args):
    left = [r for r in rows(tc, player) if not r["done"]]
    if not left:
        return "Everything on the list is done."
    return "%d left: %s." % (len(left), "; ".join(_row_text(r) for r in left))


commands = {"done": cmd_done, "add": cmd_add, "undone": cmd_undone, "target": cmd_target, "goal": cmd_goal, "status": cmd_status, "left": cmd_left}

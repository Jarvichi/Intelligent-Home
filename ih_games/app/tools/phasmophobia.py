"""Tool: Phasmophobia evidence-to-ghost helper. Static data only (no API, no account): you say which evidence you
found (or ruled out) and it lists the ghosts that still fit. The ghost list is the table GHOSTS below, written from
the public game guides; if the game changes, edit the table. The picked evidence is kept per player in
/data/phasmophobia/state_<player>.json until you clear it."""
import json, os
import library as L

NAME = "phasmophobia"
TITLES = ("phasmophobia",)

# short key -> display name
EVIDENCE = {
    "emf": "EMF Level 5",
    "box": "Spirit Box",
    "uv": "Ultraviolet",
    "orb": "Ghost Orb",
    "write": "Ghost Writing",
    "freeze": "Freezing Temperatures",
    "dots": "D.O.T.S Projector",
}
# words people type -> short key
ALIASES = {
    "emf": "emf", "emf5": "emf", "emf level 5": "emf",
    "box": "box", "spirit": "box", "spiritbox": "box", "spirit box": "box",
    "uv": "uv", "ultraviolet": "uv", "fingerprints": "uv", "prints": "uv",
    "orb": "orb", "orbs": "orb", "ghost orb": "orb", "ghost orbs": "orb",
    "write": "write", "writing": "write", "book": "write", "ghost writing": "write",
    "freeze": "freeze", "freezing": "freeze", "cold": "freeze", "temp": "freeze", "temps": "freeze",
    "freezing temperatures": "freeze",
    "dots": "dots", "dot": "dots", "projector": "dots", "d.o.t.s": "dots", "d.o.t.s projector": "dots",
}
# ghost -> its three evidence. The Mimic also always shows Ghost Orbs (a fourth, fake one).
GHOSTS = {
    "Spirit": ("emf", "box", "write"),
    "Wraith": ("emf", "box", "dots"),
    "Phantom": ("box", "uv", "dots"),
    "Poltergeist": ("box", "uv", "write"),
    "Banshee": ("uv", "orb", "dots"),
    "Jinn": ("emf", "uv", "freeze"),
    "Mare": ("box", "orb", "write"),
    "Revenant": ("orb", "write", "freeze"),
    "Shade": ("emf", "write", "freeze"),
    "Demon": ("uv", "write", "freeze"),
    "Yurei": ("orb", "freeze", "dots"),
    "Oni": ("emf", "freeze", "dots"),
    "Yokai": ("box", "orb", "dots"),
    "Hantu": ("uv", "orb", "freeze"),
    "Goryo": ("emf", "uv", "dots"),
    "Myling": ("emf", "uv", "write"),
    "Onryo": ("box", "orb", "freeze"),
    "The Twins": ("emf", "box", "freeze"),
    "Raiju": ("emf", "orb", "dots"),
    "Obake": ("emf", "uv", "orb"),
    "The Mimic": ("box", "uv", "freeze", "orb"),
    "Moroi": ("box", "write", "freeze"),
    "Deogen": ("box", "write", "dots"),
    "Thaye": ("orb", "write", "dots"),
}
STATE_DIR = "phasmophobia"
MAX_LISTED = 24


def matches(entry):
    return L.norm(entry.get("title")) in TITLES


def parse_evidence(words):
    """List of words -> (short keys, unknown words). Two-word names (spirit box, ghost orb) are joined first."""
    words = [str(w).strip().lower() for w in words if str(w).strip()]
    keys, unknown, i = [], [], 0
    while i < len(words):
        two = " ".join(words[i:i + 2])
        if i + 1 < len(words) and two in ALIASES:
            k, i = ALIASES[two], i + 2
        elif words[i] in ALIASES:
            k, i = ALIASES[words[i]], i + 1
        else:
            unknown.append(words[i])
            i += 1
            continue
        if k not in keys:
            keys.append(k)
    return keys, unknown


def possible(found, ruled_out=()):
    """Ghost names that have every found evidence and none of the ruled-out ones. Pure function (tested)."""
    found, ruled_out = set(found), set(ruled_out)
    return [g for g, ev in GHOSTS.items() if found <= set(ev) and not (ruled_out & set(ev))]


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
    for k in ("found", "out"):
        s[k] = [e for e in s.get(k, []) if e in EVIDENCE] if isinstance(s.get(k), list) else []
    return s


def save_state(tc, player, s):
    p = state_path(tc, player)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"found": s["found"], "out": s["out"]}, f)
    os.replace(tmp, p)


def _names(keys):
    return ", ".join(EVIDENCE[k] for k in keys) or "none"


def _report(s):
    ghosts = possible(s["found"], s["out"])
    head = "Found: %s." % _names(s["found"])
    if s["out"]:
        head += " Ruled out: %s." % _names(s["out"])
    if not ghosts:
        return head + " No ghost fits: check the evidence (or clear and start again)."
    if len(ghosts) == 1:
        return head + " It is the %s." % ghosts[0]
    more = ""
    if len(ghosts) > MAX_LISTED:
        ghosts, more = ghosts[:MAX_LISTED], ", ..."
    return head + " %d ghosts fit: %s%s." % (len(ghosts), ", ".join(ghosts), more)


def _change(tc, player, args, mode):
    keys, unknown = parse_evidence(args)
    if unknown or not keys:
        return "Evidence not understood%s. Use: %s." % (": " + " ".join(unknown) if unknown else "", ", ".join(EVIDENCE))
    s = load_state(tc, player)
    mine, other = ("found", "out") if mode == "add" else ("out", "found")
    for k in keys:
        s[other] = [e for e in s[other] if e != k]
        if k not in s[mine]:
            s[mine].append(k)
    save_state(tc, player, s)
    return _report(s)


def cmd_add(tc, player, args):
    """add <evidence...>: you found this evidence (emf, box, uv, orb, write, freeze, dots)."""
    return _change(tc, player, args, "add")


def cmd_not(tc, player, args):
    """not <evidence...>: this evidence is NOT this ghost's (you tested for it and got nothing)."""
    return _change(tc, player, args, "not")


def cmd_ghosts(tc, player, args):
    return _report(load_state(tc, player))


def cmd_clear(tc, player, args):
    save_state(tc, player, {"found": [], "out": []})
    return "Cleared. Ready for the next ghost."


def cmd_info(tc, player, args):
    """info <ghost name>: its evidence."""
    name = " ".join(args).strip().lower().replace("the ", "", 1) if args else ""
    for g, ev in GHOSTS.items():
        if name and name == g.lower().replace("the ", "", 1):
            return "%s: %s." % (g, ", ".join(EVIDENCE[e] for e in ev))
    return "Ghost not found. Try: " + ", ".join(GHOSTS)


def summary(tc, player):
    return "Phasmophobia helper: say 'add <evidence>' to narrow the ghosts. " + _report(load_state(tc, player))


def upcoming(tc, player):
    return []


def cmd_help(tc, player, args):
    return "Commands: add <evidence>, not <evidence>, ghosts, info <ghost>, clear. Evidence: " + ", ".join(EVIDENCE) + "."


commands = {"add": cmd_add, "not": cmd_not, "ghosts": cmd_ghosts, "clear": cmd_clear, "info": cmd_info, "help": cmd_help}

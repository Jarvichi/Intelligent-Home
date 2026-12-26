"""Which model a task's worker may use (task #81, the owner 15 Nov 2026).
No tag = sonnet. haiku/sonnet: a [model X] tag anywhere (description or comment) is honoured.
opus/fable: only when an OWNER-actor history event (the owner, via the Agents page / owner token) carries the tag;
a tag written by a worker or outside AI (description, worker comment) falls back to sonnet and is logged.
The last valid tag wins, owner events counting after the description."""
import re, sys
ALLOWED_ANY = ("haiku", "sonnet"); OWNER_ONLY = ("opus", "fable"); DEFAULT = "sonnet"
_TAG = re.compile(r"\[model\s+([a-z0-9_-]+)\]", re.I)

def _log(msg): print("model_tag: " + msg, file=sys.stderr)

def pick_model(task, log=_log):
    task = task or {}
    cands = [(m.group(1).lower(), False) for m in _TAG.finditer(task.get("description") or "")]
    for ev in task.get("history") or []:
        for m in _TAG.finditer(ev.get("text") or ""):
            cands.append((m.group(1).lower(), ev.get("actor") == "owner"))
    chosen = DEFAULT
    for name, by_owner in cands:
        if name in ALLOWED_ANY or (name in OWNER_ONLY and by_owner): chosen = name
        elif name in OWNER_ONLY: log("ignored [model %s] on task %s: not set by the owner, using %s" % (name, task.get("id"), chosen))
        else: log("ignored unknown [model %s] on task %s" % (name, task.get("id")))
    return chosen

def pick_legacy(item, log=_log):
    """To-do item with no task behind it: haiku/sonnet only, never opus/fable."""
    return pick_model({"id": item.get("id") or item.get("uid"), "description": item.get("description") or ""}, log)

def prompt_line(model):
    return ("\nMODEL: this run uses %s. Do not start helpers/subagents on a bigger model than %s, and do not switch models.\n" % (model, model))

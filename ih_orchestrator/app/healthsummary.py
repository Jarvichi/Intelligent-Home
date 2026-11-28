"""Plain-words health summary for assistants (stdlib only, read-only).

Built ONLY from the orchestrator's own snapshot (states, ages). It never holds secrets, addresses or message text:
the lines are made from fixed words plus the state and an age.
"""

# area -> manifest names that answer for it (first one found wins; all found ones are combined)
AREAS = {
    "bridge": ("ih_assistant",),
    "voice": ("ih_speaker",),
    "email": ("ih_email",),
    "mailbox": ("ai_mailbox", "ih_mailbox"),
}
LABEL = {"bridge": "Assistant bridge", "voice": "Voice (speaker)", "email": "Email", "mailbox": "AI mailbox"}


def _age_text(age_s):
    if age_s is None:
        return "no report yet"
    a = int(age_s)
    if a < 90:
        return "checked %d s ago" % a
    if a < 5400:
        return "checked %d min ago" % round(a / 60)
    return "checked %d h ago" % round(a / 3600)


def _combine(states):
    if "FAIL" in states:
        return "FAIL"
    if not states or "UNKNOWN" in states:
        return "UNKNOWN"
    return "OK"


def summarise(snap):
    """snap = the orchestrator snapshot dict. Returns {overall, areas: [{area, state, line}], line}."""
    by_name = {s.get("name"): s for s in (snap or {}).get("services", []) if isinstance(s, dict)}
    age = (snap or {}).get("age_s")
    stale = bool((snap or {}).get("stale"))
    rows = []
    for area, names in AREAS.items():
        found = [by_name[n] for n in names if n in by_name]
        if not found:
            state, line = "UNKNOWN", "%s: UNKNOWN - no health check is registered for it yet." % LABEL[area]
        else:
            state = _combine([str(s.get("state")) for s in found])
            if stale and state == "OK":
                state = "UNKNOWN"
            words = {"OK": "working", "FAIL": "NOT working", "UNKNOWN": "cannot tell"}[state]
            line = "%s: %s - %s (%s)." % (LABEL[area], state, words, _age_text(age))
        rows.append({"area": area, "state": state, "line": line})
    overall = _combine([r["state"] for r in rows if not r["line"].endswith("registered for it yet.")]) if any(
        not r["line"].endswith("registered for it yet.") for r in rows) else "UNKNOWN"
    head = {"OK": "All checked areas are working.", "FAIL": "At least one area is NOT working.",
            "UNKNOWN": "Some areas cannot be checked right now."}[overall]
    return {"overall": overall, "areas": rows, "line": head + " " + " ".join(r["line"] for r in rows)}

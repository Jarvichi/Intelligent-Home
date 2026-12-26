#!/usr/bin/env python3
"""Shared "already done?" logic for the two Claude work runners (overnight/overnight.py, work_queue/queue_worker.py) - the owner 13 Nov 2026:
Needs-you cards kept asking about things already discussed and built. Pure python, no network.
- DONE_CHECK_RULES: prompt text (mandatory step before acting or asking for an OK)
- ALREADY_DONE_SCHEMA: extra schema parts (outcome value + evidence/remaining fields)
- resolve_already_done(res): maps outcome already_done onto the existing outcomes so the old handling (close item, annotate, no new card) just works
- comment_hints(desc): the owner's "(comment ...)" lines from a Needs-you card that say it already exists
- similar / find_duplicates / brain_titles: cheap duplicate check for creating new to-dos or queue items"""
import difflib, glob, os, re

DONE_CHECK_RULES = """- ALREADY-DONE CHECK (mandatory, the owner 13 Nov 2026), BEFORE you act or ask for any OK: find out whether this item is already done or already built.
  Look in: (1) the House Brain: brain_search with 2-3 different wordings, then brain_read the best notes and read to the END (decisions and "done" lines are often at the bottom);
  (2) the IH repo and add-ons: `git -C /homeassistant log --oneline -i --grep=<word>`, `ls /homeassistant/claude_scripts/ih/export`, add-on names;
  (3) live Home Assistant: entities, automations, helpers (read-only); (4) closed/done to-do items and [done-approved #N] / [declined #N] lines in this description.
  If it is fully done: return outcome "already_done" with `evidence` quoting what you found (brain note path / commit hash / entity id / add-on name). Do NOT ask for an OK.
  If only part is done: return "already_done" with `evidence` AND `remaining` (what is still missing), and ask ONLY about the remaining part.
  Lines like (comment ...) are the owner's own comments on the Needs-you card: if one says it is already built/done/exists, take it as a strong hint and verify it first.
- NEEDS THE OWNER (the owner 13 Nov 2026): if what is left can only be done or decided by the owner himself (a quote, a phone step, a physical step, a decision, information, his account), return outcome "needs_you" with `what` = one plain sentence saying exactly what only the owner can do
  (optional `question` = the one thing to answer). It appears on his Needs-you card. Do prepare everything you can first. Use "cannot" ONLY for technical dead ends (a tool is broken, no access, impossible), never for something the owner could do or decide.
- LINKED PLAN (the owner 13 Nov 2026): if this item's description has "AI job <id>" or "PLAN (unreviewed)", an outside AI wrote a plan for it. Read it, and say in `note` in one short phrase whether that plan was good or wrong (with the reason). Same outcome rules as above; no new outcome.
"""
ALREADY_DONE_SCHEMA = {
    "outcome_value": "already_done",
    "props": {"evidence": {"type": "string", "description": "already_done only (required): where the finished work is: brain note path / commit / entity id / add-on name"},
              "remaining": {"type": "string", "description": "already_done only, optional: what is still missing if the item is only partly done"}}}


NEEDS_YOU_PROPS = {"what": {"type": "string", "description": "needs_you only (required): plain description of what only the owner can do or decide"}}


def extend_schema(schema):
    """Add already_done (+ evidence/remaining) and needs_you (+ what) to a runner SCHEMA (returns a new dict)."""
    s = {**schema, "properties": {**schema["properties"]}}
    s["properties"]["outcome"] = {"enum": list(schema["properties"]["outcome"]["enum"]) + ["already_done", "needs_you"]}
    s["properties"].update(ALREADY_DONE_SCHEMA["props"]); s["properties"].update(NEEDS_YOU_PROPS)
    return s


def needs_you_what(res):
    """Marker text for outcome needs_you: `what` (falls back to summary), plus the optional question. One line, max 700 chars."""
    t = str(res.get("what") or res.get("summary") or "Needs the owner").strip()
    q = str(res.get("question") or "").strip()
    return re.sub(r"\s+", " ", t + (" Question: " + q if q else ""))[:700]


def apply_needs_you(desc, res, stamp, next_n, label="queue"):
    """Write the '[needs-you #N] <what>' marker line into a to-do description. Returns (new_desc, n).
    A re-ask on an item that already has an open [needs-you #N] keeps that number and replaces the line; otherwise n = next_n() (the shared next_ok counter, so numbers never clash with [needs-ok #N])."""
    desc = desc or ""; m = re.search(r"\[needs-you #(\d+)\]", desc)
    n = int(m.group(1)) if m else next_n()
    desc = re.sub(r"\n?\[needs-you #%d\][^\n]*" % n, "", desc)
    return desc + f"\n[{label} {stamp}] {res.get('note', '')}".rstrip() + f"\n[needs-you #{n}] {needs_you_what(res)}", n


def open_needs_you(desc):
    """True if the description has a [needs-you #N] marker that has no matching [done-you #N] (the owner has not done it yet)."""
    desc = desc or ""
    return any(not re.search(r"\[done-you #%s[ \]]" % n, desc) for n in re.findall(r"\[needs-you #(\d+)\]", desc))


def resolve_already_done(res):
    """Map outcome already_done onto done / needs_ok / progress. Returns a new dict; other outcomes pass through unchanged.
    No evidence -> not trusted: becomes progress with a note (never silently closes an item). Fully done -> done (item closed, annotated).
    Partly done -> keeps the worker's own question about the REMAINING part (needs_ok) or progress; the note says what is already done."""
    if not isinstance(res, dict) or res.get("outcome") != "already_done": return res
    r = dict(res); ev = str(r.get("evidence") or "").strip(); rem = str(r.get("remaining") or "").strip()
    if not ev:
        r["outcome"] = "progress"; r["note"] = ("Claimed already done but gave no evidence, so not closed. " + str(r.get("note") or "")).strip(); return r
    r["note"] = (f"Already done: {ev[:400]}" + (f" | Remaining: {rem[:300]}" if rem else "")).strip()
    if not rem: r["outcome"] = "done"; r.pop("question", None); r.pop("questions", None)   # nothing to ask: no Needs-you card
    else: r["outcome"] = "needs_ok" if (r.get("question") or r.get("questions")) else "progress"
    return r


_DONE_WORDS = re.compile(r"\b(already\s+(built|done|exists?|made|set\s*up|there|have|did|doing|working|discussed)|(is|was|been|it'?s)\s+(built|done|finished|set\s*up|live)|exists?\s+already|we\s+(built|did|have)|built\s+already|done\s+already|duplicate|why\s+(are\s+you\s+)?ask)", re.I)


def comment_hints(desc):
    """the owner's '(comment ...) text' lines (the Needs-you card stores them in the to-do description) that say the work already exists."""
    return [m.strip()[:300] for m in re.findall(r"^\(comment [^)]*\) ?(.*)$", desc or "", re.M) if _DONE_WORDS.search(m)]


def hint_block(desc):
    h = comment_hints(desc)
    return ("\nTHE OWNER'S COMMENTS SAY THIS MAY ALREADY EXIST (strong hint, verify first with the already-done check):\n" + "\n".join("- " + x for x in h) + "\n") if h else ""


def _norm(s):
    s = re.sub(r"^(handoff( from \w+)?|plan|built|waiting|todo)\s*:\s*", "", (s or "").lower().strip())
    return re.sub(r"[^a-z0-9 ]+", " ", s).split()


def similar(a, b):
    """0..1: max of sequence ratio and word-overlap (Jaccard) of two titles."""
    wa, wb = _norm(a), _norm(b)
    if not wa or not wb: return 0.0
    sa, sb = set(wa), set(wb)
    return max(difflib.SequenceMatcher(None, " ".join(wa), " ".join(wb)).ratio(), len(sa & sb) / len(sa | sb))


def brain_titles(root="/share/brain"):
    """[(title, relative path)] from brain note file names and front-matter titles. Local, no search call."""
    out = []
    for p in glob.glob(os.path.join(root, "**", "*.md"), recursive=True):
        rel = os.path.relpath(p, root)
        if rel.startswith(("attachments", "templates")): continue
        t = os.path.splitext(os.path.basename(p))[0].replace("-", " ")
        try:
            with open(p, encoding="utf-8") as f: head = f.read(600)
            m = re.search(r'^title:\s*"?(.+?)"?\s*$', head, re.M)
            if m: t = m.group(1)
        except OSError: pass
        out.append((t, rel))
    return out


def find_duplicates(title, open_titles=(), closed_titles=(), brain=(), threshold=0.72):
    """Matches for a would-be new item: [(kind, title_or_path, score)] best first. kind: open | closed | brain. Empty list = looks new."""
    hits = []
    for kind, titles in (("open", open_titles), ("closed", closed_titles)):
        for t in titles:
            s = similar(title, t)
            if s >= threshold: hits.append((kind, t, round(s, 2)))
    for t, rel in brain:
        s = similar(title, t)
        if s >= threshold + 0.08: hits.append(("brain", rel, round(s, 2)))   # brain titles are long: stricter
    return sorted(hits, key=lambda h: -h[2])[:5]


if __name__ == "__main__":
    import sys
    t = " ".join(sys.argv[1:])
    print(find_duplicates(t, brain=brain_titles()) or "looks new")

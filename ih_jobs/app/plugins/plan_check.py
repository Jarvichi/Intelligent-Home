"""plan_check: once a day, check every outside-AI plan saved in the brain (projects/*/plan.md) and keep a per-AI, per-month tally of how often a plan
names a Home Assistant entity that does not exist (owner, 15 Dec 2026: "a matrix of how often the plans are wrong").
Per plan (read from the brain, read-only): agent and job id (from the '**Agent:**' line), month (from the job id), the entity ids the AI's output names,
how many of them do not exist now, how many of those sit on a line that proposes something NEW ("new", "create", "add", "helper"), whether the AI
said UNCONFIRMED, and whether Claude has reviewed the plan yet (the review section no longer says NOT REVIEWED YET).
Stored in the plugin's own database /data/plan_check/plan_check.db. Counts only: entity names are never logged. Dry: logs the totals, stores nothing.
A miss that is not 'proposed' is a claim that something exists when it does not. input_* helpers are ignored (they are often created by the plan).
Settings: folder [/share/brain/projects]."""
import os
import re

from ihlib import db as ihdb

NAME = 'plan_check'
SCHEDULE = {'kind': 'every', 'minutes': 1440}
DEFAULTS = {'folder': '/share/brain/projects', 'minutes': 1440}
DB_NAME = 'plan_check.db'
MIGRATIONS = [
    (1, 'CREATE TABLE plans(job TEXT PRIMARY KEY, agent TEXT NOT NULL, month TEXT NOT NULL, entities INTEGER NOT NULL, missing INTEGER NOT NULL, '
        'proposed INTEGER NOT NULL, unconfirmed INTEGER NOT NULL, reviewed INTEGER NOT NULL, checked REAL NOT NULL)'),
]
AGENT = re.compile(r'\*\*Agent:\*\*\s*([a-z]+).*?job `(\d{8})-\d{6}')
OUTPUT = re.compile(r"^## [a-z]+'s output \(unchanged\)\s*$", re.M)
NEW_WORDS = re.compile(r'\b(new|create|creates|created|add|adds|helper|template sensor)\b', re.I)
_DBS = {}


def parse_plan(text):
    """-> (agent, month, output, reviewed) or None when this note is not an unchanged outside-AI plan."""
    m = AGENT.search(text)
    o = OUTPUT.search(text)
    if not m or not o:
        return None
    reviewed = 'NOT REVIEWED YET' not in text[:o.start()]
    return m.group(1), m.group(2)[:6], text[o.end():], reviewed


def check_output(output, entity_ids):
    """-> (entities, missing, proposed, unconfirmed). Missing counts entities that do not exist; proposed = missing ones named on a 'new/create/add' line."""
    domains = {e.split('.')[0] for e in entity_ids}
    rx = re.compile(r'\b(%s)\.[a-z0-9_]{3,}\b' % '|'.join(sorted(re.escape(d) for d in domains)))
    seen, missing, proposed = set(), set(), set()
    for line in output.splitlines():
        for m in rx.finditer(line):
            e = m.group(0)
            if e.startswith('input_') or e in seen:
                continue
            seen.add(e)
            if e not in entity_ids:
                missing.add(e)
                if NEW_WORDS.search(line):
                    proposed.add(e)
    return len(seen), len(missing), len(proposed), 'UNCONFIRMED' in output


def scan(folder, entity_ids):
    rows = []
    for dp, dn, fn in os.walk(folder):
        dn[:] = [d for d in dn if not d.startswith('.')]
        if 'plan.md' not in fn:
            continue
        try:
            with open(os.path.join(dp, 'plan.md'), encoding='utf-8', errors='replace') as f:
                text = f.read()
        except OSError:
            continue
        p = parse_plan(text)
        if not p:
            continue
        agent, month, out, reviewed = p
        n, miss, prop, unc = check_output(out, entity_ids)
        m = re.search(r'job `(\d{8}-\d{6})', text)
        rows.append((m.group(1), agent, month, n, miss, prop, int(unc), int(reviewed)))
    return rows


def _db(folder):
    if folder not in _DBS:
        os.makedirs(folder, exist_ok=True)
        _DBS[folder] = ihdb.DB(os.path.join(folder, DB_NAME), MIGRATIONS, accept_fresh=True)
    return _DBS[folder]


def run(ctx):
    entity_ids = {s['entity_id'] for s in (ctx.ha.get('states') or []) if isinstance(s, dict) and s.get('entity_id')}
    if not entity_ids:
        ctx.log('no entity list; nothing checked')
        return False
    rows = scan(ctx.settings.get('folder', DEFAULTS['folder']), entity_ids)
    if ctx.dry:
        ctx.log('[DRY] would store %d plans, %d with a missing entity' % (len(rows), sum(1 for r in rows if r[4])))
        return True
    db = _db(ctx.state.folder)
    ts = ctx.now.timestamp()
    with db.tx() as c:
        c.executemany('INSERT OR REPLACE INTO plans(job, agent, month, entities, missing, proposed, unconfirmed, reviewed, checked) VALUES (?,?,?,?,?,?,?,?,?)',
                      [r + (ts,) for r in rows])
    ctx.log('stored %d plans' % len(rows))
    return True


def read_matrix(folder):
    """Read-only, for the Jobs page: [{agent, month, plans, with_miss, claimed_miss, unconfirmed, reviewed}] oldest month first."""
    path = os.path.join(folder, DB_NAME)
    if not os.path.exists(path):
        return []
    import sqlite3
    con = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    try:
        q = ('SELECT agent, month, COUNT(*), SUM(missing>0), SUM(missing>proposed), SUM(unconfirmed), SUM(reviewed) FROM plans GROUP BY agent, month ORDER BY month, agent')
        return [{'agent': a, 'month': m, 'plans': int(n), 'with_miss': int(w or 0), 'claimed_miss': int(c or 0), 'unconfirmed': int(u or 0), 'reviewed': int(r or 0)}
                for a, m, n, w, c, u, r in con.execute(q)]
    except sqlite3.Error:
        return []
    finally:
        con.close()

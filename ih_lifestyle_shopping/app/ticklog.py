"""Tick log and aisle learner (replaces the host tick_order.py and learn_order.py).

The poller notes each newly completed item of the shopping list in <dir>/<date>.tsv
("HH:MM:SS<TAB>item"). The learner turns the newest trips into an aisle order and a
0..1 rank per item name, stored in the layouts document and, if asked, in aisles.json.
"""
import datetime
import glob
import json
import os
import re
import threading

import layouts


def norm(s):
    """Lower case, no quantity (same rule as the shop card and the bot)."""
    s = s.strip().lower()
    m = re.match(r'^(.*?)\s+[x×]\s?\d+(\s*\(.*\))?\s*$', s)
    if m and m.group(1).strip():
        s = (m.group(1) + (m.group(2) or '')).strip()
    return re.sub(r'^\d+\s?[x×]\s+', '', s)


def learn(files, match, default):
    """files: tsv paths. Returns (order, rank). Newest trip counts double the one before; trips under 3 ticks are skipped."""
    rx = [(a, re.compile(r'\b(' + p + r')')) for a, p in match]
    aisle_of = lambda t: next((a for a, r in rx if r.search(t.lower())), 'Other')
    ranks, aisle_pos = {}, {}
    for k, f in enumerate(sorted(files, reverse=True)):
        with open(f) as fh:
            names = [l.rstrip('\n').split('\t', 1)[1] for l in fh if '\t' in l]
        if len(names) < 3:
            continue
        w = 0.5 ** k
        for i, nm in enumerate(names):
            pos = i / (len(names) - 1)
            ranks.setdefault(norm(nm), []).append((w, pos))
            aisle_pos.setdefault(aisle_of(nm), []).append((w, pos))
    avg = lambda v: sum(w * p for w, p in v) / sum(w for w, _ in v)
    seen = sorted(aisle_pos, key=lambda a: avg(aisle_pos[a]))
    order = [a for a in seen if a != 'Other'] + [a for a in default if a not in seen and a != 'Other'] + ['Other']
    return order, {n: round(avg(v), 4) for n, v in sorted(ranks.items())}


def apply_learned(db, order, rank, aisles_path=''):
    """Store order and rank in the layouts document (if one exists) and in aisles.json (if a path is set)."""
    doc, rev = layouts.read(db)
    if doc is not None:
        doc['aisles']['order'], doc['aisles']['rank'] = order, rank
        layouts.save(db, doc, rev)
    if aisles_path and os.path.exists(aisles_path):
        with open(aisles_path) as f:
            cfg = json.load(f)
        cfg['order'], cfg['rank'] = order, rank
        tmp = aisles_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(cfg, f, indent=1, ensure_ascii=False)
        os.replace(tmp, aisles_path)
    return doc is not None


class TickLog:
    def __init__(self, shopping, directory, db, aisles_path='', clock=datetime.datetime.now):
        self.shopping, self.dir, self.db, self.aisles_path, self.clock = shopping, directory, db, aisles_path, clock
        self.seen = None

    def poll(self):
        """One check. First call only learns what is already ticked. Returns the names logged."""
        done = {i['uid']: i['summary'] for i in self.shopping.items()['completed']}
        if self.seen is None:
            self.seen = set(done)
            return []
        new = [(u, s) for u, s in done.items() if u not in self.seen]
        self.seen = set(done)   # un-ticked items leave the set, so a re-tick is logged again
        if not new:
            return []
        os.makedirs(self.dir, exist_ok=True)
        now = self.clock()
        with open(os.path.join(self.dir, now.strftime('%Y-%m-%d') + '.tsv'), 'a') as f:
            for _, s in new:
                f.write(f'{now:%H:%M:%S}\t{s}\n')
        self.relearn()
        return [s for _, s in new]

    def relearn(self):
        doc, _ = layouts.read(self.db)
        match = (doc or {}).get('aisles', {}).get('match') or []
        default = (doc or {}).get('aisles', {}).get('order') or []
        if not match and self.aisles_path and os.path.exists(self.aisles_path):
            with open(self.aisles_path) as f:
                cfg = json.load(f)
            match, default = cfg.get('match', []), cfg.get('order', [])
        if not match:
            return False
        order, rank = learn(glob.glob(os.path.join(self.dir, '*.tsv')), match, default)
        return apply_learned(self.db, order, rank, self.aisles_path) or bool(self.aisles_path)

    def run(self, every=15, stop=None):
        stop = stop or threading.Event()
        while not stop.wait(every):
            try:
                self.poll()
            except Exception:
                pass

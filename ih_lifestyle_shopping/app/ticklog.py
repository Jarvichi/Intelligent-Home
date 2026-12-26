"""Tick log and aisle learner (replaces the host tick_order.py and learn_order.py).

Only while a shop trip is running (start(), ended by stop(), a receipt or the time limit)
the poller notes each newly completed item of the shopping list in <dir>/<date>.tsv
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
    """Store order and rank in the layouts document (if one exists) and in aisles.json (if a path is set).
    Items not in the logged trips keep the rank they had."""
    doc, rev = layouts.read(db)
    if doc is not None:
        doc['aisles']['order'], doc['aisles']['rank'] = order, {**(doc['aisles'].get('rank') or {}), **rank}
        layouts.save(db, doc, rev)
    if aisles_path and os.path.exists(aisles_path):
        with open(aisles_path) as f:
            cfg = json.load(f)
        cfg['order'], cfg['rank'] = order, {**(cfg.get('rank') or {}), **rank}
        tmp = aisles_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(cfg, f, indent=1, ensure_ascii=False)
        os.replace(tmp, aisles_path)
    return doc is not None


class TickLog:
    def __init__(self, shopping, directory, db, aisles_path='', clock=datetime.datetime.now):
        self.shopping, self.dir, self.db, self.aisles_path, self.clock = shopping, directory, db, aisles_path, clock
        self.seen = None
        self.lock = threading.RLock()

    def _until_file(self):
        return os.path.join(self.dir, 'trip_until')

    def until(self):
        """End of the running trip, or None."""
        try:
            with open(self._until_file()) as f:
                end = datetime.datetime.fromisoformat(f.read().strip())
        except (OSError, ValueError):
            return None
        return end if self.clock() < end else None

    def _completed(self):
        return {i['uid']: i['summary'] for i in self.shopping.items()['completed']}

    def start(self, minutes=120):
        """Start (or extend) a trip. What is already ticked is not logged."""
        with self.lock:
            if self.until() is None or self.seen is None:
                self.seen = set(self._completed())
            os.makedirs(self.dir, exist_ok=True)
            end = self.clock() + datetime.timedelta(minutes=minutes)
            with open(self._until_file(), 'w') as f:
                f.write(end.isoformat())
            return end

    def stop(self):
        """Log any last ticks and end the trip."""
        with self.lock:
            try:
                self.poll()
            except Exception:
                pass
            try:
                os.remove(self._until_file())
            except FileNotFoundError:
                pass
            self.seen = None

    def poll(self):
        """One check, only during a trip. Returns the names logged."""
        with self.lock:
            if self.until() is None:
                self.seen = None
                return []
            done = self._completed()
            if self.seen is None:   # restarted mid-trip: only learn what is already ticked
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

    def import_trip(self, day, text):
        """Add an older trip's log (history from the host script). An existing day is left alone."""
        with self.lock:
            day = datetime.date.fromisoformat(day).isoformat()
            path = os.path.join(self.dir, day + '.tsv')
            if os.path.exists(path):
                return False
            lines = [l for l in text.splitlines() if '\t' in l]
            os.makedirs(self.dir, exist_ok=True)
            with open(path, 'w') as f:
                f.write(''.join(l + '\n' for l in lines))
            self.relearn()
            return True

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
        if not rank:   # no trip long enough yet: keep what is there
            return False
        return apply_learned(self.db, order, rank, self.aisles_path) or bool(self.aisles_path)

    def run(self, every=15, stop=None):
        stop = stop or threading.Event()
        while not stop.wait(every):
            try:
                self.poll()
            except Exception:
                pass

"""Room predictor + training data (task #728). This is the ONLY room decision of ih_where.

Data sources (nothing is guessed): RSSI sensors from Home Assistant states (one per BLE proxy board per device),
motion/door/lock state changes, the labels a person taps on the training page, and the house map floorplan.json
(rooms, doors, doorways). Everything is stored in this add-on's own /data/ih.db (tables rssi, cue, label).
Read-only towards Home Assistant: only GET states. Other evidence (Wi-Fi node, linked devices, lights) comes in as
`extra` log-score bonuses from the engine."""
import json
import math
import os
import re
import sqlite3
import threading
import time

STEP = 10            # seconds per prediction window
MISSING = -105.0     # dBm used for a board that heard nothing in a window
SIGMA = 9.0          # dB, width of the Gaussian signal model
SAMPLE_S = 5         # logger period
SETTLE_S = 5         # a label counts as a settled stretch from +5 s ...
STRETCH_S = 55       # ... to +55 s (or the next label)
WINDOW_S = 60        # live prediction looks at the last minute
READING_MAX_AGE_S = 30
LABEL_FRESH_S = 600  # a label older than this is not compared with the live prediction
MIN_STRETCHES = 3
MIN_SPREAD = 1.0     # best room must beat the worst by this much log-score, else "no evidence"
SPECIAL = ('moving', 'out')
MOTION_ON = 4.0
CUE_LOOKBACK_S = 6 * 3600
CUE_WORDS = ('motion', 'occupancy', 'door', 'presence')
DEFAULT_PLAN = '/share/ih_house/floorplan.json'
LEGACY_DB = '/share/ih_where/rssi.db'   # optional: a copy of the old stand-alone logger database, imported once

MIGRATIONS = [
    (5, 'CREATE TABLE rssi(ts REAL, board TEXT, who TEXT, dbm REAL)'),
    (6, 'CREATE TABLE cue(ts REAL, entity TEXT, state TEXT)'),
    (7, 'CREATE TABLE label(ts REAL, person TEXT, room TEXT, note TEXT)'),
    (8, 'CREATE INDEX rssi_ts ON rssi(ts)'),
    (9, 'CREATE INDEX cue_ts ON cue(ts)'),
]


# ---------------------------------------------------------------- house map
def _poly(pts):
    return [tuple(map(float, p.split(','))) for p in pts.split()]


def _dist_seg(p, a, b):
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    t = 0 if dx == dy == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _near_rooms(mid, polys):
    return [r for r, p in polys.items() if min(_dist_seg(mid, p[i], p[(i + 1) % len(p)]) for i in range(len(p))) < 8]


def parse_housemap(data):
    """floorplan.json (dict) -> {'rooms': {key: name}, 'labels': {key: [x,y]}, 'floors': [{slug,title,viewBox,polygons,stairs,doors}],
    'links': {room: set(rooms)}}. Two rooms are linked when a door or doorway lies on their shared wall."""
    names = {k: str((v or {}).get('name') or k) for k, v in (data.get('rooms') or {}).items()}
    labels = {k: v['label'] for k, v in (data.get('rooms') or {}).items() if isinstance(v, dict) and isinstance(v.get('label'), list)}
    links, floors = {}, []

    def link(near):
        for a in near:
            for b in near:
                if a != b:
                    links.setdefault(a, set()).add(b)
    for f in data.get('floors') or []:
        svg = f.get('svg') or ''
        polys = {m.group(1): _poly(m.group(2)) for m in re.finditer(r'<polygon data-room="([^"]+)" points="([^"]+)"', svg)}
        stairs = [[float(v) for v in m.groups()] for m in re.finditer(r'<rect [^>]*class="stairs" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg)]
        doors = []
        for m in re.finditer(r'<g data-door="([^"]+)">(.*?)</g>', svg, re.S):
            c = re.search(r'class="dclosed" x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"', m.group(2))
            if not c:
                continue
            x1, y1, x2, y2 = map(float, c.groups())
            doors.append([x1, y1, x2, y2])
            link(_near_rooms(((x1 + x2) / 2, (y1 + y2) / 2), polys))
        for m in re.finditer(r'<line [^>]*data-doorway="([^"]+)"[^>]*x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"', svg):
            x1, y1, x2, y2 = map(float, m.groups()[1:])
            link(_near_rooms(((x1 + x2) / 2, (y1 + y2) / 2), polys))
        xs = [p[0] for pl in polys.values() for p in pl]
        ys = [p[1] for pl in polys.values() for p in pl]
        vb = [min(xs) - 10, min(ys) - 10, max(xs) - min(xs) + 20, max(ys) - min(ys) + 20] if xs else [0, 0, 100, 100]
        floors.append({'slug': str(f.get('slug') or ''), 'title': str(f.get('title') or f.get('slug') or ''), 'viewBox': vb,
                       'polygons': [{'room': r, 'points': [list(p) for p in pl]} for r, pl in polys.items()],
                       'stairs': stairs, 'doors': doors})
    rooms = {r: names.get(r, r) for fl in floors for r in (p['room'] for p in fl['polygons'])}
    count = {}
    for n in rooms.values():
        count[n] = count.get(n, 0) + 1
    for fl in floors:   # two rooms with one name (a bathroom on each floor): add the floor so the UI never shows twins
        for p in fl['polygons']:
            if count.get(rooms[p['room']], 0) > 1 and fl['title']:
                rooms[p['room']] = '%s (%s)' % (rooms[p['room']], fl['title'])
    return {'rooms': rooms, 'labels': labels, 'floors': floors, 'links': links}


def load_housemap(path):
    with open(path) as fh:
        return parse_housemap(json.load(fh))


def adjacency(rooms, links, extra_links=()):
    """Room -> set of rooms one can walk to. links: {room: set}; extra_links: 'a=b' pairs (stairs between floors) from the options."""
    adj = {r: set(links.get(r, ())) & set(rooms) for r in rooms}
    for item in extra_links:
        a, _, b = str(item).partition('=')
        a, b = a.strip(), b.strip()
        if a in adj and b in adj:
            adj[a].add(b)
            adj[b].add(a)
    return adj


# ---------------------------------------------------------------- predictor
def kind(device):
    return 'watch' if 'watch' in device else 'phone'


def list_fetch(rows):
    """fetch(t0, t1) over an in-memory list of (ts, board, who, dbm) rows."""
    return lambda t0, t1: [r for r in rows if t0 <= r[0] < t1]


def vec(rows, who, boards):
    d = {}
    for _ts, b, w, v in rows:
        if w == who:
            d.setdefault(b, []).append(v)
    return [sum(d[b]) / len(d[b]) if b in d else MISSING for b in boards]


def stretches(labels, person, rooms):
    """labels: (ts, person, room) sorted by ts -> [(start, end, room)] settled stretches of real rooms."""
    mine = [l for l in labels if l[1] == person]
    out = []
    for i, (ts, _p, r) in enumerate(mine):
        if r in rooms:
            nxt = mine[i + 1][0] if i + 1 < len(mine) else ts + STRETCH_S
            out.append((ts + SETTLE_S, min(ts + STRETCH_S, nxt), r))
    return out


def all_stretches(labels, person_devices, rooms):
    """[(start, person, end, room)] of every settled stretch of every person with a device, in time order."""
    return sorted((a, person, b, r) for person in person_devices for a, b, r in stretches(labels, person, rooms))


def train_stretches(fetch, items, person_devices, boards):
    S = {}
    for a, person, b, r in items:
        for dev in person_devices.get(person, ()):
            for t in range(int(a), int(b) - STEP + 1, STEP):
                v = vec(fetch(t, t + STEP), dev, boards)
                if any(x != MISSING for x in v):
                    S.setdefault((kind(dev), r), []).append(v)
    return {k: [sum(v[j] for v in vs) / len(vs) for j in range(len(boards))] for k, vs in S.items()}


def train(fetch, labels, person_devices, rooms, boards):
    """-> {(kind, room): mean board vector}. person_devices {person: [device, ...]}."""
    return train_stretches(fetch, all_stretches(labels, person_devices, rooms), person_devices, boards)


CAL_MIN_WINDOWS = 20   # held-out windows needed before a confidence is called calibrated
CAL_TEMPS = (0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 20, 40)
DEFAULT_TEMPERATURE = 3.0   # used until there are labels to fit one: deliberately soft


def window_scores(fetch, model, devs, t, rooms, boards):
    """Mean log score per room of one STEP window over a person's devices, or None when nothing was heard."""
    rows = fetch(t, t + STEP)
    parts = []
    for dev in devs:
        x = vec(rows, dev, boards)
        if any(v != MISSING for v in x):
            parts.append(emission(model, dev, x, rooms))
    return {r: sum(p[r] for p in parts) / len(parts) for r in rooms} if parts else None


def calibrate(fetch, labels, person_devices, rooms, boards):
    """Two-fold cross-validation by stretch (train on every other stretch, test on the rest, then swap), so the numbers are not
    the model grading its own homework. Fits ONE temperature T for softmax(score / T) by log loss.
    -> {'calibrated', 'temperature', 'windows', 'accuracy', 'per_room': {room: {windows, accuracy}}, 'reliability': [...]}."""
    items = all_stretches(labels, person_devices, rooms)
    seen_n, fold = {}, []
    for it in items:                      # alternate within each room so both folds see every room that has two stretches
        key = (it[1], it[3])
        fold.append(seen_n.get(key, 0) % 2)
        seen_n[key] = seen_n.get(key, 0) + 1
    obs = []   # (true room, scores)
    for k in (0, 1):
        model = train_stretches(fetch, [s for s, f in zip(items, fold) if f != k], person_devices, boards)
        if not model:
            continue
        for a, person, b, r in [s for s, f in zip(items, fold) if f == k]:
            for t in range(int(a), int(b) - STEP + 1, STEP):
                sc = window_scores(fetch, model, person_devices.get(person, ()), t, rooms, boards)
                if sc:
                    obs.append((r, sc))
    out = {'calibrated': False, 'temperature': DEFAULT_TEMPERATURE, 'windows': len(obs), 'accuracy': None, 'per_room': {}, 'reliability': []}
    if not obs:
        return out

    def probs(sc, T):
        m = max(sc.values())
        e = {r: math.exp((v - m) / T) for r, v in sc.items()}
        z = sum(e.values())
        return {r: v / z for r, v in e.items()}

    def loss(T):
        return -sum(math.log(max(1e-9, probs(sc, T).get(r, 0.0))) for r, sc in obs)
    T = min(CAL_TEMPS, key=loss)
    hits = {}
    bins = [[0, 0], [0, 0], [0, 0]]   # confidence < .5, .5-.8, >= .8: [windows, correct]
    for r, sc in obs:
        p = probs(sc, T)
        best = min(p, key=lambda q: (-p[q], q))
        h = hits.setdefault(r, [0, 0])
        h[0] += 1
        h[1] += best == r
        i = 0 if p[best] < 0.5 else (1 if p[best] < 0.8 else 2)
        bins[i][0] += 1
        bins[i][1] += best == r
    out.update(temperature=T, accuracy=round(sum(h[1] for h in hits.values()) / len(obs), 3),
               per_room={r: {'windows': h[0], 'accuracy': round(h[1] / h[0], 3)} for r, h in sorted(hits.items())},
               reliability=[{'band': b, 'windows': n, 'accuracy': round(c / n, 3) if n else None} for b, (n, c) in zip(('under 50%', '50-80%', '80% and over'), bins)],
               calibrated=len(obs) >= CAL_MIN_WINDOWS and len(hits) >= 2)
    return out


def emission(model, dev, x, rooms):
    """Log score per room. A room with no training data gets the MEDIAN score of the trained rooms in this window (neutral:
    it neither wins nor loses by accident); with nothing trained at all every room scores 0."""
    out = {}
    for r in rooms:
        m = model.get((kind(dev), r))
        if m:
            out[r] = -sum((a - b) ** 2 for a, b in zip(x, m)) / (2 * SIGMA ** 2)
    if out:
        vals = sorted(out.values())
        mid = len(vals) // 2
        neutral = vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2
    else:
        neutral = 0.0
    return {r: out.get(r, neutral) for r in rooms}


def trained_rooms(model, rooms):
    return [r for r in rooms if any((k, r) in model for k in ('phone', 'watch'))]


def motion_state(cues, ent, t):
    """(is_on, time of last change) of a motion sensor at time t from logged changes. Unknown before the first change."""
    st = since = None
    for ts, e, v in cues:
        if e == ent and ts <= t:
            st, since = (v == 'on'), ts
    return bool(st), since


def predict(fetch, cues, model, devices, rooms, boards, adj, motion, t0, t1, extra=None, use_motion=True, use_travel=True):
    """Windows of STEP seconds from t0 to t1. -> (best path, final log scores per room, readings_seen).
    extra: {room: log-score bonus} of other evidence (Wi-Fi node, lights...), added to the last window only."""
    steps, seen, t = [], False, t0
    while t < t1:
        rows = fetch(t, t + STEP)
        parts = []
        for dev in devices:
            x = vec(rows, dev, boards)
            if any(v != MISSING for v in x):
                seen = True
                parts.append(emission(model, dev, x, rooms))
        e = {r: (sum(p[r] for p in parts) / len(parts) if parts else 0.0) for r in rooms}
        if use_motion:
            for ent, room in motion.items():
                if room not in e:
                    continue
                on, since = motion_state(cues, ent, t + STEP)
                if on:
                    e[room] += MOTION_ON   # absence of motion is never evidence against a room (someone may be watching TV)
        steps.append(e)
        t += STEP
    if not steps:
        return [], {}, seen
    for r, w in (extra or {}).items():
        if r in steps[-1]:
            steps[-1][r] += w
    if not use_travel:
        return [max(e, key=e.get) for e in steps], steps[-1], seen
    stay, move = math.log(0.9), math.log(0.1 / 3)
    V, B = [dict(steps[0])], []
    for e in steps[1:]:
        nv, nb = {}, {}
        for r in rooms:
            best = max(((V[-1][p] + (stay if p == r else move)), p) for p in rooms if p == r or r in adj[p] or not adj[p])
            nv[r], nb[r] = best[0] + e[r], best[1]
        V.append(nv)
        B.append(nb)
    r = max(V[-1], key=V[-1].get)
    path = [r]
    for nb in reversed(B):
        r = nb[r]
        path.append(r)
    return path[::-1], V[-1], seen


def shares(scores):
    """Softmax over the final scores: {room: share}. A model score, not a calibrated probability."""
    if not scores:
        return {}
    m = max(scores.values())
    z = sum(math.exp(v - m) for v in scores.values())
    return {r: math.exp(v - m) / z for r, v in scores.items()}


# ---------------------------------------------------------------- options
def _pairs(items):
    out = []
    for it in items or []:
        a, _, b = str(it).partition('=')
        if a.strip():
            out.append((a.strip(), b.strip()))
    return out


def _slug(s):
    return ''.join(c if c.isalnum() else '_' for c in str(s).strip().lower()).strip('_')


def parse_options(opts):
    boards = [(a, b or a) for a, b in _pairs(opts.get('training_boards'))]        # name[=text in entity id]
    devices = [(_slug(p), d) for p, d in _pairs(opts.get('training_devices')) if d]  # person=device key (sensor id ends _<key>_rssi)
    people = []
    for p, _d in devices:
        if p not in people:
            people.append(p)
    return {'boards': boards, 'devices': devices, 'people': people,
            'plan': opts.get('training_floorplan') or DEFAULT_PLAN, 'extra_links': list(opts.get('training_extra_links') or []),
            'keep_days': int(opts.get('training_keep_days') or 30)}


def match_board(entity_id, boards):
    best, blen = None, 0
    for name, text in boards:
        if ('proxy_%s_' % text) in entity_id or ('_%s_' % text) in entity_id:
            if len(text) > blen:
                best, blen = name, len(text)
    return best


def match_device(entity_id, devices):
    best, blen = None, 0
    for _person, key in devices:
        if entity_id.endswith('_%s_rssi' % key) and len(key) > blen:
            best, blen = key, len(key)
    return best


# ---------------------------------------------------------------- service
class Training:
    def __init__(self, db, ha, opts, log=None, clock=time.time, motion=None, fallback_rooms=(), links=None):
        """motion: {entity: room} room motion sensors (the engine's room_motion_entities). fallback_rooms/links: used when no house map is readable."""
        self.db, self.ha, self.clock = db, ha, clock
        self.log = log or (lambda *a: None)
        self.o = parse_options(opts or {})
        self.motion = dict(motion or {})
        self.fallback_rooms = list(fallback_rooms)
        self.links = {a: set(b) for a, b in (links or {}).items()}
        self.boards = [b for b, _t in self.o['boards']]
        self.person_devices = {}
        for p, d in self.o['devices']:
            self.person_devices.setdefault(p, []).append(d)
        self._last_cue = {}
        self._map = None
        self._map_at = -1e9
        self._map_err = ''
        self._model = None
        self._model_key = None
        self._lock = threading.Lock()
        self.last_sample = None   # (time, rows stored)
        self.last_error = ''
        self.view = None          # engine hook: person -> the answer the engine gives (same shape as predict); None = BLE-only model
        self._cal = None
        self._cal_key = None

    # ---- house map
    def housemap(self):
        now = self.clock()
        if now - self._map_at > 300:
            try:
                self._map = load_housemap(self.o['plan'])
                self._map_err = ''
            except (OSError, ValueError, KeyError) as e:
                self._map, self._map_err = None, 'Could not read the house map %s (%s)' % (self.o['plan'], type(e).__name__)
            self._map_at = now
        return self._map

    def rooms(self):
        m = self.housemap()
        return list(m['rooms']) if m else list(self.fallback_rooms)

    def adj(self):
        hm = self.housemap()
        rooms = self.rooms()
        links = {a: set(b) for a, b in (hm['links'] if hm else {}).items()}
        for a, b in self.links.items():
            links.setdefault(a, set()).update(b)
        return adjacency(rooms, links, self.o['extra_links'])

    def path(self, a, b):
        """Shortest walk a -> b over the room links, as [a, ..., b]; None when unknown or unconnected."""
        adj = self.adj()
        if a not in adj or b not in adj:
            return None
        prev, todo = {a: None}, [a]
        for r in todo:
            if r == b:
                out = []
                while r is not None:
                    out.append(r); r = prev[r]
                return out[::-1]
            for n in sorted(adj[r]):
                if n not in prev:
                    prev[n] = r; todo.append(n)
        return None

    # ---- logger
    def sample_states(self, states, now=None, rssi=True):
        """One pass over a Home Assistant states list: store RSSI readings (unless rssi=False) and motion/door/lock changes
        (a sensor first seen 'on' counts as a change). -> rows stored."""
        now = now if now is not None else self.clock()
        n = 0
        with self.db.tx() as con:
            for s in states or []:
                e = s.get('entity_id', '')
                st = s.get('state')
                if e.startswith('sensor.') and e.endswith('_rssi'):
                    if not rssi:
                        continue
                    dev, b = match_device(e, self.o['devices']), match_board(e, self.o['boards'])
                    if dev and b and st not in ('unknown', 'unavailable', None):
                        try:
                            con.execute('INSERT INTO rssi VALUES(?,?,?,?)', (now, b, dev, float(st)))
                            n += 1
                        except ValueError:
                            pass
                elif e in self.motion or e.startswith('lock.') or (e.startswith('binary_sensor.') and any(w in e for w in CUE_WORDS)):
                    if self._last_cue.get(e) != st:
                        if e in self._last_cue or st == 'on':
                            con.execute('INSERT INTO cue VALUES(?,?,?)', (now, e, st))
                            n += 1
                        self._last_cue[e] = st
        self.last_sample = (now, n)
        return n

    def configured(self):
        return bool(self.o['boards'] and self.o['devices'])

    def purge(self):
        """Delete signal and cue rows older than training_keep_days. Signal under a room label is kept for as long as the
        label exists: the model is rebuilt from these rows, so without them the label trains nothing."""
        cut = self.clock() - self.o['keep_days'] * 86400
        with self.db.tx() as con:
            con.execute('DELETE FROM rssi WHERE ts < ? AND NOT EXISTS (SELECT 1 FROM label WHERE label.room NOT IN (?, ?) '
                        'AND label.ts BETWEEN rssi.ts - ? AND rssi.ts)', (cut,) + SPECIAL + (STRETCH_S,))
            con.execute('DELETE FROM cue WHERE ts < ?', (cut,))

    def import_legacy(self, path, force=False):
        """One-off copy of an old stand-alone logger database (tables rssi, cue, label) into this add-on's tables.
        The old file is opened read-only and never changed. Safe to repeat: rows already present are skipped, and a file
        already imported (same name, size and time) is skipped unless force. Signal and cue rows at or after the first
        signal row this add-on logged itself are skipped, so the two loggers never double-count the same time.
        -> {'rssi': n, 'cue': n, 'label': n} rows added, or None when the file is missing or was already imported."""
        try:
            st = os.stat(path)
        except OSError:
            return None
        key = '%s|%d|%d' % (os.path.basename(path), st.st_size, int(st.st_mtime))
        if not force and self.db.query('SELECT 1 FROM legacy_import WHERE src = ?', (key,)):
            return None
        src = sqlite3.connect('file:%s?mode=ro' % path, uri=True, timeout=30)
        added = {'rssi': 0, 'cue': 0, 'label': 0}
        try:
            first = self.db.query('SELECT MIN(ts) FROM rssi')[0][0]
            cut = first if first is not None else float('inf')
            with self.db.tx() as con:
                for ts, board, who, dbm in src.execute('SELECT ts, board, who, dbm FROM rssi WHERE ts < ? ORDER BY ts', (cut,)):
                    if not con.execute('SELECT 1 FROM rssi WHERE ts = ? AND board = ? AND who = ?', (ts, board, who)).fetchone():
                        con.execute('INSERT INTO rssi VALUES(?,?,?,?)', (ts, board, who, dbm))
                        added['rssi'] += 1
                for ts, entity, state in src.execute('SELECT ts, entity, state FROM cue WHERE ts < ? ORDER BY ts', (cut,)):
                    if not con.execute('SELECT 1 FROM cue WHERE ts = ? AND entity = ? AND state = ?', (ts, entity, state)).fetchone():
                        con.execute('INSERT INTO cue VALUES(?,?,?)', (ts, entity, state))
                        added['cue'] += 1
                for ts, person, room, note in src.execute('SELECT ts, person, room, note FROM label ORDER BY ts'):
                    if not con.execute('SELECT 1 FROM label WHERE ts = ? AND person = ? AND room = ?', (ts, person, room)).fetchone():
                        con.execute('INSERT INTO label VALUES(?,?,?,?)', (ts, person, room, note))
                        added['label'] += 1
                con.execute('INSERT OR REPLACE INTO legacy_import VALUES(?,?,?,?,?)', (key, self.clock(), added['rssi'], added['cue'], added['label']))
        finally:
            src.close()
        self.log('training: imported old logger data %s', added)
        return added

    def run_logger(self):
        """Blocking loop for a daemon thread."""
        try:
            self.import_legacy(os.environ.get('IHWH_IMPORT_DB', LEGACY_DB))
        except Exception as e:
            self.log('training import failed (%s)', type(e).__name__)
        last_purge = 0.0
        while True:
            t = time.time()
            try:
                if self.configured():
                    self.sample_states(self.ha.get('states', timeout=20), t)
                    self.last_error = ''
                if t - last_purge > 86400:
                    self.purge()
                    last_purge = t
            except Exception as e:
                msg = type(e).__name__
                if msg != self.last_error:
                    self.log('training logger: %s', msg)
                self.last_error = msg
            time.sleep(max(1.0, SAMPLE_S - (time.time() - t)))

    # ---- labels
    def add_label(self, person, room, note=''):
        if person not in self.o['people']:
            raise ValueError('unknown person')
        if room not in SPECIAL and room not in self.rooms():
            raise ValueError('unknown room')
        with self.db.tx() as con:
            cur = con.execute('INSERT INTO label VALUES(?,?,?,?)', (self.clock(), person, room, str(note)[:200]))
            return cur.lastrowid

    def delete_label(self, label_id):
        with self.db.tx() as con:
            return con.execute('DELETE FROM label WHERE rowid = ?', (int(label_id),)).rowcount

    def labels(self, person=None, limit=50):
        q, p = 'SELECT rowid, ts, person, room, note FROM label', ()
        if person:
            q, p = q + ' WHERE person = ?', (person,)
        rows = self.db.query(q + ' ORDER BY ts DESC, rowid DESC LIMIT ?', p + (int(limit),))
        return [{'id': r[0], 'ts': r[1], 'person': r[2], 'room': r[3], 'note': r[4] or ''} for r in rows]

    # ---- readings
    def readings(self, person):
        """Latest reading per board per device of a person: [{device, board, dbm, age_s}]; dbm None = no reading."""
        now = self.clock()
        out = []
        for dev in self.person_devices.get(person, []):
            for b in self.boards:
                r = self.db.query('SELECT ts, dbm FROM rssi WHERE who = ? AND board = ? AND ts > ? ORDER BY ts DESC LIMIT 1', (dev, b, now - READING_MAX_AGE_S))
                out.append({'device': dev, 'board': b, 'dbm': r[0][1] if r else None, 'age_s': round(now - r[0][0], 1) if r else None})
        return out

    # ---- samples
    def _fetch(self):
        con = self.db.con
        return lambda t0, t1: con.execute('SELECT ts, board, who, dbm FROM rssi WHERE ts >= ? AND ts < ?', (t0, t1)).fetchall()

    def _all_labels(self):
        return self.db.query('SELECT ts, person, room FROM label ORDER BY ts, rowid')

    def samples(self):
        """Per room: labelled stretches and trained windows. Flags rooms with fewer than MIN_STRETCHES stretches."""
        rooms = self.rooms()
        labels = self._all_labels()
        fetch = self._fetch()
        names = (self.housemap() or {}).get('rooms', {})
        rows = []
        for r in rooms:
            n = w = 0
            last = None
            for person, devs in self.person_devices.items():
                for a, b, _rr in stretches(labels, person, [r]):
                    n += 1
                    last = max(last or 0, a - SETTLE_S)
                    for t in range(int(a), int(b) - STEP + 1, STEP):
                        if any(any(x != MISSING for x in vec(fetch(t, t + STEP), dev, self.boards)) for dev in devs):
                            w += 1
            rows.append({'room': r, 'name': names.get(r, r), 'stretches': n, 'windows': w, 'last': last, 'walk_here_next': n < MIN_STRETCHES})
        return {'rooms': rows, 'min_stretches': MIN_STRETCHES,
                'rssi_rows': self.db.query('SELECT COUNT(*) FROM rssi')[0][0], 'label_rows': len(labels)}

    def model(self):
        labels = self._all_labels()
        key = (len(labels), labels[-1][0] if labels else None, int(self.clock() // 30))
        with self._lock:
            if self._model_key != key:
                self._model = train(self._fetch(), labels, self.person_devices, self.rooms(), self.boards)
                self._model_key = key
            return self._model

    # ---- BLE-only scores and calibration (inputs of the engine's forward filter)
    def ble_scores(self, person, now=None):
        """({room: mean log score over the last WINDOW_S}, devices_seen). (None, False) when the person has no device or nothing was heard.
        Rooms with no training data score the neutral median (see emission)."""
        devs = self.person_devices.get(person)
        if not devs or not self.boards:
            return None, False
        now = self.clock() if now is None else now
        rooms = self.rooms()
        if not rooms:
            return None, False
        model, fetch = self.model(), self._fetch()
        t_end = math.ceil(now)
        per = [window_scores(fetch, model, devs, t, rooms, self.boards) for t in range(t_end - WINDOW_S, t_end, STEP)]
        per = [p for p in per if p]
        if not per:
            return None, False
        return {r: sum(p[r] for p in per) / len(per) for r in rooms}, True

    def calibration(self):
        """Cross-validated temperature + accuracy from the labels (cached until the labels change)."""
        labels = self._all_labels()
        key = (len(labels), labels[-1][0] if labels else None, tuple(self.rooms()))
        with self._lock:
            if self._cal_key != key:
                self._cal = calibrate(self._fetch(), labels, self.person_devices, self.rooms(), self.boards) if self.configured() else \
                    {'calibrated': False, 'temperature': DEFAULT_TEMPERATURE, 'windows': 0, 'accuracy': None, 'per_room': {}, 'reliability': []}
                self._cal_key = key
            return self._cal

    def untrained_rooms(self):
        """Rooms with fewer than MIN_STRETCHES labelled stretches (the signal model has little or nothing to say there)."""
        if not self.configured():
            return []
        return [r['room'] for r in self.samples()['rooms'] if r['walk_here_next']]

    def silent_boards(self, quiet_s=600):
        """Boards that logged nothing for any tracked device in the last quiet_s seconds (only meaningful while the logger runs)."""
        if not self.configured():
            return []
        cut = self.clock() - quiet_s
        heard = {r[0] for r in self.db.query('SELECT DISTINCT board FROM rssi WHERE ts > ?', (cut,))}
        return [b for b in self.boards if b not in heard]

    # ---- prediction (BLE model alone; the engine's answer replaces it on the pages via `view`)
    def predict(self, person, extra=None):
        """THE room answer. extra: {room: log bonus} from other evidence. -> {room|None, share, odds, reason, label, match}."""
        now = self.clock()
        rooms = self.rooms()
        res = {'person': person, 'room': None, 'confidence': None, 'reason': '', 'odds': [], 'scores': [], 'label': None, 'match': None}
        lab = self.labels(person, 1)
        if lab:
            lab[0]['age_s'] = round(now - lab[0]['ts'])
            res['label'] = lab[0]
        if not rooms:
            res['reason'] = self._map_err or 'No rooms known (no house map and no motion sensors configured).'
            return res
        model = self.model()
        adj = self.adj()
        t_end = math.ceil(now)
        t0 = t_end - WINDOW_S
        cues = self.db.query('SELECT ts, entity, state FROM cue WHERE ts > ? ORDER BY ts', (now - CUE_LOOKBACK_S,))
        path, scores, seen = predict(self._fetch(), cues, model, self.person_devices.get(person, []), rooms, self.boards, adj,
                                     self.motion, t0, t_end, extra)
        if not scores or max(scores.values()) - min(scores.values()) < MIN_SPREAD:
            res['reason'] = ('No readings yet for this person in the last minute and no motion or other evidence.' if not seen
                             else 'No labelled samples yet: tap a room on the training page to label where you are.')
            return res
        sh = shares(scores)
        room = path[-1]
        names = (self.housemap() or {}).get('rooms', {})
        res['room'] = room
        res['confidence'] = round(sh[room], 3)
        res['odds'] = [{'room': r, 'p': round(p, 3)} for r, p in sorted(sh.items(), key=lambda kv: -kv[1]) if p >= 0.02]
        res['scores'] = [{'room': r, 'name': names.get(r, r), 'share': round(p, 3)} for r, p in sorted(sh.items(), key=lambda kv: -kv[1])[:3]]
        res['readings_seen'] = seen
        res['trained'] = bool(model)
        if lab and lab[0]['age_s'] <= LABEL_FRESH_S and lab[0]['room'] in rooms:
            res['match'] = lab[0]['room'] == room
        return res

    # ---- replay (task #727): read-only views of the logged history
    def _replay_args(self, person):
        return (self._fetch(), self.model(), person, self.person_devices.get(person, []), self.rooms(), self.boards, self.adj(), self.motion)

    def replay(self, person, t0, t1):
        """The logged signal, cues, labels and the model's guess for one person between t0 and t1 (epoch seconds)."""
        import replay as R
        t1 = min(float(t1), float(t0) + R.MAX_RANGE_S)
        cues = self.db.query('SELECT ts, entity, state FROM cue WHERE ts >= ? AND ts < ? ORDER BY ts', (float(t0) - CUE_LOOKBACK_S, t1))
        fetch, model, person, devs, rooms, boards, adj, motion = self._replay_args(person)
        return R.build(fetch, cues, self._all_labels(), model, person, devs, rooms, boards, adj, motion, t0, t1)

    def replay_days(self, person, offset_min=0):
        import replay as R
        cues = self.db.query('SELECT ts, entity, state FROM cue ORDER BY ts')
        fetch, model, person, devs, rooms, boards, adj, motion = self._replay_args(person)
        days = R.day_scores(fetch, cues, self._all_labels(), model, person, devs, rooms, boards, adj, motion, offset_min)
        span = self.db.query('SELECT MIN(ts), MAX(ts) FROM rssi')[0]
        return {'days': days, 'first': span[0], 'last': span[1]}

    # ---- API (shared by the ingress page and the token endpoints)
    def map_json(self):
        hm = self.housemap()
        if not hm:
            return {'error': self._map_err or 'No house map', 'floors': [], 'rooms': {}}
        return {'floors': hm['floors'], 'rooms': hm['rooms'], 'labels': hm['labels']}

    def config_json(self):
        hm = self.housemap()
        return {'configured': self.configured(), 'people': self.o['people'], 'boards': self.boards,
                'devices': dict(self.person_devices), 'plan_error': '' if hm else self._map_err,
                'sources': {'rssi': 'Home Assistant sensors whose id ends _<device>_rssi, one per BLE proxy board',
                            'cues': 'motion, door and lock state changes from Home Assistant', 'labels': 'taps on this page',
                            'map': self.o['plan']},
                'logger': {'last_sample': self.last_sample[0] if self.last_sample else None, 'last_rows': self.last_sample[1] if self.last_sample else None,
                           'error': self.last_error}}

    def get(self, name, params, extra_for=None):
        """GET handler. extra_for(person) -> bonuses from the engine, so this page shows the same answer as /where."""
        person = (params.get('person') or [''])[0]
        if name == 'config':
            return 200, self.config_json()
        if name == 'map':
            return 200, self.map_json()
        if name == 'samples':
            return 200, self.samples()
        if name == 'calibration':
            return 200, self.calibration()
        if name == 'labels':
            return 200, {'labels': self.labels(person or None, int((params.get('limit') or ['50'])[0] or 50))}
        if name in ('replay', 'replay_days'):
            if person not in self.person_devices:
                return 404, {'error': 'unknown person', 'people': self.o['people']}
            try:
                if name == 'replay_days':
                    return 200, self.replay_days(person, int((params.get('offset') or ['0'])[0] or 0))
                t1 = float((params.get('to') or [self.clock()])[0])
                t0 = float((params.get('from') or [t1 - 3600])[0])
            except ValueError:
                return 400, {'error': 'bad number'}
            if not t1 > t0:
                return 400, {'error': 'from must be before to'}
            return 200, self.replay(person, t0, t1)
        if name in ('readings', 'predict', 'state'):
            if person not in self.person_devices:
                return 404, {'error': 'unknown person', 'people': self.o['people']}
            if name == 'readings':
                return 200, {'person': person, 'readings': self.readings(person)}
            pred = (self.view(person) if self.view else None) or self.predict(person, extra_for(person) if extra_for else None)
            if name == 'predict':
                return 200, pred
            return 200, {'person': person, 'readings': self.readings(person), 'prediction': pred, 'now': self.clock()}
        return 404, {'error': 'not found'}

    def post(self, name, body):
        try:
            if name == 'label':
                return 200, {'id': self.add_label(str(body.get('person', '')), str(body.get('room', '')), body.get('note', ''))}
            if name == 'delete':
                return 200, {'deleted': self.delete_label(body.get('id'))}
        except (ValueError, TypeError) as e:
            return 400, {'error': str(e)}
        return 404, {'error': 'not found'}

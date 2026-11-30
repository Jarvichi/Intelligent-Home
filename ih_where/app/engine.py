"""Where is each person? READ-ONLY: reads Home Assistant states, writes only to its own /data/ih.db. No service call exists in this add-on.
Rules (brain projects/where-am-i/method): home/away from the three *_home switches; room from a Wi-Fi node (strong, optional) or from room motion
(weak: says someone, not who). One person home = motion is them. Several home = name a person only when the Wi-Fi node agrees. Never invent a room."""
from datetime import datetime, timezone

VERSION = '0.1.0'
MIGRATIONS = [
    (1, 'CREATE TABLE motion(room TEXT PRIMARY KEY, seen_at REAL NOT NULL, entity TEXT)'),
    (2, 'CREATE TABLE answers(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, person TEXT NOT NULL, home INTEGER, room TEXT, confidence TEXT, text TEXT)'),
]
PEOPLE = ('andrew', 'claire', 'rob')
SWITCH = 'switch.%s_home'
ROOMS = {
    'kitchen': 'binary_sensor.kitchen_motion_detector',
    'living_room': 'binary_sensor.living_room_motion_detector',
    'hall': 'binary_sensor.hall_motion_detector',
    'utility_room': 'binary_sensor.utility_room_motion_detector',
    'upstairs_hallway': 'binary_sensor.upstairs_hallway_sensor_occupancy',
    'top_floor_hallway': 'binary_sensor.top_floor_hallway_sensor_occupancy',
}
DEFAULT_NODE_ATTRS = ('node', 'ap', 'ap_name', 'access_point', 'connected_to', 'connected_node', 'access_host')
KEEP_DAYS = 14


def nice(room):
    return room.replace('_', ' ')


def slug(s):
    return ''.join(c if c.isalnum() else '_' for c in str(s).strip().lower()).strip('_')


def mins(age_s):
    m = int(age_s // 60)
    return 'just now' if m < 1 else ('%d min ago' % m)


def pairs(items):
    """['a=b', ...] -> {'a': 'b'}; bad items are skipped."""
    out = {}
    for it in items or []:
        if isinstance(it, str) and '=' in it:
            k, v = it.split('=', 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
    return out


def home_state(states, person):
    s = (states.get(SWITCH % person) or {}).get('state')
    if s == 'on':
        return True
    if s == 'off':
        return False
    return None


def motion_ages(states, seen, now):
    """{room: age_s} for rooms with motion at 'now' or last seen (from DB `seen`: room -> epoch). Unavailable sensors give no signal."""
    out = {}
    for room, ent in ROOMS.items():
        st = (states.get(ent) or {}).get('state')
        if st == 'on':
            out[room] = 0.0
        elif room in seen:
            out[room] = max(0.0, now - seen[room])
    return out


def wifi_rooms(states, opts):
    """{person: room} from tracker attributes. Empty when HA does not expose a node (today: it does not)."""
    trackers = pairs(opts.get('wifi_trackers'))
    attrs = [a for a in (opts.get('wifi_node_attributes') or []) if a] or list(DEFAULT_NODE_ATTRS)
    node_rooms = {slug(k): v for k, v in pairs(opts.get('node_rooms')).items()}
    out = {}
    for person, ent in trackers.items():
        st = states.get(ent) or {}
        if st.get('state') != 'home':
            continue
        a = st.get('attributes') or {}
        for k in attrs:
            node = a.get(k)
            if node:
                room = node_rooms.get(slug(node))
                if room and room in ROOMS:
                    out[person.lower()] = room
                break
    return out


def decide(person, homes, motion, wifi, window_s, wifi_available):
    """-> dict {person, home, room, confidence, evidence, age_s, text}. Pure function."""
    name = person.capitalize()
    home = homes.get(person)
    ev = []
    if home is None:
        return {'person': person, 'home': None, 'room': None, 'confidence': 'none', 'evidence': ev, 'age_s': None,
                'text': "%s: I cannot tell if they are home (the home switch is unavailable)." % name}
    ev.append({'kind': 'home_switch', 'entity': SWITCH % person, 'detail': 'home' if home else 'away'})
    if not home:
        return {'person': person, 'home': False, 'room': None, 'confidence': 'certain', 'evidence': ev, 'age_s': None,
                'text': '%s: away.' % name}
    recent = sorted(((r, a) for r, a in motion.items() if a <= window_s), key=lambda x: x[1])
    for r, a in recent:
        ev.append({'kind': 'motion', 'entity': ROOMS[r], 'room': r, 'age_s': int(a), 'detail': 'someone, not who'})
    wroom = wifi.get(person)
    if wroom:
        ev.append({'kind': 'wifi', 'room': wroom, 'age_s': 0, 'detail': 'phone is on the Wi-Fi node in this room'})
        agree = any(r == wroom for r, _ in recent)
        age = int(dict(recent).get(wroom, 0)) if agree else 0
        return {'person': person, 'home': True, 'room': wroom, 'confidence': 'certain' if agree else 'likely', 'evidence': ev, 'age_s': age,
                'text': '%s: home, in the %s (Wi-Fi%s).' % (name, nice(wroom), ' and motion agree' if agree else '')}
    if not recent:
        why = '' if wifi_available else ' (no Wi-Fi node available; motion only)'
        return {'person': person, 'home': True, 'room': None, 'confidence': 'none', 'evidence': ev, 'age_s': None,
                'text': '%s: home, room unknown%s.' % (name, why)}
    room, age = recent[0]
    others = [p for p, h in homes.items() if h and p != person]
    if not others:
        return {'person': person, 'home': True, 'room': room, 'confidence': 'likely', 'evidence': ev, 'age_s': int(age),
                'text': '%s: home, probably in the %s (motion %s; the only one home).' % (name, nice(room), mins(age))}
    return {'person': person, 'home': True, 'room': room, 'confidence': 'weak', 'evidence': ev, 'age_s': int(age),
            'text': '%s: home. Someone is in the %s (motion %s), but I cannot tell who%s.' % (
                name, nice(room), mins(age), '' if wifi_available else '; no Wi-Fi node available')}


class Engine:
    def __init__(self, db, ha, opts, clock=None, log=lambda *a: None):
        self.db, self.ha, self.opts, self.log = db, ha, opts, log
        self.clock = clock or (lambda: datetime.now(timezone.utc).timestamp())
        self.last = {}

    def window_s(self):
        return int(self.opts.get('window_min', 10)) * 60

    def run_once(self):
        now = self.clock()
        states = {s['entity_id']: s for s in (self.ha.get('states') or []) if isinstance(s, dict) and 'entity_id' in s}
        for room, ent in ROOMS.items():
            if (states.get(ent) or {}).get('state') == 'on':
                self.db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?) ON CONFLICT(room) DO UPDATE SET seen_at=excluded.seen_at', (room, now, ent))
            elif (states.get(ent) or {}).get('state') == 'off':
                # Off just now: a short pulse may have fallen between two polls. Ask the history when the last 'on' ended.
                # (A bare last_changed is not used: after a Home Assistant restart it is the restart time, not a motion time.)
                lc = _epoch(states[ent].get('last_changed'))
                known = dict(self.db.query('SELECT room, seen_at FROM motion')).get(room, 0)
                if lc and now - lc <= self.window_s() and lc > known:
                    end = self._last_on_end(ent, now)
                    if end:
                        self.db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?) ON CONFLICT(room) DO UPDATE SET seen_at=MAX(seen_at,excluded.seen_at)', (room, end, ent))
        seen = {r: t for r, t in self.db.query('SELECT room, seen_at FROM motion')}
        motion = motion_ages(states, seen, now)
        wifi = wifi_rooms(states, self.opts)
        available = bool(pairs(self.opts.get('wifi_trackers')) and pairs(self.opts.get('node_rooms')))
        homes = {p: home_state(states, p) for p in PEOPLE}
        people = {p: decide(p, homes, motion, wifi, self.window_s(), available) for p in PEOPLE}
        self._log_changes(now, people)
        self.last = {'at': now, 'version': VERSION, 'window_min': self.window_s() // 60, 'wifi_available': available,
                     'notes': [] if available else ['Wi-Fi node per phone is not available from Home Assistant; rooms come from motion only.'],
                     'people': people}
        return self.last

    def _last_on_end(self, ent, now):
        """Epoch when the latest 'on' period inside the window ended, or None."""
        try:
            hist = self.ha.history(ent, datetime.fromtimestamp(now - self.window_s(), timezone.utc), datetime.fromtimestamp(now, timezone.utc))
        except Exception as e:
            self.log('history failed for %s (%s)' % (ent, type(e).__name__))
            return None
        end = None
        for i, h in enumerate(hist):
            if h.get('state') == 'on':
                nxt = _epoch(hist[i + 1].get('last_changed')) if i + 1 < len(hist) else now
                end = nxt or now
        return end

    def _log_changes(self, now, people):
        for p, a in people.items():
            row = self.db.query('SELECT home, room, confidence FROM answers WHERE person=? ORDER BY id DESC LIMIT 1', (p,))
            cur = (None if a['home'] is None else int(a['home']), a['room'], a['confidence'])
            if not row or tuple(row[0]) != cur:
                self.db.execute('INSERT INTO answers(at,person,home,room,confidence,text) VALUES(?,?,?,?,?,?)', (now, p, cur[0], cur[1], cur[2], a['text']))
        self.db.execute('DELETE FROM answers WHERE at<?', (now - KEEP_DAYS * 86400,))

    def recent(self, limit=30):
        return [{'at': r[0], 'person': r[1], 'text': r[2]} for r in
                self.db.query('SELECT at, person, text FROM answers ORDER BY id DESC LIMIT ?', (int(limit),))]


def _epoch(iso):
    try:
        return datetime.fromisoformat(str(iso).replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError):
        return None

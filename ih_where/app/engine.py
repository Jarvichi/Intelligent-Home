"""Read-only household location: home/away from the home switches and the room from ONE forward filter (tracker.py).

Each person carries a belief over the rooms of the house plan between ticks (persisted in this add-on's own database).
Real motion edges move people (Predict, Deduce); BLE signal strength only weights the belief and chooses among candidates
(Triangulate); a TV, light or hint in a room is a reason to stay there (Presence), never motion. Wi-Fi node, linked-device and
iBeacon reports are weights too. Anonymous motion never identifies a person unless the others cannot have made it.
"""
from datetime import datetime, timezone
import json
import math
import re
import threading

import tracker
import training

VERSION = '2.1.1'
MIGRATIONS = [
    (1, 'CREATE TABLE motion(room TEXT PRIMARY KEY, seen_at REAL NOT NULL, entity TEXT)'),
    (2, 'CREATE TABLE answers(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, person TEXT NOT NULL, home INTEGER, room TEXT, confidence TEXT, text TEXT)'),
    (3, 'CREATE TABLE motion_events(id INTEGER PRIMARY KEY AUTOINCREMENT, room TEXT NOT NULL, at REAL NOT NULL, source TEXT NOT NULL)'),
    (4, 'CREATE TABLE story(key TEXT PRIMARY KEY, at REAL NOT NULL, updated_at REAL NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, was TEXT)'),
] + training.MIGRATIONS + [
    (10, 'DROP TABLE IF EXISTS story'),   # the movement story went with the old room logic (0.20.0)
    (11, 'CREATE TABLE belief(person TEXT PRIMARY KEY, at REAL NOT NULL, since REAL, mode TEXT, moved_at REAL, last_event INTEGER, belief TEXT NOT NULL)'),
    (12, 'CREATE TABLE trail(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, person TEXT NOT NULL, kind TEXT NOT NULL, room TEXT, from_room TEXT, detail TEXT)'),
    (13, 'CREATE INDEX trail_person ON trail(person, at)'),
    (14, 'CREATE TABLE legacy_import(src TEXT PRIMARY KEY, at REAL NOT NULL, rssi INTEGER, cue INTEGER, label INTEGER)'),
]
# Empty generic defaults. Household-specific mappings belong in add-on options.
PEOPLE = ()
SWITCH = 'switch.%s_home'
ROOMS = {}
DEFAULT_NODE_ATTRS = ('node', 'ap', 'ap_name', 'access_point', 'connected_to', 'connected_node', 'access_host')
KEEP_DAYS = 14
HOLD_S = 360  # motion sensors hold 'on' ~4 min after the last movement; an 'on' older than this is a sensor still being retriggered
WIFI_NODE_MAX_S = 6 * 3600  # a phone stays on its Wi-Fi node (sticky) and reports only on change: an old reading is still a weak sign
RESTART_GRACE_S = 300  # a light change this close to the add-on start is probably an HA restart artefact, not a person
RESTART_BURST = 20     # this many non-light entities changing within ~30 s of a light = an HA restart, not a person
# Log-score bonuses these reports add to a room of a person's belief (they weigh the rooms the belief allows; they never add one).
EVIDENCE_W = {'linked_device': 4.0, 'ibeacon': 3.0, 'wifi': 3.0, 'wifi_node': 2.0}
NODE_OTHER_W = 0.25   # a Wi-Fi node reading for someone who is not 'firm' for that room counts a quarter
LIGHT_W = 1.5         # a light just switched in the room
TV_W = 1.5            # a TV that is awake in the room
LIGHT_STALE_W = 0.5   # a light on for longer than the window
CONF_LIKELY = 0.8     # posterior at which the answer may say 'likely' (and only with calibrated or motion-placed evidence)
MIN_SHARE = 0.4       # below this the best room is barely better than a guess: 'room unknown'
BELIEF_MAX_AGE_S = 12 * 3600   # a saved belief older than this is not trusted after a restart
HELD_MIN = 0.5        # the signal model must give a room at least this share before we call it 'held'
RESIDUAL = 0.05       # a deduced move keeps this much of the old belief (a false event must not teleport anyone for good)
SEED_SIGNAL = 0.7     # a person-linked report seeds an unknown belief with this share for the reported room
HEALTH_EVERY_S = 300
MISSED_WINDOW_S = 60   # one sensor on a walk may stay silent when the edges either side of it are this close together
EDGE_JITTER_S = 3  # 2.0.3: edges this close are one simultaneous group (sensor/radio reporting jitter); path order, not report order
MOMENTUM_WINDOW_S = 300  # 2.0.2: a person whose last movement edge was this recent, next to a new edge, is walking on
PATHWAY_ROOMS = ('hall', 'foyer', 'upstairs_hallway', 'bathroom_approach', 'top_floor_hallway')  # 2.0.5: rooms people pass through, not stay in
PATHWAY_S = 60   # 2.0.5: a person last placed in a pathway room with no later sensor settles back into a normal room after this long
MISSED_TAG = 'a sensor on the way (%s) did not fire; moved on timing'
TRAIL_KEEP_S = 7 * 86400
# Built-in aliases from older option names to the floor plan ids. Only used when the plan does not know the name itself.
DEFAULT_ALIASES = {'hall': 'hallway', 'upstairs_hallway': 'first_floor_landing', 'top_floor_hallway': 'top_floor_landing',
                   'bathroom_approach': 'first_floor_landing'}
TV_ON = ('on', 'playing', 'paused', 'idle', 'buffering')  # a TV that is awake; 'off', 'standby', 'unavailable' give no signal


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


def firm_people(opts):
    """{room: {people}} from option bssid_firm_people ('room=person'; repeat the room for several people).
    Only these people are placed in that room by its Wi-Fi node; anyone else on that node is a weak reading."""
    out = {}
    for item in opts.get('bssid_firm_people') or []:
        if isinstance(item, str) and '=' in item:
            room, who = item.split('=', 1)
            room, who = croom(room), who.strip().lower()
            if room and who:
                out.setdefault(room, set()).add(who)
    return out


def valid_room(value):
    room = slug(value)
    return room if room and len(room) <= 64 and room not in ('unknown', 'unavailable', 'none', 'home', 'not_home') else None


# One canonical room list: the floor plan's ids. The Engine installs a resolver here that maps option names the plan does not
# know (hall, upstairs_hallway ...) to plan ids; with no readable plan names are used as given.
_CANON = [lambda s: s]


def croom(value):
    """Canonical room id for a name from the options or from a sensor; None when it is not a usable name."""
    room = valid_room(value)
    return _CANON[0](room) if room else None


def motion_sensors(opts, previous=None):
    """{entity: room}: the room motion sensors. Several sensors may watch one room (two halves of a landing). Later sources win per
    entity: built-in defaults, rooms recovered from the database, then the options."""
    result = {}
    for room, entity in list(ROOMS.items()) + list((previous or {}).items()):
        room = croom(room)
        if room and isinstance(entity, str) and entity.startswith('binary_sensor.'):
            result[entity] = room
    for item in opts.get('room_motion_entities') or []:
        if isinstance(item, str) and '=' in item:
            room, entity = (x.strip() for x in item.split('=', 1))
            room = croom(room)
            if room and entity.startswith('binary_sensor.'):
                result[entity] = room
    return result


def motion_rooms(opts, previous=None):
    """{room: first entity} view of motion_sensors."""
    out = {}
    for entity, room in motion_sensors(opts, previous).items():
        out.setdefault(room, entity)
    return out


def tv_entities(opts):
    """{room: media_player entity} from option room_tv_entities ('room=media_player.x')."""
    out = {}
    for room, ent in pairs(opts.get('room_tv_entities')).items():
        room = croom(room)
        if room and ent.startswith('media_player.'):
            out[room] = ent
    return out


def light_entities(opts):
    """{room: [light entities]} from option room_light_entities ('room=light.x'; several per room allowed)."""
    out = {}
    for item in opts.get('room_light_entities') or []:
        if isinstance(item, str) and '=' in item:
            room, ent = item.split('=', 1)
            room, ent = croom(room), ent.strip()
            if room and ent.startswith('light.') and ent not in out.setdefault(room, []):
                out[room].append(ent)
    return out


def wifi_reach(opts):
    """{node_room: [rooms it also covers]} from option wifi_reach ('kitchen=bathroom', repeat the node room for several)."""
    out = {}
    for item in opts.get('wifi_reach') or []:
        if isinstance(item, str) and '=' in item:
            node, room = (croom(x) for x in item.split('=', 1))
            if node and room and node != room and room not in out.setdefault(node, []):
                out[node].append(room)
    return out


def restart_buckets(states):
    """30 s time buckets in which many non-light entities changed at once: that is HA starting, not a person."""
    counts = {}
    for eid, s in states.items():
        t = _epoch((s or {}).get('last_changed'))
        if t is not None and not eid.startswith('light.'):
            counts[int(t // 30)] = counts.get(int(t // 30), 0) + 1
    return {b for b, n in counts.items() if n >= RESTART_BURST}


def light_signals(states, opts, now, window_s, started, mem):
    """Room lights as a weak room signal (someone, not who). -> {'fresh': {room: {age, entity, how}}, 'stale': {room: entity}}.
    fresh: a real on/off change (last_changed) or a brightness change seen while on, within the window.
    stale: on, but for longer than the window (or its change time is untrustworthy): a weak sign only.
    A change within RESTART_GRACE_S of the add-on start, or inside a burst of other entities changing together, is ignored
    (after an HA restart last_changed is the restart time). `mem` keeps {entity: (brightness, seen_at)} between runs."""
    fresh, stale = {}, {}
    burst = restart_buckets(states)
    for room, ents in light_entities(opts).items():
        for ent in ents:
            st = states.get(ent) or {}
            state = st.get('state')
            if state not in ('on', 'off'):
                mem.pop(ent, None)
                continue
            lc = _epoch(st.get('last_changed'))
            suspect = lc is None or abs(lc - started) <= RESTART_GRACE_S or int(lc // 30) in burst or int(lc // 30) + 1 in burst or int(lc // 30) - 1 in burst
            seen = None
            if state == 'on':
                b = (st.get('attributes') or {}).get('brightness')
                prev = mem.get(ent)
                seen = prev[1] if prev else None
                if prev and b is not None and prev[0] is not None and b != prev[0]:
                    seen = now
                mem[ent] = (b, seen)
            else:
                mem.pop(ent, None)
            t = None if suspect or not (-60 <= now - lc) else lc
            if seen is not None and (t is None or seen > t):
                t = seen
            if t is not None and 0 <= now - t <= window_s:
                age = max(0.0, now - t)
                if room not in fresh or age < fresh[room]['age']:
                    fresh[room] = {'age': age, 'entity': ent, 'how': 'on' if state == 'on' else 'off'}
            elif state == 'on':
                stale.setdefault(room, ent)
    return {'fresh': fresh, 'stale': {r: e for r, e in stale.items() if r not in fresh}}


def home_state(states, person, switches=None):
    s = (states.get((switches or {}).get(person, SWITCH % person)) or {}).get('state')
    if s == 'on':
        return True
    if s == 'off':
        return False
    return None


def on_edge(state, now):
    """Sighting time of a sensor that is 'on': its rising edge (last_changed), never later. An edge older than the hold time
    (or missing/in the future) means the sensor keeps being retriggered, so it is seen now."""
    lc = _epoch((state or {}).get('last_changed'))
    return lc if lc is not None and 0 <= now - lc <= HOLD_S else now


def motion_ages(states, seen, now, sensors):
    """{room: age_s} for rooms with motion at 'now' or last seen (from DB `seen`: room -> epoch). Unavailable sensors give no signal.
    sensors: {entity: room}; several sensors may share a room."""
    by_room = {}
    for ent, room in sensors.items():
        by_room.setdefault(room, []).append((states.get(ent) or {}).get('state'))
    out = {}
    for room, sts in by_room.items():
        if 'on' in sts:
            out[room] = max(0.0, now - seen[room]) if room in seen else 0.0
        elif 'off' in sts and room in seen:
            out[room] = max(0.0, now - seen[room])
    return out


def wifi_rooms(states, opts, now=None, max_age=None):
    """{person: room} from tracker attributes. Empty when HA does not expose a node (today: it does not)."""
    trackers = pairs(opts.get('wifi_trackers'))
    attrs = [a for a in (opts.get('wifi_node_attributes') or []) if a] or list(DEFAULT_NODE_ATTRS)
    node_rooms = {slug(k): croom(v) for k, v in pairs(opts.get('node_rooms')).items()}
    out = {}
    for person, ent in trackers.items():
        st = states.get(ent) or {}
        if st.get('state') != 'home':
            continue
        if now is not None:
            observed = _epoch(st.get('last_updated') or st.get('last_changed'))
            if observed is None or observed > now + 60 or now - observed > max_age:
                continue
        a = st.get('attributes') or {}
        for k in attrs:
            node = a.get(k)
            if node:
                room = node_rooms.get(slug(node))
                if room:
                    out[person.lower()] = room
                    break
    return out


def person_room_signals(states, opts, now, max_age, people=None):
    """Optional person-linked room entity. Stale, conflicting and invalid reports are ignored."""
    candidates = {}
    for person, entity in pairs(opts.get('person_room_entities')).items():
        person = person.lower()
        state = states.get(entity) or {}
        room = croom(state.get('state') or '')
        updated = _epoch(state.get('last_updated') or state.get('last_changed'))
        if person in (people if people is not None else PEOPLE) and room and updated is not None and -60 <= now - updated <= max_age:
            candidates[person] = (room, max(0, now - updated))
    return candidates


def norm_bssid(value):
    """'AA:BB:CC:0:0:1' -> 'aa:bb:cc:00:00:01' (each hex group to 2 digits); None when it is not a 6-group address."""
    parts = str(value or '').strip().lower().replace('-', ':').split(':')
    if len(parts) != 6:
        return None
    out = []
    for p in parts:
        if not 1 <= len(p) <= 2 or any(c not in '0123456789abcdef' for c in p):
            return None
        out.append(p.zfill(2))
    return ':'.join(out)


def bssid_signals(states, opts, now, people=None, max_age=WIFI_NODE_MAX_S):
    """{person: (room, age_s)} from a phone sensor whose STATE is the connected Wi-Fi node address.
    Timed from last_changed (the phone reports only on change). Unmapped, unknown, unavailable or empty = no signal."""
    node_rooms = {}
    for addr, room in pairs(opts.get('bssid_rooms')).items():
        a, r = norm_bssid(addr), croom(room)
        if a and r:
            node_rooms[a] = r
    out = {}
    for person, entity in pairs(opts.get('person_bssid_entities')).items():
        person, st = person.lower(), states.get(entity) or {}
        room = node_rooms.get(norm_bssid(st.get('state')))
        changed = _epoch(st.get('last_changed'))
        if person in (people if people is not None else PEOPLE) and room and changed is not None and -60 <= now - changed <= max_age:
            out[person] = (room, max(0, now - changed))
    return out


def ibeacon_signals(states, opts, now, max_age, people=None):
    """Map a person's beacon distance sensor's reporting receiver to a room, if close and recent."""
    receivers = {slug(source): croom(room) for source, room in pairs(opts.get('ibeacon_receivers')).items()}
    try:
        limit = float(opts.get('ibeacon_max_distance_m', 3.0))
        if not math.isfinite(limit) or limit <= 0:
            return {}
    except (ValueError, TypeError):
        return {}
    result = {}
    for person, entity in pairs(opts.get('ibeacon_sensors')).items():
        person, st = person.lower(), states.get(entity) or {}
        try:
            distance = float(st.get('state'))
        except (TypeError, ValueError):
            continue
        source = (st.get('attributes') or {}).get('source')
        room = receivers.get(slug(source)) if source else None
        updated = _epoch(st.get('last_reported') or st.get('last_updated') or st.get('last_changed'))
        if person in (people if people is not None else PEOPLE) and room and math.isfinite(distance) and 0 <= distance <= limit and updated is not None and -60 <= now - updated <= max_age:
            result[person] = (room, max(0, now - updated))
    return result


def room_context(states, opts):
    """Optional playing media is context, never proof of presence or identity."""
    result = []
    for room, entity in pairs(opts.get('room_context_entities')).items():
        room = croom(room)
        if room and (states.get(entity) or {}).get('state') == 'playing':
            result.append({'room': room, 'detail': 'Media playing; this does not establish who is there or whether anyone is present.'})
    return result




def adjacency(opts):
    adj = {}
    for item in opts.get('room_links', []) or []:
        if isinstance(item, str) and '=' in item:
            a, b = (croom(x) for x in item.split('=', 1))
            if a and b and a != b:
                adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
    return adj



OPTION_ROOM_KEYS = (('room_motion_entities', 'key'), ('room_tv_entities', 'key'), ('room_hint_entities', 'key'), ('room_context_entities', 'key'),
                    ('room_person_rules', 'key'), ('bssid_rooms', 'value'), ('bssid_firm_people', 'key'), ('node_rooms', 'value'),
                    ('ibeacon_receivers', 'value'), ('wifi_reach', 'both'), ('room_links', 'both'), ('training_extra_links', 'both'))


def option_room_names(opts):
    """[(option, raw room name as slug)] for every room name the options use. Light entries are 'room=light.x'."""
    out = []
    for opt, where in OPTION_ROOM_KEYS:
        for item in opts.get(opt) or []:
            if not isinstance(item, str) or '=' not in item:
                continue
            a, b = item.split('=', 1)
            for part, use in ((a, where in ('key', 'both')), (b, where in ('value', 'both'))):
                name = valid_room(part)
                if use and name:
                    out.append((opt, name))
    for item in opts.get('room_light_entities') or []:
        if isinstance(item, str) and '=' in item and valid_room(item.split('=', 1)[0]):
            out.append(('room_light_entities', valid_room(item.split('=', 1)[0])))
    return out


class Engine:
    def __init__(self, db, ha, opts, clock=None, log=lambda *a: None):
        self.db, self.ha, self.opts, self.log = db, ha, opts, log
        self.clock = clock or (lambda: datetime.now(timezone.utc).timestamp())
        self.lock = threading.RLock()
        self.last = {}
        self.started = self.clock()
        self.light_mem = {}
        self.active_rooms = set()
        self.extra = {}      # person -> {room: log bonus} evidence that weighs the belief (last run)
        self.belief = {}     # person -> {'p': {room: prob}, 'since', 'mode', 'moved_at', 'at'}: the forward filter's memory (persisted)
        self.ble = {}        # person -> {'post': {room: prob}, 'calibrated': bool} signal-model posterior (last run)
        self.last_stay = {}  # person -> (room, since): last normal (not pathway) room the belief put them in
        self.held_cur = {}   # person -> {'room', 'share', 'at'} while the signal model wants a room the belief rules out
        self.unassigned = [] # recent motion nobody could have made: [{'at', 'room'}]
        self.last_event = None
        self._homes = {}
        self.saved = {}
        self.health = {}
        self.health_at = -1e9
        configured = pairs(opts.get('people'))
        self.switches = {slug(name): entity for name, entity in configured.items()
                         if valid_room(name) and entity.startswith(('switch.', 'binary_sensor.', 'input_boolean.'))}
        if not opts.get('people'):
            # Existing installations already have answer history. Recover the
            # previous names locally without shipping any household identifiers.
            existing = [row[0] for row in db.query('SELECT DISTINCT person FROM answers')]
            self.switches = {name: SWITCH % name for name in existing if name and valid_room(name) == name}
            if not self.switches:
                self.switches = {name: SWITCH % name for name in PEOPLE}
        self.people = tuple(self.switches)
        self.training = training.Training(db, ha, opts, log=log, clock=self.clock)
        self.training.view = self._training_view
        self.aliases = dict(DEFAULT_ALIASES)
        for a, b in pairs(opts.get('room_aliases')).items():
            if valid_room(a) and valid_room(b):
                self.aliases[valid_room(a)] = valid_room(b)
        _CANON[0] = self.canon
        self._refresh_rooms()
        self._load_beliefs()
        self.check_health(self.clock())
        for item in self.health.get('unknown_rooms', []):
            log('unknown room name %s in option %s (not on the house plan)' % (item['name'], item['option']))

    # ---------------------------------------------------------------- room vocabulary
    def disp(self, room):
        """Display name of a room: the house map's unique name ('Bathroom (First floor)') when the map has one, else the id spaced out."""
        try:
            name = ((self.training.housemap() or {}).get('rooms') or {}).get(room)
        except Exception:
            name = None
        return name if name and name != room else nice(room or '')

    def known_rooms(self):
        hm = self.training.housemap()
        return set(hm['rooms']) if hm else set()

    def canon(self, room):
        """Plan id for a room name: the name itself when the plan knows it, else its alias when the plan knows that, else as given."""
        known = self.known_rooms()
        if known and room not in known:
            alias = self.aliases.get(room)
            if alias in known:
                return alias
        return room

    def _refresh_rooms(self):
        _CANON[0] = self.canon
        previous = {room: entity for room, entity in self.db.query('SELECT room, entity FROM motion') if valid_room(room) and isinstance(entity, str)}
        self.sensors = motion_sensors(self.opts, previous)    # entity -> room
        self.rooms = {}
        for entity, room in self.sensors.items():
            self.rooms.setdefault(room, entity)
        self.training.motion = dict(self.sensors)
        self.training.fallback_rooms = list(self.rooms)
        self.training.links = adjacency(self.opts)

    def check_health(self, now):
        """Config health: room names in the options the plan does not know, what was aliased, rooms with no training, silent boards,
        people without a tracked device, calibration. Cheap enough to run every few minutes."""
        known = self.known_rooms()
        names = option_room_names(self.opts)
        unknown, aliased, seen = [], [], set()
        for opt, raw in names:
            c = self.canon(raw)
            if known and c not in known and (opt, raw) not in seen:
                unknown.append({'option': opt, 'name': raw})
            if c != raw and (raw, c) not in seen:
                aliased.append({'from': raw, 'to': c})
            seen.update({(opt, raw), (raw, c)})
        for entity, room in self.sensors.items():
            if known and room not in known and ('room_motion_entities', room) not in seen:
                unknown.append({'option': 'room_motion_entities', 'name': room})
        cal = self.training.calibration()
        self.health = {
            'checked_at': now, 'map_ok': bool(known), 'plan_error': '' if known else (self.training._map_err or 'No house map'),
            'unknown_rooms': unknown, 'aliased': aliased,
            'untrained_rooms': self.training.untrained_rooms(), 'silent_boards': self.training.silent_boards(),
            'people_without_device': [p for p in self.people if p not in self.training.person_devices],
            'calibration': {k: cal.get(k) for k in ('calibrated', 'temperature', 'windows', 'accuracy', 'per_room', 'reliability')},
        }
        self.health['missed_sensors'] = self._missed_counts(now)
        self.health['ok'] = bool(known) and not unknown
        self.health_at = now
        return self.health

    # ---------------------------------------------------------------- persistence
    def _load_beliefs(self):
        now = self.clock()
        rooms = set(self.training.rooms())
        for person, at, since, mode, moved_at, last_event, blob in self.db.query('SELECT person, at, since, mode, moved_at, last_event, belief FROM belief'):
            if person == '*':
                self.last_event = last_event
                continue
            if person not in self.people or now - at > BELIEF_MAX_AGE_S:
                continue
            try:
                p = {}
                for r, v in json.loads(blob).items():
                    if self.canon(r) in rooms and float(v) > 0:
                        p[self.canon(r)] = p.get(self.canon(r), 0.0) + float(v)
                p = tracker.normalize(p)
            except (ValueError, TypeError, AttributeError):
                continue
            if p:
                self.belief[person] = {'p': p, 'since': since or at, 'mode': 'restored', 'moved_at': moved_at or 0.0, 'at': now}
                self.saved[person] = json.dumps(p, sort_keys=True)

    def _save(self, now, persons):
        for person in persons:
            b = self.belief.get(person)
            if b is None:
                if person in self.saved:
                    self.db.execute('DELETE FROM belief WHERE person=?', (person,))
                    self.saved.pop(person, None)
                continue
            blob = json.dumps({r: round(v, 5) for r, v in b['p'].items() if v >= 1e-4}, sort_keys=True)
            if self.saved.get(person) != blob:
                self.db.execute('INSERT OR REPLACE INTO belief(person, at, since, mode, moved_at, last_event, belief) VALUES(?,?,?,?,?,?,?)',
                                (person, now, b['since'], b['mode'], b['moved_at'], self.last_event, blob))
                self.saved[person] = blob
            else:
                self.db.execute('UPDATE belief SET at=? WHERE person=?', (now, person))
        self.db.execute('INSERT OR REPLACE INTO belief(person, at, last_event, belief) VALUES(?,?,?,?)', ('*', now, self.last_event, '{}'))

    def _trail(self, at, person, kind, room, from_room, detail):
        self.db.execute('INSERT INTO trail(at, person, kind, room, from_room, detail) VALUES(?,?,?,?,?,?)', (at, person, kind, room, from_room, detail))

    def trail(self, person, limit=12):
        return [{'at': r[0], 'kind': r[1], 'room': r[2], 'from': r[3], 'detail': r[4]} for r in
                self.db.query('SELECT at, kind, room, from_room, detail FROM trail WHERE person=? ORDER BY at DESC, id DESC LIMIT ?', (person, int(limit)))]

    def held_count(self, person, now):
        return self.db.query("SELECT COUNT(*) FROM trail WHERE person=? AND kind='held' AND at>?", (person, now - 86400))[0][0]

    # ---------------------------------------------------------------- timing helpers
    def window_s(self):
        return int(self.opts.get('window_min', 10)) * 60

    def stale(self):
        if not self.last:
            return True
        return self.clock() - self.last.get('at', 0) > max(90, int(self.opts.get('interval_s', 30)) * 3)

    def timeline(self, limit=80):
        return [{'room': r[0], 'at': r[1], 'source': r[2]} for r in
                self.db.query('SELECT room, at, source FROM motion_events ORDER BY at DESC, id DESC LIMIT ?', (int(limit),))]

    # ---------------------------------------------------------------- the tick
    def run_once(self):
        with self.lock:
            return self._run_once()

    def _run_once(self):
        now = self.clock()
        states = {s['entity_id']: s for s in (self.ha.get('states') or []) if isinstance(s, dict) and 'entity_id' in s}
        self._refresh_rooms()
        active_now = set()
        tr = self.training
        if not (tr.last_sample and now - tr.last_sample[0] < 15):   # the logger thread normally does this every 5 s
            tr.sample_states(list(states.values()), now, rssi=False)
        known_seen = dict(self.db.query('SELECT room, seen_at FROM motion'))
        for ent, room in self.sensors.items():
            if (states.get(ent) or {}).get('state') == 'on':
                edge = on_edge(states[ent], now)  # the rising edge is the sighting; the later off edge never is
                if room not in active_now and room not in self.active_rooms and not self.db.query('SELECT 1 FROM motion_events WHERE room=? AND ABS(at-?)<1 LIMIT 1', (room, edge)) and not self._same_period(ent, room, states[ent], edge, now):
                    self.db.execute('INSERT INTO motion_events(room,at,source) VALUES(?,?,?)', (room, edge, 'observed'))
                active_now.add(room)
                self.db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?) ON CONFLICT(room) DO UPDATE SET seen_at=MAX(seen_at,excluded.seen_at)', (room, edge, ent))
        for ent, room in self.sensors.items():
            if room in active_now or (states.get(ent) or {}).get('state') != 'off':
                continue
            # Off just now: a short pulse may have fallen between two polls. Ask the history when the latest 'on' period began
            # (its rising edge; the off edge is not a sighting, and a bare last_changed is no motion time after a restart).
            lc = _epoch(states[ent].get('last_changed'))
            known = max(known_seen.get(room, 0), dict(self.db.query('SELECT room, seen_at FROM motion')).get(room, 0))
            if lc and now - lc <= self.window_s() and lc > known:
                start = self._last_on_start(ent, now)
                if start and start > known:
                    self.db.execute('INSERT INTO motion_events(room,at,source) VALUES(?,?,?)', (room, start, 'recovered'))
                    self.db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?) ON CONFLICT(room) DO UPDATE SET seen_at=MAX(seen_at,excluded.seen_at)', (room, start, ent))
        self.active_rooms = active_now
        self.db.execute('DELETE FROM motion_events WHERE at<?', (now - 86400,))
        self.db.execute('DELETE FROM trail WHERE at<?', (now - TRAIL_KEEP_S,))
        seen = {r: t for r, t in self.db.query('SELECT room, seen_at FROM motion')}
        motion = motion_ages(states, seen, now, self.sensors)   # sensors only: a TV or a light is NOT motion
        tvs = tv_entities(self.opts)
        tv_awake = {room for room, ent in tvs.items() if (states.get(ent) or {}).get('state') in TV_ON}
        lights = light_signals(states, self.opts, now, self.window_s(), self.started, self.light_mem)
        wifi = wifi_rooms(states, self.opts, now, self.window_s())
        available = bool(wifi)
        trackers = {k.lower(): v for k, v in pairs(self.opts.get('wifi_trackers')).items()}
        wifi_ages = {person: max(0, now - _epoch((states.get(trackers.get(person)) or {}).get('last_updated') or (states.get(trackers.get(person)) or {}).get('last_changed'))) for person in wifi}
        linked = person_room_signals(states, self.opts, now, self.window_s(), self.people)
        signals, ages = dict(wifi), dict(wifi_ages)
        kinds = {p: 'wifi' for p in wifi}
        conflicts = []
        beacon = ibeacon_signals(states, self.opts, now, self.window_s(), self.people)
        node = bssid_signals(states, self.opts, now, self.people)
        for kind, observations in (('linked_device', linked), ('ibeacon', beacon)):
            for person, (room, age) in observations.items():
                if person in conflicts:
                    continue
                if person in signals and signals[person] != room:
                    conflicts.append(person)
                    del signals[person]; del ages[person]; del kinds[person]
                else:
                    signals[person], ages[person], kinds[person] = room, age, kind
        # A Wi-Fi node address is sticky and can lag: it only fills in when no fresher kind of report exists, and it never conflicts.
        for person, (room, age) in node.items():
            if person not in signals and person not in conflicts:
                signals[person], ages[person], kinds[person] = room, age, 'wifi_node'
        available = available or bool(node)

        homes = {p: home_state(states, p, self.switches) for p in self.people}
        firm = firm_people(self.opts)
        hints = set(tv_awake)
        for r, ent in pairs(self.opts.get('room_hint_entities')).items():   # fire switch, speaker: a sign of use
            r, hs = croom(r), states.get(ent) or {}
            lc = _epoch(hs.get('last_changed'))
            if r and (hs.get('state') in ('on', 'playing') or (hs.get('state') in ('paused', 'idle') and lc is not None and now - lc <= 1800)):
                hints.add(r)
        presence = hints | set(lights['fresh'])   # Presence: rooms in use. A reason to STAY, never movement.
        self.extra = {p: self._bonuses(p, now, signals, ages, kinds, conflicts, firm, lights, hints) for p in self.people}

        self._homes = homes
        self._track(now, homes, signals, kinds, conflicts, presence, active_now)
        people = {}
        for p in self.people:
            people[p] = self._answer(p, homes[p], now, signals, ages, kinds, conflicts, motion, lights, presence, hints, tv_awake)
        self._log_changes(now, people)
        self._save(now, self.people)
        if now - self.health_at >= HEALTH_EVERY_S:
            self.check_health(now)
        activity = [{'room': r, 'age_s': int(a), 'active': r in active_now} for r, a in sorted(motion.items(), key=lambda x: x[1]) if a <= self.window_s()]
        in_use = [{'room': r, 'what': ', '.join(w for w, on in (('TV or media on', r in tv_awake), ('hint on', r in hints - tv_awake), ('light switched', r in lights['fresh'])) if on)}
                  for r in sorted(presence)]
        by_room = {}
        for ent, room in self.sensors.items():
            by_room.setdefault(room, []).append((states.get(ent) or {}).get('state'))
        unavailable = [room for room, sts in by_room.items() if not any(s in ('on', 'off') for s in sts)]
        notes = ([] if self.people else ['Configure household members in the add-on settings.']) + ([] if available else ['No recent usable Wi-Fi node reports.'])
        if self.health.get('unknown_rooms'):
            notes.append('Room names the house plan does not know: %s.' % ', '.join(sorted({u['name'] for u in self.health['unknown_rooms']})))
        if not self.health.get('map_ok'):
            notes.append('House plan not readable: %s' % self.health.get('plan_error'))
        self.last = {'at': now, 'version': VERSION, 'window_min': self.window_s() // 60, 'wifi_available': available, 'notes': notes,
                     'unavailable_rooms': unavailable, 'activity': activity, 'presence': in_use, 'context': room_context(states, self.opts),
                     'timeline': self.timeline(), 'config_health': self.health, 'missed_sensors': self._missed_counts(now), 'unassigned': list(self.unassigned[-5:]), 'people': people}
        return self.last

    def _bonuses(self, person, now, signals, ages, kinds, conflicts, firm, lights, hints):
        """Other evidence as {room: log bonus}. They weigh the rooms a person's belief allows; they never add a room."""
        extra = {}
        if person in signals and person not in conflicts:
            room, kind_, age = signals[person], kinds.get(person), ages.get(person, 0)
            span = WIFI_NODE_MAX_S if kind_ == 'wifi_node' else max(1, self.window_s())
            w = EVIDENCE_W.get(kind_, 1.0) * max(0.25, 1 - age / span)
            if kind_ == 'wifi_node' and firm.get(room) and person not in firm[room]:
                w *= NODE_OTHER_W
            extra[room] = extra.get(room, 0.0) + w
            for other in wifi_reach(self.opts).get(room, ()):   # a node that also covers neighbouring rooms
                extra[other] = extra.get(other, 0.0) + w * 0.5
        for room, f in lights['fresh'].items():
            extra[room] = extra.get(room, 0.0) + LIGHT_W * max(0.25, 1 - f['age'] / max(1, self.window_s()))
        for room in lights['stale']:
            extra[room] = extra.get(room, 0.0) + LIGHT_STALE_W
        for room in hints:
            extra[room] = extra.get(room, 0.0) + TV_W
        return extra

    def extra_for(self, person):
        return dict(self.extra.get(person, {}))

    # ---------------------------------------------------------------- forward filter
    def _ble_for(self, person, now):
        scores, seen = self.training.ble_scores(person, now)
        if not scores:
            return None
        cal = self.training.calibration()
        trained = set(training.trained_rooms(self.training.model(), list(scores)))
        if not trained:
            return None    # nothing trained: the signal says nothing about any room
        # Rooms with no training data are left out: they have no likelihood to compare, so the signal neither favours nor excludes them.
        return {'post': tracker.softmax({r: v for r, v in scores.items() if r in trained}, cal['temperature']),
                'calibrated': bool(cal['calibrated']), 'untrained': set(scores) - trained}

    @staticmethod
    def _seed_near(post, adj, sensed):
        """Trained rooms next to the signal model's top room (through rooms with no sensor): an untrained room would get a fixed 0.5 signal factor and could overtake the top room, so it gets nothing. For the capped model-only seed."""
        r = tracker.top(post)[0]
        return sorted(x for x in tracker.reach_set(r, adj, sensed) if x in post) if r else []

    def _track(self, now, homes, signals, kinds, conflicts, presence, active_now):
        rooms = self.training.rooms()
        room_set = set(rooms)
        if not rooms:
            return
        adj = self.training.adj()
        sensed = set(self.rooms)
        self.ble = {}
        for p in self.people:
            if homes[p] is not True:
                self.belief.pop(p, None)
                self.held_cur.pop(p, None)
                continue
            b = self.belief.get(p)
            if b is not None:
                b['p'] = tracker.normalize({r: v for r, v in b['p'].items() if r in room_set})
                if not b['p']:
                    b = self.belief.pop(p)
                    b = None
            ble = self._ble_for(p, now)
            if ble:
                self.ble[p] = ble
            if b is None:
                self.belief[p] = b = {'p': tracker.uniform(rooms), 'since': now, 'mode': 'unknown', 'moved_at': 0.0, 'at': now}
            if b['mode'] == 'unknown':   # nothing placed this person yet: the first usable report seeds the belief
                if ble:
                    b.update(p=tracker.seed_from_ble(ble['post'], self._seed_near(ble['post'], adj, sensed)), mode='ble_seed', since=now)
                    self._trail(now, p, 'seeded', tracker.top(b['p'])[0], None, 'from the signal model only (no earlier belief)')
                elif p in signals and p not in conflicts and signals[p] in room_set:
                    r = signals[p]
                    rest = [x for x in rooms if x != r]
                    b.update(p=tracker.normalize(dict({r: SEED_SIGNAL}, **{x: (1 - SEED_SIGNAL) / len(rest) for x in rest})), mode='signal_seed', since=now)
                    self._trail(now, p, 'seeded', r, None, 'from a %s report (no earlier belief)' % kinds.get(p, 'person-linked'))
        # events: real rising edges, in time order, one event -> one person
        self._remember_stay(self.pathway_set())
        events = self._new_events(now)
        if events:
            self._process_events(events, homes, adj, sensed, room_set)
        self._settle(now, adj, self.pathway_set())
        for p in self.people:
            b = self.belief.get(p)
            if b is not None:
                dt = min(300.0, max(0.0, now - b['at']))
                b['p'] = tracker.leak(b['p'], adj, sensed, active_now, presence, tracker.LEAK * dt / 30.0)
                b['at'] = now

    def _same_period(self, ent, room, state, edge, now):
        """True when this 'on' sensor only has a made-up sighting time (no usable rising edge: stale last_changed, a clock skew or a
        sensor held on) and its on-period already produced an event. One on-period is one rising edge: without this guard such a sensor
        was recorded again on every tick (2.0.1: a living room entry repeating every ~30 s in the unassigned list)."""
        lc = _epoch((state or {}).get('last_changed'))
        if lc is not None and 0 <= now - lc <= HOLD_S:
            return False                      # a genuine, recent rising edge
        since = lc if lc is not None and lc <= now else now - HOLD_S
        return bool(self.db.query('SELECT 1 FROM motion_events WHERE room=? AND at>=? LIMIT 1', (room, since - 1.0)))

    def _new_events(self, now):
        if self.last_event is None:
            floor, cutoff = 0, now - self.window_s()
        else:
            floor, cutoff = self.last_event, None
        rows = self.db.query('SELECT id, room, at FROM motion_events WHERE id > ? ORDER BY at, id', (floor,))
        if rows:
            self.last_event = max(r[0] for r in rows)
        elif self.last_event is None:
            self.last_event = 0
        return [(i, self.canon(r), at) for i, r, at in rows if cutoff is None or at >= cutoff]

    def _edge_between(self, room, since, until):
        return bool(self.db.query('SELECT 1 FROM motion_events WHERE room=? AND at>? AND at<=? LIMIT 1', (room, since + 0.5, until)))

    def _momentum_s(self):
        try:
            return min(1800.0, max(30.0, float(self.opts.get('momentum_window_s', MOMENTUM_WINDOW_S))))
        except (TypeError, ValueError):
            return float(MOMENTUM_WINDOW_S)

    def _momentum(self, person, room, at, adj):
        """True when the person's last accepted movement edge (moved / deduced; not a model-only seed or a hand correction) put them in
        this room or one next to it within the momentum window: they are walking on. -> the room they walk on from, or None."""
        b = self.belief.get(person)
        if not b or b.get('mode') == 'corrected' or b.get('moved_at', 0) <= 0:
            return None
        gap = at - b['moved_at']
        if not (0 <= gap <= self._momentum_s()):
            return None
        here, share = tracker.top(b['p'])
        if here is None or share < 0.5 or not (here == room or here in adj.get(room, ())):
            return None
        return here

    def pathway_set(self):
        """Plan ids of the pathway rooms (option `pathway_rooms`; default hall, foyer, both landing halves, top floor hallway)."""
        raw = self.opts.get('pathway_rooms')
        names = PATHWAY_ROOMS if raw is None else raw
        return {r for r in (croom(n) for n in names if isinstance(n, str)) if r}

    def _pathway_s(self):
        try:
            return float(min(600, max(10, int(self.opts.get('pathway_timeout_s', PATHWAY_S)))))
        except (TypeError, ValueError):
            return float(PATHWAY_S)

    def _remember_stay(self, pathway):
        for p in self.people:
            b = self.belief.get(p)
            if b is not None:
                room, share = tracker.top(b['p'])
                if room is not None and room not in pathway and share >= 0.5:
                    self.last_stay[p] = (room, b['since'])

    def _settle(self, now, adj, pathway):
        """2.0.5: a pathway room is a short hold. A person whose belief still sits in pathway rooms `pathway_timeout_s` after their last
        movement edge (and with no newer sensor) has gone on somewhere no sensor saw: that mass goes back to the room they were last in
        (when it is within reach), else to the nearest normal rooms, weighted by the signal model when there is one."""
        for p in self.people:
            b = self.belief.get(p)
            if b is None:
                continue
            top_room = tracker.top(b['p'])[0]
            m = tracker.mass(b['p'], pathway)
            ref = b['moved_at'] or b['since']
            if m < tracker.REACH_MIN or now - ref < self._pathway_s():
                continue
            old = top_room
            stay = self.last_stay.get(p)
            ble = self.ble.get(p)
            new = {r: v for r, v in b['p'].items() if r not in pathway}
            since = None
            for r, v in b['p'].items():
                if r not in pathway or v <= 0:
                    continue
                dist, level, found = {r: 0}, [r], {}
                while level and not found:
                    nxt = []
                    for x in level:
                        for n in adj.get(x, ()):
                            if n not in dist:
                                dist[n] = dist[x] + 1
                                nxt.append(n)
                                if n not in pathway:
                                    found[n] = dist[n]
                    level = nxt
                if stay and stay[0] in dist and stay[0] not in pathway and dist[stay[0]] <= tracker.MAX_HOPS:
                    dest = {stay[0]: 1.0}
                    since = stay[1] - 1.0
                elif found:
                    w = {n: (max(0.05, ble['post'].get(n, 0.0)) if ble else 1.0) for n in found}
                    z = sum(w.values())
                    dest = {n: x / z for n, x in w.items()}
                else:
                    dest = {}
                if not dest:
                    new[r] = new.get(r, 0.0) + v     # nowhere to go: stay as believed
                    continue
                for n, x in dest.items():
                    new[n] = new.get(n, 0.0) + v * x
            b['p'] = tracker.normalize(new)
            b['since'] = since if since is not None else now
            room = tracker.top(b['p'])[0]
            if room != old:
                self._trail(now, p, 'settled', room, old, 'no sensor after the %s for %d s: a pathway room is not a place to stay, so back to the %s' % (
                    self.disp(old or ''), round(now - ref), self.disp(room or '')))

    def _jitter_s(self):
        try:
            return float(min(10, max(1, int(self.opts.get('edge_jitter_s', EDGE_JITTER_S)))))
        except (TypeError, ValueError):
            return float(EDGE_JITTER_S)

    def _chain_order(self, group, at_home, adj, sensed):
        """group: events (eid, room, at) whose times are within the jitter of each other, in report order. -> (events in path order, person)
        when exactly ONE person at home (believed in a room, 50%+) could have walked them as one path of adjacent rooms (nearest first, each
        room next to the one before, no two at the same distance); the original times are handed out in path order. Otherwise (group, None)."""
        rooms = []
        for _e, r, _a in group:
            if r not in rooms:
                rooms.append(r)
        if len(rooms) < 2:
            return group, None
        fits = {}
        for p in at_home:
            a, share = tracker.top(self.belief[p]['p'])
            if a is None or share < 0.5:
                continue
            dist = {}
            for r in rooms:
                path = a == r and [a] or self._path(a, r, adj)
                if path is None:
                    break
                dist[r] = len(path) - 1
            else:
                order = sorted(rooms, key=lambda r: (dist[r], r))
                if len({dist[r] for r in rooms}) == len(rooms) and all(order[i + 1] in adj.get(order[i], ()) for i in range(len(order) - 1)) \
                        and a in tracker.reach_set(order[0], adj, sensed):
                    fits[p] = order
        if len(fits) != 1:                    # nobody, or several who could (two people): keep the report order and the 2 s rule
            return group, None
        who, order = next(iter(fits.items()))
        times = sorted(a for _e, _r, a in group)
        out, i = [], 0
        for r in order:
            for e, rr, _a in sorted(group, key=lambda x: x[2]):
                if rr == r:
                    out.append((e, r, times[i]))
                    i += 1
        return out, who

    def _groups(self, events, room_set):
        """Events in report order -> lists of events each within the jitter of the one before."""
        out, jit = [], self._jitter_s()
        for ev in events:
            if ev[1] not in room_set:
                continue
            if out and ev[2] - out[-1][-1][2] < jit:
                out[-1].append(ev)
            else:
                out.append([ev])
        return out

    def _ble_near(self, person, room, adj):
        ble = self.ble.get(person)
        if not ble:
            return None
        return sum(ble['post'].get(r, 0.0) for r in {room} | set(adj.get(room, ())))

    def _process_events(self, events, homes, adj, sensed, room_set):
        rules = {croom(r): slug(who) for r, who in pairs(self.opts.get('room_person_rules')).items()}
        at_home = [p for p in self.people if homes[p] is True and p in self.belief]
        def walk():       # a room the plan does not know is skipped: reported by the health check, not guessed
            for group in self._groups(events, room_set):     # ordered lazily: the belief moves as the earlier groups are processed
                grp, chain = self._chain_order(group, at_home, adj, sensed)
                for e, r, a in grp:
                    yield e, r, a, chain
        for _eid, room, at, chain in walk():
            reach = tracker.reach_set(room, adj, sensed)
            cands = {}
            for p in at_home:
                b = self.belief[p]
                here = tracker.top(b['p'])[0] == room
                # Someone sitting in a watched room cannot reach the event without that room's sensor firing on the way out:
                # their mass counts only if the room's sensor is on now or fired after they were placed there.
                m = sum(v for r, v in b['p'].items() if r in reach and (r == room or r not in sensed or r in self.active_rooms or self._edge_between(r, b['since'], at)))
                if m < tracker.REACH_MIN or (not here and p != chain and at < b['moved_at'] + tracker.MIN_HOP_S):
                    continue
                cands[p] = {'reach': m, 'ble': self._ble_near(p, room, adj), 'rule': rules.get(room) == p}
            if chain in cands:
                cands = {chain: cands[chain]}     # the group is one walk along a path: it is that person's
            missed = None
            if not cands:
                cands, missed = self._missed_sensor_cands(room, at, at_home, adj, sensed)
            alone = False
            if not cands and len(at_home) == 1 and all(h is not None for h in homes.values()) and sum(1 for h in homes.values() if h is True) == 1:
                cands, alone = {at_home[0]: {'reach': 1.0, 'ble': None, 'rule': False}}, True
            who, kind, post = tracker.assign(cands)
            walked_on = None
            if who is None and kind == 'ambiguous':      # the signal does not choose: exactly one walker beats the people sitting still
                walkers = {p: self._momentum(p, room, at, adj) for p in cands}
                walkers = {p: r for p, r in walkers.items() if r}
                if len(walkers) == 1:
                    who, kind = next(iter(walkers)), 'moved'
                    walked_on = walkers[who]
            when = datetime.fromtimestamp(at, timezone.utc).strftime('%H:%M:%S')
            if who is None and kind == 'unassigned':
                self.unassigned = (self.unassigned + [{'at': at, 'room': room}])[-20:]
                self._trail(at, '', 'unassigned', room, None, 'motion in the %s at %s UTC: nobody at home could have reached it (guest or pet?)' % (self.disp(room), when))
                continue
            if who is None:       # ambiguous: probabilities sum to one event; nobody is moved outright
                names = ' or '.join('%s (%d%%)' % (p.capitalize(), round(v * 100)) for p, v in sorted(post.items(), key=lambda kv: -kv[1]))
                for p, v in post.items():
                    self._move(p, room, at, v, 'ambiguous', 'motion in the %s at %s UTC could be %s; no clear choice, so it only partly counts' % (self.disp(room), when, names), reach, soft=True)
                continue
            if walked_on:
                detail = 'motion in the %s at %s UTC; followed on from %s (walking chain)' % (self.disp(room), when, self.disp(walked_on))
            elif missed and who in missed:
                detail = MISSED_TAG % nice(missed[who])
            elif alone:
                detail = 'motion in the %s at %s UTC; nobody else is home, so it is theirs' % (self.disp(room), when)
            elif kind == 'deduced':
                detail = 'motion in the %s at %s UTC; no one else at home could have reached it' % (self.disp(room), when)
            else:
                detail = 'motion in the %s at %s UTC; the signal model chose among %s' % (self.disp(room), when, ', '.join('%s %d%%' % (p, round(v * 100)) for p, v in sorted(post.items(), key=lambda kv: -kv[1])))
            self._move(who, room, at, 1.0, 'moved' if (missed and who in missed) else kind, detail, reach, soft=False, everyone=alone)

    def _missed_window_s(self):
        try:
            return max(float(tracker.MIN_HOP_S), float(self.opts.get('missed_sensor_window_s', MISSED_WINDOW_S)))
        except (TypeError, ValueError):
            return float(MISSED_WINDOW_S)

    def _path(self, a, b, adj):
        """Shortest room path a..b (inclusive) over the plan links, or None."""
        prev, level = {a: None}, [a]
        while level and b not in prev:
            nxt = []
            for x in level:
                for n in sorted(adj.get(x, ())):
                    if n not in prev:
                        prev[n] = x
                        nxt.append(n)
            level = nxt
        if b not in prev:
            return None
        out, x = [], b
        while x is not None:
            out.append(x)
            x = prev[x]
        return out[::-1]

    def _missed_sensor_cands(self, room, at, at_home, adj, sensed):
        """Nobody has a normal path to this event. Tolerate ONE silent sensor: a person believed in room A, the shortest path A..room has
        exactly one sensed room between them and it did not fire, and the last edge in A (or their placement there) is within
        the window of this edge (and not under 2 s). -> ({person: cand}, {person: the silent room})."""
        window, found, silent = self._missed_window_s(), {}, {}
        for p in at_home:
            b = self.belief[p]
            a, share = tracker.top(b['p'])
            if a is None or a == room or a not in sensed or share < 0.5:
                continue
            path = self._path(a, room, adj)
            if not path or len(path) < 3:
                continue
            mids = [r for r in path[1:-1] if r in sensed]
            if len(mids) != 1 or any(r in self.active_rooms for r in mids):
                continue
            rows = self.db.query('SELECT MAX(at) FROM motion_events WHERE room=? AND at<=?', (a, at))
            t_a = max([t for t in (rows[0][0] if rows else None, b['since']) if t is not None] or [0.0])
            if not (tracker.MIN_HOP_S <= at - t_a <= window) or at < b['moved_at'] + tracker.MIN_HOP_S:
                continue
            if self._edge_between(mids[0], t_a - 0.5, at):
                continue                      # it did fire: the normal rules apply
            found[p] = {'reach': share, 'ble': self._ble_near(p, room, adj), 'rule': False}
            silent[p] = mids[0]
        if len(found) > 1 and tracker.assign(found)[0] is None:
            return {}, {}                     # several could have done it and nothing separates them: hold, do not guess
        return found, silent

    def _missed_counts(self, now):
        out = {}
        for (detail,) in self.db.query("SELECT detail FROM trail WHERE kind='moved' AND at>? AND detail LIKE 'a sensor on the way (%) did not fire%'", (now - 86400,)):
            m = re.match(r'a sensor on the way \((.*?)\) did not fire', detail or '')
            if m:
                out[m.group(1)] = out.get(m.group(1), 0) + 1
        return out

    def _move(self, person, room, at, weight, kind, detail, reach, soft, everyone=False):
        b = self.belief[person]
        old = tracker.top(b['p'])[0]
        target = {room: 1.0}
        if not soft:
            keep = {r: v * RESIDUAL for r, v in b['p'].items() if r != room}
            target = tracker.normalize(dict(keep, **{room: 1.0}))
        new = {r: weight * target.get(r, 0.0) + (1 - weight) * b['p'].get(r, 0.0) for r in set(target) | set(b['p'])}
        b['p'] = tracker.normalize(new)
        b['mode'] = 'events'
        if not soft:
            b['moved_at'] = at
        if tracker.top(b['p'])[0] != old or kind == 'ambiguous':
            if not soft:
                b['since'] = at
            self._trail(at, person, kind, room, old, detail)

    # ---------------------------------------------------------------- the answer
    def _answer(self, person, home, now, signals, ages, kinds, conflicts, motion, lights, presence, hints, tv_awake):
        name = person.capitalize()
        ev = [{'kind': 'home_switch', 'entity': self.switches[person], 'detail': 'home' if home else ('away' if home is False else 'unknown')}]
        base = {'person': person, 'home': home, 'room': None, 'confidence': 'none', 'evidence': ev, 'age_s': None, 'rooms': [], 'moving': None,
                'basis': 'none', 'calibrated': False, 'has_device': person in self.training.person_devices, 'trail': [], 'held': None, 'pathway': False,
                'held_24h': 0, 'why': []}
        if home is False:
            return dict(base, confidence='certain', text=name + ': away.')
        if home is None:
            return dict(base, text=name + ': home status unknown (the home switch is unavailable).')
        b = self.belief.get(person)
        if b is None:
            return dict(base, text='%s: home, room unknown. No house map or rooms known yet.' % name)
        ble = self.ble.get(person)
        factors = {r: math.exp(min(v, 8.0)) for r, v in self.extra.get(person, {}).items()}
        post = tracker.posterior(b['p'], ble['post'] if ble else None, factors, ble['untrained'] if ble else ())
        pathway = self.pathway_set()
        room, share = tracker.top(post, pathway)
        # Held: the signal model prefers a room the belief rules out (no movement led there). Say so once per episode.
        held = None
        if ble and room is not None:
            want, wp = tracker.top(ble['post'])
            if want != room and want not in pathway and wp >= HELD_MIN and b['p'].get(want, 0.0) < tracker.REACH_MIN:   # nobody is 'held' in a pathway room
                held = {'room': want, 'share': round(wp, 3)}
        cur = self.held_cur.get(person)
        if held and (cur is None or cur['room'] != held['room']):
            self._trail(now, person, 'held', held['room'], room, 'the room model says %s (%d%%) but no movement led there; staying in the %s' % (self.disp(held['room']), round(held['share'] * 100), self.disp(room)))
            self.held_cur[person] = dict(held, at=now)
        elif not held:
            self.held_cur.pop(person, None)
        for room_, a in sorted(motion.items(), key=lambda x: x[1]):
            if a <= self.window_s():
                ev.append({'kind': 'motion', 'room': room_, 'age_s': int(a), 'detail': 'anonymous motion'})
        for room_, f in sorted(lights['fresh'].items(), key=lambda x: x[1]['age']):
            ev.append({'kind': 'light', 'room': room_, 'age_s': int(f['age']), 'detail': 'a room light was switched: a reason to stay, not movement'})
        for room_ in sorted(presence):
            if room_ == room:
                ev.append({'kind': 'presence', 'room': room_, 'detail': 'a TV, hint or light is on here: a reason to stay (no motion needed)'})
        if person in conflicts:
            ev.append({'kind': 'conflict', 'detail': 'person-linked room reports disagree; none was used'})
        elif person in signals:
            ev.append({'kind': kinds.get(person), 'room': signals[person], 'age_s': int(ages.get(person, 0)), 'detail': 'used as evidence for this room'})
        trail = self.trail(person)
        held_24h = self.held_count(person, now)
        why = self._why(person, room, held, trail, ble, signals, conflicts, presence)
        trail = [dict(t, pathway=t['room'] in pathway) for t in trail]
        base = dict(base, pathway=room in pathway, evidence=ev, trail=trail, held=held, held_24h=held_24h, why=why)
        if room is None or share < MIN_SHARE:
            reason = 'No movement or device has placed this person yet.' if b['mode'] == 'unknown' else 'The evidence is spread over several rooms.'
            return dict(base, text='%s: home, room unknown. %s' % (name, reason), rooms=[{'room': r, 'p': round(p, 3)} for r, p in sorted(post.items(), key=lambda kv: -kv[1])[:5] if p >= 0.02])
        cal = bool(ble and ble['calibrated'])
        strong = cal or (b['mode'] == 'events' and self._alone_at_home(person))
        seeded = b['mode'] in ('ble_seed', 'signal_seed') and not held   # placed by the model only: unsure until movement confirms it
        label = 'likely' if share >= CONF_LIKELY and strong and not held and not seeded else 'weak'
        if ble:
            basis = 'held' if held else ('ble_calibrated' if cal else 'ble_uncalibrated')
        else:
            basis = 'motion_only'
        if b['mode'] in ('ble_seed', 'signal_seed') and not held:
            basis = basis + '_seeded'
        tail = (' Held: the room model says the %s, but no movement led there.' % self.disp(held['room'])) if held else ''
        if not self.training.person_devices.get(person):
            how = 'from motion and other reports only; no tracked device for %s' % name
        elif not ble:
            how = 'from motion and other reports only; no signal readings just now'
        elif cal:
            how = '%d%%, room model calibrated on your labels' % round(share * 100)
        else:
            how = 'room model not calibrated yet, so no percentage'
        if b['mode'] in ('ble_seed', 'signal_seed') and not held:
            how += '; placed by the model only since the restart or arrival, no movement seen yet'
        verb = 'most likely' if label == 'likely' else 'probably'
        ages_ = [ages[person]] if person in ages else [0]
        return dict(base, room=room, confidence=label, basis=basis, calibrated=cal, share=share,
                    rooms=[{'room': r, 'p': round(p, 3), 'pathway': r in pathway} for r, p in sorted(post.items(), key=lambda kv: -kv[1]) if p >= 0.02][:6],
                    age_s=int(min(ages_)), text='%s: home, %s in the %s (%s).%s' % (name, verb, self.disp(room), how, tail))

    def _alone_at_home(self, person):
        return all(p == person or self._homes.get(p) is False for p in self.people)

    def _why(self, person, room, held, trail, ble, signals, conflicts, presence):
        out = []
        for t in trail[:4]:
            if t['kind'] in ('moved', 'deduced', 'corrected', 'seeded', 'ambiguous'):
                out.append({'group': 'moved' if t['kind'] in ('moved', 'corrected', 'seeded') else t['kind'], 'at': t['at'], 'text': t['detail']})
        if held:
            out.append({'group': 'held', 'at': None, 'text': 'The room model says the %s (%d%%), but no motion led there from the %s, so %s stays in the %s.' % (
                self.disp(held['room']), round(held['share'] * 100), self.disp(room or ''), person.capitalize(), self.disp(room or ''))})
        if ble:
            rank = sorted(ble['post'].items(), key=lambda kv: -kv[1])[:3]
            out.append({'group': 'evidence', 'at': None, 'text': 'Signal ranking: ' + ', '.join('%s %d%%' % (self.disp(r), round(p * 100)) for r, p in rank) + ('' if ble['calibrated'] else ' (not calibrated)') + '.'})
        elif person in self.training.person_devices:
            out.append({'group': 'evidence', 'at': None, 'text': 'No signal readings in the last minute.'})
        else:
            out.append({'group': 'evidence', 'at': None, 'text': 'No tracked device for this person: the answer comes from motion (deduced by who else could have reached it) and other reports only.'})
        if room in presence:
            out.append({'group': 'evidence', 'at': None, 'text': 'A TV, hint or light in the %s says it is in use: a reason to stay put.' % self.disp(room)})
        return out

    # ---------------------------------------------------------------- corrections and views
    def correct(self, person, room):
        """'Not here': the person says where they really are. Saves a training label (when they have a tracked device), puts the
        belief in that room and clears any held move."""
        person = slug(person)
        with self.lock:
            if person not in self.people:
                raise ValueError('unknown person')
            room = self.canon(valid_room(room) or '')
            if room not in set(self.training.rooms()):
                raise ValueError('unknown room')
            now = self.clock()
            labelled = False
            if person in self.training.person_devices:
                self.training.add_label(person, room, 'correction')
                labelled = True
            old = tracker.top(self.belief.get(person, {}).get('p', {}))[0]
            self.belief[person] = {'p': {room: 1.0}, 'since': now, 'mode': 'corrected', 'moved_at': now, 'at': now}
            self.held_cur.pop(person, None)
            self._trail(now, person, 'corrected', room, old, 'corrected by hand: really in the %s%s' % (self.disp(room), '; saved as a training label' if labelled else ''))
            self._save(now, [person])
            try:
                self._run_once()      # refresh the answer so the page shows the correction at once
            except Exception as e:
                self.log('refresh after correction failed (%s)' % type(e).__name__)
            return {'ok': True, 'labelled': labelled}

    def _training_view(self, person):
        a = (self.last.get('people') or {}).get(person)
        if not a or a.get('home') is not True:
            return None
        rooms = self.training.rooms()
        names = (self.training.housemap() or {}).get('rooms', {})
        res = {'person': person, 'room': a.get('room'), 'confidence': a.get('share'), 'reason': a.get('text') if not a.get('room') else '',
               'odds': a.get('rooms') or [], 'scores': [{'room': o['room'], 'name': names.get(o['room'], o['room']), 'share': o['p']} for o in (a.get('rooms') or [])[:3]],
               'label': None, 'match': None, 'basis': a.get('basis'), 'calibrated': a.get('calibrated'), 'held': a.get('held')}
        lab = self.training.labels(person, 1)
        if lab:
            lab[0]['age_s'] = round(self.clock() - lab[0]['ts'])
            res['label'] = lab[0]
            if lab[0]['age_s'] <= training.LABEL_FRESH_S and lab[0]['room'] in rooms and a.get('room'):
                res['match'] = lab[0]['room'] == a['room']
        return res

    def _last_on_start(self, ent, now):
        """Epoch when the latest 'on' period that ended inside the window began (its rising edge), or None."""
        try:
            hist = self.ha.history(ent, datetime.fromtimestamp(now - self.window_s(), timezone.utc), datetime.fromtimestamp(now, timezone.utc))
        except Exception as e:
            self.log('history failed for %s (%s)' % (ent, type(e).__name__))
            return None
        end = None
        for i, h in enumerate(hist):
            if h.get('state') == 'on' and i + 1 < len(hist) and hist[i + 1].get('state') == 'off':
                nxt = _epoch(hist[i + 1].get('last_changed'))
                begin = _epoch(h.get('last_changed'))
                if nxt and begin and nxt <= now:
                    end = min(begin, nxt)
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

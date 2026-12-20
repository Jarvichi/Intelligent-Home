"""Read-only household location: home/away from the home switches and the room from ONE predictor (training.py).

The predictor reads BLE signal strength and motion cues; Wi-Fi node, linked-device, iBeacon, light and TV reports
enter it as evidence bonuses. Anonymous motion never identifies a person on its own.
"""
from datetime import datetime, timezone
import math

import training

VERSION = '0.20.0'
MIGRATIONS = [
    (1, 'CREATE TABLE motion(room TEXT PRIMARY KEY, seen_at REAL NOT NULL, entity TEXT)'),
    (2, 'CREATE TABLE answers(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, person TEXT NOT NULL, home INTEGER, room TEXT, confidence TEXT, text TEXT)'),
    (3, 'CREATE TABLE motion_events(id INTEGER PRIMARY KEY AUTOINCREMENT, room TEXT NOT NULL, at REAL NOT NULL, source TEXT NOT NULL)'),
    (4, 'CREATE TABLE story(key TEXT PRIMARY KEY, at REAL NOT NULL, updated_at REAL NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, was TEXT)'),
] + training.MIGRATIONS + [
    (10, 'DROP TABLE IF EXISTS story'),   # the movement story went with the old room logic (0.20.0)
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
# Log-score bonuses these reports add to a room in the predictor (motion cues add +4 inside it).
EVIDENCE_W = {'linked_device': 4.0, 'ibeacon': 3.0, 'wifi': 3.0, 'wifi_node': 2.0}
NODE_OTHER_W = 0.25   # a Wi-Fi node reading for someone who is not 'firm' for that room counts a quarter
LIGHT_W = 1.5         # a light just switched in the room
TV_W = 1.5            # a TV that is awake in the room
LIGHT_STALE_W = 0.5   # a light on for longer than the window
RULE_W = 3.0          # motion in a room an identity rule names for this person
CONF_LIKELY = 0.8     # model share at which the answer says 'likely'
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
            room, who = valid_room(room), who.strip().lower()
            if room and who:
                out.setdefault(room, set()).add(who)
    return out


def valid_room(value):
    room = slug(value)
    return room if room and len(room) <= 64 and room not in ('unknown', 'unavailable', 'none', 'home', 'not_home') else None


def motion_rooms(opts, previous=None):
    result = dict(ROOMS)
    result.update(previous or {})
    for room, entity in pairs(opts.get('room_motion_entities')).items():
        room = valid_room(room)
        if room and entity.startswith('binary_sensor.'):
            result[room] = entity
    return result


def tv_entities(opts):
    """{room: media_player entity} from option room_tv_entities ('room=media_player.x')."""
    out = {}
    for room, ent in pairs(opts.get('room_tv_entities')).items():
        room = valid_room(room)
        if room and ent.startswith('media_player.'):
            out[room] = ent
    return out


def light_entities(opts):
    """{room: [light entities]} from option room_light_entities ('room=light.x'; several per room allowed)."""
    out = {}
    for item in opts.get('room_light_entities') or []:
        if isinstance(item, str) and '=' in item:
            room, ent = item.split('=', 1)
            room, ent = valid_room(room), ent.strip()
            if room and ent.startswith('light.') and ent not in out.setdefault(room, []):
                out[room].append(ent)
    return out


def wifi_reach(opts):
    """{node_room: [rooms it also covers]} from option wifi_reach ('kitchen=bathroom', repeat the node room for several)."""
    out = {}
    for item in opts.get('wifi_reach') or []:
        if isinstance(item, str) and '=' in item:
            node, room = (valid_room(x) for x in item.split('=', 1))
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


def motion_ages(states, seen, now, rooms=None):
    """{room: age_s} for rooms with motion at 'now' or last seen (from DB `seen`: room -> epoch). Unavailable sensors give no signal."""
    out = {}
    for room, ent in (rooms or ROOMS).items():
        st = (states.get(ent) or {}).get('state')
        if st == 'on':
            out[room] = max(0.0, now - seen[room]) if room in seen else 0.0
        elif st == 'off' and room in seen:
            out[room] = max(0.0, now - seen[room])
    return out


def wifi_rooms(states, opts, now=None, max_age=None):
    """{person: room} from tracker attributes. Empty when HA does not expose a node (today: it does not)."""
    trackers = pairs(opts.get('wifi_trackers'))
    attrs = [a for a in (opts.get('wifi_node_attributes') or []) if a] or list(DEFAULT_NODE_ATTRS)
    node_rooms = {slug(k): valid_room(v) for k, v in pairs(opts.get('node_rooms')).items()}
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
        room = valid_room(state.get('state') or '')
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
        a, r = norm_bssid(addr), valid_room(room)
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
    receivers = {slug(source): valid_room(room) for source, room in pairs(opts.get('ibeacon_receivers')).items()}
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
        room = valid_room(room)
        if room and (states.get(entity) or {}).get('state') == 'playing':
            result.append({'room': room, 'detail': 'Media playing; this does not establish who is there or whether anyone is present.'})
    return result




def adjacency(opts):
    adj = {}
    for item in opts.get('room_links', []) or []:
        if isinstance(item, str) and '=' in item:
            a, b = (valid_room(x) for x in item.split('=', 1))
            if a and b and a != b:
                adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
    return adj



class Engine:
    def __init__(self, db, ha, opts, clock=None, log=lambda *a: None):
        self.db, self.ha, self.opts, self.log = db, ha, opts, log
        self.clock = clock or (lambda: datetime.now(timezone.utc).timestamp())
        self.last = {}
        self.started = self.clock()
        self.light_mem = {}
        self.active_rooms = set()
        self.extra = {}      # person -> {room: bonus} evidence passed to the predictor in the last run
        self.placed = {}     # person -> (room, since): where we last put them; a move needs movement evidence (can_move)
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
        previous = {room: entity for room, entity in db.query('SELECT room, entity FROM motion') if valid_room(room) and isinstance(entity, str) and entity.startswith('binary_sensor.')}
        self.rooms = motion_rooms(opts, previous)
        self.training = training.Training(db, ha, opts, log=log, clock=self.clock, motion={e: r for r, e in self.rooms.items()},
                                          fallback_rooms=list(self.rooms), links=adjacency(opts))

    def window_s(self):
        return int(self.opts.get('window_min', 10)) * 60

    def stale(self):
        if not self.last:
            return True
        return self.clock() - self.last.get('at', 0) > max(90, int(self.opts.get('interval_s', 30)) * 3)

    def timeline(self, limit=80):
        return [{'room': r[0], 'at': r[1], 'source': r[2]} for r in
                self.db.query('SELECT room, at, source FROM motion_events ORDER BY at DESC, id DESC LIMIT ?', (int(limit),))]


    def run_once(self):
        now = self.clock()
        states = {s['entity_id']: s for s in (self.ha.get('states') or []) if isinstance(s, dict) and 'entity_id' in s}
        active_now = set()
        rooms = self.rooms
        tr = self.training
        if not (tr.last_sample and now - tr.last_sample[0] < 15):   # the logger thread normally does this every 5 s
            tr.sample_states(list(states.values()), now, rssi=False)
        for room, ent in rooms.items():
            if (states.get(ent) or {}).get('state') == 'on':
                active_now.add(room)
                edge = on_edge(states[ent], now)  # the rising edge is the sighting; the later off edge never is
                if room not in self.active_rooms:
                    self.db.execute('INSERT INTO motion_events(room,at,source) VALUES(?,?,?)', (room, edge, 'observed'))
                self.db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?) ON CONFLICT(room) DO UPDATE SET seen_at=MAX(seen_at,excluded.seen_at)', (room, edge, ent))
            elif (states.get(ent) or {}).get('state') == 'off':
                # Off just now: a short pulse may have fallen between two polls. Ask the history when the latest 'on' period began
                # (its rising edge; the off edge is not a sighting, and a bare last_changed is no motion time after a restart).
                lc = _epoch(states[ent].get('last_changed'))
                known = dict(self.db.query('SELECT room, seen_at FROM motion')).get(room, 0)
                if lc and now - lc <= self.window_s() and lc > known:
                    start = self._last_on_start(ent, now)
                    if start and start > known:
                        self.db.execute('INSERT INTO motion_events(room,at,source) VALUES(?,?,?)', (room, start, 'recovered'))
                        self.db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?) ON CONFLICT(room) DO UPDATE SET seen_at=MAX(seen_at,excluded.seen_at)', (room, start, ent))
        # A TV that is on is a room signal like motion (someone, not who). A TV that is off or offline (WiFi standby) is no signal.
        tvs = tv_entities(self.opts)
        for room, ent in tvs.items():
            if (states.get(ent) or {}).get('state') in TV_ON:
                active_now.add(room)
                if room not in self.active_rooms:
                    self.db.execute('INSERT INTO motion_events(room,at,source) VALUES(?,?,?)', (room, now, 'tv'))
                self.db.execute('INSERT INTO motion(room,seen_at,entity) VALUES(?,?,?) ON CONFLICT(room) DO UPDATE SET seen_at=excluded.seen_at', (room, now, ent))
        self.active_rooms = active_now
        self.db.execute('DELETE FROM motion_events WHERE at<?', (now - 86400,))
        seen = {r: t for r, t in self.db.query('SELECT room, seen_at FROM motion')}
        motion = motion_ages(states, seen, now, rooms)
        rooms = dict(rooms)
        for room, ent in tvs.items():
            rooms.setdefault(room, ent)
            if room in active_now:
                motion[room] = 0.0
            elif room in seen and room not in motion:
                motion[room] = max(0.0, now - seen[room])
        # Room lights: someone switched them (or dimmed them) recently, not who. Weaker than motion; kept in memory only
        # (not in the motion table or the path timeline, so a light never starts or extends a followed route).
        lights = light_signals(states, self.opts, now, self.window_s(), self.started, self.light_mem)
        sensor_motion = dict(motion)
        light_rooms = set()
        for room, f in lights['fresh'].items():
            rooms.setdefault(room, f['entity'])
            if room not in motion or f['age'] < motion[room]:
                motion[room] = f['age']; light_rooms.add(room)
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
        hints = {r for r, ent in tvs.items() if (states.get(ent) or {}).get('state') in TV_ON}
        for r, ent in pairs(self.opts.get('room_hint_entities')).items():   # fire switch, speaker: a sign of use
            r, hs = valid_room(r), states.get(ent) or {}
            lc = _epoch(hs.get('last_changed'))
            if r and (hs.get('state') in ('on', 'playing') or (hs.get('state') in ('paused', 'idle') and lc is not None and now - lc <= 1800)):
                hints.add(r)
        self.extra = {}
        people = {}
        for p in self.people:
            self.extra[p] = self._bonuses(p, now, signals, ages, kinds, conflicts, firm, lights, hints, motion)
            people[p] = self._answer(p, homes[p], now, signals, ages, kinds, conflicts, motion, active_now, lights, light_rooms)
        self._log_changes(now, people)
        activity = [{'room': r, 'age_s': int(a), 'active': r in active_now} for r, a in sorted(motion.items(), key=lambda x: x[1]) if a <= self.window_s()]
        unavailable = [room for room, ent in self.rooms.items() if (states.get(ent) or {}).get('state') not in ('on', 'off')]
        self.last = {'at': now, 'version': VERSION, 'window_min': self.window_s() // 60, 'wifi_available': available,
                     'notes': ([] if self.people else ['Configure household members in the add-on settings.']) + ([] if available else ['No recent usable Wi-Fi node reports.']),
                     'unavailable_rooms': unavailable, 'activity': activity, 'context': room_context(states, self.opts), 'timeline': self.timeline(),
                     'people': people}
        return self.last

    def _bonuses(self, person, now, signals, ages, kinds, conflicts, firm, lights, hints, motion):
        """Other evidence as {room: log-score bonus} for the predictor. The predictor itself already reads BLE strength and the logged motion cues."""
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
        for room, who in pairs(self.opts.get('room_person_rules')).items():   # identity rule: motion in this room is this person
            room = valid_room(room)
            if room and slug(who) == person and motion.get(room, float('inf')) <= self.window_s():
                extra[room] = extra.get(room, 0.0) + RULE_W
        return extra

    def extra_for(self, person):
        return dict(self.extra.get(person, {}))

    def _answer(self, person, home, now, signals, ages, kinds, conflicts, motion, active_now, lights, light_rooms):
        name = person.capitalize()
        ev = [{'kind': 'home_switch', 'entity': self.switches[person], 'detail': 'home' if home else ('away' if home is False else 'unknown')}]
        base = {'person': person, 'home': home, 'room': None, 'confidence': 'none', 'evidence': ev, 'age_s': None, 'rooms': [], 'moving': None}
        if home is not True:
            self.placed.pop(person, None)
        if home is False:
            return dict(base, confidence='certain', text=name + ': away.')
        if home is None:
            return dict(base, text=name + ': home status unknown (the home switch is unavailable).')
        res = self.training.predict(person, self.extra.get(person))
        held = self._gate(person, res, now, signals, ages, motion)
        if person in conflicts:
            ev.append({'kind': 'conflict', 'detail': 'person-linked room reports disagree; none was used'})
        elif person in signals:
            k = kinds.get(person)
            ev.append({'kind': k, 'room': signals[person], 'age_s': int(ages.get(person, 0)), 'detail': 'used as evidence for this room'})
        for room, a in sorted(motion.items(), key=lambda x: x[1]):
            if a <= self.window_s():
                ev.append({'kind': 'light' if room in light_rooms else 'motion', 'room': room, 'age_s': int(a),
                           'detail': 'a room light was switched; someone, not who' if room in light_rooms else 'anonymous motion'})
        if res['room'] is None:
            return dict(base, evidence=ev, text='%s: home, room unknown. %s' % (name, res['reason']))
        if held:
            ev.append({'kind': 'held', 'room': held, 'detail': 'the signal model preferred %s, but no movement along the way to it was seen; staying put' % nice(held)})
        share = res['confidence']
        label = 'likely' if share >= CONF_LIKELY else 'weak'
        ev.append({'kind': 'predictor', 'room': res['room'], 'detail': 'signal model share %d%%%s' % (round(share * 100), '' if res.get('trained') else '; not trained yet, from motion and other evidence only')})
        return dict(base, room=res['room'], confidence=label, evidence=ev, rooms=res['odds'], share=share,
                    age_s=int(min([ages[person]] if person in ages else [0])),
                    text='%s: home, %s in the %s (%d%% by the room model).' % (name, 'probably' if label == 'weak' else 'most likely', nice(res['room']), round(share * 100)))

    def _gate(self, person, res, now, signals, ages, motion):
        """A person cannot change room without movement on the way: the signal model may only say WHO moved, never move
        someone alone. Mutates res when the move is refused. -> the refused room, or None."""
        room = res.get('room')
        if room is None:
            self.placed.pop(person, None)
            return None
        cur = self.placed.get(person)
        if cur is None or cur[0] == room:
            if cur is None:
                self.placed[person] = (room, now)
            return None
        old, since = cur
        if self.can_move(person, old, room, now, since, signals, ages, motion):
            self.placed[person] = (room, now)
            return None
        odds = {o['room']: o['p'] for o in res.get('odds', [])}
        res['room'] = old
        res['confidence'] = odds.get(old, 0.3)
        return room

    def can_move(self, person, old, new, now, since, signals, ages, motion):
        win = min(self.window_s(), max(10, now - since))
        if signals.get(person) == new and ages.get(person, 0) <= win:
            return True                                 # a report tied to this person names the new room
        path = self.training.path(old, new)
        if not path:
            return True                                 # not on the room graph: nothing to check against
        fresh = lambda r: r in motion and motion[r] <= win
        sensed = [r for r in path[1:] if r in self.rooms or r in motion]
        return all(fresh(r) for r in sensed) if sensed else fresh(old)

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

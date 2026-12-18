"""Read-only household location evidence, anonymous activity and experimental route previews.

Person-linked device reports are fallible; anonymous motion never identifies a person.
"""
from datetime import datetime, timezone
import math

VERSION = '0.18.0'
MIGRATIONS = [
    (1, 'CREATE TABLE motion(room TEXT PRIMARY KEY, seen_at REAL NOT NULL, entity TEXT)'),
    (2, 'CREATE TABLE answers(id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, person TEXT NOT NULL, home INTEGER, room TEXT, confidence TEXT, text TEXT)'),
    (3, 'CREATE TABLE motion_events(id INTEGER PRIMARY KEY AUTOINCREMENT, room TEXT NOT NULL, at REAL NOT NULL, source TEXT NOT NULL)'),
    (4, 'CREATE TABLE story(key TEXT PRIMARY KEY, at REAL NOT NULL, updated_at REAL NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, was TEXT)'),
]
# Empty generic defaults. Household-specific mappings belong in add-on options.
PEOPLE = ()
SWITCH = 'switch.%s_home'
ROOMS = {}
DEFAULT_NODE_ATTRS = ('node', 'ap', 'ap_name', 'access_point', 'connected_to', 'connected_node', 'access_host')
KEEP_DAYS = 14
STORY_KEEP = 200  # movement story rows kept (and at most 24 h)
HOLD_S = 360  # motion sensors hold 'on' ~4 min after the last movement; an 'on' older than this is a sensor still being retriggered
WIFI_NODE_MAX_S = 6 * 3600  # a phone stays on its Wi-Fi node (sticky) and reports only on change: an old reading is still a weak sign
RESTART_GRACE_S = 300  # a light change this close to the add-on start is probably an HA restart artefact, not a person
RESTART_BURST = 20     # this many non-light entities changing within ~30 s of a light = an HA restart, not a person
LIGHT_FACTOR = 0.5     # a light is weaker evidence than motion: half the motion weight
LIGHT_NEAR_W = 0.8     # a long-on light in the room (or beside the room) where this person was last firmly placed
LIGHT_STALE_W = 0.2    # a light that has simply been on for longer than the window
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


def decide(person, homes, motion, wifi, window_s, wifi_available, wifi_ages=None, source_kinds=None, rooms=None, switches=None, adj=None, firm=None):
    """-> dict {person, home, room, confidence, evidence, age_s, text}. Pure function."""
    rooms = rooms or ROOMS
    name = person.capitalize()
    home = homes.get(person)
    ev = []
    if home is None:
        return {'person': person, 'home': None, 'room': None, 'confidence': 'none', 'evidence': ev, 'age_s': None,
                'text': "%s: I cannot tell if they are home (the home switch is unavailable)." % name}
    ev.append({'kind': 'home_switch', 'entity': (switches or {}).get(person, SWITCH % person), 'detail': 'home' if home else 'away'})
    if not home:
        return {'person': person, 'home': False, 'room': None, 'confidence': 'likely', 'evidence': ev, 'age_s': None,
                'text': '%s: home switch says away.' % name}
    recent = sorted(((r, a) for r, a in motion.items() if a <= window_s), key=lambda x: x[1])
    wroom = wifi.get(person)
    if wroom and (source_kinds or {}).get(person) == 'wifi_node':
        wifi_age = int((wifi_ages or {}).get(person, 0))
        ev.append({'kind': 'wifi_node', 'room': wroom, 'age_s': wifi_age, 'detail': 'phone connected to this room\'s Wi-Fi node; sticky, so it may lag behind the person'})
        # Fresher motion beats a sticky reading: in a room linked to the node's room, or anywhere once the reading is stale (> 2 windows).
        stale = wifi_age > 2 * window_s
        # Weak node: this room's node has a firm-people list and this person is not on it (bssid_firm_people).
        weak_node = bool(firm and firm.get(wroom) and person not in firm[wroom])
        alone_home = all(h is False for q, h in homes.items() if q != person)
        # Most recent data wins (owner rule, 1 Dec 2026). When the person is the only one home, any motion newer than the Wi-Fi reading
        # beats it, in any room and even after the recent window has passed (the phone only reports when its app wakes).
        # With others home motion cannot say who moved, so the old rule stays: the window, and a linked room unless the reading is stale.
        pool = sorted(motion.items(), key=lambda x: x[1]) if alone_home else recent
        newer = [(r, a) for r, a in pool if r != wroom and a < wifi_age and (weak_node or alone_home or stale or not adj or r in adj.get(wroom, ()))]
        if weak_node and not newer:
            # Last resort only: nothing newer anywhere (motion or a bedside lamp), and the node room itself is not this person's firm room.
            ev[-1]['detail'] += '; this person is not listed as firm for that room, so it is only a weak sign'
            return {'person': person, 'home': True, 'room': None, 'confidence': 'weak', 'evidence': ev, 'age_s': wifi_age,
                    'text': '%s: home, probably upstairs, room unclear (on the %s Wi-Fi node %s, but that node is not a sure sign for them).' % (name, nice(wroom), mins(wifi_age))}
        if newer:
            room, age = newer[0]
            ev.append({'kind': 'motion', 'entity': rooms.get(room, ''), 'room': room, 'age_s': int(age), 'detail': 'someone, not who; newer than the Wi-Fi node reading'})
            alone = all(h is False for p, h in homes.items() if p != person)
            return {'person': person, 'home': True, 'room': room, 'confidence': 'likely' if alone else 'weak', 'evidence': ev, 'age_s': int(age),
                    'text': '%s: home, probably in the %s (motion %s, newer than the %s Wi-Fi node reading from %s, which may lag).' % (name, nice(room), mins(age), nice(wroom), mins(wifi_age))}
        agree = any(r == wroom for r, _ in recent)
        if agree:
            ev.append({'kind': 'motion', 'entity': rooms.get(wroom, ''), 'room': wroom, 'age_s': int(dict(recent)[wroom]), 'detail': 'someone, not who'})
        return {'person': person, 'home': True, 'room': wroom, 'confidence': 'likely', 'evidence': ev, 'age_s': wifi_age,
                'text': '%s: home, on the %s Wi-Fi node (may lag; reading %s)%s.' % (name, nice(wroom), mins(wifi_age), '; motion also detected there' if agree else '')}
    if wroom:
        wifi_age = int((wifi_ages or {}).get(person, 0))
        kind = (source_kinds or {}).get(person, 'wifi')
        ev.append({'kind': kind, 'room': wroom, 'age_s': wifi_age, 'detail': 'person-linked device report; person may be elsewhere'})
        agree = any(r == wroom for r, _ in recent)
        if agree:
            ev.append({'kind': 'motion', 'entity': rooms.get(wroom, ''), 'room': wroom, 'age_s': int(dict(recent)[wroom]), 'detail': 'someone, not who'})
        label = ('phone last reported by the %s Wi-Fi node' % nice(wroom) if kind == 'wifi' else 'iBeacon last reported near the %s receiver' % nice(wroom) if kind == 'ibeacon' else 'linked device last reported in the %s' % nice(wroom))
        return {'person': person, 'home': True, 'room': wroom, 'confidence': 'likely' if agree else 'weak', 'evidence': ev, 'age_s': wifi_age,
                'text': '%s: home; %s %s%s. They may be elsewhere.' % (name, label, mins(wifi_age), '; motion also detected there' if agree else '')}
    if not recent:
        why = '' if wifi_available else ' (no Wi-Fi node available; motion only)'
        return {'person': person, 'home': True, 'room': None, 'confidence': 'none', 'evidence': ev, 'age_s': None,
                'text': '%s: home, room unknown%s.' % (name, why)}
    room, age = recent[0]
    others = [h for p, h in homes.items() if p != person]
    if all(h is False for h in others):
        ev.append({'kind': 'motion', 'entity': rooms.get(room, ''), 'room': room, 'age_s': int(age), 'detail': 'someone, not who'})
        return {'person': person, 'home': True, 'room': room, 'confidence': 'likely', 'evidence': ev, 'age_s': int(age),
                'text': '%s: home, probably in the %s (motion %s; only known resident home, assuming no visitors).' % (name, nice(room), mins(age))}
    # Still 'room unknown' here on purpose: the stay-put and followed-path rules run after this and may name a better room.
    # run_once() then applies best_room_guess() so a room is never replaced by 'unknown' when any room has evidence.
    return {'person': person, 'home': True, 'room': None, 'confidence': 'none', 'evidence': ev, 'age_s': None,
            'text': '%s: home, room unknown. Recent motion cannot identify who moved.' % name}


def sensor_room_set(rooms, tvs, states):
    """Rooms where someone can be seen: motion rooms, plus TV rooms while their TV is awake."""
    return set(rooms) | {r for r, ent in tvs.items() if (states.get(ent) or {}).get('state') in TV_ON}


def near_stale_lights(last, stale, adj):
    """Rooms with a long-on light that are where `last` (room, epoch) says the person was last firmly placed, or next to it."""
    if not last:
        return set()
    return {r for r in stale if r == last[0] or r in adj.get(last[0], set())}


def best_room_guess(answer, odds, now, motion=None, last_known=None):
    """A room beats 'unknown' (owner rule, 30 Nov 2026). If the person is home but the answer names no room, and the rough odds
    hold any room with p > 0 (even when 'unknown' has the higher share), name the best one, weak. Pure; returns a new answer or the
    same one. 'unknown' stays in the odds list. With no room evidence at all the answer stays 'room unknown'."""
    if answer.get('home') is not True or answer.get('room'):
        return answer
    cand = [o for o in (odds or []) if o.get('room') != 'unknown' and o.get('p', 0) > 0]
    if not cand:
        return answer
    room = max(cand, key=lambda o: o['p'])['room']
    if last_known and last_known[0] == room:
        age, why = int(now - last_known[1]), 'last seen'
    elif motion and room in motion:
        age, why = int(motion[room]), 'last seen'
    else:
        age, why = None, None
    text = '%s: home, probably in the %s' % (answer['person'].capitalize(), nice(room))
    if age is not None:
        text += ' (%s %s; weak guess, best of the rough odds)' % (why, mins(age))
    else:
        text += ' (weak guess, best of the rough odds)'
    return dict(answer, room=room, confidence='weak', age_s=age, text=text + '.',
                evidence=list(answer.get('evidence') or []) + [{'kind': 'best_guess', 'room': room, 'age_s': age, 'detail': 'best room in the rough odds; a room is named even when unknown has the higher share'}])



TRANSIT_S = 120  # a person moved by motion this recently is "in transit": the likeliest owner of the next linked-room motion


def eliminate(positions, events, adj, wifi=None, window_s=600, now=0.0, trace=None):
    """Elimination rule (owner rule, 13 Dec 2026). Pure. `positions` {person: (room, at)} (last firm place or Wi-Fi reading), `events` [{room, at}].
    Each motion event, oldest first: someone already placed in that room explains it (stay-put). Otherwise the candidates are
    the people placed in a room linked to it (before the event). One candidate: the motion is theirs, they move there. Several:
    the one moved by motion in the last TRANSIT_S wins, else the one whose Wi-Fi room is next to the motion room, else nobody moves.
    -> {person: (room, at)} of those moved (later events chain from the new place).
    `trace` (a list) gets one dict per explained event: {room, at, kind: stay|moved|either, who: [...], by: how it was settled, placed: {person: room}}."""
    pos, moved = dict(positions), {}
    for ev in sorted(events, key=lambda e: e['at']):
        room, at = ev['room'], ev['at']
        if now - at > window_s:
            continue
        here = [p for p, (r, _) in pos.items() if r == room]
        if here:
            if trace is not None:
                trace.append({'room': room, 'at': at, 'kind': 'stay', 'who': sorted(here), 'by': 'stay', 'placed': {}})
            continue
        cands = [p for p, (r, t) in pos.items() if t < at and room in adj.get(r, ())]
        first, by = list(cands), 'only'
        if len(cands) > 1:
            transit = [p for p in cands if p in moved and at - moved[p][1] <= TRANSIT_S]
            if len(transit) == 1:
                cands, by = transit, 'transit'
            elif transit:
                cands = []
            else:
                cands = [p for p in cands if (wifi or {}).get(p) in adj.get(room, ())]
                by = 'wifi'
        if trace is not None and first:
            placed = {p: pos[p][0] for p in first}
            trace.append({'room': room, 'at': at, 'kind': 'moved' if len(cands) == 1 else 'either', 'who': sorted(cands if len(cands) == 1 else first), 'by': by, 'placed': placed})
        if len(cands) == 1:
            pos[cands[0]] = moved[cands[0]] = (room, at)
    return moved


STAY_QUIET_S = 120      # a sensor room quiet this long: the person has probably moved into a sensorless neighbour
DARK_DEDUCE_W = 0.8     # weight a dark neighbour gets from quiet motion next door
STAY_ROOM_SHARE = 0.15  # what the sensor room itself keeps once it has been quiet


def story_text(item):
    """Wording for one eliminate() trace item. Names come from the data, never from here."""
    room, who, placed = nice(item['room']), [w.capitalize() for w in item['who']], item['placed']
    if item['kind'] == 'stay':
        return 'Motion in the %s: %s (already there).' % (room, ' or '.join(who))
    if item['kind'] == 'either':
        return 'Motion in the %s: %s.' % (room, ' or '.join(who))
    if item['by'] == 'only':
        return 'Motion in the %s: %s (the only one placed next door).' % (room, who[0])
    others = [w for w in sorted(placed) if w.capitalize() != who[0]]
    if item['by'] == 'transit':
        return '%s was already moving through the house, so the %s motion was %s.' % (who[0], room, who[0])
    if others:
        return '%s was in the %s, so it was %s (motion in the %s).' % (' and '.join(o.capitalize() for o in others), ' and '.join(nice(placed[o]) for o in others), who[0], room)
    return 'Motion in the %s: %s.' % (room, who[0])


def predict_text(who, came_from, room, adj, sensor_rooms):
    """'<Who>, next probably the X or Y (prediction).' from the rooms next to where they were last placed, or None."""
    nxt = sorted(nice(r) for r in adj.get(room, ()) if r != came_from)[:3]
    if not nxt:
        return None
    return 'Motion in the %s: %s, next probably the %s (prediction).' % (nice(room), who.capitalize(), ' or '.join(nxt))


def adjacency(opts):
    adj = {}
    for item in opts.get('room_links', []) or []:
        if isinstance(item, str) and '=' in item:
            a, b = (valid_room(x) for x in item.split('=', 1))
            if a and b and a != b:
                adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
    return adj


def stay_put(room, at, now, adj, sensor_rooms, seen, hints=None):
    """Stay-put rule: a person stays where they were last placed until a sensor on one of that room's exits fires.
    -> {'dist': {room: share}, 'dark': [...]} or None when an exit has fired since (we can no longer tell)."""
    exits = adj.get(room, set())
    dark = sorted(n for n in exits if n not in sensor_rooms)
    # He may have stepped into a sensorless neighbour: its exits count too (except the room he came from).
    watched = (set(exits) | {x for d in dark for x in adj.get(d, set())}) - {room}
    if any(n in sensor_rooms and seen.get(n, 0) > at + 5 for n in watched):
        return None
    if room not in sensor_rooms:
        return {'dist': {room: 1.0}, 'dark': dark}
    quiet = now - max(at, seen.get(room, 0))
    if not dark or quiet < STAY_QUIET_S:
        return {'dist': {room: 1.0}, 'dark': dark}
    # Context hints (fire lit, TV on, speaker playing in a sensorless room) make that room 4x as likely as one without.
    weights = {n: (4.0 if n in (hints or ()) else 1.0) for n in dark}
    dist = {room: STAY_ROOM_SHARE}
    for n in dark:
        dist[n] = (1.0 - STAY_ROOM_SHARE) * weights[n] / sum(weights.values())
    return {'dist': dist, 'dark': dark}


def room_probabilities(person, home, motion, signals, ages, track, others_home, window_s, now, stay=None, stay_age=0, kind=None, lights=None, reach=None, near=None, dark_exits=None, sensored=None):
    """Rough, rule-of-thumb odds per room for one person: {'rooms': [{'room','p'}...], 'moving': {...} or None}.
    NOT a measured probability. Weights: a device report 3, a followed path end 2, recent motion 1 (0.4 when other
    residents are home, as motion cannot say who), each fading to 0 over the window; 'unknown' always keeps 1."""
    if home is not True:
        return {'rooms': [], 'moving': None, 'p_away': 1.0 if home is False else None}
    if stay:
        # Stay-put odds do not fade with time; only a slow rise of 'unknown' (5 % per hour, at most 40 %).
        unknown = min(0.4, 0.1 + 0.05 * stay_age / 3600.0)
        rooms = [{'room': r, 'p': round(v * (1.0 - unknown), 3)} for r, v in sorted(stay.items(), key=lambda x: -x[1])]
        rooms.append({'room': 'unknown', 'p': round(unknown, 3)})
        return {'rooms': cap_odds(rooms), 'moving': None, 'p_away': 0.0}
    w = {}
    def add(room, weight):
        if room and weight > 0:
            w[room] = w.get(room, 0.0) + weight
    fade = lambda age: max(0.0, 1.0 - float(age) / float(window_s)) if window_s else 0.0
    if person in signals and kind == 'wifi_node':
        # Sticky reading: weight 1.5 fading to a floor of 0.3 of that; fresher motion in another room outranks it.
        base = 1.5 * max(0.3, fade(ages.get(person, 0)))
        newer = [(1.0 if not others_home else 0.4) * fade(a) for r, a in motion.items() if r != signals[person] and a < ages.get(person, 0)]
        base = min(base, 0.5 * max(newer)) if newer and max(newer) > 0 else base
        covered = (reach or {}).get(signals[person]) or []
        if covered:
            # The node also reaches these rooms (kitchen node reaches the bathroom above the snug): half stays on the node room, half is shared.
            # A node room with a motion sensor that has been silent for a while is unlikely: most of the weight goes to the rooms it reaches.
            quiet_node = signals[person] in (sensored or ()) and motion.get(signals[person], float('inf')) >= STAY_QUIET_S
            keep = 0.2 if quiet_node else 0.5
            add(signals[person], base * keep)
            for r in covered:
                add(r, base * (1.0 - keep) / len(covered))
        else:
            add(signals[person], base)
    elif person in signals:
        stale = bool(track and len(track['path']) > 1 and track['path'][0] == signals[person])  # motion has moved on since the report
        add(signals[person], (0.3 if stale else 3.0) * fade(ages.get(person, 0)))
    if track:
        add(track['room'], 2.0 * fade(max(0.0, now - track['at'])))
    for room, age in motion.items():
        add(room, (0.4 if others_home else 1.0) * fade(age))
    # Deduction: motion in a sensor room that has gone quiet, with no sensored exit fired since, and a dark (sensorless) room next door:
    # the person has probably stepped into the dark room.
    for room, age in motion.items():
        dark, watched = (dark_exits or {}).get(room, ([], []))
        if dark and age >= STAY_QUIET_S and all(motion.get(x, float('inf')) >= age for x in watched):
            for n in dark:
                add(n, DARK_DEDUCE_W * (0.4 if others_home else 1.0) * fade(age) / len(dark))
    # Room lights: half the motion weight, fading over the window. A light that is merely still on adds a small flat weight,
    # capped at half the strongest other room so it never beats fresher motion, Wi-Fi or device reports.
    for room, age in ((lights or {}).get('fresh') or {}).items():
        add(room, LIGHT_FACTOR * (0.4 if others_home else 1.0) * fade(age))
    cap = 0.5 * max(w.values()) if w else None
    for room in sorted((lights or {}).get('stale') or ()):
        weight = LIGHT_NEAR_W if room in (near or ()) else LIGHT_STALE_W
        add(room, weight if cap is None else min(weight, cap))
    total = sum(w.values()) + 1.0
    rooms = [{'room': r, 'p': round(v / total, 3)} for r, v in sorted(w.items(), key=lambda x: -x[1])]
    rooms.append({'room': 'unknown', 'p': round(1.0 / total, 3)})
    moving = None
    if track and len(track['path']) > 1 and now - track['at'] <= 90:
        moving = {'from': track['path'][-2], 'to': track['path'][-1], 'age_s': int(now - track['at']),
                  'text': 'Moving from the %s to the %s (%d s ago).' % (nice(track['path'][-2]), nice(track['room']), int(now - track['at']))}
    return {'rooms': cap_odds(rooms), 'moving': moving, 'p_away': 0.0}


MAX_P = 0.95          # the UI never shows certainty
SHARED_FACTOR = 0.3   # a room already held by a confirmed other person explains motion there


def cap_odds(rooms, cap=MAX_P):
    """Cap every room at `cap`; the excess moves to 'unknown'. Sum stays 1."""
    out, extra = [], 0.0
    for o in rooms:
        if o['room'] != 'unknown' and o['p'] > cap:
            extra += o['p'] - cap
            o = {'room': o['room'], 'p': cap}
        out.append(dict(o))
    if extra:
        for o in out:
            if o['room'] == 'unknown':
                o['p'] = round(o['p'] + extra, 3); break
        else:
            out.append({'room': 'unknown', 'p': round(extra, 3)})
    return out


def exclude_between_people(people):
    """Confirmed evidence for one person changes the others' odds. A person whose answer is 'likely'/'certain' in a room
    explains the motion there, so every OTHER person's weight for that room is scaled by SHARED_FACTOR (unless that
    other person is confirmed in the same room); the odds are renormalised to 1 and capped at 95 %. Mutates `people`."""
    held = {w: a['room'] for w, a in people.items()
            if a.get('home') is True and a.get('room') and a.get('confidence') in ('certain', 'likely')}
    for who, a in people.items():
        rooms = a.get('rooms')
        if a.get('home') is not True or not rooms or who in held:
            continue
        taken = {r for q, r in held.items() if q != who}
        if not taken:
            continue
        new = [{'room': o['room'], 'p': o['p'] * (SHARED_FACTOR if o['room'] in taken else 1.0)} for o in rooms]
        tot = sum(o['p'] for o in new)
        if tot <= 0:
            continue
        a['rooms'] = cap_odds([{'room': o['room'], 'p': round(o['p'] / tot, 3)} for o in new])
        a['rooms'].sort(key=lambda o: (o['room'] == 'unknown', -o['p']))


class Engine:
    def __init__(self, db, ha, opts, clock=None, log=lambda *a: None):
        self.db, self.ha, self.opts, self.log = db, ha, opts, log
        self.clock = clock or (lambda: datetime.now(timezone.utc).timestamp())
        self.last = {}
        self.started = self.clock()
        self.light_mem = {}
        self.active_rooms = set()
        self.anchors = {}
        self.followed_people = set()
        self.trail_last = {}
        self.last_known = {}  # person -> (room, epoch): last firm position; kept past the window for the stay-put rule
        self.changed = {}    # person -> epoch when their person-linked room value last CHANGED
        self.confirmed = {}  # person -> epoch of the latest report (a report may re-assert an unchanged value)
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

    def window_s(self):
        return int(self.opts.get('window_min', 10)) * 60

    def stale(self):
        if not self.last:
            return True
        return self.clock() - self.last.get('at', 0) > max(90, int(self.opts.get('interval_s', 30)) * 3)

    def timeline(self, limit=80):
        return [{'room': r[0], 'at': r[1], 'source': r[2]} for r in
                self.db.query('SELECT room, at, source FROM motion_events ORDER BY at DESC, id DESC LIMIT ?', (int(limit),))]

    def preview_tracks(self, homes, wifi, ages, now, events, followed=None, relaxed=False):
        # Preview only. A route is plausible, not proof of who moved. No guessing
        # is made when another known/unknown person could explain the event.
        links = set()
        for item in self.opts.get('room_links', []) or []:
            if isinstance(item, str) and '=' in item:
                a, b = (valid_room(x) for x in item.split('=', 1))
                if a and b and a != b:
                    links.add((a, b)); links.add((b, a))
        for person, room in wifi.items():
            observed = now - ages[person]
            self.confirmed[person] = observed
            # A device report that is re-asserted every minute is timed from when its VALUE last changed,
            # so motion that happened after the change can still overrule it.
            anchor_at = min(observed, self.changed.get(person, observed))
            previous = self.anchors.get(person)
            if not previous or anchor_at > previous[1] or previous[0] != room:
                self.anchors[person] = (room, anchor_at)
                self.followed_people.discard(person)
                self.trail_last.pop(person, None)
        # Identity rule (room_person_rules): motion in that room is taken to be that person, then all later
        # motion along the room links is followed as them until the trail goes cold or a device report replaces it.
        for person, (room, at) in (followed or {}).items():
            previous = self.anchors.get(person)
            if not previous or at > previous[1]:
                self.anchors[person] = (room, at)
                self.followed_people.add(person)
                self.trail_last.pop(person, None)
        result = []
        for person, (room, at) in list(self.anchors.items()):
            if homes.get(person) is not True or now - max(at, self.trail_last.get(person, 0), self.confirmed.get(person, 0)) > self.window_s():
                del self.anchors[person]; self.trail_last.pop(person, None); self.confirmed.pop(person, None); self.followed_people.discard(person); continue
            if not links:
                continue
            # Other residents must have fresh, distinct person-linked anchors;
            # an unknown or unanchored resident keeps the route ambiguous.
            other_rooms = []
            for other in ([] if relaxed or person in self.followed_people else self.people):
                if other == person or homes.get(other) is False:
                    continue
                anchor = self.anchors.get(other)
                if homes.get(other) is not True or not anchor or now - anchor[1] > self.window_s():
                    other_rooms = None; break
                other_rooms.append(anchor[0])
            if other_rooms is None or room in other_rooms or len(set(other_rooms)) != len(other_rooms):
                continue
            route = [room]; last = at; ambiguous = False
            candidates = sorted((e for e in events if e['at'] > max(at, now - self.window_s())), key=lambda e: e['at'])
            for i, event in enumerate(candidates):
                if not (relaxed or person in self.followed_people) and i + 1 < len(candidates) and candidates[i + 1]['room'] != event['room'] and candidates[i + 1]['at'] - event['at'] <= 30:
                    ambiguous = True; break
                if event['room'] == route[-1]:
                    continue
                if (route[-1], event['room']) not in links or any(event['room'] == other or (other, event['room']) in links for other in other_rooms):
                    ambiguous = True; break
                route.append(event['room']); last = event['at']
            if len(route) > 1 and not ambiguous:
                self.trail_last[person] = last  # a trail that keeps moving stays alive
            if person in self.followed_people:
                if not ambiguous:
                    result.append({'person': person, 'room': route[-1], 'path': route, 'at': last, 'followed': True,
                                   'text': 'Followed from the %s: motion since then is assumed to be them (not confirmed).' % nice(route[0])})
            elif len(route) > 1 and not ambiguous:
                result.append({'person': person, 'room': route[-1], 'path': route, 'at': last,
                               'text': 'Possible route from the device’s last reported room and later motion; it may be someone else.'})
        return result

    def run_once(self):
        now = self.clock()
        states = {s['entity_id']: s for s in (self.ha.get('states') or []) if isinstance(s, dict) and 'entity_id' in s}
        active_now = set()
        rooms = self.rooms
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
        self.changed = {}
        for person, entity in pairs(self.opts.get('person_room_entities')).items():
            person = person.lower()
            if kinds.get(person) == 'linked_device':
                t = _epoch((states.get(entity) or {}).get('last_changed'))
                if t is not None:
                    self.changed[person] = t
        homes = {p: home_state(states, p, self.switches) for p in self.people}
        people = {p: decide(p, homes, motion, signals, self.window_s(), available, ages, kinds, rooms, self.switches, adjacency(self.opts), firm_people(self.opts)) for p in self.people}
        # A weak node reading (person not firm for that node's room) must not seed last-known position, stay-put or the odds: drop it as a signal.
        for p, a in people.items():
            if kinds.get(p) == 'wifi_node' and a['room'] is None and a['confidence'] == 'weak':
                signals.pop(p, None); ages.pop(p, None); kinds.pop(p, None)
        for a in people.values():
            for e in a['evidence']:
                if e.get('kind') == 'motion' and e.get('room') in light_rooms:
                    how = lights['fresh'][e['room']]['how']
                    e['kind'] = 'light'
                    e['detail'] = 'a room light was switched %s (or dimmed); someone, not who' % how
        for person in conflicts:
            self.anchors.pop(person, None)
            if homes.get(person) is True:
                people[person] = {'person': person, 'home': True, 'room': None, 'confidence': 'none',
                                  'evidence': [{'kind': 'home_switch', 'entity': self.switches[person], 'detail': 'home'}],
                                  'age_s': None, 'text': person.capitalize() + ': home, room unknown. Person-linked room reports disagree.'}
        events = self.timeline()
        followed = {}
        for room, person in pairs(self.opts.get('room_person_rules')).items():
            room, person = valid_room(room), slug(person)
            hits = [e['at'] for e in events if e['room'] == room and now - e['at'] <= self.window_s()]
            if hits and person in self.people and homes.get(person) is True and person not in conflicts:
                followed[person] = (room, max(hits))
        # A path that continues from another person's known position wins over an identity rule: if the living-room
        # resident walks up to the landing, motion on the landing is them, not the person the rule names.
        if followed:
            for item in self.preview_tracks(homes, signals, ages, now, events, {}, relaxed=True):
                for person in list(followed):
                    if item['person'] != person and followed[person][0] in item['path'][1:]:
                        del followed[person]
        preview = self.preview_tracks(homes, signals, ages, now, events, followed)
        # Answers assume a known person's unbroken path is them (owner rule, 30 Nov): other residents' unknown positions do not block it.
        tracks = self.preview_tracks(homes, signals, ages, now, events, followed, relaxed=True)
        for item in tracks:
            who = item['person']
            # The answer still sits at the path's start (or is unknown) and motion has moved on since: the path wins.
            newer = item['room'] != people[who]['room'] and people[who]['room'] == item['path'][0]
            if people[who]['home'] and (people[who]['confidence'] == 'none' or newer) and (item.get('followed') or len(item['path']) > 1):
                people[who] = {'person': who, 'home': True, 'room': item['room'], 'confidence': 'weak',
                               'evidence': people[who]['evidence'] + [{'kind': 'followed', 'room': item['path'][0], 'age_s': int(now - item['at']), 'detail': 'identity rule: motion in the starting room is taken to be them'}],
                               'age_s': int(now - item['at']),
                               'text': '%s: home, probably in the %s (followed from the %s; assumed from the last known position or identity rule and the motion path, not confirmed).' % (who.capitalize(), nice(item['room']), nice(item['path'][0]))}
        by_person = {item['person']: item for item in tracks}
        adj = adjacency(self.opts)
        # Remember each person's last firm position (a followed path end, or a person-linked report timed from its CHANGE).
        for item in tracks:
            if homes.get(item['person']) is True:
                self.last_known[item['person']] = (item['room'], item['at'])
        for who, room in signals.items():
            if homes.get(who) is True and kinds.get(who) in ('wifi', 'ibeacon', 'linked_device', 'wifi_node'):
                at = min(now - ages.get(who, 0), self.changed.get(who, now - ages.get(who, 0)))
                if who not in by_person and (who not in self.last_known or self.last_known[who][1] <= at):
                    self.last_known[who] = (room, at)
        # Elimination (only with others home; alone, motion is already theirs): fresh motion beats a stale Wi-Fi reading along room links.
        moved, elim_set = {}, set()
        if sum(1 for h in homes.values() if h is True) > 1 and adj:
            positions = {}
            for who in self.people:
                if homes.get(who) is not True:
                    continue
                cand = [self.last_known[who]] if who in self.last_known else []
                if who in signals:
                    cand.append((signals[who], now - ages.get(who, 0)))
                if cand:
                    positions[who] = max(cand, key=lambda c: c[1])
            trace = []
            moved = eliminate(positions, events, adj, signals, self.window_s(), now, trace)
            self._record_story(now, trace, moved, positions, adj)
            for who, (room, at) in {**positions, **moved}.items():
                if who in moved:
                    self.last_known[who] = (room, at)
                a = people[who]
                if at > now - ages.get(who, float('inf')) + 5 and a['room'] != room and (kinds.get(who) == 'wifi_node' or (who in moved and a['confidence'] != 'likely')):
                    elim_set.add(who)
                    people[who] = {'person': who, 'home': True, 'room': room, 'confidence': 'weak',
                                   'evidence': a['evidence'] + [{'kind': 'motion', 'entity': rooms.get(room, ''), 'room': room, 'age_s': int(now - at), 'detail': 'elimination: the others are accounted for, so this motion is theirs; newer than any Wi-Fi node reading'}],
                                   'age_s': int(now - at),
                                   'text': '%s: home, probably in the %s (motion %s; the other residents are accounted for elsewhere, so this motion is most likely them).' % (who.capitalize(), nice(room), mins(now - at))}
        # A TV room only has a sensor while its TV is awake; with the TV off nobody there can be seen, so it is a dark room.
        sensor_rooms = sensor_room_set(self.rooms, tvs, states)
        # Rooms with a sign of use: a TV that is awake, or any room_hint_entities entry that is on / playing (a fire switch, a speaker).
        hint_rooms = {r for r, ent in tvs.items() if (states.get(ent) or {}).get('state') in TV_ON}
        for r, ent in pairs(self.opts.get('room_hint_entities')).items():
            r = valid_room(r)
            hs = states.get(ent) or {}
            lc = _epoch(hs.get('last_changed'))
            # on / playing, or a speaker that paused or went idle in the last 30 min (someone was just using it)
            if r and (hs.get('state') in ('on', 'playing') or (hs.get('state') in ('paused', 'idle') and lc is not None and now - lc <= 1800)):
                hint_rooms.add(r)
        stay = {}
        for who, a in people.items():
            if homes.get(who) is not True:
                self.last_known.pop(who, None); continue
            lk = self.last_known.get(who)
            if not lk:
                continue
            sp = stay_put(lk[0], lk[1], now, adj, sensor_rooms, {**seen, **{r: now for r in active_now}}, hint_rooms)
            if sp is None:
                del self.last_known[who]; continue
            # Only fills a gap: any answer that already names a room keeps priority. Exception: a sticky Wi-Fi node
            # reading (no motion since) yields to a sensorless neighbour that shows signs of use.
            # Elimination moved them (or did earlier, and the stale Wi-Fi node reading still names the old room): the stay-put rule predicts onward.
            override = who in elim_set
            node_only = a['room'] is not None and kinds.get(who) == 'wifi_node' and a['evidence'] and a['evidence'][-1]['kind'] == 'wifi_node'
            if a['room'] is not None and not override and not (node_only and hint_rooms & (set(sp['dist']) - {a['room']}) and max(sp['dist'].items(), key=lambda x: x[1])[0] != a['room'] and max(sp['dist'].values()) >= 0.5):
                continue
            stay[who] = (sp, lk)
            best = max(sp['dist'].items(), key=lambda x: x[1])
            if best[1] >= 0.5:
                a.update({'room': best[0], 'confidence': 'weak', 'age_s': int(now - lk[1]),
                          'evidence': a['evidence'] + [{'kind': 'stay_put', 'room': lk[0], 'age_s': int(now - lk[1]), 'detail': 'last placed here; no exit sensor has fired since' + ('; ' + ', '.join(nice(h) for h in sorted(hint_rooms & set(sp['dist']))) + ' shows signs of use (fire, TV or speaker)' if hint_rooms & set(sp['dist']) else '')}],
                          'text': '%s: home, probably in the %s (last placed in the %s %s; no exit sensor has fired since).' % (who.capitalize(), nice(best[0]), nice(lk[0]), mins(now - lk[1]))})
            else:
                names = ' or '.join(nice(r) for r in sorted(sp['dist']))
                a.update({**({'room': lk[0], 'confidence': 'weak', 'age_s': int(now - lk[1])} if override else {}), 'text': '%s: home, in the %s (last placed in the %s %s; no exit sensor has fired since).' % (who.capitalize(), names, nice(lk[0]), mins(now - lk[1]))})
        for who, a in people.items():
            others_home = any(h is not False for q, h in homes.items() if q != who)
            a.update(room_probabilities(who, homes.get(who), sensor_motion, signals, ages, by_person.get(who), others_home, self.window_s(), now,
                                        stay[who][0]['dist'] if who in stay else None, now - stay[who][1][1] if who in stay else 0, kinds.get(who),
                                        {'fresh': {r: f['age'] for r, f in lights['fresh'].items()}, 'stale': set(lights['stale'])}, wifi_reach(self.opts),
                                        near_stale_lights(self.last_known.get(who), lights['stale'], adj),
                                        {r: ([n for n in adj.get(r, ()) if n not in sensor_rooms], [n for n in adj.get(r, ()) if n in sensor_rooms])
                                         for r in sensor_motion}, set(self.rooms)))
        exclude_between_people(people)
        for who in list(people):
            people[who] = best_room_guess(people[who], people[who].get('rooms'), now, motion, self.last_known.get(who))
            a = people[who]
            if a.get('home') is True and a.get('room') in lights['stale'] and not any(e.get('kind') == 'light' for e in a['evidence']):
                a['evidence'] = list(a['evidence']) + [{'kind': 'light', 'entity': lights['stale'][a['room']], 'room': a['room'], 'age_s': None, 'detail': 'a room light has been on for a long time; a weak sign only (nobody may be there)'}]
        self._log_changes(now, people)
        activity = [{'room': r, 'age_s': int(a), 'active': r in active_now} for r, a in sorted(motion.items(), key=lambda x: x[1]) if a <= self.window_s()]
        unavailable = [room for room, ent in self.rooms.items() if (states.get(ent) or {}).get('state') not in ('on', 'off')]
        self.last = {'at': now, 'version': VERSION, 'window_min': self.window_s() // 60, 'wifi_available': available,
                     'notes': ([] if self.people else ['Configure household members in the add-on settings.']) + ([] if available else ['No recent usable Wi-Fi node reports; room activity is anonymous.']),
                     'unavailable_rooms': unavailable, 'activity': activity, 'context': room_context(states, self.opts), 'timeline': events, 'story': self.story(), 'preview': preview, 'preview_configured': bool(self.opts.get('room_links')), 'people': people}
        return self.last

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

    def _record_story(self, now, trace, moved, positions, adj):
        """Movement story: one row per motion event. Later evidence replaces an 'either' row's text by the resolved one (the old text is kept in `was`)."""
        rows = {r[0]: (r[1], r[2]) for r in self.db.query('SELECT key, kind, text FROM story')}
        for item in trace:
            key = '%s@%d' % (item['room'], int(item['at']))
            kind, text = ('either' if item['kind'] == 'either' else 'seen'), story_text(item)
            old = rows.get(key)
            if old is None:
                self.db.execute('INSERT INTO story(key,at,updated_at,kind,text) VALUES(?,?,?,?,?)', (key, item['at'], item['at'], kind, text))
            elif old[0] == 'either' and kind == 'seen' and item['kind'] == 'moved' and old[1] != text:
                self.db.execute('UPDATE story SET kind=?, text=?, was=?, updated_at=? WHERE key=?', (kind, text, old[1], now, key))
        for who, (room, at) in moved.items():
            came = positions.get(who, (None,))[0]
            text = predict_text(who, came, room, adj, None)
            key = 'next:%s@%d' % (who, int(at))
            if text and key not in rows:
                self.db.execute('DELETE FROM story WHERE key LIKE ?', ('next:%s@%%' % who,))
                self.db.execute('INSERT INTO story(key,at,updated_at,kind,text) VALUES(?,?,?,?,?)', (key, at, at, 'prediction', text))
        self.db.execute('DELETE FROM story WHERE updated_at<? AND at<?', (now - 86400, now - 86400))
        self.db.execute('DELETE FROM story WHERE key NOT IN (SELECT key FROM story ORDER BY updated_at DESC LIMIT ?)', (STORY_KEEP,))

    def story(self, limit=60):
        return [{'at': r[0], 'updated_at': r[1], 'kind': r[2], 'text': r[3], 'was': r[4]} for r in
                self.db.query('SELECT at, updated_at, kind, text, was FROM story ORDER BY updated_at DESC, at DESC LIMIT ?', (int(limit),))]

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

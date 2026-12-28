"""Pure payload builders for the House page. No network, no clock: callers pass states and `today`.
Every builder accepts missing or odd data and returns an 'available: False' or empty result, never raises."""
import json as _json
import re
from datetime import date, datetime, timezone

import appliances
import energy
import glance
import household
import today as today_list

STOCK_PREFIX = 'input_number.battery_stock_'
BATT_DUE_DAYS = 21
BATT_DUE_PCT = 25
HEAT_BELOW_C = 1.0      # a room this far under its target counts as "cold"


def _num(v):
    if isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n == n and n not in (float('inf'), float('-inf')) else None


def _attrs(st):
    a = st.get('attributes') if isinstance(st, dict) else None
    return a if isinstance(a, dict) else {}


def index_states(states):
    """list of HA state dicts -> {entity_id: state dict}. Odd input gives {}."""
    out = {}
    for s in (states if isinstance(states, list) else []):
        if isinstance(s, dict) and isinstance(s.get('entity_id'), str):
            out[s['entity_id']] = s
    return out


def _state_ok(st):
    return isinstance(st, dict) and st.get('state') not in (None, 'unknown', 'unavailable')


# ---------------------------------------------------------------- heating
# The car's climate control is not house heating (owner decision, 11 Dec): always skipped, whatever the exclude option says.
CAR_CLIMATE_WORDS = ('volkswagen', 'troc', 't_roc', 'climate_control')


def race_payload(by_id):
    """The warm-up race from sensor.heating_race (attribute `race`): minutes from boiler on until each room reached its target.
    None when the sensor is missing. `rooms` is empty until a room has finished warming up."""
    st = by_id.get('sensor.heating_race')
    if not _state_ok(st):
        return None
    r = _attrs(st).get('race')
    r = r if isinstance(r, dict) else {}
    last = r.get('last') if isinstance(r.get('last'), dict) else {}
    avg = r.get('avg') if isinstance(r.get('avg'), dict) else {}
    rooms = []
    for row in (last.get('rooms') if isinstance(last.get('rooms'), list) else [])[:20]:
        if not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str):
            continue
        name, mins = row[0], _num(row[1])
        result = 'done' if mins is not None and mins >= 0 else row[1] if row[1] in ('open', 'warm') else None
        if not result:
            continue
        usual = avg.get(name)
        # an average of one run says nothing, so it is only kept from two runs up
        usual = _num(usual[0]) if isinstance(usual, list) and len(usual) == 2 and (_num(usual[1]) or 0) > 1 else None
        rooms.append({'name': name[:40], 'result': result, 'minutes': mins if result == 'done' else None, 'usual': usual})
    return {'day': str(last.get('day') or '')[:10], 'start': str(last.get('start') or '')[:5], 'days': _num(r.get('days')), 'rooms': rooms}


def heating_payload(by_id, exclude=()):
    """Per-room heating cards from climate.* plus Room Insights sensors (sensor.ih_warmup_<room>, ih_mould_risk, ih_frozen_valves).
    `exclude` = words; a climate whose entity id contains one is skipped."""
    words = [str(w).lower() for w in (exclude or []) if str(w).strip()] + list(CAR_CLIMATE_WORDS)
    warm = {}
    for eid, st in by_id.items():
        if eid.startswith('sensor.ih_warmup_') and _state_ok(st):
            warm[eid[len('sensor.ih_warmup_'):]] = _num(st.get('state'))
    frozen_st = by_id.get('sensor.ih_frozen_valves')
    frozen_rooms = [str(r).lower() for r in (_attrs(frozen_st).get('rooms') or []) if isinstance(r, str)] if frozen_st else []
    rooms = []
    for eid in sorted(by_id):
        if not eid.startswith('climate.') or any(w in eid.lower() for w in words):
            continue
        st = by_id[eid]
        a = _attrs(st)
        obj = eid[len('climate.'):]
        name = str(a.get('friendly_name') or obj.replace('_', ' ').title())[:60]
        available = _state_ok(st)
        cur, tgt = _num(a.get('current_temperature')), _num(a.get('temperature'))
        action = str(a.get('hvac_action') or '')[:12]
        mode = str(st.get('state') or '')[:12]
        # Room Insights names its sensors by room; match the room key that the climate id starts with or contains.
        key = next((k for k in sorted(warm, key=len, reverse=True) if k and (obj == k or obj.startswith(k + '_') or k in obj)), None)
        is_frozen = any(f and (f in obj or obj in f or f.replace(' ', '_') in obj) for f in frozen_rooms)
        heating = action in ('heating', 'cooling')    # underfloor climates report cooling while heating (see Room Insights docs)
        gap = round(tgt - cur, 1) if cur is not None and tgt is not None else None
        if not available:
            status = 'unavailable'
        elif mode == 'off':
            status = 'off'
        elif is_frozen:
            status = 'check'
        elif heating:
            status = 'heating'
        elif gap is not None and gap >= HEAT_BELOW_C:
            status = 'cold'
        else:
            status = 'ok'
        rooms.append({'id': eid[:80], 'name': name, 'current': cur, 'target': tgt, 'gap': gap, 'status': status,
                      'heating': bool(heating and available), 'mode': mode,
                      'warmup_min': warm.get(key) if key else None, 'frozen': is_frozen})
    rooms.sort(key=lambda r: (r['status'] == 'unavailable', r['name'].lower()))
    mould_st = by_id.get('sensor.ih_mould_risk')
    mould = str(mould_st.get('state'))[:10] if _state_ok(mould_st) else None
    live = [r for r in rooms if r['status'] != 'unavailable']
    temps = [r for r in live if r['current'] is not None]
    coldest = min(temps, key=lambda r: r['current']) if temps else None
    return {'available': bool(rooms), 'rooms': rooms, 'mould': mould,
            'frozen_count': len([r for r in rooms if r['frozen']]),
            'insights': bool(warm or frozen_st or mould_st), 'race': race_payload(by_id),
            'summary': {'rooms': len(rooms), 'heating': len([r for r in live if r['heating']]),
                        'cold': len([r for r in live if r['status'] == 'cold']),
                        'coldest': {'name': coldest['name'], 'temp': coldest['current']} if coldest else None}}


# ---------------------------------------------------------------- where
PERSON_STALE_H = 3   # a person entity whose tracker has not reported for this long is 'unknown', not 'home'


def _tracker_age_h(by_id, person_state, now):
    """Hours since the newest of the person's device trackers reported (None when unknown)."""
    best = None
    for t in (_attrs(person_state).get('device_trackers') or []):
        st = by_id.get(t) or {}
        raw = st.get('last_reported') or st.get('last_updated')
        try:
            when = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
        except ValueError:
            continue
        age = (now - when).total_seconds() / 3600
        best = age if best is None else min(best, age)
    return best


def _odds(rooms):
    """The Where add-on's per-room odds [{room, p}] cut down: p 0..1, biggest first, at most 8 rooms."""
    out = []
    for o in rooms if isinstance(rooms, list) else []:
        if isinstance(o, dict) and o.get('room') and _num(o.get('p')) is not None:
            out.append({'room': str(o['room'])[:40], 'p': max(0.0, min(1.0, _num(o['p'])))})
    out.sort(key=lambda o: -o['p'])
    return out[:8]


def _story(rows):
    """The Where add-on's movement story [{at, updated_at, kind, text, was}] cut down: newest first, at most 40, epoch seconds."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, dict) and r.get('text') and _num(r.get('updated_at') if r.get('updated_at') is not None else r.get('at')) is not None:
            at = _num(r.get('updated_at') if r.get('updated_at') is not None else r.get('at'))
            out.append({'at': at, 'kind': str(r.get('kind') or '')[:12], 'text': str(r['text'])[:200], 'was': str(r['was'])[:200] if r.get('was') else ''})
    out.sort(key=lambda x: -x['at'])
    return out[:40]


def where_payload(raw, by_id=None, now=None):
    """`raw` = the Where add-on's /where answer (dict with `people`) or None. Falls back to person.* states (home or away, no room)."""
    people = []
    src = None
    p = raw.get('people') if isinstance(raw, dict) else None
    if isinstance(p, dict):
        p = list(p.values())
    if isinstance(p, list) and p:
        src = 'where'
        for x in p:
            if not isinstance(x, dict):
                continue
            home = x.get('home')
            people.append({'person': str(x.get('person') or '')[:40], 'home': home if isinstance(home, bool) else None,
                           'room': str(x['room'])[:40] if x.get('room') else None,
                           'confidence': str(x.get('confidence') or '')[:12], 'text': str(x.get('text') or '')[:160],
                           'age_s': _num(x.get('age_s')), 'odds': _odds(x.get('rooms')),
                           'moving': str(x['moving'].get('text') or '')[:120] if isinstance(x.get('moving'), dict) else ''})
    else:
        for eid in sorted(by_id or {}):
            if eid.startswith('person.'):
                st = by_id[eid]
                if not _state_ok(st):
                    continue
                age = _tracker_age_h(by_id, st, now or datetime.now(timezone.utc))
                stale = age is not None and age > PERSON_STALE_H
                people.append({'person': str(_attrs(st).get('friendly_name') or eid[7:]).replace('_', ' ')[:40],
                               'home': None if stale else st.get('state') == 'home', 'room': None, 'confidence': '',
                               'text': ('Phone last reported %d h ago, so not known' % round(age)) if stale else '', 'age_s': None})
        src = 'person' if people else None
    people.sort(key=lambda x: (x['home'] is not True, x['person'].lower()))
    return {'available': bool(people), 'source': src, 'people': people,
            'stale': bool(raw.get('stale')) if isinstance(raw, dict) else False,
            'activity': [str(a)[:80] if not isinstance(a, dict) else str(a.get('room') or '')[:40] for a in (raw.get('activity') or [])][:12]
            if isinstance(raw, dict) and isinstance(raw.get('activity'), list) else [],
            'notes': [n[:160] for n in (raw.get('notes') or []) if isinstance(n, str)][:5] if isinstance(raw, dict) else [],
            'story': _story(raw.get('story')) if isinstance(raw, dict) else []}


# ---------------------------------------------------------------- batteries (ported from ih_jobs ui_server.py)
def battery_audit_rows(rows):
    out = []
    for r in (rows if isinstance(rows, list) else []):
        if not isinstance(r, dict):
            continue
        ent = str(r.get('entity') or '')
        if not ent.startswith(STOCK_PREFIX):
            continue
        n = lambda k: int(_num(r.get(k)) or 0)
        out.append({'type': str(r.get('type') or '')[:20], 'entity': ent[:80], 'devices': n('devices'), 'cells': n('cells'), 'stock': n('stock'),
                    'soon': n('soon'), 'buy': n('buy'), 'status': str(r.get('status') or '')[:12],
                    'list': str(r.get('list') or '')[:600], 'soon_list': str(r.get('soon_list') or '')[:600]})
    return out


def battery_payload(forecast, rows, today, audit=None):
    """forecast = sensor.battery_forecast `forecast` attribute, rows = sensor.battery_swap_log `rows`, audit = sensor.battery_audit `rows`."""
    out = []
    for eid, v in (forecast.items() if isinstance(forecast, dict) else []):
        if not isinstance(v, dict):
            continue
        pct = _num(v.get('p'))
        change = str(v.get('c') or '')[:10]
        empty = str(v.get('e') or '')[:10]
        try:
            left = (date.fromisoformat(change) - today).days
        except ValueError:
            change = ''
            left = None
        due = (left is not None and left <= BATT_DUE_DAYS) or (pct is not None and pct <= BATT_DUE_PCT)
        out.append({'id': str(eid)[:80], 'name': str(v.get('n') or eid)[:80], 'area': str(v.get('a') or '')[:40], 'kind': str(v.get('k') or '')[:40],
                    'type': str(v.get('b') or '')[:60], 'pct': pct, 'change': change, 'empty': empty, 'days_to_change': left,
                    'due': bool(due), 'blind': bool(v.get('s'))})
    out.sort(key=lambda r: (r['change'] == '', r['change'], r['pct'] if r['pct'] is not None else 101, r['name'].lower()))
    log = []
    for r in (rows if isinstance(rows, list) else []):
        t = r.get('line') if isinstance(r, dict) else r
        if isinstance(t, str) and t.strip():
            log.append(t.strip()[:200])
    audit_rows = battery_audit_rows(audit)
    return {'available': bool(out or audit_rows or log), 'forecast': out, 'swap_log': log[-10:][::-1], 'audit': audit_rows}


def batteries_from_states(by_id, today):
    def attr(eid, key):
        return _attrs(by_id.get(eid)).get(key)
    return battery_payload(attr('sensor.battery_forecast', 'forecast'), attr('sensor.battery_swap_log', 'rows'), today, attr('sensor.battery_audit', 'rows'))


def stock_change(body, ha):
    """POST /api/battery/stock {type, delta}: only input_number.battery_stock_<type>, delta int -50..50 (not 0), clamped to 0..helper max. -> (http code, dict)."""
    t = str(body.get('type') or '').lower() if isinstance(body, dict) else ''
    d = body.get('delta') if isinstance(body, dict) else None
    if not re.fullmatch(r'[a-z0-9_]{1,20}', t) or isinstance(d, bool) or not isinstance(d, int) or d == 0 or abs(d) > 50:
        return 400, {'ok': False, 'error': 'Bad request.'}
    ent = STOCK_PREFIX + t
    try:
        st = ha.get('states/' + ent) or {}
        cur = _num(st.get('state'))
        mx = _num(_attrs(st).get('max'))
        if cur is None:
            return 404, {'ok': False, 'error': 'Unknown stock helper.'}
        new = max(0, cur + d)
        if mx is not None:
            new = min(new, mx)
        ha.call_service('input_number', 'set_value', {'entity_id': ent, 'value': new})
        return 200, {'ok': True, 'type': t, 'stock': int(new)}
    except Exception:
        return 502, {'ok': False, 'error': 'Home Assistant did not accept the change.'}


# ---------------------------------------------------------------- status overview
def status_payload(heating, where, batteries, security=None, energy=None, networks=None):
    """Overview cards from the three payloads. Each card says 'available': False when its source is missing."""
    cards = {}
    if where.get('available'):
        home = [p for p in where['people'] if p['home'] is True]
        cards['where'] = {'available': True, 'home': len(home), 'total': len(where['people']),
                          'names': [p['person'] + (' (' + p['room'] + ')' if p.get('room') else '') for p in home][:8], 'stale': where.get('stale', False)}
    else:
        cards['where'] = {'available': False}
    if heating.get('available'):
        s = heating['summary']
        cards['heating'] = {'available': True, 'rooms': s['rooms'], 'heating': s['heating'], 'cold': s['cold'], 'coldest': s['coldest'], 'mould': heating.get('mould')}
    else:
        cards['heating'] = {'available': False}
    if batteries.get('available'):
        due = [r for r in batteries['forecast'] if r['due']]
        buy = [a for a in batteries['audit'] if a['status'] == 'BUY']
        cards['batteries'] = {'available': True, 'due': len(due), 'buy': [a['type'] for a in buy][:8],
                              'next': {'name': due[0]['name'], 'change': due[0]['change']} if due else None}
    else:
        cards['batteries'] = {'available': False}
    if security is not None:
        if security.get('available'):
            cards['security'] = dict(security['summary'], available=True)
        else:
            cards['security'] = {'available': False}
    if energy is not None:
        top = (energy.get('power') or [None])[0]
        cards['energy'] = {'available': bool(energy.get('available')), 'power': top}
    if networks is not None:
        z = networks.get('zigbee') or {}
        cards['networks'] = {'available': bool(networks.get('available')), 'zigbee': z.get('count', 0), 'offline': len(z.get('offline') or [])}
    issues = []
    for key, label in (('where', 'Where'), ('heating', 'Heating'), ('batteries', 'Batteries')):
        if not cards[key]['available']:
            issues.append(label + ' data is not available')
    if where.get('stale'):
        issues.append('Where answer is stale')
    if heating.get('frozen_count'):
        issues.append('%d radiator valve(s) look stuck' % heating['frozen_count'])
    if heating.get('mould') == 'high':
        issues.append('Mould risk is high')
    unavailable = [r['name'] for r in heating.get('rooms', []) if r['status'] == 'unavailable']
    if unavailable:
        issues.append('%d heating room(s) unavailable' % len(unavailable))
    if cards.get('networks', {}).get('offline'):
        issues.append('%d Zigbee device(s) offline' % cards['networks']['offline'])
    if cards.get('security', {}).get('unlocked'):
        issues.append('%d lock(s) unlocked' % cards['security']['unlocked'])
    if cards['batteries'].get('buy'):
        issues.append('Buy batteries: ' + ', '.join(cards['batteries']['buy']))
    return {'cards': cards, 'issues': issues}


# ---------------------------------------------------------------- security (discovered by domain / device class; read-only)
SEC_CONTACT_CLASSES = ('door', 'window', 'garage_door', 'opening')


def _is_car(name):
    n = name.lower()
    return 't-roc' in n or 'cooper e' in n


def security_payload(by_id):
    locks, contacts, alarms = [], [], []
    for eid in sorted(by_id):
        st = by_id[eid]
        a = _attrs(st)
        name = str(a.get('friendly_name') or eid.split('.', 1)[1].replace('_', ' '))[:60]
        s = str(st.get('state'))[:20]
        if _is_car(name):
            continue
        if eid.startswith('lock.'):
            locks.append({'id': eid[:80], 'name': name, 'state': s, 'ok': s == 'locked', 'available': _state_ok(st)})
        elif eid.startswith('alarm_control_panel.'):
            alarms.append({'id': eid[:80], 'name': name, 'state': s, 'available': _state_ok(st)})
        elif eid.startswith('binary_sensor.') and a.get('device_class') in SEC_CONTACT_CLASSES:
            contacts.append({'id': eid[:80], 'name': name, 'state': 'open' if s == 'on' else 'closed' if s == 'off' else s,
                             'ok': s == 'off', 'available': _state_ok(st), 'kind': a.get('device_class')})
    unlocked = [x for x in locks if x['available'] and not x['ok']]
    open_c = [x for x in contacts if x['available'] and not x['ok']]
    away = household.away_motion(by_id)
    return {'available': bool(locks or contacts or alarms or away), 'away': away, 'locks': locks, 'contacts': contacts, 'alarms': alarms,
            'summary': {'unlocked': len(unlocked), 'open': len(open_c), 'locks': len(locks), 'contacts': len(contacts)}}


# ---------------------------------------------------------------- activity (shown on the Security tab, read only)
# Rooms come from sensor.motion_recency_<room> (active/recent/fading/idle) and sensor.activity_<room>[_<extra>] (motion starts in the last 3 hours).
RECENCY = ('active', 'recent', 'fading', 'idle')
APPLIANCE_DOORS = ('fridge', 'freezer', 'oven', 'dishwasher', 'washer', 'washing', 'dryer', 'bsh_', 'doorstate')


def _activity_room(key, plan):
    """Plan room for a sensor's room word, or None. A short word ('top_floor') also matches the only plan room that starts with it."""
    hit = _room_key(key, plan)
    if hit:
        return hit
    near = [k for k in ((plan or {}).get('rooms') or {}) if k.startswith(key + '_')]
    return near[0] if len(near) == 1 else None


def activity_payload(by_id, areas=None, plan=None):
    """Per-room motion (3 hour count, how recent, detector on now, doors), grouped by the floor-plan floor. Rooms not on the plan go under 'Other'."""
    areas = areas or {}
    recency, counts = 'sensor.motion_recency_', 'sensor.activity_'
    keys = {e[len(recency):] for e in by_id if e.startswith(recency)}
    found = {}   # room word -> count sensors
    for eid in sorted(by_id):
        if not eid.startswith(counts):
            continue
        tail = eid[len(counts):]
        # activity_<room>_<extra> (a second sensor) counts towards <room>
        key = tail if tail in keys else next((k for k in sorted(keys, key=len, reverse=True) if tail.startswith(k + '_')), tail)
        # without a recency sensor, only a motion counter (history_stats has no device class or unit) is a room
        if key not in keys and (_attrs(by_id[eid]).get('unit_of_measurement') or _num(by_id[eid].get('state')) is None):
            continue
        found.setdefault(key, []).append(eid)
    rooms = {}
    for key in sorted(keys | set(found)):
        values = [_num(by_id[e].get('state')) for e in found.get(key, [])]
        values = [v for v in values if v is not None and v >= 0]
        seen = str((by_id.get(recency + key) or {}).get('state'))
        plan_key = _activity_room(key, plan)
        name = ((((plan or {}).get('rooms') or {}).get(plan_key) or {}).get('name')) or key.replace('_', ' ').title()
        rooms[plan_key or key] = {'name': str(name)[:40], 'count': int(sum(values)) if values else None,
                                  'recency': seen if seen in RECENCY else None, 'now': False, 'doors': [], 'plan_key': plan_key}
    for eid in sorted(by_id):
        st = by_id[eid]
        a = _attrs(st)
        cls = a.get('device_class')
        if not eid.startswith('binary_sensor.') or cls not in ('motion', 'occupancy', 'door'):
            continue
        k = _entity_room(eid, plan) or _room_key(areas.get(eid), plan)
        room = rooms.get(k) if k else None
        if cls != 'door':
            if room and st.get('state') == 'on':
                room['now'] = True
            continue
        name = str(a.get('friendly_name') or eid.split('.', 1)[1].replace('_', ' ')).strip()[:50]
        if not k or not _state_ok(st) or _is_car(name) or any(w in eid.lower() for w in APPLIANCE_DOORS):
            continue
        if not room:
            label = ((plan or {}).get('rooms') or {}).get(k, {}).get('name') or k.replace('_', ' ').title()
            room = rooms[k] = {'name': str(label)[:40], 'count': None, 'recency': None, 'now': False, 'doors': [], 'plan_key': k, 'door_only': True}
        same = next((d for d in room['doors'] if d['name'] == name), None)   # two integrations can report one door under one name
        if same:
            same['open'] = same['open'] or st.get('state') == 'on'
        else:
            room['doors'].append({'name': name, 'open': st.get('state') == 'on'})
    floors, placed = [], set()
    order = lambda r: (r.get('door_only', False), -(r['count'] or 0), r['name'].lower())
    clean = lambda rs: [{k: r[k] for k in ('name', 'count', 'recency', 'now', 'doors')} for r in sorted(rs, key=order)]
    for f in (plan or {}).get('floors') or []:
        on_floor = set(re.findall(r'data-room=["\']([^"\']+)', f.get('svg') or '')) - placed
        here = [r for r in rooms.values() if r['plan_key'] in on_floor]
        placed |= on_floor
        if here:
            floors.append({'title': str(f.get('title') or '')[:40], 'rooms': clean(here)})
    other = [r for r in rooms.values() if r['plan_key'] not in placed]
    if other:
        floors.append({'title': 'Other', 'rooms': clean(other)})
    motion = [r for r in rooms.values() if not r.get('door_only')]
    return {'available': bool(motion), 'floors': floors if motion else [], 'total': sum(r['count'] or 0 for r in motion),
            'now': [r['name'] for r in motion if r['now'] or r['recency'] == 'active']}


# ---------------------------------------------------------------- energy: named sources (the Octopus Energy integration, the same ones the HA Energy dashboard uses)
# Each row: (label, kind, name suffix, format). The meter / MPAN part of the entity id is found at run time, so no meter ids are stored here.
ENERGY_GROUPS = [
    ('Electricity now', 'electricity', [('Using now', 'current_demand', 'w'), ('Rate now', 'current_rate', 'rate'), ('Next rate', 'next_rate', 'rate'), ('Standing charge a day', 'current_standing_charge', 'gbp')]),
    ('Electricity', 'electricity', [('Used today', 'current_accumulative_consumption', 'kwh'), ('Cost today', 'current_accumulative_cost', 'gbp'), ('Used yesterday', 'previous_accumulative_consumption', 'kwh'), ('Cost yesterday', 'previous_accumulative_cost', 'gbp')]),
    ('Gas', 'gas', [('Used today', 'current_accumulative_consumption_kwh', 'kwh'), ('Cost today', 'current_accumulative_cost', 'gbp'), ('Rate now', 'current_rate', 'rate'), ('Standing charge a day', 'current_standing_charge', 'gbp')]),
]
ENERGY_TRACKERS = [('Electricity this week', 'sensor.octopus_energy_cost_tracker_energy_cost_electricity_week'), ('Electricity this month', 'sensor.octopus_energy_cost_tracker_energy_cost_electricity_month'),
                   ('Gas this week', 'sensor.octopus_energy_cost_tracker_energy_cost_gas_week'), ('Gas this month', 'sensor.octopus_energy_cost_tracker_energy_cost_gas_month'),
                   ('Heating cost today', 'sensor.heating_cost_today')]


def _find_octopus(by_id, kind, suffix):
    pre, suf = 'sensor.octopus_energy_%s_' % kind, '_' + suffix
    hits = [e for e in by_id if e.startswith(pre) and e.endswith(suf) and '_export_' not in e]
    return sorted(hits)[0] if hits else None


def _energy_row(label, eid, by_id, fmt):
    v = _num((by_id.get(eid) or {}).get('state')) if eid else None
    return {'name': label, 'value': None if v is None else round(v, 3), 'fmt': fmt}


def energy_payload(by_id, history=None, moment=None):
    groups = []
    for title, kind, rows in ENERGY_GROUPS:
        out = [_energy_row(label, _find_octopus(by_id, kind, suf), by_id, fmt) for label, suf, fmt in rows]
        groups.append({'title': title, 'rows': out})
    groups.append({'title': 'Running costs', 'rows': [_energy_row(label, eid, by_id, 'gbp') for label, eid in ENERGY_TRACKERS]})
    groups = [g for g in groups if any(r['value'] is not None for r in g['rows'])]
    now = next((r for g in groups for r in g['rows'] if r['name'] == 'Using now' and r['value'] is not None), None)
    more = energy.extras(by_id, history, moment)
    machines = appliances.payload(by_id, moment)
    return dict(more, appliances=machines, available=bool(groups or more['prices']['slots'] or more['graphs'] or machines['cards']), groups=groups,
                power=[{'name': 'Using now', 'value': now['value'], 'unit': 'W'}] if now else [])


# ---------------------------------------------------------------- tab registry: ONE entry per tab. slug, title, icon, builder(ctx) -> payload
def _b_heating(c):
    return heating_payload(c['by_id'], c['exclude'])


def _b_where(c):
    return where_payload(c['where_raw'], c['by_id'], c.get('now'))


def _b_batteries(c):
    return batteries_from_states(c['by_id'], c['today'])


def _b_security(c):
    return dict(security_payload(c['by_id']), activity=activity_payload(c['by_id'], (c.get('reg') or {}).get('areas'), c.get('plan')))


def _b_energy(c):
    return energy_payload(c['by_id'], c.get('history'), c.get('now'))


# ---------------------------------------------------------------- floor plan (drawing and room mapping come from floorplan.json)
def _norm(text):
    return re.sub(r'[^a-z0-9]+', '_', str(text or '').lower()).strip('_')


def valid_plan(plan):
    """Return the plan if it has floors with an svg and a rooms map, else None. The svg is only parsed in the browser, never trusted as markup:
    the page draws its polygons itself."""
    if not isinstance(plan, dict) or not isinstance(plan.get('rooms'), dict) or not isinstance(plan.get('floors'), list) or not plan['floors']:
        return None
    for f in plan['floors']:
        if not isinstance(f, dict) or not isinstance(f.get('svg'), str) or not f.get('slug') or not f.get('title'):
            return None
    return plan


def clean_details(items, limit=400):
    """Optional per-floor 3D detail shapes (furniture, lights, interior doors), as plain numbers only. Anything malformed is dropped, never raised.
    furniture: {kind, x, y, w, h} or {kind, points: [[x,y],...]}; light: {kind, x, y, room?}; door: {kind, x1, y1, x2, y2, swing: 1|-1} (x1,y1 is the hinge)."""
    def nums(d, keys):
        try:
            v = [float(d[k]) for k in keys]
        except (KeyError, TypeError, ValueError):
            return None
        return v if all(abs(x) < 100000 and x == x for x in v) else None
    out = []
    for it in (items if isinstance(items, list) else [])[:limit]:
        if not isinstance(it, dict):
            continue
        kind = it.get('kind')
        if kind == 'furniture':
            if isinstance(it.get('points'), list):
                pts = [nums({'x': q[0], 'y': q[1]}, ('x', 'y')) if isinstance(q, (list, tuple)) and len(q) == 2 else None for q in it['points'][:24]]
                if len(pts) >= 3 and all(pts):
                    out.append({'kind': kind, 'points': pts})
            else:
                v = nums(it, ('x', 'y', 'w', 'h'))
                if v and v[2] > 0 and v[3] > 0:
                    out.append({'kind': kind, 'x': v[0], 'y': v[1], 'w': v[2], 'h': v[3]})
        elif kind == 'light':
            v = nums(it, ('x', 'y'))
            if v:
                out.append({'kind': kind, 'x': v[0], 'y': v[1], 'room': str(it.get('room') or '')[:60]})
        elif kind == 'door':
            v = nums(it, ('x1', 'y1', 'x2', 'y2'))
            if v and (v[0], v[1]) != (v[2], v[3]):
                out.append({'kind': kind, 'x1': v[0], 'y1': v[1], 'x2': v[2], 'y2': v[3], 'swing': -1 if it.get('swing') == -1 else 1})
    return out


def load_plan(read_override, read_default):
    """The override file if it parses and is valid, otherwise the shipped default. Each argument is a callable returning text (or raising)."""
    for reader in (read_override, read_default):
        try:
            plan = valid_plan(_json.loads(reader()))
        except Exception:
            plan = None
        if plan:
            return plan
    return None


def _room_key(text, plan):
    """Free text (HA area, Where room, climate id) -> a room key of the plan, or None. Names in the plan's `areas` win; then the key itself; then a key at the start or end."""
    t = _norm(text)
    rooms = (plan or {}).get('rooms') or {}
    if not t:
        return None
    for k, r in rooms.items():
        if t == k or t == _norm(r.get('name')) or t in [_norm(a) for a in (r.get('areas') or [])]:
            return k
    hit = [k for k in rooms if t.startswith(k + '_') or t.endswith('_' + k)]
    return max(hit, key=len) if hit else None


# Entities that are never part of a room view: cars, outdoor cameras and appliance doors.
FLOOR_SKIP = ('t_roc', 'troc', 'cooper', 'volkswagen', 'garage_', 'bsh_', 'doorstate', 'iphone', 'camera', 'person_detected', 'pet_detected',
              'utility_room_door', 'shed', 'back_garden', 'front_door_', 'side_door_', 'outdoors')
COLD_BELOW, HOT_ABOVE = 18.0, 23.0     # used when a room has no heating target (the snug)
TARGET_BAND = 1.0


def _heat_class(cur, tgt):
    """cold = blue, warm = orange, hot = red. Against the target when there is one, else against fixed limits."""
    if cur is None:
        return None
    lo, hi = (tgt - TARGET_BAND, tgt + TARGET_BAND) if tgt is not None else (COLD_BELOW, HOT_ABOVE)
    return 'cold' if cur < lo else 'hot' if cur > hi else 'warm'


PROFILE_DIR = '/local/house-wall-profiles/'   # the round photos the wall display uses for "who is home" (www/house-wall-profiles/<first name>.png)


def _first(eid):
    return eid[7:].split('_')[0]


def _avatar(by_id, person_name):
    """URL of the profile picture for a Where person name (matched to person.* by first name), or None.
    A person.* picture is used when HA has one, else the wall display's round photo for that first name."""
    first = str(person_name or '').strip().lower().split(' ')[0]
    if not first or not first.isalnum():
        return None
    for eid in sorted(by_id or {}):
        if eid.startswith('person.'):
            a = _attrs(by_id[eid])
            fn = str(a.get('friendly_name') or eid[7:]).lower()
            if fn.split(' ')[0] == first or _first(eid) == first:
                return 'api/avatar/' + eid[7:]
    return None


ARRIVALS_DIR = '/media/arrivals'   # the Discord "arrived home" photos: <dir>/<first>/<first>_<n>_round.png, n = input_number.arrival_last_photo_<first>


def avatar_files(by_id, object_id):
    """Files to try first for a person's picture: the photo used in their last Discord arrival message, then their first arrival photo. [] if unknown."""
    oid = str(object_id)
    first = oid.split('_')[0]
    if (by_id or {}).get('person.' + oid) is None or not first.isalnum():
        return []
    n = _num(((by_id or {}).get('input_number.arrival_last_photo_' + first) or {}).get('state'))
    out = ['%s/%s/%s_%d_round.png' % (ARRIVALS_DIR, first, first, int(n))] if n is not None and 1 <= n <= 999 else []
    return out + ['%s/%s/%s_1_round.png' % (ARRIVALS_DIR, first, first)]


def avatar_path(by_id, object_id):
    """HA paths to try, in order, for a person's picture (the person.* picture under /api/image/serve, then the wall display photo), or []."""
    oid = str(object_id)
    pic = str(_attrs((by_id or {}).get('person.' + oid)).get('entity_picture') or '')
    out = [pic] if pic.startswith('/api/image/serve/') and '..' not in pic else []
    first = oid.split('_')[0]
    if (by_id or {}).get('person.' + oid) is not None and first.isalnum():
        out.append(PROFILE_DIR + first + '.png')
    return out


def _entity_room(eid, plan):
    """Room whose `entities` in the plan lists this entity explicitly (climate, motion, openings), else None."""
    for k, rc in ((plan or {}).get('rooms') or {}).items():
        ent = rc.get('entities') or {}
        listed = list(ent.get('climate') or []) + list(ent.get('motion') or []) + list(ent.get('lights') or []) + [o.get('entity') if isinstance(o, dict) else o for o in ent.get('openings') or []]
        if eid in listed:
            return k
    return None


def floor_payload(heating, where, batteries, by_id=None, areas=None, plan=None):
    """Per-room overlay for the Floor plan tab: heat class and temperature, heating and fire emoji flags, motion, people (with picture),
    door/window/lock states and a short list of things to look at. Rooms with nothing to show are left out."""
    by_id, areas = by_id or {}, areas or {}
    plan_rooms = (plan or {}).get('rooms') or {}
    rooms, notes = {}, []
    get = lambda k: rooms.setdefault(k, {'temp': None, 'target': None, 'status': None, 'heat': None, 'heating': False, 'fire': False, 'motion': False, 'lights': 0,
                                         'people': [], 'batteries': [], 'openings': []})
    for r in (heating.get('rooms') if isinstance(heating, dict) else None) or []:
        k = _entity_room(r.get('id'), plan) or _room_key(areas.get(r.get('id')), plan) or _room_key(str(r.get('id') or '').replace('climate.', ''), plan)
        if k and r.get('status') != 'unavailable':
            g = get(k)
            g['temp'], g['target'], g['status'] = r.get('current'), r.get('target'), r.get('status')
            g['heating'] = g['heating'] or bool(r.get('heating'))
            if r.get('status') == 'check':
                notes.append({'room': k, 'kind': 'valve', 'text': '%s: the radiator valve may be stuck.' % r.get('name')})
    for k, rc in plan_rooms.items():
        ent = rc.get('entities') or {}
        tg = by_id.get(ent.get('temperature'))
        if _state_ok(tg) and _num(tg.get('state')) is not None:
            get(k)['temp'] = _num(tg.get('state'))   # the room's own sensor beats the radiator valve, which sits by the radiator and reads low when a fire heats the room
        if ent.get('fire') and (by_id.get(ent['fire']) or {}).get('state') == 'on':
            get(k)['fire'] = True
        if any((by_id.get(m) or {}).get('state') == 'on' for m in ent.get('motion') or []):
            get(k)['motion'] = True
    for k, g in list(rooms.items()):
        g['heat'] = _heat_class(g['temp'], None if g['fire'] else g['target'])   # fire lit: the boiler target does not apply, use the fixed limits
    for p in (where.get('people') if isinstance(where, dict) else None) or []:
        k = _room_key(p.get('room'), plan) if p.get('home') else None
        if k:
            get(k)['people'].append({'name': str(p.get('person') or '')[:40], 'confidence': str(p.get('confidence') or '')[:12], 'picture': _avatar(by_id, p.get('person')),
                                  'odds': p.get('odds') or []})
    for b in (batteries.get('forecast') if isinstance(batteries, dict) else None) or []:
        k = _room_key(b.get('area'), plan)
        if k and b.get('due'):
            get(k)['batteries'].append({'name': str(b.get('name') or '')[:60], 'pct': b.get('pct')})
            why = '%s battery is %s%%' % (b.get('name'), round(b['pct'])) if b.get('pct') is not None else '%s battery needs changing' % b.get('name')
            when = b.get('days_to_change')
            try:
                nice = date.fromisoformat(b.get('change')).strftime('%a %d %b').replace(' 0', ' ')
            except (TypeError, ValueError):
                nice = None
            tail = '; it is overdue.' if when is not None and when < 0 else ('; change it by %s.' % nice) if nice else '.'
            notes.append({'room': k, 'kind': 'battery', 'text': why + tail})
    for eid, st in sorted(by_id.items()):
        k = _entity_room(eid, plan) or _room_key(areas.get(eid), plan)
        if k and eid.startswith('light.') and not any(w in eid.lower() for w in FLOOR_SKIP):
            if st.get('state') == 'on':
                get(k)['lights'] += 1   # lights on in the room (HA area, or the room's listed `lights`)
            continue
        if not k or any(w in eid.lower() for w in FLOOR_SKIP) or not eid.startswith(('binary_sensor.', 'lock.')):
            continue
        a = _attrs(st)
        name = str(a.get('friendly_name') or eid.split('.', 1)[1].replace('_', ' ')).strip()[:50]
        cls = a.get('device_class')
        if eid.startswith('lock.'):
            if _state_ok(st):
                get(k)['openings'].append({'name': name, 'kind': 'lock', 'open': False, 'unlocked': st.get('state') != 'locked'})
                if st.get('state') != 'locked':
                    notes.append({'room': k, 'kind': 'unlocked', 'text': '%s is unlocked.' % name})
        elif cls in ('motion', 'occupancy'):
            if st.get('state') == 'on':
                get(k)['motion'] = True
        elif cls in ('door', 'window', 'opening') and _state_ok(st):
            opened = st.get('state') == 'on'
            get(k)['openings'].append({'name': name, 'kind': 'window' if cls == 'window' else 'door', 'open': opened, 'unlocked': False})
            if opened:
                notes.append({'room': k, 'kind': 'open', 'text': '%s is open.' % name})
    home = [p for p in ((where or {}).get('people') or []) if p.get('home')]
    placed = sum(len(v['people']) for v in rooms.values())
    opens = {}
    for f in (plan or {}).get('floors') or []:
        for o in f.get('openings') or []:
            if not isinstance(o, dict) or not o.get('id'):
                continue
            st, lk = by_id.get(o.get('entity')), by_id.get(o.get('lock'))
            known = _state_ok(st) or _state_ok(lk)
            opens[str(o['id'])] = {'open': (st or {}).get('state') == 'on', 'unlocked': _state_ok(lk) and lk.get('state') != 'locked', 'known': bool(known)}
            if opens[str(o['id'])]['open'] or opens[str(o['id'])]['unlocked']:
                what = 'open' if opens[str(o['id'])]['open'] else 'unlocked'
                notes.append({'room': o.get('room'), 'kind': what if what == 'unlocked' else 'open', 'text': '%s is %s.' % (str(o.get('name') or o['id'])[:50], what)})
    shown = {'floors': [{'slug': f['slug'], 'title': f['title'], 'svg': f['svg'], 'details': clean_details(f.get('details'))} for f in (plan or {}).get('floors') or []],
             'rooms': {k: {'name': str(rc.get('name') or k)[:40], 'label': rc.get('label')} for k, rc in plan_rooms.items()}}
    return {'available': bool(rooms), 'rooms': rooms, 'notes': notes[:30], 'people_home': len(home), 'people_placed': placed, 'plan': shown, 'openings': opens}


def _b_floor(c):
    d = c['done']
    return floor_payload(d.get('heating'), d.get('where'), d.get('batteries'), c['by_id'], ((c.get('reg') or {}).get('areas')), c.get('plan'))


# ---------------------------------------------------------------- networks (PROTOTYPE: from entities only; no registry or integration calls)
def wifi_payload(by_id):
    """Mesh nodes = '<name> Internet status' sensors (TP-Link Deco style); router client counts from '*_total_*clients' sensors."""
    nodes, clients = [], {}
    for eid in sorted(by_id):
        if not eid.startswith('sensor.'):
            continue
        st = by_id[eid]
        a = _attrs(st)
        name = str(a.get('friendly_name') or eid[7:].replace('_', ' '))
        if eid.endswith('_internet_status'):
            nodes.append({'name': re.sub(r'\s*internet status$', '', name, flags=re.I)[:40], 'online': st.get('state') == 'online', 'available': _state_ok(st)})
        for key, label in (('_total_clients', 'total'), ('_total_main_wifi_clients', 'wifi'), ('_total_wired_clients', 'wired'), ('_total_iot_clients', 'iot'), ('_total_guest_wifi_clients', 'guest')):
            if eid.endswith(key) and 'router' in eid:
                v = _num(st.get('state'))
                if v is not None:
                    clients[label] = int(v)
    return {'found': bool(nodes or clients), 'nodes': nodes[:12], 'clients': clients,
            'offline': [n['name'] for n in nodes if not n['online']]}


def registry_payload(reg):
    """reg = {'matter': [devices], 'thread': [datasets]} fetched by the server over the websocket; any part may be missing."""
    reg = reg if isinstance(reg, dict) else {}
    m = [d for d in (reg.get('matter') or []) if isinstance(d, dict)]
    t = [d for d in (reg.get('thread') or []) if isinstance(d, dict)]
    mrows = [{'name': str(d.get('name') or 'Matter device')[:50], 'online': bool(d.get('online'))} for d in m]
    return {'matter': {'found': bool(mrows), 'count': len(mrows), 'offline': [r['name'] for r in mrows if not r['online']], 'devices': mrows[:20]},
            'thread': {'found': bool(t), 'networks': [{'name': str(d.get('network_name') or '')[:40], 'channel': d.get('channel'), 'preferred': bool(d.get('preferred'))} for d in t][:4]}}


def _zha_rows(zha):
    out = []
    for d in zha or []:
        if not isinstance(d, dict) or str(d.get('device_type')) == 'Coordinator':
            continue
        name = str(d.get('user_given_name') or d.get('name') or 'Zigbee device')[:60]
        lqi = _num(d.get('lqi'))
        out.append({'id': str(d.get('ieee') or name)[:40], 'name': name, 'quality': lqi, 'available': bool(d.get('available', True))})
    return out


def networks_payload(by_id, zha=None, reg=None):
    """Zigbee devices = entities that report a link quality attribute (linkquality / lqi); offline = those unavailable.
    Connectivity = binary_sensors with device_class connectivity."""
    zig, conn = {}, []
    for eid in sorted(by_id):
        st = by_id[eid]
        a = _attrs(st)
        name = str(a.get('friendly_name') or eid.split('.', 1)[1].replace('_', ' '))[:60]
        if eid.startswith('binary_sensor.') and a.get('device_class') == 'connectivity' and not _is_car(name) and not re.match(r'^\d+\.\d+\.\d+\.\d+$', name):
            conn.append({'id': eid[:80], 'name': name, 'online': st.get('state') == 'on', 'available': _state_ok(st)})
        if 'linkquality' in a or 'lqi' in a:
            q = _num(a.get('linkquality') if 'linkquality' in a else a.get('lqi'))
            zig[eid] = {'id': eid[:80], 'name': name, 'quality': q, 'available': _state_ok(st)}
    for r in _zha_rows(zha):
        zig[r['id']] = r
    zrows = sorted(zig.values(), key=lambda r: (r['available'], r['quality'] if r['quality'] is not None else 999, r['name'].lower()))
    offline = [r for r in zrows if not r['available']]
    wifi, rp = wifi_payload(by_id), registry_payload(reg)
    return {'available': bool(zrows or conn or wifi['found'] or rp['matter']['found']), 'zigbee': {'found': bool(zrows), 'count': len(zrows), 'offline': offline[:20], 'weakest': [r for r in zrows if r['available']][:5]},
            'connectivity': conn[:20], 'wifi': wifi, 'matter': rp['matter'], 'thread': rp['thread']}


def _b_networks(c):
    return networks_payload(c['by_id'], c.get('zha'), c.get('reg'))


def _b_status(c):
    d = c['done']
    return status_payload(d['heating'], d['where'], d['batteries'], d.get('security'), d.get('energy'), d.get('networks'))


def _b_bedtime(c):
    return household.bedtime_payload(c['by_id'], c['today'])


def _b_today(c):
    out = today_list.build(c['by_id'], c.get('now'), c.get('reg'))
    out['glance'] = glance.build(c['by_id'], c.get('now'), c.get('reg'), c.get('birthdays'))
    return out


# Status must stay last in build order because it reads the others; it is shown first.
TABS = [
    {'slug': 'today', 'title': 'Today', 'icon': 'mdi:calendar-today', 'build': _b_today},
    {'slug': 'status', 'title': 'Status', 'icon': 'mdi:view-dashboard', 'build': _b_status, 'last': True},
    {'slug': 'bedtime', 'title': 'Bedtime', 'icon': 'mdi:weather-night', 'build': _b_bedtime},
    {'slug': 'floor', 'title': 'Floor plan', 'icon': 'mdi:floor-plan', 'build': _b_floor, 'last': True},
    {'slug': 'heating', 'title': 'Heating', 'icon': 'mdi:radiator', 'build': _b_heating},
    {'slug': 'where', 'title': 'Where', 'icon': 'mdi:map-marker-account', 'build': _b_where},
    {'slug': 'batteries', 'title': 'Batteries', 'icon': 'mdi:battery-alert', 'build': _b_batteries},
    {'slug': 'security', 'title': 'Security', 'icon': 'mdi:shield-home', 'build': _b_security},
    {'slug': 'networks', 'title': 'Networks', 'icon': 'mdi:lan', 'build': _b_networks},
    {'slug': 'energy', 'title': 'Energy', 'icon': 'mdi:flash', 'build': _b_energy},
    {'slug': 'editor', 'title': 'Editor', 'icon': 'mdi:pencil-ruler', 'build': lambda c: {'available': True}},   # admin only (ui_server.ADMIN_ONLY_TABS); the page loads its own data
]


def build_all(by_id, where_raw, today, exclude=(), tabs=None, zha=None, now=None, reg=None, plan=None, history=None, birthdays=None):
    """Run every registered builder. A builder that raises gives {'available': False} for that tab only."""
    tabs = TABS if tabs is None else tabs
    ctx = {'by_id': by_id, 'where_raw': where_raw, 'today': today, 'exclude': exclude, 'zha': zha, 'now': now, 'reg': reg, 'plan': plan, 'history': history, 'birthdays': birthdays, 'done': {}}
    for t in sorted(tabs, key=lambda t: bool(t.get('last'))):
        try:
            ctx['done'][t['slug']] = t['build'](ctx)
        except Exception:
            ctx['done'][t['slug']] = {'available': False, 'cards': {}, 'issues': ['%s could not be built' % t['title']]}
    return {'tabs': [{'slug': t['slug'], 'title': t['title'], 'icon': t['icon']} for t in tabs], 'data': ctx['done']}

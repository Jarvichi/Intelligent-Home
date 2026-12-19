"""Pure logic for the per-room temperature: which sensors belong to a room, the room temperature, and the dry-run nudge.
No network, no HA calls, no writes. A room temperature is the mean of the room's free-standing sensors; with none,
the mean of its radiator valves (they sit by the radiator and read warm, so they are only the fallback)."""
import re

AREAS_TEMPLATE = ("{% set ns = namespace(l=[]) %}{% for a in areas() %}"
                  "{% set ns.l = ns.l + [[area_name(a), area_entities(a)]] %}{% endfor %}{{ ns.l | tojson }}")
GAIN, MIN_SET, MAX_SET, STEP = 0.5, 5.0, 25.0, 0.5
SANE = (0.0, 45.0)   # a reading outside this is a broken sensor, not a temperature


def slug(text):
    return re.sub(r'[^a-z0-9]+', '_', str(text).lower()).strip('_')


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if SANE[0] <= x <= SANE[1] else None


def room_map(area_rows, states, exclude=()):
    """HA areas [[name, [entity_id, ...]]] + states {entity_id: state dict} -> {room_slug: {'name','sensors','valves'}}.
    sensors = temperature sensors (device_class temperature, sensor domain) in the area; valves = climate entities.
    Entities whose id contains an `exclude` word are skipped (underfloor, say). Rooms with neither are left out."""
    ex = tuple(x.lower() for x in exclude if x)
    out = {}
    for name, ents in area_rows or []:
        sens, valves = [], []
        for e in ents or []:
            if any(x in e.lower() for x in ex):
                continue
            st = states.get(e) or {}
            if e.startswith('climate.'):
                valves.append(e)
            elif e.startswith('sensor.') and (st.get('attributes') or {}).get('device_class') == 'temperature':
                sens.append(e)
        if sens or valves:
            out[slug(name)] = {'name': name, 'sensors': sorted(sens), 'valves': sorted(valves)}
    return out


def apply_overrides(rooms, overrides):
    """overrides: [{room, sensors?: [..], valves?: [..], target?: entity}] replace the area-derived lists for that room."""
    rooms = {k: dict(v) for k, v in rooms.items()}
    for o in overrides or []:
        k = slug(o.get('room', ''))
        if not k:
            continue
        r = rooms.setdefault(k, {'name': o.get('room'), 'sensors': [], 'valves': []})
        for key in ('sensors', 'valves'):
            if o.get(key) is not None:
                r[key] = [e for e in o[key] if e]
        if o.get('target'):
            r['target'] = o['target']
    return rooms


def room_temperature(sensor_vals, valve_vals):
    """-> (temperature or None, source 'sensor'|'valves'|'none', count). Free-standing sensors win when any has a sane reading."""
    s = [v for v in (_f(x) for x in sensor_vals) if v is not None]
    if s:
        return round(sum(s) / len(s), 2), 'sensor', len(s)
    v = [x for x in (_f(x) for x in valve_vals) if x is not None]
    if v:
        return round(sum(v) / len(v), 2), 'valves', len(v)
    return None, 'none', 0


def would_set(target, temp, gain=GAIN, lo=MIN_SET, hi=MAX_SET, step=STEP):
    """Valve setpoint to ask for: target + gain x (target - room temperature), clamped to lo..hi, rounded to `step`.
    None when the target or the room temperature is unknown."""
    t, c = _f(target), _f(temp)
    if t is None or c is None:
        return None
    raw = max(lo, min(hi, t + gain * (t - c)))
    return round(round(raw / step) * step, 2)


def target_entity(room, rooms):
    return (rooms.get(room) or {}).get('target') or 'input_number.heating_target_' + room

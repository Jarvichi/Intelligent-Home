"""Sensors provider: current room temperature, humidity and battery level from chosen Home Assistant sensors (read only, no outside call, no database).

Only entities listed in the `sensors_entities` option (lines `entity_id|label`, for example `sensor.some_room_temperature|Snug temperature`) are ever shown,
and only when Home Assistant says their device class is temperature, humidity or battery. Nothing else is read, so nothing leaks by accident.
Per sensor: label, kind, value, unit, last_changed. A sensor that is missing, unavailable or not a number is reported as "unavailable", never guessed.
params: room=<word> optional (only sensors whose label contains the word, e.g. room=snug).
Served only to the clients named in the `sensors_clients` option (default: nobody; the ingress page can always look).
"""
import re

TOPIC = 'sensors'
DESCRIPTION = 'Current room temperatures, humidity and battery levels from a short list of house sensors: label, value, unit, last changed. params: room (optional word, e.g. snug).'
INGRESS_CLIENT = 'ingress page'
KINDS = ('temperature', 'humidity', 'battery')
ENTITY = re.compile(r'^sensor\.[a-z0-9_]{1,100}$')
MAX_SENSORS = 60


def parse_entities(raw):
    """option lines 'entity_id|label' -> [(entity_id, label)]. Bad lines are ignored; the label defaults to the entity id."""
    out, seen = [], set()
    for line in raw or []:
        eid, _, label = str(line).partition('|')
        eid, label = eid.strip().lower(), label.strip()
        if ENTITY.match(eid) and eid not in seen:
            seen.add(eid)
            out.append((eid, label[:60] or eid))
    return out[:MAX_SENSORS]


class Sensors:
    def __init__(self, opts):
        self.allowed = {str(c).strip().lower() for c in (opts.get('sensors_clients') or []) if str(c).strip()}
        self.entities = parse_entities(opts.get('sensors_entities'))

    def allows(self, client):
        return client == INGRESS_CLIENT or str(client).lower() in self.allowed


def _one(eid, label, st):
    attrs = st.get('attributes') if isinstance(st, dict) and isinstance(st.get('attributes'), dict) else {}
    kind = str(attrs.get('device_class') or '').lower()
    if st is None:
        return {'label': label, 'status': 'unavailable'}
    if kind not in KINDS:
        return {'label': label, 'status': 'not a temperature, humidity or battery sensor'}
    try:
        v = float(str(st.get('state')))
    except ValueError:
        v = None
    if v is None or v != v or abs(v) > 1e5:
        return {'label': label, 'kind': kind, 'status': 'unavailable'}
    return {'label': label, 'kind': kind, 'status': 'ok', 'value': round(v, 1), 'unit': str(attrs.get('unit_of_measurement') or ''), 'last_changed': st.get('last_changed')}


def get(c, ha, params, now):
    if not c.entities:
        raise ValueError('no sensors listed')
    room = str(params.get('room') or '').strip().lower()
    if len(room) > 40:
        raise ValueError('bad room')
    by_id = {s.get('entity_id'): s for s in (ha.get('states') or []) if isinstance(s, dict)}
    rows = [_one(eid, label, by_id.get(eid)) for eid, label in c.entities if not room or room in label.lower()]
    return {'sensors': rows, 'count': len(rows), 'room': room or None}


def text(d):
    if not d.get('sensors'):
        return 'No sensors found.'
    return '\n'.join('%s: %s' % (s['label'], ('%s%s' % (s['value'], (' ' + s['unit']) if s.get('unit') else '')) if s['status'] == 'ok' else s['status']) for s in d['sensors'])

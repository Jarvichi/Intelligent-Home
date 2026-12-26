"""Car provider: one car-state answer from Home Assistant entities (read only, no new cloud calls).

The car-to-entity mapping comes from the `cars` option, one line per car: `<id>:<fuel_type>:<field>=<entity>,<field>=<entity>,...`
(for example `car1:petrol:odometer=sensor.my_odometer,fuel=sensor.my_fuel_level`). Nothing about a car is stored in the repository.
Fields and the entity reading rules are ported from ih_transport (cars.py, car_sources): the state, unit and last update of each entity.
Only the fields below are read; position, images and controls are never passed on. Entity states are shown as numbers or short text, attributes are not copied.
Clients named in the `car_basic_clients` option get every car but only BASIC_FIELDS: the other entities are removed from the mapping before anything is read.
"""
import re

TOPIC = 'car'
DESCRIPTION = 'Car state from Home Assistant entities: odometer, fuel or charge level, range, locks, doors, service due. GET /data/car lists cars; GET /data/car/<id> reads one.'
ID = re.compile(r'^[a-z0-9][a-z0-9_-]{0,39}$')
ENTITY = re.compile(r'^[a-z_]+\.[a-z0-9_]+$')
FUEL_TYPES = ('electric', 'petrol', 'diesel', 'hybrid', 'unknown')
FIELDS = ('battery', 'fuel', 'range', 'odometer', 'charging', 'lock_state', 'doors', 'windows', 'boot', 'bonnet', 'cable', 'charge_limit', 'time_to_full',
          'voltage_12v', 'service_due', 'oil_level', 'door_fl', 'door_fr', 'door_rl', 'door_rr', 'window_fl', 'window_fr', 'window_rl', 'window_rr',
          'doors_secured', 'since_refuel', 'oil_change_in', 'service_in', 'status')
BASIC_FIELDS = ('battery', 'fuel', 'range', 'charging')     # an allow-list: a new field is hidden from basic clients until it is added here
BASIC_DESCRIPTION = 'Car battery, fuel level, range and charging only. GET /data/car lists cars; GET /data/car/<id> reads one.'
NUMERIC = ('battery', 'fuel', 'range', 'odometer', 'charge_limit', 'time_to_full', 'voltage_12v', 'service_due', 'oil_level', 'since_refuel', 'oil_change_in', 'service_in')
OPEN_FLAGS = ('doors', 'windows', 'boot', 'bonnet', 'door_fl', 'door_fr', 'door_rl', 'door_rr', 'window_fl', 'window_fr', 'window_rl', 'window_rr')
SKIP = (None, 'unknown', 'unavailable')


def parse_cars(raw):
    """option lines -> {id: {'fuel_type', 'entities': {field: entity}}}. Bad lines, unknown fields and bad entity ids are ignored."""
    out = {}
    for line in raw or []:
        ident, _, rest = str(line).partition(':')
        fuel, _, pairs = rest.partition(':')
        ident, fuel = ident.strip().lower(), fuel.strip().lower()
        if not ID.match(ident) or fuel not in FUEL_TYPES:
            continue
        ents = {}
        for pair in pairs.split(','):
            field, _, ent = pair.partition('=')
            field, ent = field.strip().lower(), ent.strip().lower()
            if field in FIELDS and ENTITY.match(ent):
                ents[field] = ent
        if ents:
            out[ident] = {'fuel_type': fuel, 'entities': ents}
    return out


def parse_basic_clients(raw):
    """option list of client names -> set of lower-case names (empty = no client is limited)."""
    return {str(c).strip().lower() for c in raw or [] if str(c).strip()}


def basic_view(cars):
    """The same cars with only the BASIC_FIELDS entities mapped. A car with none of them stays in the list."""
    return {k: {'fuel_type': v['fuel_type'], 'entities': {f: e for f, e in v['entities'].items() if f in BASIC_FIELDS}} for k, v in cars.items()}


def _number(value):
    """A finite number from a number or numeric text, else None (same rule as ih_transport cars._number)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.strip().replace(',', ''))
        except ValueError:
            return None
    if isinstance(value, (int, float)) and value == value and abs(value) != float('inf'):
        return float(value)
    return None


def _metric(field, row):
    attrs = row.get('attributes') if isinstance(row.get('attributes'), dict) else {}
    state = row.get('state')
    unit = str(attrs.get('unit_of_measurement') or '')[:20]
    if field in NUMERIC:
        n = _number(state)
        if n is None:
            return None
        return {'value': int(n) if n.is_integer() else round(n, 2), 'unit': unit, 'updated': str(row.get('last_updated') or '')[:40]}
    return {'value': str(state)[:60], 'unit': unit, 'updated': str(row.get('last_updated') or '')[:40]}


def _flag(field, row):
    """True/False from an on/off or lock entity, None when it cannot be told. For lock_state an on binary sensor means locked (the VW 'doors locked' sensor)."""
    state = str(row.get('state')).lower()
    if str(row.get('entity_id', '')).startswith('lock.'):
        return state == 'locked' if state in ('locked', 'unlocked') else None
    return state == 'on' if state in ('on', 'off') else None


def build(car_id, cfg, states, now):
    """cfg + {entity: HA state dict or None} -> car answer, or None when no entity answered."""
    metrics, flags = {}, {}
    for field, ent in cfg['entities'].items():
        row = states.get(ent)
        if not isinstance(row, dict) or row.get('state') in SKIP:
            continue
        row = dict(row, entity_id=ent)
        if field in NUMERIC or field in ('status', 'time_to_full'):
            m = _metric(field, row)
            if m:
                metrics[field] = m
        f = _flag(field, row)
        if f is not None and field not in NUMERIC:
            flags[field] = f
        elif field not in NUMERIC and field not in ('status',):
            m = _metric(field, row)
            if m:
                metrics[field] = m
    if not metrics and not flags:
        return None
    out = {'id': car_id, 'fuel_type': cfg['fuel_type'], 'metrics': metrics}
    if 'odometer' in metrics:
        out['odometer'] = metrics['odometer']['value']
    for k, field in (('fuel_pct', 'fuel'), ('charge_pct', 'battery'), ('range', 'range'), ('service_due', 'service_due')):
        if field in metrics:
            out[k] = metrics[field]['value']
    if 'range' in metrics:
        out['range_unit'] = metrics['range']['unit']
    if 'lock_state' in flags:
        out['locked'] = flags['lock_state']
    if 'doors_secured' in flags:
        out['secured'] = flags['doors_secured']
    opened = sorted(f for f in OPEN_FLAGS if flags.get(f))
    if any(f in flags for f in OPEN_FLAGS):
        out['open'] = opened
    if 'charging' in flags:
        out['charging'] = flags['charging']
    stamps = [m['updated'] for m in metrics.values() if m['updated']]
    out['updated_at'] = max(stamps) if stamps else None
    out['read_at'] = now
    return out


def listing(cars):
    return {'cars': [{'id': k, 'fuel_type': v['fuel_type'], 'fields': sorted(v['entities'])} for k, v in sorted(cars.items())]}


def get(ha, cars, params, now, basic=False):
    """basic=True (a car_basic_clients client): only BASIC_FIELDS are listed or read, and the answer carries limited=True.
    params['id'] = the car id from the path. No id: the list. Unknown id: ValueError('unknown car'). No entity readable: LookupError (served stale by the hub)."""
    ident = str(params.get('id') or '').strip().lower()
    if basic:
        cars = basic_view(cars)
    if not ident:
        return dict(listing(cars), limited=True) if basic else listing(cars)
    if ident not in cars:
        raise ValueError('unknown car')
    cfg = cars[ident]
    states, failed = {}, 0
    for ent in sorted(set(cfg['entities'].values())):
        try:
            states[ent] = ha.get('states/' + ent, 5)
        except Exception:
            states[ent] = None
            failed += 1
    out = build(ident, cfg, states, now)
    if basic:
        if not cfg['entities']:     # nothing this client may see is mapped for this car: an empty answer, not an error
            out = {'id': ident, 'fuel_type': cfg['fuel_type'], 'metrics': {}, 'updated_at': None, 'read_at': now}
        if out is not None:
            out['limited'] = True
    if out is None:
        raise LookupError('no car data')
    if failed:
        out['missing'] = failed
    return out


def text(d):
    if 'cars' in d:
        return '\n'.join('%s (%s)' % (c['id'], c['fuel_type']) for c in d['cars']) or 'No cars set up.'
    lines = ['Car %s (%s):' % (d['id'], d['fuel_type'])]
    for label, key, unit in (('Odometer', 'odometer', ''), ('Fuel', 'fuel_pct', '%'), ('Charge', 'charge_pct', '%'), ('Range', 'range', ' ' + d.get('range_unit', '')), ('Service due in', 'service_due', '')):
        if key in d:
            lines.append('%s: %g%s' % (label, d[key], unit))
    if 'locked' in d:
        lines.append('Locked: %s' % ('yes' if d['locked'] else 'no'))
    if 'open' in d:
        lines.append('Open: %s' % (', '.join(d['open']) or 'nothing'))
    if d.get('limited'):
        if 'charging' in d:
            lines.append('Charging: %s' % ('yes' if d['charging'] else 'no'))
        elif 'charging' in d['metrics']:
            lines.append('Charging: %s' % d['metrics']['charging']['value'])
        lines.append('Only battery, fuel, range and charging are available.')
    return '\n'.join(lines)

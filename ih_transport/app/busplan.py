"""Buses tab helpers: the scheduled-watch form and the stop/route lookup. Pure functions over the bus_watch settings (stops, schedule, return_leg, closed); nothing here
touches the network or the disk, so the Services class (main.py) does the reading and saving.
A "watch" is one rule {stop, time, name} on one or more weekdays. To college = the morning schedule {mon..sun: [{stop, time}]} and settings.stops; To home = the return leg's own
fixed schedule (return_leg.schedule, which wins over the computed lesson-end rule for that day) and return_leg.stops. `name` is an extra key the bus job ignores."""
import copy
import hashlib
import json
import re
from datetime import datetime, timedelta

from plugins import bus_watch

DAYS = bus_watch.DAYS
DAY_LABELS = {'mon': 'Monday', 'tue': 'Tuesday', 'wed': 'Wednesday', 'thu': 'Thursday', 'fri': 'Friday', 'sat': 'Saturday', 'sun': 'Sunday'}
JOURNEYS = {'morning': 'To college', 'return': 'To home'}
TIME = re.compile(r'(?:[01]\d|2[0-3]):[0-5]\d')
CODE = re.compile(r'[A-Za-z0-9]{3,20}')
ENTITY_DEFAULTS = {'morning_entity': 'sensor.college_bus_ih', 'publish_entity': 'sensor.college_bus_home_ih', 'promise_entity': 'sensor.college_bus_promise_ih', 'schedule_entity': 'sensor.college_bus_schedule_ih'}


class Invalid(ValueError):
    pass


def effective(settings, old):
    """The configuration bus_watch actually reads: Transport settings, with empty stops/schedule/closed/return_leg seeded from the imported config.json (same rule as bus_watch.load_cfg)."""
    s = dict(settings)
    old = old if isinstance(old, dict) else {}
    for k in ('stops', 'schedule', 'closed'):
        if not s.get(k) and old.get(k):
            s[k] = old[k]
    if not s.get('return_leg') and old.get('return'):
        s['return_leg'] = old['return']
    return s


def _legs(cfg):
    ret = cfg.get('return_leg') if isinstance(cfg.get('return_leg'), dict) else {}
    return (('morning', cfg.get('schedule') or {}, cfg.get('stops') or {}), ('return', ret.get('schedule') or {}, ret.get('stops') or {}))


def stop_options(cfg):
    """{'morning': [{key, name, code}], 'return': [...]}: the stops a watch can use."""
    out = {}
    for journey, _, stops in _legs(cfg):
        out[journey] = [{'key': k, 'name': str(v.get('name') or k), 'code': str(v.get('code') or '')} for k, v in stops.items() if isinstance(v, dict)]
    return out


def watch_id(journey, stop, time, name):
    return hashlib.sha1(json.dumps([journey, stop, time, name]).encode()).hexdigest()[:16]


def watches(cfg):
    """Every rule grouped by journey, stop, time and name, with the weekdays it runs: [{id, journey, journey_label, stop, stop_name, time, name, days}]."""
    groups = {}
    for journey, by_day, stops in _legs(cfg):
        if not isinstance(by_day, dict):
            continue
        for day in DAYS:
            for r in by_day.get(day) or []:
                if not isinstance(r, dict) or not r.get('stop') or not TIME.fullmatch(str(r.get('time') or '')):
                    continue
                name = str(r.get('name') or '')
                g = groups.setdefault((journey, r['stop'], r['time'], name), {'id': watch_id(journey, r['stop'], r['time'], name), 'journey': journey, 'journey_label': JOURNEYS[journey], 'stop': r['stop'],
                                                                              'stop_name': str((stops.get(r['stop']) or {}).get('name') or r['stop']), 'time': r['time'], 'name': name, 'days': []})
                g['days'].append(day)
    return sorted(groups.values(), key=lambda g: (g['journey'] != 'morning', g['time'], g['stop_name']))


def _remove(cfg, ident):
    found = False
    for journey, by_day, _ in _legs(cfg):
        for day in list(by_day) if isinstance(by_day, dict) else []:
            keep = []
            for r in by_day[day] or []:
                if isinstance(r, dict) and watch_id(journey, r.get('stop'), r.get('time'), str(r.get('name') or '')) == ident:
                    found = True
                else:
                    keep.append(r)
            by_day[day] = keep
    return found


def _clean(value):
    if not isinstance(value, dict) or set(value) - {'name', 'days', 'time', 'journey', 'stop', 'new_stop'}:
        raise Invalid('Check the watch details.')
    name = str(value.get('name') or '').strip()
    if not name or len(name) > 60 or any(ord(c) < 32 for c in name):
        raise Invalid('Give the watch a name (up to 60 characters).')
    days = value.get('days')
    if not isinstance(days, list) or not days or any(d not in DAYS for d in days):
        raise Invalid('Choose at least one day.')
    if not isinstance(value.get('time'), str) or not TIME.fullmatch(value['time']):
        raise Invalid('Enter the usual bus time as HH:MM.')
    if value.get('journey') not in JOURNEYS:
        raise Invalid('Choose the direction.')
    return name, [d for d in DAYS if d in days], value['time'], value['journey']


def apply_watch(cfg, value, ident=None):
    """Return the settings to save ({stops, schedule} or {return_leg}) after adding the watch `value` (replacing watch `ident` when given). cfg is not changed."""
    name, days, time, journey = _clean(value)
    work = {'schedule': copy.deepcopy(cfg.get('schedule') or {}), 'stops': copy.deepcopy(cfg.get('stops') or {}),
            'return_leg': copy.deepcopy(cfg.get('return_leg') if isinstance(cfg.get('return_leg'), dict) else {})}
    if ident is not None and not _remove(work, ident):
        raise Invalid('That watch no longer exists.')
    if journey == 'morning':
        stops, by_day = work['stops'], work['schedule']
    else:
        leg = work['return_leg']
        leg.setdefault('direction', 'outbound'); leg.setdefault('stops', {}); leg.setdefault('schedule', {})
        stops, by_day = leg['stops'], leg['schedule']
    key = value.get('stop')
    new = value.get('new_stop')
    if new:
        if not isinstance(new, dict) or set(new) - {'name', 'code', 'lat', 'lon'}:
            raise Invalid('Check the new stop.')
        sname, code = str(new.get('name') or '').strip(), str(new.get('code') or '').strip()
        try:
            lat, lon = float(new.get('lat')), float(new.get('lon'))
        except (TypeError, ValueError):
            raise Invalid('Enter the new stop latitude and longitude as numbers.') from None
        if not sname or len(sname) > 80 or not CODE.fullmatch(code) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise Invalid('Check the new stop name, code, latitude and longitude.')
        key = re.sub(r'[^a-z0-9]+', '_', sname.lower()).strip('_')[:30] or code.lower()
        while key in stops and stops[key].get('code') != code:
            key += '_'
        stops[key] = {'name': sname, 'code': code, 'lat': lat, 'lon': lon}
    if not isinstance(key, str) or key not in stops:
        raise Invalid('Choose a stop.')
    if journey == 'return' and not leg.get('stop'):
        leg['stop'] = key
    for day in days:
        rules = [r for r in (by_day.get(day) or []) if isinstance(r, dict)]
        if any(r.get('stop') == key and r.get('time') == time for r in rules):
            raise Invalid('There is already a bus at that stop and time on %s.' % DAY_LABELS[day])
        rules.append({'stop': key, 'time': time, 'name': name})
        by_day[day] = sorted(rules, key=lambda r: str(r.get('time')))
    return {'stops': work['stops'], 'schedule': work['schedule']} if journey == 'morning' else {'return_leg': work['return_leg']}


def delete_watch(cfg, ident):
    """Settings to save after removing watch `ident` ({schedule} or {return_leg})."""
    found = next((w for w in watches(cfg) if w['id'] == ident), None)
    if not found:
        raise Invalid('That watch no longer exists.')
    work = {'schedule': copy.deepcopy(cfg.get('schedule') or {}), 'stops': {}, 'return_leg': copy.deepcopy(cfg.get('return_leg') if isinstance(cfg.get('return_leg'), dict) else {})}
    _remove(work, ident)
    return {'schedule': work['schedule']} if found['journey'] == 'morning' else {'return_leg': work['return_leg']}


def entity_rows(schedule_item, prefix='Bus home: '):
    """Fallback rows from the published schedule sensor when no local schedule exists: [{journey, day, stop_name, time}]."""
    rows = ((schedule_item or {}).get('attributes') or {}).get('rows') or {}
    out = []
    for day in DAYS:
        for x in rows.get(day) or []:
            if isinstance(x, list) and len(x) >= 2 and TIME.fullmatch(str(x[1])):
                name = str(x[0]); back = name.startswith(prefix)
                out.append({'journey': 'return' if back else 'morning', 'day': day, 'stop_name': name[len(prefix):] if back else name, 'time': str(x[1]), 'name': ''})
    return out


def rule_rows(cfg, fallback=()):
    """Flat [{journey, day, stop, stop_name, time, name}] for the lookup: the local schedule (morning, return fixed rules, and the computed return rule), else the published rows."""
    out = []
    for journey, by_day, stops in _legs(cfg):
        for day in DAYS:
            rules = (by_day.get(day) or []) if isinstance(by_day, dict) else []
            if journey == 'return' and not rules:
                try:
                    rules = bus_watch.return_rules_day(cfg, day)
                except Exception:
                    rules = []
            for r in rules:
                if isinstance(r, dict) and r.get('stop') and TIME.fullmatch(str(r.get('time') or '')):
                    out.append({'journey': journey, 'day': day, 'stop': r['stop'], 'stop_name': str((stops.get(r['stop']) or {}).get('name') or r['stop']), 'time': r['time'], 'name': str(r.get('name') or '')})
    return out or list(fallback)


def next_buses(rows, now, stop='', journey='', limit=8, closed=()):
    """The next scheduled (usual) buses from `now`, looking 14 days ahead: [{date, day, time, when, stop_name, journey_label, name, closed?}]. These are the usual buses, not a full timetable."""
    pick = [r for r in rows if (not stop or r.get('stop') == stop or r.get('stop_name') == stop) and (not journey or r['journey'] == journey)]
    out = []
    for offset in range(15):
        day = (now + timedelta(days=offset)).date()
        for r in sorted((r for r in pick if r['day'] == DAYS[day.weekday()]), key=lambda r: r['time']):
            at = datetime.combine(day, datetime.strptime(r['time'], '%H:%M').time(), tzinfo=now.tzinfo)
            if at < now:
                continue
            item = {'date': day.isoformat(), 'day': DAY_LABELS[DAYS[day.weekday()]], 'time': r['time'], 'when': 'Today' if offset == 0 else 'Tomorrow' if offset == 1 else DAY_LABELS[DAYS[day.weekday()]] + ' ' + day.strftime('%d %b'),
                    'stop_name': r['stop_name'], 'journey_label': JOURNEYS[r['journey']], 'name': r.get('name', '')}
            why = bus_watch.closed_reason(list(closed), day) if closed else None
            if why:
                item['closed'] = str(why)
            out.append(item)
        if len(out) >= limit:
            break
    return out[:limit]

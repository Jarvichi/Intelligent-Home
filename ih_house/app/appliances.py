"""Energy tab: dishwasher and oven cards, and the one fixed overnight wash action. Appliances are recognised by the kind of
entities they have (Home Connect naming), so no serial numbers are stored here. Pure functions apart from start_wash."""
import re
from datetime import datetime, timezone

WASH = 'overnight_wash'   # script.overnight_wash is the ONLY thing this file can start
ACTIVE = ('Run', 'Pause', 'DelayedStart')
STATUS = '_bsh_common_status_operationstate'
MARKS = (('dishwasher', 'Dishwasher', re.compile(r'^[a-z_]+\.(.+?)_dishcare_dishwasher_')),
         ('oven', 'Oven', re.compile(r'^sensor\.(.+?)_cooking_oven_status_currentcavitytemperature$')))


def _value(by_id, eid):
    v = str((by_id.get(eid) or {}).get('state') or '')
    return None if v in ('', 'unknown', 'unavailable', 'None') else v


def _words(text):
    """'...OperationState.DelayedStart' -> 'Delayed start', '...Program.Eco50' -> 'Eco 50'."""
    if not text:
        return None
    name = text.rsplit('.', 1)[-1]
    name = re.sub(r'(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Z])', ' ', name)
    return name[:1].upper() + name[1:].lower()


def _number(text):
    try:
        n = float(text)
    except (TypeError, ValueError):
        return None
    return round(n) if -1000 < n < 1000 else None


def _finish(text):
    try:
        t = datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _card(by_id, kind, title, pre, now):
    state = _value(by_id, 'sensor.' + pre + STATUS)
    raw = state.rsplit('.', 1)[-1] if state else ''
    door = _value(by_id, 'binary_sensor.' + pre + '_bsh_common_status_doorstate')
    out = {'kind': kind, 'title': title, 'state': _words(state), 'program': None, 'progress': None, 'left_min': None, 'finish': None,
           'door': {'on': 'Open', 'off': 'Closed'}.get(door)}
    if raw in ACTIVE:
        out['program'] = _words(_value(by_id, 'sensor.' + pre + '_active_program') or _value(by_id, 'sensor.' + pre + '_selected_program'))
        out['progress'] = _number(_value(by_id, 'sensor.' + pre + '_bsh_common_option_programprogress'))
        end = _finish(_value(by_id, 'sensor.' + pre + '_bsh_common_option_remainingprogramtime'))
        if end and end > now:
            out['finish'] = end.timestamp()
            out['left_min'] = int((end - now).total_seconds() + 59) // 60
    if kind == 'oven':
        out['temp'] = _number(_value(by_id, 'sensor.' + pre + '_cooking_oven_status_currentcavitytemperature'))
        out['target'] = _number(_value(by_id, 'number.' + pre + '_cooking_oven_option_setpointtemperature'))
    return out


def payload(by_id, now=None):
    """{cards: [dishwasher, oven] (only those found), wash: True when script.overnight_wash can be run}."""
    now = now or datetime.now(timezone.utc)
    cards = []
    for kind, title, mark in MARKS:
        pres = sorted(m.group(1) for m in (mark.match(e) for e in by_id) if m)
        pre = next((p for p in pres if 'sensor.' + p + STATUS in by_id), None)
        if pre:
            cards.append(_card(by_id, kind, title, pre, now))
    wash = by_id.get('script.' + WASH)
    return {'cards': cards, 'wash': bool(wash) and wash.get('state') != 'unavailable'}


def start_wash(body, ha):
    """POST /api/overnight_wash {confirm: true} -> (http code, dict). Nothing in the body chooses what runs."""
    if not isinstance(body, dict) or body.get('confirm') is not True:
        return 400, {'ok': False, 'error': 'Bad request.'}
    try:
        ha.call_service('script', WASH)
    except Exception:
        return 502, {'ok': False, 'error': 'Home Assistant did not accept the request.'}
    return 200, {'ok': True}

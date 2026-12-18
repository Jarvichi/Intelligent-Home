"""Octopus provider: facts for the Octoplus free-electricity hours (read only, no outside call, no new secret). Facts only: it never books anything.

Entities are found by name (the Octopus Energy integration's token sensor and power-up event entity), nothing is hard-coded.
Returns: the token balance, the free-hour slots on offer (code, start, end, token_cost), how many booked free hours have not ended yet,
and the mean hourly kWh per weekday and hour over the last 8 weeks (Home Assistant long-term statistics, hours in the house time zone).
The booking decision lives in the ih_jobs `octopus_booking` plugin.
"""
from datetime import datetime, timedelta, timezone

TOPIC = 'octopus'
DESCRIPTION = ('Octoplus free-hour facts from Home Assistant: token balance, free-hour slots on offer (code, start, end, token_cost), booked free hours still to come, '
               'and mean hourly kWh per weekday and hour over the last 8 weeks. Facts only, never books.')
TOKEN_SUFFIX = '_octoplus_weekend_happy_hour_tokens'
EVENT_SUFFIX = '_octoplus_power_up_events'
WEEKS = 8
MAX_SLOTS = 60


def parse_dt(value):
    """Aware datetime from an ISO text, epoch seconds or a datetime; None when unreadable."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return datetime.fromtimestamp(value, timezone.utc)
    try:
        d = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def find_entities(states):
    """(token entity id, event entity id) from the full states list; '' when not found. First match in sorted order."""
    tok = ev = ''
    for eid in sorted(s.get('entity_id', '') for s in states or [] if isinstance(s, dict)):
        if not tok and eid.startswith('sensor.octopus_energy_') and eid.endswith(TOKEN_SUFFIX):
            tok = eid
        if not ev and eid.startswith('event.octopus_energy_') and eid.endswith(EVENT_SUFFIX):
            ev = eid
    return tok, ev


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def clean_slots(raw, now):
    """Future slots with a code and readable times, sorted by start: [{code, start, end, token_cost}] (ISO UTC text)."""
    out = []
    for s in raw or []:
        if not isinstance(s, dict) or not s.get('code'):
            continue
        a, b = parse_dt(s.get('start')), parse_dt(s.get('end'))
        if not a or not b or b <= a or a <= now:
            continue
        out.append({'code': str(s['code'])[:80], 'start': a.astimezone(timezone.utc).isoformat(), 'end': b.astimezone(timezone.utc).isoformat(),
                    'token_cost': _int(s.get('token_cost'))})
    return sorted(out, key=lambda x: (x['start'], x['code']))[:MAX_SLOTS]


def future_booked(events, now):
    n = 0
    for e in events or []:
        end = parse_dt(e.get('end')) if isinstance(e, dict) else None
        if end and end > now:
            n += 1
    return n


def usage_profile(rows, now, tz, weeks=WEEKS):
    """[{weekday, hour, kwh, samples}] mean kWh per local weekday (0 = Monday) and hour. rows: [{'start': epoch s or ISO, 'change': kWh}]."""
    since = now - timedelta(weeks=weeks)
    sums, counts = {}, {}
    for r in rows or []:
        t, kwh = parse_dt(r.get('start')), r.get('change')
        if t is None or isinstance(kwh, bool) or not isinstance(kwh, (int, float)) or kwh < 0 or t < since or t >= now:
            continue
        lt = t.astimezone(tz)
        k = (lt.weekday(), lt.hour)
        sums[k] = sums.get(k, 0.0) + kwh
        counts[k] = counts.get(k, 0) + 1
    return [{'weekday': k[0], 'hour': k[1], 'kwh': round(sums[k] / counts[k], 4), 'samples': counts[k]} for k in sorted(sums)]


def _ms_to_s(v):
    return v / 1000.0 if isinstance(v, (int, float)) and v > 1e11 else v


def _zone(ha):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo((ha.get('config', 5) or {}).get('time_zone') or 'UTC'), (ha.get('config', 5) or {}).get('time_zone') or 'UTC'
    except Exception:
        return timezone.utc, 'UTC'


def _history(ha, now, tz):
    """(profile list, ok). Never raises: no statistic or a failed read gives ([], False)."""
    try:
        ids = ha.ws({'type': 'recorder/list_statistic_ids', 'statistic_type': 'sum'}) or []
        cands = sorted(i['statistic_id'] for i in ids if isinstance(i, dict) and str(i.get('statistic_id', '')).startswith('octopus_energy:electricity_')
                       and str(i['statistic_id']).endswith('_previous_accumulative_consumption'))
        if not cands:
            return [], False
        res = ha.ws({'type': 'recorder/statistics_during_period', 'start_time': (now - timedelta(weeks=WEEKS)).isoformat(), 'end_time': now.isoformat(),
                     'statistic_ids': [cands[0]], 'period': 'hour', 'types': ['change']}) or {}
        rows = [{'start': _ms_to_s(r.get('start')), 'change': r.get('change')} for r in res.get(cands[0], []) if isinstance(r, dict)]
        prof = usage_profile(rows, now, tz)
        return prof, bool(prof)
    except Exception:
        return [], False


def build(tokens_state, event_state, profile, usage_ok, tzname, now):
    """Answer from the two entity states (HA state dicts or None) and the usage profile."""
    nowdt = datetime.fromtimestamp(now, timezone.utc)
    attrs = (event_state or {}).get('attributes') if isinstance((event_state or {}).get('attributes'), dict) else {}
    slots = clean_slots(attrs.get('available_events'), nowdt)
    return {'tokens': _int((tokens_state or {}).get('state')), 'available': slots, 'booked_future': future_booked(attrs.get('events'), nowdt),
            'usage': profile, 'usage_ok': bool(usage_ok), 'weeks': WEEKS, 'timezone': tzname, 'read_at': now}


def get(ha, params, now):
    """No Octopus token sensor or event entity found: LookupError (the hub serves its last good answer stale)."""
    tok, ev = find_entities(ha.get('states', 15))
    if not tok and not ev:
        raise LookupError('no Octopus token sensor or power-up event entity found')
    ts = ha.get('states/' + tok, 5) if tok else None
    es = ha.get('states/' + ev, 5) if ev else None
    tz, tzname = _zone(ha)
    prof, ok = _history(ha, datetime.fromtimestamp(now, timezone.utc), tz)
    return build(ts, es, prof, ok, tzname, now)


def text(d):
    toks = 'unknown' if d.get('tokens') is None else str(d['tokens'])
    s = '%s token(s), %d free-hour slot(s) on offer, %d booked still to come' % (toks, len(d.get('available') or []), d.get('booked_future') or 0)
    return s + ('' if d.get('usage_ok') else ' (no usage history)')

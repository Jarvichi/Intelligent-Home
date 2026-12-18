"""Octopus free-electricity provider: today's free sessions, bookable Power Up slots with token cost, and the token balance.

Read only, current state only (no database, no outside call, no new secret). Entities are found by name pattern from the Home Assistant state list:
  event.*octoplus_free_electricity_session_events  attribute `events`            -> sessions (the live ones are set here, not in available/joined lists)
  event.*octoplus_power_up_events                  attribute `available_events`  -> bookable slots, each with `token_cost`
  sensor.*octoplus_weekend_happy_hour_tokens       state                         -> token balance
When none of the three entities exists or all are unavailable the provider raises and the hub serves its last good answer flagged stale.
"""
import re
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    LOCAL = ZoneInfo('Europe/London')
except Exception:       # no tz database: fall back to UTC
    LOCAL = timezone.utc

TOPIC = 'octopus_free'
DESCRIPTION = "Octopus free electricity: today's sessions (start, end, live now), bookable Power Up slots with token cost, and the token balance."
FREE = re.compile(r'^event\.[a-z0-9_]*octoplus_free_electricity_session_events$')
POWER_UP = re.compile(r'^event\.[a-z0-9_]*octoplus_power_up_events$')
TOKENS = re.compile(r'^sensor\.[a-z0-9_]*octoplus_weekend_happy_hour_tokens$')
BAD = ('unavailable', 'unknown', 'none', '')
MAX_ITEMS = 100
UPCOMING_DAYS = 14


def _dt(v):
    try:
        d = datetime.fromisoformat(str(v).replace('Z', '+00:00'))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f == int(f) else f


def _slot(it, now_dt, with_cost):
    if not isinstance(it, dict):
        return None
    s, e = _dt(it.get('start')), _dt(it.get('end'))
    if not s or not e:
        return None
    out = {'start': s.astimezone(LOCAL).isoformat(timespec='minutes'), 'end': e.astimezone(LOCAL).isoformat(timespec='minutes'),
           'minutes': _num(it.get('duration_in_minutes')) or int((e - s).total_seconds() // 60), 'live_now': s <= now_dt < e, '_s': s, '_e': e}
    if with_cost:
        out['token_cost'] = _num(it.get('token_cost'))
    return out


def _clean(rows):
    for r in rows:
        r.pop('_s', None), r.pop('_e', None)
    return rows


def read(states, now):
    """HA state list, epoch seconds -> (answer dict, entities seen, entities usable)."""
    now_dt = datetime.fromtimestamp(now, timezone.utc)
    day0 = now_dt.astimezone(LOCAL).replace(hour=0, minute=0, second=0, microsecond=0)
    day1, horizon = day0 + timedelta(days=1), day0 + timedelta(days=1 + UPCOMING_DAYS)
    sessions, slots, balance, seen, ok = [], [], None, 0, 0
    for st in states if isinstance(states, list) else []:
        eid = st.get('entity_id') if isinstance(st, dict) else None
        if not isinstance(eid, str):
            continue
        attrs = st.get('attributes') if isinstance(st.get('attributes'), dict) else {}
        good = str(st.get('state')).strip().lower() not in BAD
        if FREE.match(eid):
            seen += 1
            ok += good
            sessions += [x for x in (_slot(i, now_dt, False) for i in attrs.get('events') or []) if x]
        elif POWER_UP.match(eid):
            seen += 1
            ok += good
            slots += [x for x in (_slot(i, now_dt, True) for i in attrs.get('available_events') or []) if x]
        elif TOKENS.match(eid):
            seen += 1
            ok += good
            balance = _num(st.get('state')) if good else balance
    sessions.sort(key=lambda r: r['_s'])
    slots.sort(key=lambda r: r['_s'])
    today = [r for r in sessions if day0 <= r['_s'].astimezone(LOCAL) < day1]
    upcoming = [r for r in sessions if day1 <= r['_s'].astimezone(LOCAL) < horizon]
    bookable = [r for r in slots if r['_e'] > now_dt][:MAX_ITEMS]
    ans = {'today': _clean(today), 'upcoming': _clean(upcoming[:MAX_ITEMS]), 'live_now': any(r['live_now'] for r in today),
           'bookable': _clean(bookable), 'tokens': balance,
           'affordable': [r['start'] for r in bookable if balance is not None and r.get('token_cost') is not None and r['token_cost'] <= balance]}
    return ans, seen, ok


def get(c, ha, params, now):
    ans, seen, ok = read(ha.get('states'), now)
    if not ok:
        raise LookupError('Octopus free-electricity entities not found or unavailable')     # the hub then serves the last good answer, flagged stale
    return ans


def text(d):
    lines = []
    for r in d.get('today') or []:
        lines.append('Free today %s-%s%s' % (r['start'][11:16], r['end'][11:16], ' (live now)' if r['live_now'] else ''))
    if not lines:
        lines.append('No free-electricity session today.')
    for r in d.get('bookable') or []:
        lines.append('Bookable %s-%s, %s tokens' % (r['start'][:16].replace('T', ' '), r['end'][11:16], r.get('token_cost')))
    lines.append('Tokens: %s' % d.get('tokens'))
    return '\n'.join(lines)

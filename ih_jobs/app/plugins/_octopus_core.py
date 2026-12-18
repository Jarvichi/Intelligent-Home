"""octopus_booking helper: pure decision logic (no network). Picks which Octoplus free-hour slots to book.

A slot is a dict from the integration's `available_events`: {code, start, end, token_cost}.
Score of a slot = the kWh the house normally uses in that time, from the last weeks of real hourly usage
(per weekday and hour). The more the house normally uses then, the more a free hour saves."""
from datetime import datetime, timedelta, timezone

DEFAULT_COST = 2          # tokens, when a slot carries no token_cost (same as the old automation)
DEFAULT_KWH = 0.8         # score of an hour with no history at all (same as the old automation's fallback)
COST_PENALTY = 0.1        # score lost per token spent: a cheaper pair wins a near tie


def parse_dt(value):
    """Aware datetime from an ISO text, an epoch number or a datetime. None when it cannot be read."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc)
    try:
        d = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def token_cost(slot):
    try:
        return max(0, int(slot.get('token_cost', DEFAULT_COST)))
    except (TypeError, ValueError):
        return DEFAULT_COST


def clean_slots(raw, now):
    """Usable future slots, sorted by start. Drops entries without a code or readable times."""
    out = []
    for s in raw or []:
        if not isinstance(s, dict) or not s.get('code'):
            continue
        a, b = parse_dt(s.get('start')), parse_dt(s.get('end'))
        if not a or not b or b <= a or a <= now:
            continue
        out.append({'code': str(s['code']), 'start': a, 'end': b, 'cost': token_cost(s)})
    return sorted(out, key=lambda x: (x['start'], x['code']))


def usage_profile(rows, now, tz, weeks=8):  # kept for tests and callers that hold raw hourly rows
    """{(weekday, hour): mean kWh} over the last `weeks` weeks.
    rows: [{'start': epoch seconds or ISO text of the hour, 'change': kWh used in that hour}]. Hours are placed in local time `tz`."""
    since = now - timedelta(weeks=weeks)
    sums, counts = {}, {}
    for r in rows or []:
        t, kwh = parse_dt(r.get('start')), r.get('change')
        if t is None or not isinstance(kwh, (int, float)) or kwh < 0 or t < since or t >= now:
            continue
        lt = t.astimezone(tz)
        key = (lt.weekday(), lt.hour)
        sums[key] = sums.get(key, 0.0) + kwh
        counts[key] = counts.get(key, 0) + 1
    return {k: sums[k] / counts[k] for k in sums}


def slot_kwh(slot, profile, tz):
    """Expected kWh the house uses during the slot: each local hour it touches counts for the part of the hour it covers."""
    total, cur = 0.0, slot['start']
    while cur < slot['end']:
        lt = cur.astimezone(tz)
        hour_end = (lt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).astimezone(timezone.utc)
        part = (min(hour_end, slot['end']) - cur).total_seconds() / 3600.0
        total += part * profile.get((lt.weekday(), lt.hour), DEFAULT_KWH)
        cur = min(hour_end, slot['end'])
    return total


def pair_options(slots, tokens, profile, tz):
    """Every back-to-back pair (first ends exactly when the second starts) whose total cost fits `tokens`, best first.
    Order: highest score (kWh saved minus a small token penalty), then lower cost, then earlier."""
    opts = []
    for a in slots:
        for b in slots:
            if a is b or a['end'] != b['start']:
                continue
            cost = a['cost'] + b['cost']
            if cost > tokens:
                continue
            kwh = slot_kwh(a, profile, tz) + slot_kwh(b, profile, tz)
            opts.append({'slots': [a, b], 'cost': cost, 'kwh': kwh, 'score': kwh - COST_PENALTY * cost})
    opts.sort(key=lambda o: (-round(o['score'], 6), o['cost'], o['slots'][0]['start']))
    return opts


def choose_pairs(slots, tokens, profile, tz, max_pairs=2):
    """Best pair that fits the tokens, then the best pair that still fits what is left, and so on (up to max_pairs).
    A slot is used once; a later pair never overlaps an earlier one."""
    chosen, left, free = [], tokens, list(slots)
    while len(chosen) < max_pairs:
        opts = pair_options(free, left, profile, tz)
        if not opts:
            break
        best = opts[0]
        chosen.append(best)
        left -= best['cost']
        used = {s['code'] for s in best['slots']}
        lo, hi = best['slots'][0]['start'], best['slots'][1]['end']
        free = [s for s in free if s['code'] not in used and not (s['start'] < hi and s['end'] > lo)]
    return chosen


def future_booked(events, now):
    """Count of booked free-hour events that have not ended yet (the integration's `events` attribute)."""
    n = 0
    for e in events or []:
        end = parse_dt(e.get('end')) if isinstance(e, dict) else None
        if end and end > now:
            n += 1
    return n


def describe(pair, tz):
    a, b = pair['slots']
    s, e = a['start'].astimezone(tz), b['end'].astimezone(tz)
    return '%s %s-%s' % (s.strftime('%a %d %b'), s.strftime('%H:%M'), e.strftime('%H:%M'))


def decide(now, tz, tokens, available, booked_events, profile, max_pairs=2, paused=False):
    """The whole decision as plain data. action is 'book' (pairs chosen), or 'wait' with a plain reason.
    This function never books anything: the caller does, only in live mode."""
    d = {'action': 'wait', 'reason': '', 'tokens': tokens, 'pairs': [], 'slots': []}
    slots = clean_slots(available, now)
    d['slots'] = [{'code': s['code'], 'start': s['start'].isoformat(), 'end': s['end'].isoformat(), 'cost': s['cost'],
                   'kwh': round(slot_kwh(s, profile, tz), 2)} for s in slots]
    if paused:
        d['reason'] = 'paused (the pause switch is off)'
        return d
    if tokens is None:
        d['reason'] = 'token sensor unreadable'
        return d
    if tokens < 1:
        d['reason'] = 'no tokens banked (%s)' % tokens
        return d
    n = future_booked(booked_events, now)
    if n:
        d['reason'] = '%d free hour(s) already booked, waiting until they are over' % n
        return d
    if not slots:
        d['reason'] = 'no free-hour slots on offer'
        return d
    pairs = choose_pairs(slots, tokens, profile, tz, max_pairs)
    if not pairs:
        d['reason'] = 'no back-to-back pair fits %d token(s)' % tokens
        return d
    d['action'] = 'book'
    d['pairs'] = [{'codes': [s['code'] for s in p['slots']], 'text': describe(p, tz), 'cost': p['cost'], 'kwh': round(p['kwh'], 2),
                   'score': round(p['score'], 2)} for p in pairs]
    d['reason'] = '%d pair(s) fit %d token(s)' % (len(pairs), tokens)
    return d


def status_text(decision, live):
    """Status line for the Kindle text helper: dry run says what it would do; live keeps the old 'booked ...' wording."""
    if decision['action'] != 'book':
        return None
    texts = ', '.join(p['text'] for p in decision['pairs'])
    return ('booking ' if live else 'would book ') + texts


def profile_from_hub(rows):
    """{(weekday, hour): kWh} from the ih_data `octopus` topic's `usage` list [{weekday, hour, kwh}]. Bad rows dropped."""
    out = {}
    for r in rows or []:
        try:
            k = (int(r['weekday']), int(r['hour']))
            v = float(r['kwh'])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= k[0] <= 6 and 0 <= k[1] <= 23 and v >= 0:
            out[k] = v
    return out

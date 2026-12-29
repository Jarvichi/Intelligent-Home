"""Energy tab extras: next 24 hours of prices, saving and free electricity sessions, 24 hour demand and gas graphs.
Pure functions (callers pass states, history rows and `now`). Entities are found by name pattern, so no meter or account numbers are stored here."""
from datetime import datetime, timedelta, timezone

from ihlib import series

PREFIX = 'octopus_energy_'
BUCKET_S = 15 * 60
GRAPH_S = 24 * 3600


def find(by_id, domain, kind, suffix):
    """First import entity `<domain>.octopus_energy[_<kind>]_..._<suffix>`, or None. Export meters are skipped."""
    pre = '%s.%s%s' % (domain, PREFIX, kind + '_' if kind else '')
    hits = sorted(e for e in by_id if e.startswith(pre) and e.endswith('_' + suffix) and '_export_' not in e)
    return hits[0] if hits else None


def graph_entities(by_id):
    """{graph key: entity id} for the history the server has to read."""
    out = {'demand': find(by_id, 'sensor', 'electricity', 'current_demand'),
           'gas': find(by_id, 'sensor', 'gas', 'current_accumulative_consumption_kwh')}
    return {k: v for k, v in out.items() if v}


def _ts(text):
    try:
        return series.ts_of(text)
    except (TypeError, ValueError):
        return None


def _attrs(by_id, eid):
    a = (by_id.get(eid) or {}).get('attributes') if eid else None
    return a if isinstance(a, dict) else {}


def _num(v):
    if isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if -1e9 < n < 1e9 else None


def prices(by_id, now):
    """{slots: [{start, end, price}] for the next 24 hours, cheap: {start, end, price} or None}. price is GBP/kWh, times are epoch seconds.
    `cheap` is the first unbroken run of slots at the lowest price; None when every slot costs the same."""
    t0, seen = now.timestamp(), {}
    for suffix in ('current_day_rates', 'next_day_rates'):
        rows = _attrs(by_id, find(by_id, 'event', 'electricity', suffix)).get('rates')
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict):
                continue
            a, b, p = _ts(r.get('start')), _ts(r.get('end')), _num(r.get('value_inc_vat'))
            if a is not None and b is not None and p is not None and b > t0 and a < t0 + GRAPH_S:
                seen[a] = {'start': a, 'end': b, 'price': round(p, 6)}
    slots = [seen[k] for k in sorted(seen)]
    cheap = None
    if slots:
        low = min(s['price'] for s in slots)
        if low < max(s['price'] for s in slots):
            i = next(n for n, s in enumerate(slots) if s['price'] == low)
            end = slots[i]['end']
            for s in slots[i + 1:]:
                if s['price'] != low or s['start'] != end:
                    break
                end = s['end']
            cheap = {'start': slots[i]['start'], 'end': end, 'price': low}
    return {'slots': slots, 'cheap': cheap}


# (title, event entity suffixes with the list attribute, binary sensor suffixes). Octopus renamed saving sessions to
# "power down" and free electricity to "power up", so both names are read.
SESSIONS = [
    ('Saving sessions', ('saving_session_events', 'power_down_events'), ('octoplus_saving_sessions',)),
    ('Free electricity', ('free_electricity_session_events', 'power_up_events'), ('free_electricity_session',)),
]


def sessions(by_id, now):
    """[{title, known, now: {start, end} or None, next: {start, end} or None}]. A kind with no entity at all is left out.
    `known` is False when nothing readable is published, so the page does not claim that there is no session."""
    t = now.timestamp()
    out = []
    for title, events, sensors in SESSIONS:
        found, known, spans = False, False, set()
        for suffix in events:
            eid = find(by_id, 'event', '', suffix)
            found = found or bool(eid)
            a = _attrs(by_id, eid)
            for key in ('joined_events', 'events'):
                if isinstance(a.get(key), list):
                    known = True
                    for r in a[key]:
                        if isinstance(r, dict):
                            spans.add((_ts(r.get('start')), _ts(r.get('end'))))
        for suffix in sensors:
            eid = find(by_id, 'binary_sensor', '', suffix)
            found = found or bool(eid)
            if (by_id.get(eid) or {}).get('state') in ('on', 'off'):
                known = True
                a = _attrs(by_id, eid)
                for pre in ('current_joined_event', 'next_joined_event', 'current_event', 'next_event'):
                    spans.add((_ts(a.get(pre + '_start')), _ts(a.get(pre + '_end'))))
        if not found:
            continue
        spans = sorted((a, b) for a, b in spans if a is not None and b is not None and b > t)
        cur = next(({'start': a, 'end': b} for a, b in spans if a <= t), None)
        nxt = next(({'start': a, 'end': b} for a, b in spans if a > t), None)
        out.append({'title': title, 'known': known, 'now': cur, 'next': nxt})
    return out


def graph(rows, now, mode):
    """[[epoch seconds, value]] in 15 minute buckets over the last 24 hours. mode 'mean' (power) or 'last' (running total).
    Buckets with no reading are left out."""
    t1 = now.timestamp()
    t0 = t1 - GRAPH_S
    buckets = {}
    for t, v in series.num(series.series(rows)):
        if t <= t1 and -1e9 < v < 1e9:
            buckets.setdefault(int(max(t - t0, 0) // BUCKET_S), []).append(v)
    return [[t0 + k * BUCKET_S, round(sum(v) / len(v) if mode == 'mean' else v[-1], 3)] for k, v in sorted(buckets.items())]


GRAPHS = [('demand', 'Electricity demand, last 24 hours', 'W', 'mean'), ('gas', 'Gas daily total, last 24 hours (starts again at midnight)', 'kWh', 'last')]


def extras(by_id, history, now=None):
    """The new parts of the energy payload. history = {graph key: HA history rows}.
    `latest` is the sensor state now: the last bucket is an average or a cached read, so it can be behind."""
    now = now or datetime.now(timezone.utc)
    history = history or {}
    graphs, entities = [], graph_entities(by_id)
    for key, title, unit, mode in GRAPHS:
        points = graph(history.get(key), now, mode)
        if points:
            latest = _num((by_id.get(entities.get(key)) or {}).get('state'))
            graphs.append({'key': key, 'title': title, 'unit': unit, 'points': points, 'latest': None if latest is None else round(latest, 3),
                           'from': (now - timedelta(seconds=GRAPH_S)).timestamp(), 'to': now.timestamp()})
    return {'prices': prices(by_id, now), 'sessions': sessions(by_id, now), 'graphs': graphs}

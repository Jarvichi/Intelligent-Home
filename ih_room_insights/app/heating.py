"""Read-only heating analysis ported from the old claude_scripts (race, heating_days, gas_per_degree_day, nest_schedule,
boost_compare, warm_room status). Pure functions over HA history rows (REST shape: {state, last_updated, attributes}).
No network, no writes, no service calls. Entity ids and output shapes match the old scripts."""
import collections
import statistics
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

LON = ZoneInfo('Europe/London')
BOILER = 'binary_sensor.boiler_heating'
NEST = 'climate.hallway_thermostat'
WEATHER = 'weather.forecast_home'
GAS_START, GAS_KWH_END = 'sensor.octopus_energy_gas_', '_previous_accumulative_consumption_kwh'
# the gas meter ids are private: the prefix is found from the live entity list (or the gas_prefix option), never written here
ROOMS = [('Living room', ['climate.living_room_thermostat_thermostat']),
         ('Bedroom', ['climate.bedroom_window_radiator_thermostat', 'climate.bedroom_door_radiator_thermostat']),
         ('Office', ['climate.office_thermostat_thermostat']),
         ('Guest bedroom', ['climate.guest_bedroom_thermostat_thermostat']),
         ('Bathroom', ['climate.first_floor_bathroom_thermostat']),
         ('Landing', ['climate.first_floor_landing_thermostat_thermostat']),
         ('Small bedroom', ['climate.radiator_thermostat'])]
# boost_compare: climate -> target helper
BOOST_ROOMS = {
    'bedroom_window': ('climate.bedroom_window_radiator_thermostat', 'input_number.heating_target_bedroom'),
    'bedroom_door': ('climate.bedroom_door_radiator_thermostat', 'input_number.heating_target_bedroom'),
    'guest': ('climate.guest_bedroom_thermostat_thermostat', 'input_number.heating_target_guest_bedroom'),
    'living': ('climate.living_room_thermostat_thermostat', 'input_number.heating_target_living_room'),
    'bathroom': ('climate.first_floor_bathroom_thermostat', 'input_number.heating_target_bathroom'),
    'small': ('climate.radiator_thermostat', 'input_number.heating_target_small_bedroom'),
    'office': ('climate.office_thermostat_thermostat', 'input_number.heating_target_office'),
}
P_MIN = 0.0115   # GBP per boiler minute (heating-cost-estimate)


def find_gas_prefix(entity_ids):
    """'sensor.octopus_energy_gas_<meter>_' from the entity list, or None."""
    for e in sorted(entity_ids):
        if e.startswith(GAS_START) and e.endswith(GAS_KWH_END):
            return e[:-len(GAS_KWH_END)] + '_'
    return None


def gas_entities(prefix):
    return {k: prefix + v for k, v in (('prev_cost', 'previous_accumulative_cost'), ('prev_kwh', 'previous_accumulative_consumption_kwh'),
                                      ('cur_kwh', 'current_accumulative_consumption_kwh'))} if prefix else {}


def all_entities(gas_prefix=None):
    """Every entity the heating analysis reads (the engine fetches history for each; nothing else)."""
    ents = {BOILER, NEST, WEATHER}
    for _, es in ROOMS:
        ents.update(es)
    ents.update(gas_entities(gas_prefix).values())
    ents.update(h for _, h in BOOST_ROOMS.values())
    return sorted(ents)


def _ts(v):
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).timestamp()
    return datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()


def series(rows):
    """REST rows -> sorted [(epoch, state, attrs)]."""
    out = []
    for r in rows or []:
        t = r.get('last_updated') or r.get('last_changed')
        if t:
            out.append((_ts(t), r.get('state'), r.get('attributes') or {}))
    out.sort(key=lambda x: x[0])
    return out


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _local(t, tz):
    return datetime.fromtimestamp(t, tz)


def _intervals(rs, t0, t1):
    """(a, b, row) pieces of [t0, t1) with the row in force at t0 first."""
    pre = [r for r in rs if r[0] < t0]
    cur = ([(t0,) + pre[-1][1:]] if pre else []) + [r for r in rs if t0 <= r[0] < t1]
    for i, r in enumerate(cur):
        a, b = max(r[0], t0), min(cur[i + 1][0] if i + 1 < len(cur) else t1, t1)
        if b > a:
            yield a, b, r


def _day_start(d, tz):
    return datetime(d.year, d.month, d.day, tzinfo=tz).timestamp()


def _time_avg(rs, t0, t1, key):
    tot = w = 0.0
    for a, b, r in _intervals(rs, t0, t1):
        v = _f(r[2].get(key))
        if v is not None:
            tot += v * (b - a)
            w += b - a
    return tot / w if w and w > (t1 - t0) * 0.5 else None


# ---------------- race (heating/race.py) ----------------
def race(boiler, trvs, now, days=14, min_run=600, tz=LON, rooms=ROOMS):
    """Warm-up race. boiler: rows of binary_sensor.boiler_heating; trvs: {entity: rows}. -> {'last', 'avg', 'days'}."""
    since = now - days * 86400 - 86400
    runs, start, prev = [], None, None
    for t, st, _ in series(boiler):
        if t <= since:
            continue
        if st == 'on' and prev != 'on':
            start = t
        if st != 'on' and prev == 'on' and start:
            if t - start >= min_run:
                runs.append((start, t))
            start = None
        prev = st
    if prev == 'on' and start:
        runs.append((start, now))
    H = {}
    for _, es in rooms:
        for e in es:
            out, last = [], object()
            for t, st, a in series(trvs.get(e)):
                if t <= since:
                    continue
                act = a.get('hvac_action') if st != 'unavailable' else None
                if act != last:
                    out.append((t, act))
                    last = act
            H[e] = out

    def act_at(e, t):
        v = None
        for ts, a in H[e]:
            if ts > t:
                break
            v = a
        return v
    results = []
    for t0, t1 in runs:
        row = []
        for name, es in rooms:
            if all(act_at(e, t0) in (None, 'idle') for e in es) and any(act_at(e, t0) == 'idle' for e in es):
                row.append([name, 'warm'])
                continue
            times = sorted({ts for e in es for ts, _ in H[e] if t0 < ts <= t1})
            done = next((ts for ts in times if all(act_at(e, ts) == 'idle' for e in es)), None)
            row.append([name, round((done - t0) / 60) if done else 'open'])
        results.append((t0, row))
    warm = [(t0, row) for t0, row in results if any(isinstance(m, int) for _, m in row)]
    last = None
    if warm:
        t0, row = warm[-1]
        d = _local(t0, tz)
        row.sort(key=lambda r: (0, r[1]) if isinstance(r[1], int) else ((1, 0) if r[1] == 'open' else (2, 0)))
        last = {'start': d.strftime('%H:%M'), 'day': d.strftime('%a'), 'rooms': row}
    avg = {}
    for name, _ in rooms:
        m = [mm for _, row in results for n, mm in row if n == name and isinstance(mm, int)]
        if m:
            avg[name] = [round(sum(m) / len(m)), len(m)]
    return {'last': last, 'avg': avg, 'days': days}


# ---------------- nest_schedule.py ----------------
def nest_schedule(rows, now, window_days=10, cluster_min=45, min_days=3, min_share=0.5, tz=LON):
    """Observed daily schedule of the hall Nest from its target-temperature history. -> {'schedule': [{'t','c'}], 'days': N}."""
    out = {'schedule': [], 'days': 0}
    days, events, prev = set(), [], None
    for t, _, a in series(rows):
        if t < now - window_days * 86400:
            continue
        tg = a.get('temperature')
        d = _local(t, tz)
        days.add(d.date())
        if not isinstance(tg, (int, float)):
            continue
        if prev is not None and abs(tg - prev) >= 0.15 and 10 <= tg <= 26:
            events.append((d.date(), d.hour * 60 + d.minute, tg))
        prev = tg
    out['days'] = len(days)
    events.sort(key=lambda e: e[1])
    clusters, cur = [], []
    for e in events:
        if cur and e[1] - cur[0][1] > cluster_min:
            clusters.append(cur)
            cur = []
        cur.append(e)
    if cur:
        clusters.append(cur)
    need = max(min_days, min_share * len(days))
    steps = []
    for c in clusters:
        if len({e[0] for e in c}) >= need:
            steps.append({'t': int(round(statistics.median(e[1] for e in c) / 5.0) * 5),
                          'c': round(statistics.median(e[2] for e in c) * 2) / 2.0})
    if len(steps) >= 2:
        out['schedule'] = steps[:6]
    return out


# ---------------- shared by heating_days / gas_per_degree_day ----------------
def _by_day_next(rows):
    """Octopus 'previous' sensors: a state seen on day D+1 is the figure for day D."""
    out = {}
    for t, st, _ in series(rows):
        v = _f(st)
        if v is not None:
            out[_local(t, LON).date() - timedelta(days=1)] = v
    return out


def _drop_repeats(kwh, cost=None):
    for d in sorted(kwh):   # a repeated figure = late meter data: blank the copy
        p = d - timedelta(days=1)
        if p in kwh and kwh[p] == kwh[d]:
            kwh.pop(d)
            if cost is not None:
                cost.pop(d, None)


def boiler_minutes(boiler, now, tz=LON, since=None):
    """-> ({date: minutes on}, first epoch seen)."""
    mins, first, prev = collections.defaultdict(float), None, None
    for t, st, _ in series(boiler):
        if st not in ('on', 'off') or (since and t <= since):
            continue
        first = first or t
        if prev and prev[0] == 'on':
            a, b = prev[1], t
            while a < b:
                d = _local(a, tz)
                nxt = (d.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()
                e = min(b, nxt)
                mins[d.date()] += (e - a) / 60
                a = e
        prev = (st, t)
    if prev and prev[0] == 'on':
        mins[_local(now, tz).date()] += (now - prev[1]) / 60
    return mins, first


# ---------------- heating_days.py ----------------
def heating_days(boiler, gas_cost, gas_kwh, fires, now, n=21, tz=LON):
    """Daily table. fires: list of ISO start strings. -> {'days', 'fire_days', 'rows': [{d, day, min, h, gas, kwh, est, lit, fire, note}]}."""
    today = _local(now, tz).date()
    mins, first = boiler_minutes(boiler, now, tz, since=now - (n + 2) * 86400)
    cost, kwh = _by_day_next(gas_cost), _by_day_next(gas_kwh)
    _drop_repeats(kwh, cost)
    fire = collections.defaultdict(list)
    for f in fires or []:
        fire[date.fromisoformat(f[:10])].append(f[11:16])
    rows = []
    start_day = _local(first, tz).date() if first else today
    for k in range(n):
        d = today - timedelta(days=k)
        if d < start_day:
            break
        m = mins.get(d, 0)
        rows.append({'d': d.isoformat(), 'day': d.strftime('%a %-d %b'), 'min': round(m), 'h': '%dh %02dm' % divmod(round(m), 60),
                     'gas': ('£%.2f' % cost[d]) if d in cost else '', 'kwh': round(kwh[d], 1) if d in kwh else None,
                     'est': '£%.2f' % (m * P_MIN), 'lit': 'fire lit' if d in fire else 'no fire',
                     'fire': ('🔥 ' + ', '.join(fire[d])) if d in fire else '',
                     'note': 'today so far' if d == today else ('partial day' if d == start_day else '')})
    return {'days': len(rows), 'fire_days': sum(1 for r in rows if r['fire']), 'rows': rows}


# ---------------- gas_per_degree_day.py ----------------
def gas_per_degree_day(prev_kwh, cur_kwh, weather, fires, now, base=15.5, first=date(2026, 10, 12),
                       boost=date(2026, 10, 20), change=date(2026, 10, 21), need=7, tz=LON):
    """kWh per heating degree-day, before vs after the dial change. prev_kwh/cur_kwh/weather: REST rows.
    cur_kwh fallback = highest reading of the day (REST has no statistics table), marked est. -> {'rows', 'summary', 'verdict'}."""
    today = _local(now, tz).date()
    prev = _by_day_next(prev_kwh)
    _drop_repeats(prev)
    cs, ws = series(cur_kwh), series(weather)
    fireset = {date.fromisoformat(f[:10]) for f in fires or []}
    rows, d = [], first
    while d < today:
        t0, t1 = _day_start(d, tz), _day_start(d + timedelta(days=1), tz)
        g, est = prev.get(d), False
        if g is None:
            vals = [_f(s) for t, s, _ in cs if t0 <= t < t1 and _f(s)]
            g = max(vals) if vals else None
            est = g is not None
        o = _time_avg(ws, t0, min(t1, now), 'temperature')
        hdd = max(0, base - o) if o is not None else None
        grp = 'EXCL' if d == boost else ('AFTER' if d >= change else 'BEFORE')
        rows.append(dict(d=d, g=g, est=est, o=o, hdd=hdd, k=(g / hdd if g and hdd and hdd > 0.5 else None), fire=d in fireset, grp=grp))
        d += timedelta(days=1)

    def summ(sel):
        v = [r['k'] for r in rows if sel(r) and r['k'] is not None]
        return {'n': len(v), 'median': statistics.median(v), 'mean': statistics.mean(v), 'min': min(v), 'max': max(v)} if v else {'n': 0}
    summary = {'before': summ(lambda r: r['grp'] == 'BEFORE'), 'before_nofire': summ(lambda r: r['grp'] == 'BEFORE' and not r['fire']),
               'after': summ(lambda r: r['grp'] == 'AFTER'), 'after_nofire': summ(lambda r: r['grp'] == 'AFTER' and not r['fire'])}
    verdict = {'enough_days': summary['after']['n'] >= need, 'days_after': summary['after']['n'], 'need': need, 'change_pct': None}
    if summary['before']['n'] and summary['after']['n']:
        verdict['change_pct'] = round((summary['after']['median'] / summary['before']['median'] - 1) * 100)
    return {'base': base, 'rows': rows, 'summary': summary, 'verdict': verdict}


def render_gas_per_hdd(res):
    """Same printed table as the old script."""
    f = lambda v, n=1: '-' if v is None else f'{v:.{n}f}'
    out = [f"Gas per degree-day, base {res['base']} C. * = gas from running meter (not final). HDD<=0.5 gives no ratio.",
           'date        group   gas_kWh  outdoorC   HDD  kWh/HDD  fire']
    for r in res['rows']:
        out.append(f"{r['d']} {r['d'].strftime('%a')} {r['grp']:<6} {f(r['g']):>7}{'*' if r['est'] else ' '} {f(r['o']):>8} {f(r['hdd']):>6} {f(r['k']):>7}  {'FIRE' if r['fire'] else ''}")
    out.append('')
    for label, k in (('BEFORE (dial 5.5)', 'before'), ('BEFORE, no fire', 'before_nofire'), ('AFTER (dial 4)', 'after'), ('AFTER, no fire', 'after_nofire')):
        s = res['summary'][k]
        out.append(f'{label:<24} n=0' if not s['n'] else
                   f"{label:<24} n={s['n']}  median {s['median']:.1f}  mean {s['mean']:.1f}  range {s['min']:.1f}-{s['max']:.1f} kWh/HDD")
    v = res['verdict']
    if not v['enough_days']:
        out.append(f"\nVERDICT: NOT YET. Only {v['days_after']} usable day(s) after the change, need {v['need']}. Provisional only.")
    if v['change_pct'] is not None:
        out.append(f"Provisional change in median kWh/HDD: {v['change_pct']:+d}% (fire days and weather mix not controlled).")
    return '\n'.join(out)


# ---------------- boost_compare.py ----------------
def boost_compare(days, test_day, cur_kwh, weather, boiler, trvs, targets, now, base=15.5, tz=LON, rooms=BOOST_ROOMS):
    """Per day: gas (max reading), outdoor, HDD, kWh/HDD, boiler hours, minutes >=0.5 C under target per room; verdict for test_day vs the
    median of the other days. targets: {helper entity: float|None}. -> {'rows', 'verdict'}."""
    cs, ws, bs = series(cur_kwh), series(weather), series(boiler)
    tr = {e: series(trvs.get(e)) for _, (e, _) in rooms.items()}
    rows = []
    for d in days:
        t0, t1 = _day_start(d, tz), min(_day_start(d + timedelta(days=1), tz), now)
        vals = [_f(s) for t, s, _ in cs if t0 <= t < _day_start(d + timedelta(days=1), tz) and _f(s)] if t0 <= now else []
        g = max(vals) if vals else None
        o = _time_avg(ws, t0, t1, 'temperature') if t1 > t0 else None
        hdd = max(0, base - o) if o is not None else None
        boil = sum(b - a for a, b, r in _intervals(bs, t0, t1) if r[1] == 'on') / 3600 if t0 <= now else None
        under = {}
        if boil is not None:
            for k, (cl, h) in rooms.items():
                sec = 0
                for a, b, r in _intervals(tr[cl], t0, t1):
                    cur, tg = _f(r[2].get('current_temperature')), targets.get(h)
                    if cur is not None and tg is not None and cur <= tg - 0.5:
                        sec += b - a
                under[k] = round(sec / 60)
        rows.append(dict(d=d, gas=g, out=o, hdd=hdd, kdd=(g / hdd if g and hdd and hdd > 0.3 else None), boil=boil, under=under))
    oth = [r for r in rows if r['d'] != test_day]
    x = next((r for r in rows if r['d'] == test_day), None)
    med = lambda k: statistics.median([r[k] for r in oth if r[k] is not None]) if any(r[k] is not None for r in oth) else None
    verdict = {'median_gas': med('gas'), 'median_kdd': med('kdd'), 'median_boiler_h': med('boil'), 'test_day': x if x and x['gas'] else None}
    return {'rows': rows, 'verdict': verdict}


# ---------------- warm_room.py (read half only) ----------------
def warm_room_status(states, room, nest=NEST):
    """What warm_room.py logged each cycle, without holding or changing the Nest. states: {entity: {'state','attributes'}}.
    -> {'room', 'current', 'target', 'reached', 'nest_setting', 'nest_action'}. It never writes: the hold-at-25 loop is not ported."""
    r = (states.get(room) or {}).get('attributes') or {}
    n = (states.get(nest) or {}).get('attributes') or {}
    cur, tgt = r.get('current_temperature'), r.get('temperature')
    return {'room': room, 'current': cur, 'target': tgt, 'reached': cur is not None and tgt is not None and cur >= tgt,
            'nest_setting': n.get('temperature'), 'nest_action': n.get('hvac_action')}

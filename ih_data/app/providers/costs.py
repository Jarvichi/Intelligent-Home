"""Costs provider: running energy costs in pounds (Octopus electricity and gas, heating), with daily history in the hub's own database.

The Home Assistant cost sensors reset every day, so a collector (main.py, every 15 minutes) reads them and keeps one row per local day in
the table `costs_daily` (last value wins; a sensor that is missing or unavailable never overwrites an earlier value). The meter ids are found
by pattern, so no meter number is written in the repository. Reading is from that table only: this topic never calls Home Assistant for an answer.
params: days=<1..366> optional (default 30; the last N days, newest first).
Numbers only (GBP, 2 decimals). Served only to the clients named in the `costs_clients` option (default: nobody).
"""
import re
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TOPIC = 'costs'
DESCRIPTION = 'Running energy costs in pounds: electricity, gas and heating for today, this week, this month and the last N days. params: days (1 to 366, default 30). Numbers only.'
STALE_KEEP_S = 6 * 3600
DEFAULT_DAYS, MAX_DAYS = 30, 366
INGRESS_CLIENT = 'ingress page'
UNITS = (None, '', 'GBP', '£')

ELEC_NOW = re.compile(r'^sensor\.octopus_energy_electricity_[a-z0-9_]+_current_accumulative_cost$')
ELEC_PREV = re.compile(r'^sensor\.octopus_energy_electricity_[a-z0-9_]+_previous_accumulative_cost$')
GAS_NOW = re.compile(r'^sensor\.octopus_energy_gas_[a-z0-9_]+_current_accumulative_cost$')
GAS_PREV = re.compile(r'^sensor\.octopus_energy_gas_[a-z0-9_]+_previous_accumulative_cost$')
TRACKERS = {
    'sensor.octopus_energy_cost_tracker_energy_cost_electricity': 'elec_tracker',
    'sensor.octopus_energy_cost_tracker_energy_cost_electricity_week': 'elec_week',
    'sensor.octopus_energy_cost_tracker_energy_cost_electricity_month': 'elec_month',
    'sensor.octopus_energy_cost_tracker_energy_cost_gas': 'gas_tracker',
    'sensor.octopus_energy_cost_tracker_energy_cost_gas_week': 'gas_week',
    'sensor.octopus_energy_cost_tracker_energy_cost_gas_month': 'gas_month',
    'sensor.heating_cost_today': 'heating',
}
COLS = ('elec', 'gas', 'heating', 'elec_week', 'elec_month', 'gas_week', 'gas_month')
MIGRATION = ('CREATE TABLE costs_daily(day TEXT PRIMARY KEY, elec REAL, gas REAL, heating REAL, elec_week REAL, elec_month REAL, gas_week REAL, gas_month REAL, updated REAL NOT NULL)')


def _num(st):
    """HA state dict -> float pounds, or None (missing, unavailable, unknown, not a number, other unit)."""
    if not isinstance(st, dict):
        return None
    unit = (st.get('attributes') or {}).get('unit_of_measurement')
    if unit not in UNITS:
        return None
    try:
        v = float(str(st.get('state')))
    except ValueError:
        return None
    return v if v == v and abs(v) < 1e6 else None


def _sum(vals):
    vals = [v for v in vals if v is not None]
    return round(sum(vals), 4) if vals else None


class Costs:
    def __init__(self, db, opts, clock=time.time):
        self.db, self.clock = db, clock
        try:
            self.tz = ZoneInfo(str(opts.get('timezone') or 'Europe/London'))
        except Exception:
            self.tz = timezone.utc
        self.allowed = {str(c).strip().lower() for c in (opts.get('costs_clients') or []) if str(c).strip()}

    def allows(self, client):
        return client == INGRESS_CLIENT or str(client).lower() in self.allowed

    def day(self, now):
        return datetime.fromtimestamp(now, self.tz).strftime('%Y-%m-%d')

    def period(self, st):
        """The local day a previous-day sensor reports (its charges or last_reset start), or None when it does not say."""
        a = st.get('attributes') or {}
        ch = a.get('charges')
        start = ch[0].get('start') if isinstance(ch, list) and ch and isinstance(ch[0], dict) else None
        try:
            d = datetime.fromisoformat(str(start or a.get('last_reset')).replace('Z', '+00:00'))
        except ValueError:
            return None
        return (d.astimezone(self.tz) if d.tzinfo else d).strftime('%Y-%m-%d')

    def read(self, states):
        """List of HA state dicts -> {'today': {...}, 'previous': {day or None: {...}}} of floats or None."""
        groups = {'elec_now': [], 'gas_now': []}
        prev = {}
        one = {}
        for st in states if isinstance(states, list) else []:
            eid = st.get('entity_id') if isinstance(st, dict) else None
            if not isinstance(eid, str):
                continue
            for key, rx in (('elec_now', ELEC_NOW), ('elec_prev', ELEC_PREV), ('gas_now', GAS_NOW), ('gas_prev', GAS_PREV)):
                if rx.match(eid):
                    if key in groups:
                        groups[key].append(_num(st))
                    else:
                        prev.setdefault(self.period(st), {}).setdefault(key[:-5], []).append(_num(st))
            if eid in TRACKERS:
                one[TRACKERS[eid]] = _num(st)
        today = {'elec': _sum(groups['elec_now']), 'gas': _sum(groups['gas_now'])}
        if today['elec'] is None:
            today['elec'] = one.get('elec_tracker')
        if today['gas'] is None:
            today['gas'] = one.get('gas_tracker')
        for k in ('heating', 'elec_week', 'elec_month', 'gas_week', 'gas_month'):
            today[k] = one.get(k)
        return {'today': today, 'previous': {d: {f: _sum(x) for f, x in v.items()} for d, v in prev.items()}}

    def store(self, vals, now):
        """Upsert today's row and the final values of the previous-day sensors, each on the day it reports (yesterday if it does not say).
        None never overwrites a value already stored."""
        today = datetime.fromtimestamp(now, self.tz)
        yesterday = (today - timedelta(days=1)).strftime('%Y-%m-%d')
        rows = [(today.strftime('%Y-%m-%d'), vals['today'])] + [(d or yesterday, v) for d, v in vals['previous'].items()]
        with self.db.tx() as con:
            for day, v in rows:
                if all(v.get(c) is None for c in COLS):
                    continue
                args = [v.get(c) for c in COLS]
                con.execute('INSERT INTO costs_daily(day,%s,updated) VALUES(?,%s,?) ON CONFLICT(day) DO UPDATE SET %s,updated=excluded.updated'
                            % (','.join(COLS), ','.join('?' * len(COLS)), ','.join('%s=COALESCE(excluded.%s,%s)' % (c, c, c) for c in COLS)),
                            [day] + args + [now])

    def collect(self, ha, now=None):
        """One collector pass: read every cost sensor from Home Assistant (read only) and keep the day's row."""
        now = self.clock() if now is None else now
        self.store(self.read(ha.get('states')), now)


def _r(v):
    return None if v is None else round(v, 2)


def _total(*v):
    t = _sum(v)
    return None if t is None else round(t, 2)


def _int(v):
    if v in (None, ''):
        return DEFAULT_DAYS
    try:
        n = int(str(v))
    except ValueError:
        raise ValueError('bad number')
    if not 1 <= n <= MAX_DAYS:
        raise ValueError('number out of range')
    return n


def get(c, params, now):
    n = _int(params.get('days'))
    today = c.day(now)
    first = (datetime.fromtimestamp(now, c.tz) - timedelta(days=n - 1)).strftime('%Y-%m-%d')
    rows = c.db.query('SELECT day,%s,updated FROM costs_daily WHERE day>=? ORDER BY day DESC' % ','.join(COLS), (first,))
    days = []
    for r in rows:
        e, g, h = r[1], r[2], r[3]
        days.append({'day': r[0], 'electricity': _r(e), 'gas': _r(g), 'heating': _r(h), 'total': _total(e, g)})
    latest = next((r for r in rows if r[0] == today), rows[0] if rows else None)
    out = {'currency': 'GBP', 'days': days, 'count': len(days)}
    if latest:
        d = dict(zip(('day',) + COLS + ('updated',), latest))
        out['today'] = next((x for x in days if x['day'] == today), None)
        out['week'] = {'electricity': _r(d['elec_week']), 'gas': _r(d['gas_week']), 'total': _total(d['elec_week'], d['gas_week']), 'as_of': d['day']}
        out['month'] = {'electricity': _r(d['elec_month']), 'gas': _r(d['gas_month']), 'total': _total(d['elec_month'], d['gas_month']), 'as_of': d['day']}
        out['updated'] = datetime.fromtimestamp(d['updated'], timezone.utc).isoformat(timespec='minutes')
    else:
        out['today'] = out['week'] = out['month'] = None
    return out


def text(d):
    if not d.get('days'):
        return 'No cost data yet.'
    lines = []
    for k in ('today', 'week', 'month'):
        x = d.get(k)
        if x:
            lines.append('%s: electricity %s, gas %s, total %s' % (k, x.get('electricity'), x.get('gas'), x.get('total')))
    lines += ['%s: electricity %s, gas %s, heating %s' % (x['day'], x['electricity'], x['gas'], x['heating']) for x in d['days'][:7]]
    return '\n'.join(lines)

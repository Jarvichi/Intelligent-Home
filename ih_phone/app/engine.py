"""ih_phone engine: allow-listed phone/health sensors -> SQLite, per-person. Read-only towards HA (state reads only)."""
import datetime, json, re, time

VERSION = '0.2.1'
# Only these sensor suffixes (after the owner's prefix) are ever stored. Anything else is ignored.
ALLOW = re.compile(r'^(battery_level|battery_state|steps|activity|distance|floors_(ascended|descended)|connection_type|'
                   r'health_steps|active_energy|resting_energy|flights_climbed|vo2_max|stand_goal|move_goal|weight|body_fat|'
                   r'heart_rate|heart_pulse|resting_heart_rate|walking_heart_rate|respiratory_rate|blood_oxygen|water|'
                   r'sleep(_[a-z_]+)?|time_in_bed|awake|core|deep|rem)$')
# Never stored (location detail, network identity).
DENY = re.compile(r'(ssid|bssid|geocoded|location|latitude|longitude|address|ip_)')
HEALTH = re.compile(r'(health_|heart|sleep|vo2|weight|body_fat|blood|respiratory|energy|water|flights|in_bed|awake|core|deep|rem)')
# The companion app's sensor name differs from the metric name.
ALIAS = {'walking_heart_rate_average': 'walking_heart_rate'}
# Stamped with the sensor's own update time, not the collection time, so an old reading never looks current.
SENSOR_TIME = {'heart_rate', 'heart_pulse', 'resting_heart_rate', 'walking_heart_rate'}


def sensor_time(state, now):
    try:
        t = datetime.datetime.fromisoformat(str(state.get('last_updated')).replace('Z', '+00:00'))
        return min(int(t.timestamp()), now)
    except ValueError:
        return now


MIGRATIONS = [
    (1, 'CREATE TABLE samples(id INTEGER PRIMARY KEY, person TEXT NOT NULL, metric TEXT NOT NULL, value TEXT, unit TEXT, at INTEGER NOT NULL)'),
    (2, 'CREATE INDEX samples_pm ON samples(person, metric, at)'),
    (3, 'CREATE TABLE audit(id INTEGER PRIMARY KEY, at INTEGER NOT NULL, caller TEXT, person TEXT, path TEXT, status INTEGER)'),
]


def parse_owners(rows):
    """'person|tracker|prefix1,prefix2' -> {person: (tracker, [prefixes])}. Bad rows are skipped."""
    out = {}
    for r in rows or []:
        p = [x.strip() for x in str(r).split('|')]
        if len(p) == 3 and p[0] and p[2]:
            out[p[0].lower()] = (p[1], [x for x in p[2].split(',') if x])
    return out


def parse_tokens(rows):
    """-> {token: person}. A token belongs to exactly one person."""
    out = {}
    for r in rows or []:
        p = str(r).split('|', 1)
        if len(p) == 2 and p[0].strip() and len(p[1].strip()) >= 16:
            out[p[1].strip()] = p[0].strip().lower()
    return out


def metric_for(entity, prefixes):
    """-> metric name or None, enforcing allow-list and deny-list."""
    for pre in prefixes:
        if entity.startswith(pre):
            m = ALIAS.get(entity[len(pre):], entity[len(pre):])
            if DENY.search(m) or not ALLOW.match(m):
                return None
            return m
    return None


class Engine:
    def __init__(self, db, ha, opts, clock=time.time):
        self.db, self.ha, self.clock = db, ha, clock
        self.owners = parse_owners(opts.get('owners'))
        self.tokens = parse_tokens(opts.get('tokens'))
        self.enabled = {str(x).strip().lower() for x in opts.get('enabled_people') or []}
        self.keep_days = int(opts.get('keep_days', 90))

    def collect(self):
        states = self.ha.get('/states')
        now = int(self.clock())
        n = 0
        by_id = {s.get('entity_id'): s for s in states if isinstance(s, dict)}
        with self.db.tx():
            for person, (tracker, prefixes) in self.owners.items():
                for eid, s in by_id.items():
                    m = metric_for(eid.split('.', 1)[-1] if '.' in eid else eid, [x.split('.', 1)[-1] for x in prefixes]) if eid.startswith('sensor.') else None
                    if not m:
                        continue
                    v = s.get('state')
                    if v in (None, 'unknown', 'unavailable'):
                        continue
                    unit = (s.get('attributes') or {}).get('unit_of_measurement')
                    at = sensor_time(s, now) if m in SENSOR_TIME else now
                    if m in SENSOR_TIME and self.db.con.execute('SELECT 1 FROM samples WHERE person=? AND metric=? AND at=?', (person, m, at)).fetchone():
                        continue
                    self.db.con.execute('INSERT INTO samples(person,metric,value,unit,at) VALUES(?,?,?,?,?)', (person, m, str(v), unit, at))
                    n += 1
                t = by_id.get(tracker)
                if t and t.get('state') not in (None, 'unknown', 'unavailable'):
                    # zone NAME only (home / not_home / zone name): never coordinates.
                    self.db.con.execute('INSERT INTO samples(person,metric,value,unit,at) VALUES(?,?,?,?,?)', (person, 'zone', str(t['state']), None, now))
                    n += 1
            self.db.con.execute('DELETE FROM samples WHERE at < ?', (now - self.keep_days * 86400,))
            self.db.con.execute('DELETE FROM audit WHERE at < ?', (now - self.keep_days * 86400,))
        return n

    # ---- serving (the privacy rules live here, in code)
    def _audit(self, caller, person, path, status):
        self.db.execute('INSERT INTO audit(at,caller,person,path,status) VALUES(?,?,?,?,?)', (int(self.clock()), caller, person, path, status))

    def serve(self, token, path):
        """-> (status, body). path like /phone/<person>/latest or /phone/<person>/history?metric=steps&days=7."""
        caller = self.tokens.get(token or '')
        if not caller:
            return 401, {'error': 'unauthorized'}
        bare, _, query = path.partition('?')
        parts = [x for x in bare.split('/') if x]
        if len(parts) != 3 or parts[0] != 'phone' or parts[2] not in ('latest', 'history'):
            self._audit(caller, '', bare, 404)
            return 404, {'error': 'not found'}
        person = parts[1].lower()
        if person != caller:
            self._audit(caller, person, bare, 403)
            return 403, {'error': 'this token may only read its own person'}
        if caller not in self.enabled:
            self._audit(caller, person, bare, 403)
            return 403, {'error': 'phone data is not enabled for this person'}
        q = dict(kv.split('=', 1) for kv in query.split('&') if '=' in kv)
        if parts[2] == 'latest':
            rows = self.db.query('SELECT metric,value,unit,MAX(at) FROM samples WHERE person=? GROUP BY metric', (person,))
            body = {'person': person, 'metrics': {r[0]: {'value': r[1], 'unit': r[2], 'at': r[3]} for r in rows}}
        else:
            metric = q.get('metric', '')
            try:
                days = max(1, min(90, int(q.get('days', '7'))))
            except ValueError:
                days = 7
            rows = self.db.query('SELECT at,value,unit FROM samples WHERE person=? AND metric=? AND at>=? ORDER BY at',
                                 (person, metric, int(self.clock()) - days * 86400))
            body = {'person': person, 'metric': metric, 'samples': [{'at': r[0], 'value': r[1], 'unit': r[2]} for r in rows]}
        self._audit(caller, person, bare, 200)
        return 200, body

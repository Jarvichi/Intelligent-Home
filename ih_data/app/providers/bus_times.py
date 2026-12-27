"""Scheduled bus times (Bus Open Data Service, regional GTFS download): which direct buses run from one place to another on a date.

The free regional file (no account, no key) is fetched at night, about weekly. Only stops within bus_times_radius_km of the home zone are kept,
so the answer database (/data/bus_times.sqlite) stays small. It is a cache: deleting it only means a new download the next night.
An answer never says "no buses" unless the data covers both the date and that pair of places; anything else is "I don't know" (known = false).
Direct buses only: changes of bus are not worked out.
"""
import csv, io, math, os, re, shutil, sqlite3, time, urllib.request, zipfile
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from providers.places import hav_km

TOPIC = 'bus_times'
DESCRIPTION = ('Scheduled direct buses from one place or stop to another on a date (from the Bus Open Data timetables, near home only): '
               'route, operator, leave and arrive times. known=false means the data cannot tell; it does not mean there is no bus.')
URL = 'https://data.bus-data.dft.gov.uk/timetable/download/gtfs-file/%s/'
REGIONS = ('south_west', 'south_east', 'london', 'east_anglia', 'east_midlands', 'west_midlands', 'yorkshire', 'north_east', 'north_west', 'wales', 'scotland')
MAX_AGE_S = int(6.5 * 86400)
NIGHT_HOURS = (2, 3, 4)
MAX_BYTES = 1500 * 1000 * 1000
MIN_FREE = 2000 * 1000 * 1000
DOWNLOAD_DEADLINE_S = 3600
PLACE_KM = 1.5
MAX_JOURNEYS = 60
WEEKDAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
SCHEMA = '''
CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE stops(id TEXT PRIMARY KEY, name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL);
CREATE TABLE stop_times(trip TEXT NOT NULL, seq INTEGER NOT NULL, stop TEXT NOT NULL, arr INTEGER NOT NULL, dep INTEGER NOT NULL, pickup INTEGER NOT NULL, dropoff INTEGER NOT NULL);
CREATE TABLE trips(id TEXT PRIMARY KEY, service TEXT NOT NULL, route TEXT NOT NULL, operator TEXT NOT NULL, headsign TEXT NOT NULL);
CREATE TABLE calendar(service TEXT PRIMARY KEY, days TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL);
CREATE TABLE dates(service TEXT NOT NULL, day TEXT NOT NULL, kind INTEGER NOT NULL);
'''


def _rows(z, name):
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, 'utf-8-sig', newline=''))


def _secs(s):
    h, m, sec = s.strip().split(':')
    return int(h) * 3600 + int(m) * 60 + int(sec)


def _batches(it, n=5000):
    buf = []
    for x in it:
        buf.append(x)
        if len(buf) >= n:
            yield buf
            buf = []
    if buf:
        yield buf


def build(zip_path, db_path, home, radius_km, fetched_at):
    """GTFS zip -> a new database holding only what stops near `home` need. Written beside the old one, swapped in only when it has trips."""
    tmp = db_path + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    try:
        db.executescript(SCHEMA)
        with zipfile.ZipFile(zip_path) as z:
            near = set()
            for r in _rows(z, 'stops.txt'):
                try:
                    lat, lon = float(r['stop_lat']), float(r['stop_lon'])
                except (ValueError, KeyError):
                    continue
                if hav_km(home, (lat, lon)) <= radius_km:
                    near.add(r['stop_id'])
                    db.execute('INSERT OR REPLACE INTO stops VALUES(?,?,?,?)', (r['stop_id'], r['stop_name'], lat, lon))

            def times():
                for r in _rows(z, 'stop_times.txt'):
                    if r['stop_id'] not in near:
                        continue
                    a, d = r.get('arrival_time') or r.get('departure_time'), r.get('departure_time') or r.get('arrival_time')
                    if not a:
                        continue
                    yield (r['trip_id'], int(r['stop_sequence']), r['stop_id'], _secs(a), _secs(d), int(r.get('pickup_type') or 0), int(r.get('drop_off_type') or 0))
            for b in _batches(times()):
                db.executemany('INSERT INTO stop_times VALUES(?,?,?,?,?,?,?)', b)
            db.execute('CREATE INDEX st_stop ON stop_times(stop, trip)')
            keep = {t for (t,) in db.execute('SELECT trip FROM stop_times GROUP BY trip HAVING COUNT(*) > 1')}
            agencies = {r.get('agency_id', ''): r.get('agency_name', '') for r in _rows(z, 'agency.txt')}
            routes = {r['route_id']: (r.get('route_short_name') or r.get('route_long_name') or '?', agencies.get(r.get('agency_id', ''), '')) for r in _rows(z, 'routes.txt')}
            services = set()

            def trips():
                for r in _rows(z, 'trips.txt'):
                    if r['trip_id'] not in keep:
                        continue
                    name, operator = routes.get(r['route_id'], ('?', ''))
                    services.add(r['service_id'])
                    yield (r['trip_id'], r['service_id'], name, operator, r.get('trip_headsign') or '')
            for b in _batches(trips()):
                db.executemany('INSERT OR REPLACE INTO trips VALUES(?,?,?,?,?)', b)
            names = z.namelist()
            if 'calendar.txt' in names:
                for r in _rows(z, 'calendar.txt'):
                    if r['service_id'] in services:
                        db.execute('INSERT OR REPLACE INTO calendar VALUES(?,?,?,?)', (r['service_id'], ''.join(r[d] for d in WEEKDAYS), r['start_date'], r['end_date']))
            if 'calendar_dates.txt' in names:
                for b in _batches((r['service_id'], r['date'], int(r['exception_type'])) for r in _rows(z, 'calendar_dates.txt') if r['service_id'] in services):
                    db.executemany('INSERT INTO dates VALUES(?,?,?)', b)
            db.execute('CREATE INDEX d_service ON dates(service, day)')
            info = next(iter(_rows(z, 'feed_info.txt')), {}) if 'feed_info.txt' in names else {}
        start = info.get('feed_start_date') or time.strftime('%Y%m%d', time.localtime(fetched_at))
        end = info.get('feed_end_date') or db.execute('SELECT MAX(end) FROM calendar').fetchone()[0] or start
        db.executemany('INSERT INTO meta VALUES(?,?)', [('fetched_at', str(fetched_at)), ('start', start), ('end', end)])
        n = db.execute('SELECT COUNT(*) FROM trips').fetchone()[0]
        db.commit()
        if not n:
            raise ValueError('no trips near home in the timetable file')
    except BaseException:
        db.close()
        os.remove(tmp)
        raise
    db.close()
    os.replace(tmp, db_path)
    return n


def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return date(y, month, (h + l - 7 * m + 33 * month + 19) % 32)


def holiday(d):
    """True for 24 Dec to 2 Jan and the usual England bank holidays: the days when a feed is most likely to miss a late change."""
    if (d.month == 12 and d.day >= 24) or (d.month == 1 and d.day <= 3 and (d.day <= 2 or d.weekday() == 0)):
        return True
    e = easter(d.year)
    if d in (e - timedelta(days=2), e + timedelta(days=1)):
        return True
    if d.weekday() != 0:
        return False
    return (d.month == 5 and (d.day <= 7 or d.day >= 25)) or (d.month == 8 and d.day >= 25)


class BusTimes:
    def __init__(self, opts, ha=None, path=None, geo=None, clock=time.time, opener=None, log=lambda *a: None):
        region = str(opts.get('bus_times_region', 'south_west') or '').strip().lower()
        self.region = region if region in REGIONS else ''
        try:
            self.radius = max(5.0, min(60.0, float(opts.get('bus_times_radius_km') or 30)))
        except (TypeError, ValueError):
            self.radius = 30.0
        self.zone = str(opts.get('zone_entity') or '').strip() or 'zone.home'
        try:
            self.tz = ZoneInfo(str(opts.get('timezone') or 'Europe/London'))
        except Exception:
            self.tz = ZoneInfo('Europe/London')
        self.ha, self.geo, self.clock, self.log = ha, geo, clock, log
        self.path = path
        self.opener = opener or urllib.request.urlopen
        self.tried = None

    def configured(self):
        return bool(self.region and self.path)

    def meta(self):
        if not self.path or not os.path.exists(self.path):
            return {}
        db = sqlite3.connect(self.path)
        try:
            return dict(db.execute('SELECT k, v FROM meta'))
        except sqlite3.Error:
            return {}
        finally:
            db.close()

    def due(self):
        """Night hours only, once a night at most, when there is no database or it is about a week old."""
        if not self.configured():
            return False
        now = datetime.fromtimestamp(self.clock(), self.tz)
        if now.hour not in NIGHT_HOURS or self.tried == now.date():
            return False
        return self.clock() - float(self.meta().get('fetched_at') or 0) >= MAX_AGE_S

    def home(self):
        a = self.ha.get('states/' + self.zone, 10)['attributes']
        return float(a['latitude']), float(a['longitude'])

    def refresh(self):
        """Download and rebuild. The old database stays until the new one is complete; the download is always removed."""
        self.tried = datetime.fromtimestamp(self.clock(), self.tz).date()
        home = self.home()
        folder = os.path.dirname(self.path) or '.'
        if shutil.disk_usage(folder).free < MIN_FREE:
            raise LookupError('not enough free disk for the timetable download')
        part = self.path + '.zip'
        began, size = self.clock(), 0
        try:
            with self.opener(urllib.request.Request(URL % self.region, headers={'User-Agent': 'IntelligentHome-Data'}), timeout=120) as r, open(part, 'wb') as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_BYTES or self.clock() - began > DOWNLOAD_DEADLINE_S:
                        raise LookupError('timetable download too large or too slow')
                    f.write(chunk)
            return build(part, self.path, home, self.radius, self.clock())
        finally:
            if os.path.exists(part):
                os.remove(part)

    def stops_for(self, db, q):
        """A place or stop name -> ({stop_id: name}, problem). "stop name, town" narrows to that stop in that town."""
        stop_part, _, town = q.partition(',')
        stop_part, town = stop_part.strip(), town.strip()
        rows = db.execute('SELECT id, name, lat, lon FROM stops').fetchall()

        def around(place, km):
            if not self.geo:
                return []
            v = self.geo.geocode(place, self.clock())[0]
            return [r for r in rows if hav_km((v['lat'], v['lon']), (r[2], r[3])) <= km] if v else []
        if town:
            hits = [r for r in around(town, 3.0) if stop_part.lower() in r[1].lower()]
            if hits:
                return {r[0]: r[1] for r in hits}, ''
        hits = around(q, PLACE_KM)
        if not hits:
            hits = [r for r in rows if r[1].lower() == q.lower()] or [r for r in rows if q.lower() in r[1].lower()]
            if hits and any(hav_km((hits[0][2], hits[0][3]), (r[2], r[3])) > 3.0 for r in hits):
                return {}, 'Several places have a stop called "%s". Ask again with the town, as "stop name, town".' % q
        if not hits:
            return {}, 'I found no bus stops for "%s" in the area the timetables cover.' % q
        return {r[0]: r[1] for r in hits}, ''

    @staticmethod
    def running(db, day):
        """Service ids that run on this day, with the feed's own day exceptions applied."""
        ymd, i = day.strftime('%Y%m%d'), day.weekday()
        on = {s for (s,) in db.execute('SELECT service FROM calendar WHERE start<=? AND end>=? AND substr(days,?,1)=?', (ymd, ymd, i + 1, '1'))}
        for s, kind in db.execute('SELECT service, kind FROM dates WHERE day=?', (ymd,)):
            (on.add if kind == 1 else on.discard)(s)
        return on

    def journeys(self, db, start, end, day):
        """-> (journeys on `day`, last date the data has for any bus linking the two, or None when none does)."""
        marks = lambda x: ','.join('?' * len(x))
        sql = ('SELECT a.trip, a.dep, b.arr, a.stop, b.stop, t.service, t.route, t.operator, t.headsign FROM stop_times a '
               'JOIN stop_times b ON b.trip=a.trip AND b.seq>a.seq JOIN trips t ON t.id=a.trip '
               'WHERE a.stop IN (%s) AND b.stop IN (%s) AND a.pickup!=1 AND b.dropoff!=1' % (marks(start), marks(end)))
        pairs = db.execute(sql, list(start) + list(end)).fetchall()
        if not pairs:
            return [], None
        best = {}
        for p in pairs:       # per trip: the shortest ride (board late, get off early)
            if p[0] not in best or (p[2] - p[1], p[1]) < (best[p[0]][2] - best[p[0]][1], best[p[0]][1]):
                best[p[0]] = p
        services = list({p[5] for p in best.values()})
        last = ''
        for i in range(0, len(services), 500):
            part = services[i:i + 500]
            for sql2 in ('SELECT MAX(end) FROM calendar WHERE service IN (%s)', 'SELECT MAX(day) FROM dates WHERE kind=1 AND service IN (%s)'):
                last = max(last, db.execute(sql2 % marks(part), part).fetchone()[0] or '')
        today, before = self.running(db, day), self.running(db, day - timedelta(days=1))
        out = {}
        for _, dep, arr, a, b, service, route, operator, headsign in best.values():
            for shift in ([0] if service in today else []) + ([86400] if service in before and dep >= 86400 else []):
                d, r = dep - shift, arr - shift
                out[(d, r, route, operator)] = {'route': route, 'operator': operator, 'leave': _clock(d), 'arrive': _clock(r),
                                                'from_stop': start[a], 'to_stop': end[b], 'towards': headsign}
        return [out[k] for k in sorted(out)], last

    def ask(self, src, dst, day):
        d = {'from': src, 'to': dst, 'date': day.isoformat(), 'weekday': day.strftime('%A'), 'known': False, 'journeys': []}
        meta = self.meta()
        if not meta:
            d['answer'] = "I don't know: the bus timetables have not been downloaded yet (this happens at night)."
            return d
        fetched = datetime.fromtimestamp(float(meta['fetched_at']), self.tz).date()
        d['data_fetched'] = fetched.isoformat()
        if holiday(day):
            d['check_operator'] = 'This is a holiday period. Timetable data can miss late changes: check the operator.'
        ymd = day.strftime('%Y%m%d')
        if not meta['start'] <= ymd <= meta['end']:
            d['answer'] = "I don't know: that date is outside the timetable data."
            return d
        db = sqlite3.connect(self.path)
        try:
            start, why1 = self.stops_for(db, src)
            end, why2 = self.stops_for(db, dst)
            if why1 or why2:
                d['answer'] = why1 or why2
                return d
            for k in set(start) & set(end):
                del start[k], end[k]
            if not start or not end:
                d['answer'] = "I don't know: those two places share the same bus stops."
                return d
            rows, last = self.journeys(db, start, end, day)
        finally:
            db.close()
        d['from_stops'], d['to_stops'] = sorted(set(start.values()))[:8], sorted(set(end.values()))[:8]
        if last is None:
            d['answer'] = "I found no direct bus between those places in the timetable data. A change of bus may be needed; I can't work that out."
        elif not rows and ymd > last:
            d['answer'] = "I don't know: the timetable data for this journey stops before that date."
        else:
            d['known'] = True
            d['total'] = len(rows)
            d['journeys'] = rows[:MAX_JOURNEYS]
            d['answer'] = ('%d direct bus(es) on %s %s.' % (len(rows), d['weekday'], d['date']) if rows
                           else 'No direct buses run between those places on %s %s.' % (d['weekday'], d['date']))
        return d


def _clock(s):
    h, m = divmod(s // 60, 60)
    return '%02d:%02d%s' % (h % 24, m, ' (next day)' if h >= 24 else '')


def get(bt, params, now):
    src, dst = (' '.join(str(params.get(k) or '').split()) for k in ('from', 'to'))
    if not src or not dst:
        raise ValueError('from and to required')
    if len(src) > 80 or len(dst) > 80:
        raise ValueError('from or to too long')
    when = str(params.get('date') or '').strip()
    if when:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', when):
            raise ValueError('date must be YYYY-MM-DD')
        day = date.fromisoformat(when)
    else:
        day = datetime.fromtimestamp(now, bt.tz).date()
    return bt.ask(src, dst, day)


def text(d):
    lines = ['Buses %s to %s, %s %s: %s' % (d['from'], d['to'], d['weekday'], d['date'], d['answer'])]
    lines += ['%s to %s  %s (%s)  %s to %s' % (j['leave'], j['arrive'], j['route'], j['operator'], j['from_stop'], j['to_stop']) for j in d['journeys']]
    if d.get('check_operator'):
        lines.append(d['check_operator'])
    if d.get('data_fetched'):
        lines.append('Timetables fetched %s.' % d['data_fetched'])
    return '\n'.join(lines)

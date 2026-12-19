"""Bus provider (Bus Open Data Service, SIRI-VM): live positions of buses on a line, with a rough distance and ETA to a configured stop.

Port of the feed fetch and parse logic used by the Jobs bus job and ih_transport (same feed, same parse). The API key is a server-side option
(bods_api_key, empty by default), never returned or logged: errors are generic because the feed URL holds the key.
params: route=<line ref> (required), stop=<code of a stop in the bus_stops option> optional, direction=inbound|outbound optional, limit=<1..20> optional.

Poll policy ("window"): with bus_windows set, BODS is only called inside a window on a day that is not closed; outside it the provider answers from
its last cached feed (flagged not live) without calling BODS. With bus_windows empty every time is allowed, limited only by the minimum interval cache.
bus_windows entries: "<days>@<HH:MM>" or "<STOP>:<days>@<HH:MM>" (days: mon,tue,... ; HH:MM = the usual time; window = from usual - bus_window_before_min
to usual + bus_window_after_min, defaults 25 and 10). bus_closed entries: "YYYY-MM-DD" or "YYYY-MM-DD..YYYY-MM-DD" (days with no bus window).
Per-window overrides (additive, old lines unchanged): "<days>@HH:MM-B+A" opens from usual - B to usual + A minutes ("-B" before, "+A" after, either order, each optional,
each 0..240; a missing one uses bus_window_before_min / bus_window_after_min), e.g. "mon,tue@07:45-25+25" or "STOP:wed@07:45+25". A sweep entry "<days>@HH:MM-HH:MM"
(e.g. "sat@07:00-09:00") opens exactly from the first to the second time. Per-bus field journey_code = the BODS DatedVehicleJourneyRef ('' when the feed has none).
param all=1 returns every bus of the route (after the direction filter, at most 500) instead of limit (default 10, cap 20, unchanged).
bus_stops entries: "<code>:<lat>:<lon>". The ETA is never a timetable.
ETA (eta_method): with a route configured for the stop (bus_routes) it is the distance ALONG the route x road factor / average speed ("route", ported unchanged
from the Jobs bus_watch plugin: project the bus onto the route's stop sequence). A bus that already passed the stop, or is more than 6 km off the route, gets
"passed_or_off_route" and no eta_min. Without a route (or for the other direction) it stays the old straight-line distance x road factor / speed ("straight_line").
bus_routes entries: "<stop code>:<inbound|outbound>:<point>;<point>;..." points in route order, each "<lat>,<lon>" or "<code>@<lat>,<lon>"; the point whose code
equals the stop code (else the point within 0.1 km of the stop's bus_stops position) is the stop, later points are beyond it. Bad lines are ignored.
"""
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

TOPIC = 'bus'
DESCRIPTION = 'Live buses on a line (Bus Open Data). params: route=<line> (required), stop=<configured stop code> optional, direction=inbound|outbound optional, limit=<1-20> optional.'
STALE_KEEP_S = 900          # a bus position older than this is not worth serving stale
BASE = 'https://data.bus-data.dft.gov.uk/api/v1/datafeed/'
NS = {'s': 'http://www.siri.org.uk/siri'}
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
LINE = re.compile(r'^[A-Za-z0-9]{1,12}$')
CODE = re.compile(r'^[A-Za-z0-9]{3,20}$')
MAX_BODY = 8 * 1024 * 1024
USER_AGENT = 'IH-Data/0.3'
MAX_ALL = 500
MAX_CALLS_PER_MIN = 4
STALE_BUS_MIN = 5


class BusError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def km(a, b):
    la = math.radians((a[0] + b[0]) / 2)
    return math.hypot((a[1] - b[1]) * 111.2 * math.cos(la), (a[0] - b[0]) * 111.2)


def parse(xml):
    """SIRI-VM XML -> [{dir, veh, lat, lon, rec (datetime), origin, dest}]; bad activities are skipped."""
    out = []
    for va in ET.fromstring(xml).iter('{%s}VehicleActivity' % NS['s']):
        def g(path):
            e = va.find(path, NS)
            return e.text if e is not None else None
        m = 's:MonitoredVehicleJourney/'
        try:
            out.append({'dir': g(m + 's:DirectionRef'), 'veh': g(m + 's:VehicleRef'), 'lat': float(g(m + 's:VehicleLocation/s:Latitude')),
                        'lon': float(g(m + 's:VehicleLocation/s:Longitude')), 'rec': datetime.fromisoformat(g('s:RecordedAtTime')),
                        'origin': g(m + 's:OriginName'), 'dest': g(m + 's:DestinationName'),
                        'code': g(m + 's:FramedVehicleJourneyRef/s:DatedVehicleJourneyRef')})
        except Exception:
            continue
    return out


# ---------------- route-projected ETA (ported unchanged from the Jobs bus_watch plugin: project, remaining_km) ----------------
def project(p, a, b):
    """Nearest point on segment a-b: (distance km from p, fraction t)."""
    ax = (b[1] - a[1]) * math.cos(math.radians(a[0]))
    ay = b[0] - a[0]
    px = (p[1] - a[1]) * math.cos(math.radians(a[0]))
    py = p[0] - a[0]
    t = 0 if ax == 0 and ay == 0 else max(0, min(1, (px * ax + py * ay) / (ax * ax + ay * ay)))
    return km(p, (a[0] + t * ay, a[1] + t * (b[1] - a[1]))), t


def remaining_km(pl, si, p):
    """km along the polyline pl from the bus p to point index si (the stop), or None if the bus is past it or more than 6 km from the route. -> (km or None, off-route km)."""
    best = None
    for i in range(len(pl) - 1):
        d, t = project(p, pl[i], pl[i + 1])
        if best is None or d < best[0]:
            best = (d, i, t)
    d, i, t = best
    if d > 6:
        return None, d
    if i >= si:
        return None, d
    rem = (1 - t) * km(pl[i], pl[i + 1]) + sum(km(pl[j], pl[j + 1]) for j in range(i + 1, si))
    return rem, d


def parse_routes(lines, stops):
    """['STOP1:inbound:A@50.9,-3.1;50.95,-3.0;STOP1@50.96,-3.0;50.97,-2.9'] -> {(stop, direction): (points, stop index)}. Bad lines are ignored."""
    out = {}
    for line in lines or []:
        try:
            stop, direction, pts = [x.strip() for x in str(line).split(':', 2)]
            if direction not in ('inbound', 'outbound') or stop not in stops:
                continue
            pl, codes = [], []
            for pt in pts.split(';'):
                code, _, xy = pt.strip().rpartition('@')
                lat, lon = xy.split(',')
                pl.append((float(lat), float(lon)))
                codes.append(code.strip())
            if len(pl) < 2:
                continue
            if stop in codes:
                si = codes.index(stop)
            else:
                dist = [km(stops[stop], q) for q in pl]
                si = dist.index(min(dist))
                if dist[si] > 0.1:
                    continue
            if si > 0:
                out[(stop, direction)] = (pl, si)
        except (ValueError, IndexError):
            continue
    return out


# ---------------- poll policy ----------------
def _hhmm(s):
    h, m = s.split(':')
    h, m = int(h), int(m)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError
    return h * 60 + m


WIN_AT = re.compile(r'^(\d{1,2}:\d{2})((?:[-+]\d{1,3}){0,2})$')
WIN_SWEEP = re.compile(r'^(\d{1,2}:\d{2})-(\d{1,2}:\d{2})$')
WIN_ADJ = re.compile(r'([-+])(\d{1,3})')


def parse_at(at):
    """'07:45' | '07:45-25+25' | '07:00-09:00' -> (usual minute-of-day, minutes before or None, minutes after or None).
    '-B' = B minutes before the usual time, '+A' = A minutes after (either order, each at most once). 'HH:MM-HH:MM' = a sweep window, exactly start to end."""
    at = at.strip()
    m = WIN_SWEEP.match(at)
    if m:
        a, b = _hhmm(m.group(1)), _hhmm(m.group(2))
        if b <= a:
            raise ValueError
        return a, 0, b - a
    m = WIN_AT.match(at)
    if not m:
        raise ValueError
    before = after = None
    for sign, n in WIN_ADJ.findall(m.group(2)):
        n = int(n)
        if n > 240:
            raise ValueError
        if sign == '-':
            if before is not None:
                raise ValueError
            before = n
        else:
            if after is not None:
                raise ValueError
            after = n
    return _hhmm(m.group(1)), before, after


def parse_windows(lines):
    """['mon,tue@07:45', 'STOP:fri@08:10-30+25', 'mon@07:00-09:00'] -> [(stop or '', {weekday numbers}, usual minute of day, before min or None, after min or None)]
    (None = the bus_window_before_min / bus_window_after_min default). A sweep entry 'HH:MM-HH:MM' becomes (start, 0, end - start). Bad lines are ignored."""
    out = []
    for line in lines or []:
        try:
            left, _, at = str(line).partition('@')
            stop, sep, days = left.rpartition(':')
            stop = stop.strip() if sep else ''
            nums = {DAYS.index(d.strip().lower()[:3]) for d in days.split(',') if d.strip()}
            if nums:
                usual, before, after = parse_at(at)
                out.append((stop, nums, usual, before, after))
        except (ValueError, IndexError):
            continue
    return out


MAX_STORED_LINES = 100
MAX_LINE_LEN = 120


def bad_window_lines(lines):
    """-> list of lines that parse_windows would drop (or that are not short text). Empty list = every line is good."""
    bad = []
    for line in lines:
        if not isinstance(line, str) or not line.strip() or len(line) > MAX_LINE_LEN or len(parse_windows([line])) != 1:
            bad.append(line if isinstance(line, str) else str(line)[:MAX_LINE_LEN])
    return bad


def parse_closed(lines):
    out = []
    for line in lines or []:
        a, _, b = str(line).strip().partition('..')
        try:
            a = datetime.strptime(a.strip(), '%Y-%m-%d').date()
            out.append((a, datetime.strptime(b.strip(), '%Y-%m-%d').date() if b.strip() else a))
        except ValueError:
            continue
    return out


class Policy:
    def __init__(self, windows, closed, before, after, tz):
        self.rules, self.closed, self.before, self.after, self.tz = windows, closed, before, after, tz

    def _day_closed(self, day):
        return any(a <= day <= b for a, b in self.closed)

    def check(self, now, stop=''):
        """-> {'open': bool, 'next_open': iso local time or ''}. No rules = always open."""
        if not self.rules:
            return {'open': True, 'next_open': ''}
        local = datetime.fromtimestamp(now, self.tz)
        nxt = None
        for off in range(0, 9):
            day = (local + timedelta(days=off)).date()
            if self._day_closed(day):
                continue
            for rstop, nums, usual, rbefore, rafter in self.rules:
                if rstop and stop and rstop != stop or day.weekday() not in nums:
                    continue
                start = datetime(day.year, day.month, day.day, tzinfo=self.tz) + timedelta(minutes=usual - (self.before if rbefore is None else rbefore))
                end = datetime(day.year, day.month, day.day, tzinfo=self.tz) + timedelta(minutes=usual + (self.after if rafter is None else rafter))
                if start <= local <= end:
                    return {'open': True, 'next_open': ''}
                if start > local and (nxt is None or start < nxt):
                    nxt = start
            if nxt is not None:
                break
        return {'open': False, 'next_open': nxt.isoformat() if nxt else ''}


def make_policy(opts):
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(str(opts.get('timezone') or 'Europe/London'))
    except Exception:
        from datetime import timezone
        tz = timezone.utc
    def mins(k, d):
        try:
            return max(0, min(240, int(opts.get(k, d))))
        except (TypeError, ValueError):
            return d
    return Policy(parse_windows(opts.get('bus_windows')), parse_closed(opts.get('bus_closed')), mins('bus_window_before_min', 25), mins('bus_window_after_min', 10), tz)


# ---------------- provider ----------------
class Bus:
    def __init__(self, opts, clock=time.time, opener=None):
        self.key = str(opts.get('bods_api_key') or '')
        self.operator = str(opts.get('bods_operator_ref') or '').strip()
        try:
            self.min_interval = max(15, min(600, int(opts.get('bus_min_interval_s', 30))))
        except (TypeError, ValueError):
            self.min_interval = 30
        self.stops = {}
        for line in opts.get('bus_stops') or []:
            try:
                code, lat, lon = str(line).split(':')[:3]
                self.stops[code.strip()] = (float(lat), float(lon))
            except ValueError:
                continue
        self.road_factor, self.speed = 1.25, 35.0
        for attr, k, lo, hi in (('road_factor', 'bus_road_factor', 1.0, 3.0), ('speed', 'bus_speed_kmh', 5.0, 100.0)):
            try:
                setattr(self, attr, max(lo, min(hi, float(opts.get(k, getattr(self, attr))))))
            except (TypeError, ValueError):
                pass
        self.routes = parse_routes(opts.get('bus_routes'), self.stops)
        self.opts = dict(opts)
        self.policy = make_policy(opts)
        lookup = opts.get('bus_deck') is True      # off when the option is absent (tests): no outside requests
        from providers.bus_deck import Decks
        self.decks = Decks(opts.get('bus_deck_types'), str(opts.get('bus_fleet_url') or ''), os.path.join(os.environ.get('IHDATA_DATA', '/data'), 'bus_types.json') if lookup else None, background=lookup)
        self.clock = clock
        self.opener = opener or urllib.request.build_opener(NoRedirect())
        self.lock = threading.Lock()
        self.feeds = {}       # (operator, line) -> (fetched_at, [buses])
        self.calls = []

    def set_windows(self, lines):
        """Rebuild the poll policy from a window list (stored list) or, with None, from the bus_windows option. No restart needed."""
        self.policy = make_policy(dict(self.opts, bus_windows=self.opts.get('bus_windows') if lines is None else list(lines)))

    def _fetch(self, line):
        if not self.key:
            raise BusError('bus not set up (no BODS key)')
        now = self.clock()
        self.calls = [t for t in self.calls if now - t < 60]
        if len(self.calls) >= MAX_CALLS_PER_MIN:
            raise BusError('bus feed rate limit')
        self.calls.append(now)
        q = {'api_key': self.key, 'lineRef': line}
        if self.operator:
            q['operatorRef'] = self.operator
        req = urllib.request.Request(BASE + '?' + urllib.parse.urlencode(q), headers={'User-Agent': USER_AGENT, 'Accept': '*/*'})   # BODS answers 406 to Accept: application/xml
        try:
            with self.opener.open(req, timeout=20) as r:
                body = r.read(MAX_BODY + 1)
                if r.status != 200 or len(body) > MAX_BODY:
                    raise BusError('bus feed returned an invalid reply')
            return parse(body)
        except BusError:
            raise
        except Exception:
            raise BusError('bus feed unavailable') from None      # no detail: the URL holds the key

    def buses(self, line):
        """-> (buses, fetched_at, live). Cached for min_interval; on a feed failure a feed under STALE_KEEP_S old is served (live False)."""
        k = (self.operator, line)
        with self.lock:
            now = self.clock()
            hit = self.feeds.get(k)
            if hit and now - hit[0] < self.min_interval:
                return hit[1], hit[0], True
            try:
                buses = self._fetch(line)
            except BusError:
                if hit and now - hit[0] <= STALE_KEEP_S:
                    return hit[1], hit[0], False
                raise
            self.feeds[k] = (now, buses)
            return buses, now, True

    def cached(self, line):
        hit = self.feeds.get((self.operator, line))
        return (hit[1], hit[0]) if hit else ([], 0)

    def shape(self, buses, fetched, now, params, line, live, win):
        stop = params.get('stop', '')
        pos = self.stops.get(stop)
        want = params.get('direction', '')
        out = []
        for b in buses:
            if want and b['dir'] != want:
                continue
            age = (now - b['rec'].timestamp()) / 60 if b['rec'].tzinfo else 0.0
            row = {'vehicle': str(b['veh'] or '')[:40], 'direction': b['dir'], 'origin': str(b['origin'] or '')[:80], 'destination': str(b['dest'] or '')[:80],
                   'lat': round(b['lat'], 5), 'lon': round(b['lon'], 5), 'recorded_at': b['rec'].isoformat(), 'age_min': round(age, 1), 'stale': age > STALE_BUS_MIN,
                   'journey_code': str(b.get('code') or '')[:60], 'deck': self.decks.deck(b['veh'])}
            if pos:
                d = km(pos, (b['lat'], b['lon']))
                row['distance_km'] = round(d, 2)
                route = self.routes.get((stop, b['dir']))
                if route:
                    rem, off = remaining_km(route[0], route[1], (b['lat'], b['lon']))
                    row['off_route_km'] = round(off, 2)
                    if rem is None:
                        row['eta_method'] = 'passed_or_off_route'
                    else:
                        row['eta_method'] = 'route'
                        row['rem_km'] = round(rem, 2)
                        row['eta_min'] = round(rem * self.road_factor / self.speed * 60, 1)
                else:
                    row['eta_method'] = 'straight_line'
                    row['eta_min'] = round(d * self.road_factor / self.speed * 60, 1)
            out.append(row)
        if pos:
            out.sort(key=lambda r: (r.get('eta_method') != 'route', r['eta_min'] if r.get('eta_method') == 'route' else r['distance_km']) if self.routes else r['distance_km'])
        if str(params.get('all', '')).lower() in ('1', 'true', 'yes'):
            limit = MAX_ALL     # every bus on the route (shadow logging); the default limit and its cap of 20 are unchanged
        else:
            try:
                limit = max(1, min(20, int(params.get('limit', 10))))
            except ValueError:
                limit = 10
        d = {'route': line, 'stop': stop, 'buses': out[:limit], 'live': live, 'window_open': win['open'], 'updated_at': fetched}
        if win.get('next_open'):
            d['next_window'] = win['next_open']
        if not live:
            d['stale'] = True
            d['notice'] = 'Not live: outside the poll window.' if not win['open'] else 'Bus feed unavailable, last positions shown.'
        return d


def check(bus, params):
    line = str(params.get('route') or '').strip()
    if not LINE.match(line):
        raise ValueError('route (line number) is required')
    stop = str(params.get('stop') or '').strip()
    if stop and (not CODE.match(stop) or stop not in bus.stops):
        raise ValueError('unknown stop (not in bus_stops)')
    if params.get('direction') and params['direction'] not in ('inbound', 'outbound'):
        raise ValueError('direction must be inbound or outbound')
    if params.get('all') and str(params['all']).lower() not in ('0', '1', 'true', 'false', 'yes', 'no'):
        raise ValueError('all must be 1 or 0')
    if params.get('limit'):
        try:
            int(params['limit'])
        except ValueError:
            raise ValueError('limit must be a number') from None
    return line, stop


def window(bus, params, now):
    """Poll policy for the hub: {'open': bool, 'next_open': str}."""
    return bus.policy.check(now, str(params.get('stop') or ''))


def get(bus, params, now):
    line, stop = check(bus, params)
    win = window(bus, params, now)
    if not win['open']:       # outside the window: answer from the last cached feed, never call BODS
        buses, at = bus.cached(line)
        return bus.shape(buses, at, now, dict(params, stop=stop), line, False, win)
    buses, at, live = bus.buses(line)
    return bus.shape(buses, at, now, dict(params, stop=stop), line, live, win)


def text(d):
    if not d.get('buses'):
        return 'No buses on route %s%s.' % (d.get('route', ''), '' if d.get('window_open') else ' (outside the poll window)')
    lines = ['Route %s buses:' % d['route']]
    for b in d['buses']:
        eta = ' about %s min away' % b['eta_min'] if 'eta_min' in b else ''
        lines.append('- %s to %s%s (position %s min old)' % (b['vehicle'], b['destination'], eta, b['age_min']))
    return '\n'.join(lines)

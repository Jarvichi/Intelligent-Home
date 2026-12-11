"""bus_watch: a recorder for one bus route. Polls the Bus Open Data (BODS SIRI-VM) vehicle feed during morning windows, projects each bus onto the route to estimate
minutes to a stop, keeps a SHADOW log (every poll, for scoring the estimate later) and a PROMISE log (one record per day and stop: which vehicle came and whether it
was a double-decker). It never sends a DM and has no 'run' mode: it is a recorder only. Reads the ih_data hub first (add-on options data_url + data_token, /data/bus); this plugin's own BODS poller is the automatic fallback. Runs as a `service` plugin (its own thread, one pass every `seconds`, 90 by default).
A pass outside every window returns at once without touching the network.
Day logic (same as the old host script): on a day with rules for today that is not in `closed` and is Monday-Friday, each rule {stop, time} is tracked from
(time - start_before_min) to (time + shadow_after_min): the bus whose estimated arrival is nearest `time` is followed, a 'passed' row ends it, and ONE promise record is written.
Any other day (weekend, closed day, weekday without rules) is a SWEEP from sweep_start to sweep_end: every inbound bus seen within sweep_km of `sweep_stop` is recorded
(an empty window is 'no_info', never a no-show, because no timetable is known).
The estimate is distance along the route x road_factor / avg_speed_kmh; it is NOT a timetable estimate.
Every house value comes from settings (JSON in plugins[].settings); defaults in brackets:
  operator_ref, line_ref   feed filters (required)
  feed_url                 BODS data feed URL (the public one)
  bods_key_option          NAME of the add-on option holding the BODS API key (bods_api_key). The key is never logged.
  presence_entity          reserved for a future DM mode; not used (this plugin never sends)
  direction                DirectionRef to follow (inbound)
  stops                    {key: {name, code, lat, lon}}  the stops that rules refer to
  schedule                 {mon..sun: [{stop: key, time: 'HH:MM'}]}  time = timetabled time at THAT stop
  closed                   [[from 'YYYY-MM-DD', to, reason]]  days with no service (anything unsure counts as closed)
  route_stops              [{code, lat, lon, name}] real stop coordinates of the route in order, ending at or after your stops (best), OR leave empty and
                           put the old route_stops.json in plugin state; with neither, a rough 'memory' route is built from route_polyline
  route_polyline           [[lat, lon], ...] rough route (first 2 points, then the stop, then the last point) and the closing point used with route_stops
  start_before_min [25], shadow_after_min [25], dm_when_eta_min [15] (only marks 'would_dm' in the log), avg_speed_kmh [35], road_factor [1.25], stale_min [5]
  sweep_start ['07:00'], sweep_end ['09:00'], sweep_km [1.5], sweep_stop (key), promise_stop (key of the promised journey; default sweep_stop)
  deck overrides          a person's answers (12346 = single, 12347 = double), kept in the add-on's own database /data/ih.db (table bus_deck_overrides, see jobsdb.py).
                           Set with POST /plugin/bus_watch/overrides {"code": "OP-12346", "deck": "single|double|unknown"} (files_token), list with GET. Wins over every lookup and over a cached
                           AI guess; read on each lookup so a new answer applies at once. An old plugin file deck_overrides.json ({"12346": "single"}) is imported once in live mode, then moved to /data/trash.
  vehicle_page_url        page per vehicle with an og:description type text; {veh} = vehicle ref lower case (bustimes style); looked up 1 per second, cached
  promise_webhook_url     host URL that receives {"rows": [all promise records]} after every change. Optional: leave it empty and the host pulls the log instead
                           (GET /plugin/bus_watch/file/promise_log.jsonl with the files_token option). Empty = not posted.
  keep_days [90]          shadow log rows older than this are dropped once a day
  seconds [30]            pass interval (the timers below are checked every pass, so keep it a divisor of poll_seconds and publish_interval)
  poll_seconds [90]       the tracker asks the feed this often inside a window (the old script's poll_seconds)
  fleet_list_url          operator fleet list page (tier 2 of the vehicle-type lookup; cached 24 h in plugin state). Empty = tier 2 off.
  operator_name           operator's public name, used only in the AI question (tier 3). Empty = tier 3 off.
  ai_order ['gemini','groq','openrouter'], ai_retry_days [7]  tier 3 asks through the ih_ai_layer add-on (options ai_layer_url, ai_layer_token; no token = off). Only the operator name,
                           fleet number and bus code are sent. The answer is kept as 'Model (AI, unverified)' and never decides a promise verdict. Dry never asks.
RETURN JOURNEY (0.18.0). A second journey in the other direction, tracked and recorded the same way (shadow rows and promise records carry "journey": "return").
  return_leg              {direction ['outbound'], label (text for the sensor attribute 'direction'; default = direction), stop (key in its stops), stops {key: {name, code, lat, lon}},
                           min_gap_min [15], departures ['HH:MM', ...] at that stop, lesson_end {mon..sun: 'HH:MM'}, notes {day: text}, schedule {day: [{stop, time}]} (optional: fixed
                           rules that win over the computed one)}. The usual bus of a day = the first departure at least min_gap_min after lesson_end. Same shape as the old
                           config.json section "return", so it can be pasted or seeded as is. Empty = no return journey.
  return_route_stops      [{code, lat, lon, name}] stops of the return route in order (the old route_stops_outbound.json 'stops'; or put that file in plugin state as route_stops_outbound.json).
                           Required for the return journey. The stop's code must be in this list.
  The return journey uses the same start_before_min / shadow_after_min / closed days / Monday-Friday rule as the morning one. It never sends a DM.
SENSORS AND PAGE DATA (0.18.0, live only; the dashboard only READS these entities, no script has to run). Every entity id is a setting; empty = not published. All are
written with the HA state API every publish_interval seconds (HA forgets REST states when it restarts). Dry logs what it would publish and writes nothing.
  publish_entity          return-journey sensor (state text and attributes as the old publish_return script: state, eta_min, updated, direction, note, stop, usual, arrives, late_min,
                           deck, vehicle, last_seen_near, km_away, data_age_min, others + friendly_name, icon). Asks the feed only inside the window (usual time minus
                           start_before_min .. plus 10 minutes), shared with the tracker (one fetch per pass).
  morning_entity          the same sensor for the morning journey (replaces the command_line sensor that ran the old status script)
  publish_name            friendly_name of the return sensor [''= 'Bus home']; morning_name for the morning one [''= 'Bus']
  promise_entity          state = number of promise records; attributes rows (newest first, at most promise_rows [40] per journey, kept under 60 KB), counts, compare, summary, updated
  schedule_entity         state = number of rules; attributes rows ({mon..sun: [[stop name, 'HH:MM'], ...]} morning rules, then the return rule of each day with return_row_prefix
                           ['Bus home: '] before the stop name) and closed ([[from, to, reason]])
  publish_interval [120]  seconds between publishes (checked every pass, so it is kept within one pass of the interval)
  direction_label         text for the morning sensor attribute 'direction' [default = direction]
Config seeding: lists/dicts you leave empty are read from plugin state (the folder /data/bus_watch/): config.json = the old config.json (stops, schedule, closed,
route_polyline), route_stops.json = the old route_stops.json, vehicle_types.json = the old type cache. Shapes are unchanged, so the old files can be copied in:
seeding is done with POST /plugin/bus_watch/import (option files_token, header Authorization: Bearer ...).
Files in /data/bus_watch/: shadow.jsonl (same rows as the old shadow.jsonl), promise_log.jsonl (same records as the old promise_log.jsonl), sessions.json, vehicle_types.json.
share_dir [/share/bus_watch]: after each poll shadow.jsonl is copied there (read-only copy for comparing rows; empty = off; never in dry mode).
Dry: fetches the feed (read only) and the type page, logs every decision and every row it would write, writes nothing to disk (a per-process memory copy keeps the logic
running between passes) and posts nothing."""
import datetime as dt
import json
import math
import os
import re
import shutil
import urllib.parse
import xml.etree.ElementTree as ET

import ihlib.log
import jobsdb
from plugins import spare_ai

NAME = 'bus_watch'
SCHEDULE = {'kind': 'service', 'seconds': 30}
DEFAULTS = {'operator_ref': '', 'line_ref': '', 'feed_url': 'https://data.bus-data.dft.gov.uk/api/v1/datafeed/', 'bods_key_option': 'bods_api_key',
            'presence_entity': '', 'direction': 'inbound', 'stops': {}, 'schedule': {}, 'closed': [], 'route_stops': [], 'route_polyline': [],
            'start_before_min': 25, 'shadow_after_min': 25, 'dm_when_eta_min': 15, 'avg_speed_kmh': 35, 'road_factor': 1.25, 'stale_min': 5,
            'sweep_start': '07:00', 'sweep_end': '09:00', 'sweep_km': 1.5, 'sweep_stop': '', 'promise_stop': '',
            'vehicle_page_url': 'https://bustimes.org/vehicles/{veh}', 'promise_webhook_url': '', 'keep_days': 90, 'seconds': 30, 'poll_seconds': 90, 'share_dir': '/share/bus_watch',
            'fleet_list_url': '', 'operator_name': '', 'ai_order': ['gemini', 'groq', 'openrouter'], 'ai_retry_days': 7,
            'return_leg': {}, 'return_route_stops': [], 'publish_entity': '', 'morning_entity': '', 'promise_entity': '', 'schedule_entity': '', 'publish_name': '',
            'morning_name': '', 'publish_interval': 120, 'promise_rows': 40, 'return_row_prefix': 'Bus home: ', 'direction_label': ''}
NS = {'s': 'http://www.siri.org.uk/siri'}
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
_MEM = {}   # dry-run memory, per state folder


# ---------------- pure functions (same maths as the old host script) ----------------
def km(a, b):
    la = math.radians((a[0] + b[0]) / 2)
    dy = (a[0] - b[0]) * 111.2
    dx = (a[1] - b[1]) * 111.2 * math.cos(la)
    return math.hypot(dx, dy)


def project(p, a, b):
    """Nearest point on segment a-b: (distance km from p, fraction t)."""
    ax = (b[1] - a[1]) * math.cos(math.radians(a[0]))
    ay = b[0] - a[0]
    px = (p[1] - a[1]) * math.cos(math.radians(a[0]))
    py = p[0] - a[0]
    t = 0 if ax == 0 and ay == 0 else max(0, min(1, (px * ax + py * ay) / (ax * ax + ay * ay)))
    return km(p, (a[0] + t * ay, a[1] + t * (b[1] - a[1]))), t


def route(s, stop_key):
    """(polyline, index of the stop): real stop coordinates if route_stops is given, else the rough polyline with the stop inserted."""
    st = s['stops'][stop_key]
    rs = s.get('route_stops') or []
    if rs:
        pts = [[x['lat'], x['lon']] for x in rs]
        codes = [x['code'] for x in rs]
        return pts + ([] if s.get('no_closing_point') else [s['route_polyline'][-1]]), codes.index(st['code'])
    return s['route_polyline'][:2] + [[st['lat'], st['lon']]] + s['route_polyline'][-1:], 2


def remaining_km(s, stop_key, p):
    """km along the route from the bus to the stop, or None if the bus is past it or far from the route. -> (km or None, off-route km)."""
    pl, si = route(s, stop_key)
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


def parse(xml):
    out = []
    for va in ET.fromstring(xml).iter('{%s}VehicleActivity' % NS['s']):
        def g(path):
            e = va.find(path, NS)
            return e.text if e is not None else None
        m = 's:MonitoredVehicleJourney/'
        try:
            out.append({'dir': g(m + 's:DirectionRef'), 'veh': g(m + 's:VehicleRef'), 'lat': float(g(m + 's:VehicleLocation/s:Latitude')), 'lon': float(g(m + 's:VehicleLocation/s:Longitude')),
                        'rec': dt.datetime.fromisoformat(g('s:RecordedAtTime')), 'origin': g(m + 's:OriginName'), 'dest': g(m + 's:DestinationName'),
                        'code': g(m + 's:FramedVehicleJourneyRef/s:DatedVehicleJourneyRef')})
        except Exception:
            continue
    return out


def candidates(s, stop_key, buses, now):
    res = []
    for b in buses:
        if b['dir'] != s['direction']:
            continue
        age = (now - b['rec']).total_seconds() / 60
        h = b.get('hub')   # the ih_data hub already projected this bus onto the route of this stop: its distance is used, the ETA is made with OUR speed and factor
        if h and h.get('eta_method') == 'passed_or_off_route':
            continue
        if h and h.get('eta_method') == 'route' and h.get('rem_km') is not None:
            rem, off, how = float(h['rem_km']), float(h.get('off_route_km') or 0), 'route'
        else:
            rem, off = remaining_km(s, stop_key, (b['lat'], b['lon']))
            how = None
        if rem is None:
            continue
        eta = rem * s['road_factor'] / s['avg_speed_kmh'] * 60
        res.append({**b, 'age_min': age, 'rem_km': rem, 'eta_min': eta, 'off_route_km': off, 'stale': age > s['stale_min'], 'eta_method': how})
    return sorted(res, key=lambda r: r['eta_min'])


def closed_reason(closed, day):
    for a, b, why in closed:
        if a <= day.isoformat() <= b:
            return why
    return None


def rules_today(s, now):
    return s['schedule'].get(DAYS[now.weekday()], [])


# ---------------- promise log (same rules as the old promise.py) ----------------
DOUBLE = re.compile(r'(?-i:(?<![A-Za-z])[A-Z0-9]*DD\b)|Enviro ?400|Enviro ?500|Streetdeck|Olympian|Gemini|B9TL|Trident|Routemaster|Double|Titan|Scania N\d+UD|Volvo B5TL|Citaro? ?DD', re.I)
SINGLE = re.compile(r'Enviro ?(200|300|350)|StreetLite|Solo|Versa|B7RLE|B8RLE|B7R\b|Citaro|Sprinter|Dart(?! ?\w*DD)|MMC|Streetair|Yutong E1[0-9]|Tourismo|OmniLink|Wright Eclipse(?! Gemini)|Plaxton Pointer|Optare', re.I)


DOUBLE_RE = re.compile(r'DD\b|Enviro ?400|Enviro ?500|Streetdeck|Olympian|Gemini|B9TL|Trident|Dart ?\w*DD|Routemaster|Double|Titan|Scania N\d+UD|Volvo B5TL|Wright Eclipse Gemini|Citaro? ?DD|Alexander Dennis Enviro (400|500)', re.I)   # the old status script's list (used for the sensor's deck); DOUBLE above is the promise log's


def classify(text):
    """'double' / 'single' / 'unknown' from a vehicle-type description. Single only for known single-deck models."""
    if not text or text == '?':
        return 'unknown'
    if '(AI, unverified)' in text:
        return 'unknown'   # an AI guess never decides kept/broken
    if text.endswith('(manual)'):
        return 'single' if text.startswith('Single') else 'double' if text.startswith('Double') else 'unknown'   # a person's override (deck_overrides)
    if DOUBLE.search(text):
        return 'double'
    if SINGLE.search(text):
        return 'single'
    return 'unknown'


def verdict(veh, kind, timetabled=True):
    if not veh:
        return 'no_bus' if timetabled else 'no_info'
    return {'double': 'kept', 'single': 'broken'}.get(kind, 'unknown')


def make_record(day, stop, stop_name, sched, veh, vtype, first, last, day_type='college', source='live (Bus Open Data)', timetabled=True, promise_stop='', journey='morning'):
    kind = classify(vtype) if veh else 'unknown'
    return {'date': day, 'stop': stop, 'stop_name': stop_name, 'scheduled': sched, 'journey': journey, 'promise_journey': journey == 'morning' and stop == promise_stop, 'day_type': day_type, 'source': source,
            'vehicle': veh, 'vehicle_type': vtype if veh else None, 'deck': kind, 'bus_seen': bool(veh), 'first_seen': first, 'last_seen': last, 'timetabled': timetabled,
            'verdict': verdict(veh, kind, timetabled)}


def journey_of(r):
    return r.get('journey', 'morning')   # records without the field are morning records


def upsert_rows(rows, rec):
    """-> (new rows, changed). Idempotent per (date, stop, scheduled). A decided verdict is never overwritten by unknown/no_bus/no_info."""
    out, found, changed = [], False, False
    for r in rows:
        if r['date'] == rec['date'] and r['stop'] == rec['stop'] and r['scheduled'] == rec['scheduled'] and journey_of(r) == journey_of(rec):
            found = True
            if r['verdict'] in ('kept', 'broken') and rec['verdict'] in ('unknown', 'no_bus', 'no_info'):
                out.append(r)
            else:
                out.append(rec)
                changed = rec != r
        else:
            out.append(r)
    if not found:
        out.append(rec)
        changed = True
    if changed:
        out.sort(key=lambda r: (r['date'], r['scheduled']))
    return out, changed


# ---------------- storage (live = files in the plugin state folder, dry = memory) ----------------
class Box:
    def __init__(self, ctx):
        self.ctx, self.dry, self.folder = ctx, ctx.dry, ctx.state.folder
        self.mem = _MEM.setdefault(self.folder, {})

    # 31 Oct 2026: the in-progress sessions are kept on disk even in a dry run (file sessions_dry.json), so an add-on restart mid-morning
    # does not lose the buses already seen (30 Oct 07:47 restart turned a 'kept' morning into a false 'no_info' mismatch). Outcomes stay in memory.
    def _dry_file(self, name):
        return 'sessions_dry' if name == 'sessions' else None

    def load(self, name, default=None):
        d = {} if default is None else default
        if self.dry and self._dry_file(name):
            return self.ctx.state.load(self._dry_file(name), d)
        if self.dry:
            if name in self.mem:
                return self.mem[name]
            return self.ctx.state.load(name, d)   # read-only look at seeded files
        return self.ctx.state.load(name, d)

    def save(self, name, obj):
        if self.dry and self._dry_file(name):
            self.ctx.state.save(self._dry_file(name), obj)
        elif self.dry:
            self.mem[name] = obj
        else:
            self.ctx.state.save(name, obj)

    def path(self, fname):
        return os.path.join(self.folder, fname)

    def promise_rows(self):
        if self.dry:
            return self.mem.setdefault('promise_rows', [])
        try:
            with open(self.path('promise_log.jsonl')) as f:
                return [json.loads(l) for l in f if l.strip()]
        except OSError:
            return []

    def save_promise(self, rows):
        if self.dry:
            self.mem['promise_rows'] = rows
            return
        os.makedirs(self.folder, exist_ok=True)
        tmp = self.path('promise_log.jsonl.tmp')
        with open(tmp, 'w') as f:
            f.write(''.join(json.dumps(r) + '\n' for r in rows))
        os.replace(tmp, self.path('promise_log.jsonl'))

    def shadow(self, row):
        if self.dry:
            self.ctx.log('[DRY] would log shadow row: ' + ihlib.log.one_line(json.dumps(row), 220))
            return
        os.makedirs(self.folder, exist_ok=True)
        with open(self.path('shadow.jsonl'), 'a') as f:
            f.write(json.dumps(row) + '\n')

    def share_copy(self, share_dir):
        """Read-only copy of shadow.jsonl for the Pi (so rows can be compared there). Never raises; empty share_dir = off."""
        if self.dry or not share_dir or not os.path.exists(self.path('shadow.jsonl')):
            return
        try:
            os.makedirs(share_dir, exist_ok=True)
            tmp = os.path.join(share_dir, 'shadow.jsonl.tmp')
            shutil.copyfile(self.path('shadow.jsonl'), tmp)
            os.replace(tmp, os.path.join(share_dir, 'shadow.jsonl'))
        except OSError as e:
            self.ctx.log('share copy failed: ' + type(e).__name__)

    def prune_shadow(self, cutoff_day):
        if self.dry or not os.path.exists(self.path('shadow.jsonl')):
            return
        keep = []
        with open(self.path('shadow.jsonl')) as f:
            lines = f.readlines()
        for l in lines:
            try:
                r = json.loads(l)
            except ValueError:
                continue
            if (r.get('t') or r.get('first_past') or '9999')[:10] >= cutoff_day:
                keep.append(l if l.endswith('\n') else l + '\n')
        tmp = self.path('shadow.jsonl.tmp')
        with open(tmp, 'w') as f:
            f.write(''.join(keep))
        os.replace(tmp, self.path('shadow.jsonl'))


# ---------------- feed and vehicle type ----------------
def fetch(ctx, s):
    key = ctx.option(s['bods_key_option'])
    if not key:
        raise RuntimeError('no BODS key option set')
    q = urllib.parse.urlencode({'api_key': key, 'operatorRef': s['operator_ref'], 'lineRef': s['line_ref']})
    return ctx.http.get_bytes(s['feed_url'] + '?' + q, timeout=30)


HUB_TIMEOUT = 10


def hub_buses(ctx, s, code=''):
    """All buses of the line from the ih_data hub (/data/bus, all=1; with `code` the hub also projects each bus onto the route of that stop), in the same shape as parse().
    None = the hub cannot give data (options unset, down, 4xx/5xx, bad answer, live false, no buses): the caller then asks BODS itself. Nothing private is logged."""
    url = str(ctx.option('data_url') or '').strip().rstrip('/')
    tok = str(ctx.option('data_token') or '').strip()
    if not tok or not url.startswith(('http://', 'https://')):
        return None
    q = {'route': s['line_ref'], 'all': '1'}
    if code:
        q['stop'] = code
    try:
        doc = ctx.http.get_json('%s/data/bus?%s' % (url, urllib.parse.urlencode(q)), headers={'Authorization': 'Bearer ' + tok}, timeout=HUB_TIMEOUT)
        data = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
        if not isinstance(data, dict) or not data.get('live') or not isinstance(data.get('buses'), list):
            ctx.log('data hub has no live data, asking BODS')
            return None
        out = []
        for r in data['buses']:
            try:
                b = {'dir': r.get('direction'), 'veh': r.get('vehicle'), 'lat': float(r['lat']), 'lon': float(r['lon']), 'rec': dt.datetime.fromisoformat(r['recorded_at']),
                     'origin': r.get('origin'), 'dest': r.get('destination'), 'code': r.get('journey_code') or None}
                if r.get('eta_method'):
                    b['hub'] = {'eta_method': r['eta_method'], 'rem_km': r.get('rem_km'), 'off_route_km': r.get('off_route_km')}
                out.append(b)
            except Exception:
                continue
    except Exception as e:
        ctx.log('data hub failed, asking BODS: ' + type(e).__name__)
        return None
    if not out:
        ctx.log('data hub returned no buses, asking BODS')
        return None
    return out


def page_type(h):
    m = re.search(r'og:description" content="([^"]+)"', h)
    return m.group(1) if m else None


def fleet_row(html, num):
    """-> (slug, type text from the row or None) for fleet number num, or (None, None)."""
    m = re.search(r'<tr id="([a-z0-9]+-%s(?:-[a-z0-9]+)?)">(.*?)</tr>' % re.escape(num), html, re.S | re.I)
    if not m:
        return None, None
    c = re.search(r'<td>\s*([^<>\s][^<>]*?)\s*</td>', m.group(2))
    return m.group(1).lower(), (c.group(1) if c else None)


def _page(ctx, url):
    return ctx.http.get_bytes(url, min_interval=1.0, timeout=15).decode('utf8', 'ignore')


def fleet_html(ctx, box, s):
    """The operator's fleet list page, cached 24 h in the plugin state (fleet_cache). None when fleet_list_url is not set."""
    if not s['fleet_list_url']:
        return None
    c = box.load('fleet_cache')
    now = ctx.now.timestamp()
    if c.get('html') and now - float(c.get('t', 0)) < 86400:
        return c['html']
    h = _page(ctx, s['fleet_list_url'])
    box.save('fleet_cache', {'t': now, 'html': h})
    return h


def tier2(ctx, box, s, veh):
    html = fleet_html(ctx, box, s)
    if not html:
        return None
    slug, t = fleet_row(html, veh.split('-')[-1])
    if t or not slug:
        return t
    return page_type(_page(ctx, s['vehicle_page_url'].format(veh=slug)))


AI_BAD = re.compile(r"unknown|not sure|cannot|can't|unable", re.I)
AI_OK = re.compile(r"[A-Za-z0-9 .,+/()&'-]+")


def ai_answer_line(text):
    """The model name from an AI answer: first real line, 60 characters at most, plain characters only. The answer is data, never instructions. None if unusable."""
    for l in str(text).splitlines():
        if l.startswith('#') or l.startswith('by ') or l.startswith('---'):
            continue
        l = l.strip().strip('*` ').strip()
        if l and not l.lower().startswith('what bus model'):
            if AI_BAD.search(l) or len(l) > 60 or not AI_OK.fullmatch(l):
                return None
            return l
    return None


def ai_type(ctx, box, s, veh):
    """Tier 3: ask an outside AI through the ih_ai_layer add-on (public facts only: operator name and fleet number). -> 'Model (AI, unverified)' or None.
    Off unless the add-on option ai_layer_token and the setting operator_name are set. An unusable answer is not asked again for ai_retry_days; trouble reaching the layer retries in an hour."""
    token = ctx.option('ai_layer_token').strip()
    if not token or not s['operator_name']:
        return None
    num = veh.split('-')[-1]
    now = ctx.now.timestamp()
    pend = box.load('ai_pending')
    retry = float(s['ai_retry_days']) * 86400
    if num in pend and now - pend[num] < retry:
        return None
    if ctx.dry:
        ctx.log('[DRY] would ask the AI layer for the model of fleet number %s' % num)
        return None
    q = ('What bus (make and model, e.g. "ADL Enviro400", single or double deck, and registration plate) is %s fleet number %s (bustimes.org code %s)? '
         'Answer with the make and model on the first line, then on separate lines the deck (single or double) and, if you know it, the registration plate; '
         'or UNKNOWN. Public facts only.' % (s['operator_name'], num, veh))
    ans = None
    try:
        layer = spare_ai.Layer(ctx.option('ai_layer_url').strip() or spare_ai.DEFAULT_URL, token, getattr(ctx.http, 'opener', None))
        provs, _ = spare_ai.budget(layer.status(), [p for p in s['ai_order'] if isinstance(p, str)], 0, 3)
        reached = False
        for name, v in provs.items():
            if v['spare'] <= 0:
                continue
            ok, text, _ms = layer.ask(q, v['model'], 'bus-%s' % re.sub(r'[^A-Za-z0-9]', '', num)[:20])
            if ok:
                reached = True
                ans = ai_answer_line(text)
                break
        if not reached:
            raise RuntimeError('no answer')
    except Exception:   # layer trouble: try again in an hour
        pend[num] = now - retry + 3600
        box.save('ai_pending', pend)
        return None
    if not ans:
        pend[num] = now
        box.save('ai_pending', pend)
        return None
    return '%s (AI, unverified)' % ans


def jobs_db(folder, log=None):
    """The add-on's own database (the folder above this plugin's state folder; in tests the folder itself). Holds the deck answers a person gave."""
    here = os.path.basename(os.path.normpath(folder)) == NAME
    return jobsdb.shared(os.path.dirname(os.path.normpath(folder)) if here else folder, log=log, legacy_dir=folder)


def unknown_codes(folder, answered=()):
    """Bus codes the promise log saw but could not classify: [{'code': '12345', 'count': n, 'last_seen': 'YYYY-MM-DD', 'vehicle_type': text or None}], newest first.
    Codes that already have a person's answer are left out. Reads promise_log.jsonl in the plugin folder; never raises."""
    found = {}
    try:
        with open(os.path.join(folder, 'promise_log.jsonl')) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(r, dict) or not r.get('vehicle') or r.get('deck') != 'unknown':
                    continue
                num = jobsdb.fleet_number(r['vehicle']) or jobsdb.fleet_number(str(r['vehicle']).split('-')[-1])
                if not num or num in answered:
                    continue
                e = found.setdefault(num, {'code': num, 'count': 0, 'last_seen': '', 'vehicle_type': None})
                e['count'] += 1
                if str(r.get('date') or '') >= e['last_seen']:
                    e['last_seen'] = str(r.get('date') or '')[:10]
                    e['vehicle_type'] = str(r['vehicle_type'])[:80] if r.get('vehicle_type') else None
    except OSError:
        pass
    return sorted(found.values(), key=lambda e: (e['last_seen'], e['code']), reverse=True)


def unknown_attrs(folder, limit=200):
    """Attributes the promise entity carries for the Transport page's Bus types card: ALL unclassified codes without an answer (newest first, at most `limit`),
    so the dropdown lists every one. Never raises: if the database cannot be read the answered codes are simply not removed."""
    try:
        answered = jobs_db(folder).overrides()
    except Exception:
        answered = {}
    codes = [e['code'] for e in unknown_codes(folder, answered)]
    return {'unknown_codes': codes[:limit], 'unknown_count': len(codes)}


def http_overrides(folder, method, body=None, log=None):
    """GET/POST /plugin/bus_watch/overrides (files_token auth is done by main.py). GET -> the answers; POST {"code": "OP-12345", "deck": "single|double|unknown"} sets one.
    -> (http status, JSON object)."""
    db = jobs_db(folder, log)
    if method == 'GET':
        ov = db.overrides()
        return 200, {'ok': True, 'overrides': ov, 'unknown': unknown_codes(folder, ov), 'db': db.status()}
    if not isinstance(body, dict):
        return 400, {'ok': False, 'why': 'body must be {"code": "OP-12345", "deck": "single|double|unknown"}'}
    ok, msg = db.set_override(body.get('code'), body.get('deck'), by=body.get('by') or 'api')
    return (200 if ok else 400 if 'Choose' in msg else 503), {'ok': ok, 'msg': msg}


def vehicle_type(ctx, box, s, veh):
    """Vehicle type text, cached by the number after the last '-'. Tiers (same as the old script): 1 the vehicle page, 2 the operator fleet list page, 3 an outside AI
    ('(AI, unverified)'). '?' when every lookup failed (not cached); None if the page has no text."""
    num = veh.split('-')[-1]
    over = jobs_db(ctx.state.folder, ctx.log).override(num, live=not ctx.dry)   # a person's answer (the set-unknown UI) wins over every lookup and over a cached AI guess; never cached
    if over in ('single', 'double'):
        return '%s deck (manual)' % over.capitalize()
    cache = box.load('vehicle_types')
    if num not in cache:
        t = None
        try:
            t = page_type(_page(ctx, s['vehicle_page_url'].format(veh=veh.lower())))
        except Exception:
            try:
                t = tier2(ctx, box, s, veh)
            except Exception:
                t = None
            if not t:
                try:
                    t = ai_type(ctx, box, s, veh)
                except Exception:
                    t = None
            if not t:
                return '?'
        cache[num] = t
        box.save('vehicle_types', cache)
    return cache[num]


# ---------------- steps ----------------
def new_session(now):
    return {'started': now.isoformat(), 'veh': None, 'pveh': None, 'dm_done': False, 'prev_t': None, 'mind_d': 9e9, 'mind_t': None, 'first': None, 'last': None,
            'done': False, 'recorded': False, 'seen': {}}


def record_promise(ctx, box, s, rec):
    rows, changed = upsert_rows(box.promise_rows(), rec)
    ctx.log('%spromise record: %s %s %s %s' % ('[DRY] would write ' if ctx.dry else '', rec['date'], rec['stop'], rec['scheduled'], rec['verdict']))
    if changed:
        box.save_promise(rows)
        box.save('webhook', {'pending': True})
    return changed


def flush_webhook(ctx, box, s):
    if not box.load('webhook').get('pending'):
        return
    url = s['promise_webhook_url']
    if not url:
        return
    rows = box.promise_rows()
    if ctx.dry:
        ctx.log('[DRY] would POST %d promise record(s) to the configured webhook' % len(rows))
        return
    try:
        code = ctx.http.post_json(url, {'source': NAME, 'rows': rows})
        ok = 200 <= int(code) < 300
    except Exception as e:
        ctx.log('promise webhook failed: ' + type(e).__name__)
        ok = False
    if ok:
        box.save('webhook', {'pending': False})
        ctx.log('promise log posted (%d records)' % len(rows))


def poll_rule(ctx, box, s, rule, sess, buses, now, journey='morning'):
    """One poll of the shadow tracker for one rule. Mutates sess. Same decisions as the old shadow1 loop body."""
    u = dt.datetime.combine(now.date(), dt.time.fromisoformat(rule['time']), now.tzinfo)
    stop = s['stops'][rule['stop']]
    box.shadow({'kind': 'all', 'stop': rule['stop'], 't': now.isoformat(), 'buses': [[b['veh'], b['lat'], b['lon']] for b in buses]})
    cands = [r for r in candidates(s, rule['stop'], buses, now) if not r['stale']]
    if sess['veh'] is None and cands:
        sess['veh'] = min(cands, key=lambda r: abs((now + dt.timedelta(minutes=r['eta_min']) - u).total_seconds()))['veh']
    veh = sess['veh']
    if not veh:
        ctx.log('rule %s %s: %d inbound bus(es), none to track yet' % (rule['stop'], rule['time'], len(buses)))
        return
    b = next((x for x in buses if x['veh'] == veh), None)
    c = next((r for r in cands if r['veh'] == veh), None)
    if b:
        sess['first'] = sess['first'] or now.isoformat(timespec='seconds')
        sess['pveh'] = veh
        sess['last'] = now.isoformat(timespec='seconds')
        d = km((b['lat'], b['lon']), (stop['lat'], stop['lon']))
        if d < sess['mind_d']:
            sess['mind_d'], sess['mind_t'] = d, now.isoformat()
    if c:
        row = {'kind': 'poll', 'stop': rule['stop'], 'due': rule['time'], 't': now.isoformat(), 'veh': veh, 'lat': c['lat'], 'lon': c['lon'], 'rem_km': round(c['rem_km'], 2),
               'eta_min': round(c['eta_min'], 1), 'pred_arrival': (now + dt.timedelta(minutes=c['eta_min'])).isoformat(), 'route': 'stops' if c.get('eta_method') == 'route' or s.get('route_stops') else 'memory'}
        if journey == 'return':
            row['journey'] = 'return'
        if not sess['dm_done'] and c['eta_min'] <= s['dm_when_eta_min'] and c['eta_min'] > 3:
            row['would_dm'] = True
            sess['dm_done'] = True
            if journey == 'return':   # shadow only: the old script wrote this line to shadow_return.log, never sent it
                ctx.log('WOULD SEND (not sent): \U0001F68C Your bus home (the %s) is about %d min from %s.' % (s['line_ref'], max(1, round(c['eta_min'])), stop['name']))
        box.shadow(row)
        sess['prev_t'] = now.isoformat()
        ctx.log('tracking %s: %.1f km to the stop, about %.0f min' % (veh, c['rem_km'], c['eta_min']))
    elif sess['prev_t'] and b:
        box.shadow({'kind': 'passed', **({'journey': 'return'} if journey == 'return' else {}), 'stop': rule['stop'], 'veh': veh, 'last_before': sess['prev_t'], 'first_past': now.isoformat(), 'closest_km': round(sess['mind_d'], 2), 'closest_t': sess['mind_t']})
        ctx.log('bus passed the stop')
        sess['done'] = True


def finish_rule(ctx, box, s, rule, sess, now, journey='morning'):
    """Write the ONE promise record for a tracked rule (after a pass or the end of its window)."""
    if sess['recorded']:
        return
    sess['recorded'] = True
    if now.weekday() > 4:
        return
    veh = sess['pveh']
    vtype = vehicle_type(ctx, box, s, veh) if veh else None
    rec = make_record(now.date().isoformat(), rule['stop'], s['stops'][rule['stop']]['name'], rule['time'], veh, vtype, sess['first'], sess['last'], 'college',
                      promise_stop=s['promise_stop'] or s['sweep_stop'], journey=journey)
    record_promise(ctx, box, s, rec)


def sweep_poll(ctx, s, sess, buses, now):
    st = s['stops'][s['sweep_stop']]
    for b in buses:
        d = km((b['lat'], b['lon']), (st['lat'], st['lon']))
        if d <= s['sweep_km'] and (now - b['rec']).total_seconds() < 300:
            x = sess['seen'].setdefault(b['veh'], {'first': now.isoformat(timespec='seconds'), 'last': None, 'min': 9e9})
            x['last'] = now.isoformat(timespec='seconds')
            x['min'] = min(x['min'], d)
    ctx.log('sweep: %d bus(es) seen so far' % len(sess['seen']))


def finish_sweep(ctx, box, s, sess, now):
    if sess['recorded']:
        return
    sess['recorded'] = True
    st = s['stops'][s['sweep_stop']]
    day_type = 'weekend' if now.weekday() > 4 else 'holiday'
    day = now.date().isoformat()
    ps = s['promise_stop'] or s['sweep_stop']
    for veh, x in sorted(sess['seen'].items(), key=lambda kv: kv[1]['first']):
        record_promise(ctx, box, s, make_record(day, s['sweep_stop'], st['name'], x['first'][11:16], veh, vehicle_type(ctx, box, s, veh), x['first'], x['last'], day_type,
                                                'live (Bus Open Data), seen within %g km of the stop' % s['sweep_km'], False, ps))
    if not sess['seen']:
        record_promise(ctx, box, s, make_record(day, s['sweep_stop'], st['name'], '%s-%s' % (s['sweep_start'], s['sweep_end']), None, None, None, None, day_type,
                                                'live (Bus Open Data)', False, ps))


# ---------------- return journey and sensors (0.18.0) ----------------
def _mins(hhmm):
    h, m = hhmm.split(':')
    return int(h) * 60 + int(m)


def pick_departure(departures, lesson_end, gap_min):
    """First 'HH:MM' in departures that is at least gap_min after lesson_end, else None."""
    lim = _mins(lesson_end) + gap_min
    return next((d for d in sorted(departures, key=_mins) if _mins(d) >= lim), None)


def return_rules_day(s, day_key):
    """Return-journey rules for one weekday ('mon'..'sun'): [{stop, time, note, lesson_end}] (empty on days with no lesson)."""
    ret = s.get('return_leg') or {}
    fixed = (ret.get('schedule') or {}).get(day_key)
    if fixed:
        return [dict(x) for x in fixed]
    end = (ret.get('lesson_end') or {}).get(day_key)
    if not end or not ret.get('stop'):
        return []
    dep = pick_departure(ret.get('departures') or [], end, ret.get('min_gap_min', 15))
    return [{'stop': ret['stop'], 'time': dep, 'note': (ret.get('notes') or {}).get(day_key, ''), 'lesson_end': end}] if dep else []


def return_ready(s):
    ret = s.get('return_leg') or {}
    st = (ret.get('stops') or {}).get(ret.get('stop'))
    codes = [x.get('code') for x in s.get('return_route_stops') or []]
    return bool(st and st.get('code') in codes)


def journey_settings(s, journey):
    """The settings the shared functions read, for one journey (the morning ones are s itself)."""
    if journey != 'return':
        return s
    ret = s.get('return_leg') or {}
    return dict(s, stops=ret.get('stops') or {}, direction=ret.get('direction', 'outbound'), route_stops=s.get('return_route_stops') or [], no_closing_point=True)


def label_for(s, journey):
    if journey == 'return':
        ret = s.get('return_leg') or {}
        return ret.get('label') or ret.get('direction', 'outbound')
    return s.get('direction_label') or s['direction']


def rules_for_journey(s, now, journey):
    return return_rules_day(s, DAYS[now.weekday()]) if journey == 'return' else rules_today(s, now)


def deck_of(text):
    """The old sensor's deck: 'double' for a double-deck type text, 'single' for any other known text, None when unknown."""
    if not text or text == '?':
        return None
    return 'double' if DOUBLE_RE.search(text) else 'single'


def nearest_stop(js, p):
    st = js.get('route_stops') or []
    return min(st, key=lambda x: km(p, (x['lat'], x['lon'])))['name'] if st else None


def status(ctx, box, s, journey, getbuses, now):
    """The sensor payload for one journey (same state text and keys as the old status script). Asks the feed only inside a rule's window."""
    js = journey_settings(s, journey)
    why = closed_reason(s['closed'], now.date())
    rs = rules_for_journey(s, now, journey)
    out = {'state': 'Off', 'eta_min': None, 'updated': now.isoformat(timespec='seconds'), 'direction': label_for(s, journey)}
    if why or not rs:
        out.update(state='No college bus', note=why or 'No bus today')
        return out
    act = None
    nxt = []
    for r in rs:
        u = dt.datetime.combine(now.date(), dt.time.fromisoformat(r['time']), now.tzinfo)
        if u - dt.timedelta(minutes=s['start_before_min']) <= now <= u + dt.timedelta(minutes=10):
            act = r
            break
        if u > now:
            nxt.append(u)
    if not act:
        out.update(state='Off', note='Next check ' + ('%s' % (min(nxt) - dt.timedelta(minutes=s['start_before_min'])).strftime('%H:%M') if nxt else 'tomorrow'))
        return out
    u = dt.datetime.combine(now.date(), dt.time.fromisoformat(act['time']), now.tzinfo)
    out.update(stop=js['stops'][act['stop']]['name'], usual=u.strftime('%H:%M'))
    try:
        buses = [b for b in getbuses(js['stops'][act['stop']].get('code')) if b['dir'] == js['direction']]
    except Exception as e:
        out.update(state='No data', note='BODS fetch failed: ' + type(e).__name__)
        return out
    c = candidates(js, act['stop'], buses, now)
    live = [r for r in c if not r['stale']]
    if not c:
        out.update(state='No bus yet', note='No %s no. %s bus before your stop right now' % (js['direction'], s['line_ref']))
        return out
    if not live:
        b = c[0]
        out.update(state='No live data', note='Last GPS %.0f min old' % b['age_min'], last_seen_near=nearest_stop(js, (b['lat'], b['lon'])))
        return out
    pick = min(live, key=lambda r: abs((now + dt.timedelta(minutes=r['eta_min']) - u).total_seconds()))
    clock = now + dt.timedelta(minutes=pick['eta_min'])
    late = (clock - u).total_seconds() / 60
    n = round(pick['eta_min'])
    out.update(state='Due' if n < 2 else '%d min' % n, eta_min=round(pick['eta_min'], 1), arrives=clock.strftime('%H:%M'), late_min=round(late),
               deck=deck_of(vehicle_type(ctx, box, s, pick['veh'])), vehicle=pick['veh'], last_seen_near=nearest_stop(js, (pick['lat'], pick['lon'])),
               km_away=round(pick['rem_km'], 1), data_age_min=round(pick['age_min'], 1),
               others=[{'veh': r['veh'], 'eta_min': round(r['eta_min'])} for r in live if r is not pick])
    return out


def sensor_payload(out, name):
    attrs = {k: v for k, v in out.items() if k != 'state'}
    attrs.update(friendly_name=name, icon='mdi:bus-clock')
    return out['state'], attrs


LABEL = {'kept': 'Kept (double-decker)', 'broken': 'Broken (single-decker)', 'unknown': 'Unknown (bus type not confirmed)', 'no_bus': 'No bus seen in the feed',
         'no_info': 'No bus seen (no timetable info for this day)'}
GROUPS = ('college', 'holiday', 'weekend')
PAYLOAD_MAX = 60000


def row_text(r):
    n = (r.get('stop_name') or r['stop']).split(' (')[0]
    return '%s %s' % (r['scheduled'], n) + ('' if r.get('promise_journey') else ' (not the promised journey)') + ('' if r.get('day_type', 'college') == 'college' else ' (no college)')


def promise_counts(rows):
    """Promised-journey counts over college days, morning records only (same as the old report)."""
    pj = [r for r in rows if journey_of(r) == 'morning' and r.get('day_type', 'college') == 'college' and r.get('promise_journey')]
    c = {k: sum(1 for r in pj if r['verdict'] == k) for k in LABEL}
    decided = c['kept'] + c['broken']
    c.update(decided=decided, pct_kept=round(100 * c['kept'] / decided) if decided else None, days=len(pj))
    return c


def promise_compare(rows):
    out = {}
    for g in GROUPS:
        rs = [r for r in rows if journey_of(r) == 'morning' and r.get('promise_journey')
              and {'non_college': 'holiday'}.get(r.get('day_type', 'college'), r.get('day_type', 'college')) == g]
        d, sg = sum(r['verdict'] == 'kept' for r in rs), sum(r['verdict'] == 'broken' for r in rs)
        out[g] = {'days': len({r['date'] for r in rs}), 'double': d, 'single': sg, 'unknown': sum(r['verdict'] == 'unknown' for r in rs),
                  'no_bus': sum(r['verdict'] in ('no_bus', 'no_info') for r in rs), 'pct_double': round(100 * d / (d + sg)) if d + sg else None}
    return out


def promise_summary(c):
    if not c['days']:
        return 'No college days recorded yet.'
    pct = ('%s%% kept (%d of %d days with a confirmed bus type)' % (c['pct_kept'], c['kept'], c['decided'])) if c['decided'] else 'no day with a confirmed bus type yet'
    return 'Promised journey, %d day(s) recorded: %d kept, %d broken, %d unknown, %d no bus seen. %s.' % (c['days'], c['kept'], c['broken'], c['unknown'], c['no_bus'], pct)


def promise_payload(s, rows, now):
    """(state, attributes) for the promise entity: rows newest first (at most promise_rows per journey, JSON kept under PAYLOAD_MAX bytes)."""
    c = promise_counts(rows)
    n = max(1, int(s['promise_rows']))
    while True:
        out = []
        for j in ('morning', 'return'):
            sel = sorted((r for r in rows if journey_of(r) == j), key=lambda r: (r['date'], r['scheduled']), reverse=True)[:n]
            for r in sel:
                out.append({'id': '%s-%s-%s' % (r['date'], j, r['scheduled']), 'date': r['date'], 'journey': j, 'scheduled': r['scheduled'], 'stop': r['stop'], 'stop_name': r.get('stop_name'), 'day_type': r.get('day_type', 'college'),
                            'promise_journey': bool(r.get('promise_journey')), 'vehicle': r.get('vehicle'), 'vehicle_type': r.get('vehicle_type'), 'deck': r.get('deck'),
                            'verdict': r['verdict'], 'label': LABEL.get(r['verdict'], r['verdict']), 'text': row_text(r),
                            'bus': (r['vehicle'] + (' (%s)' % r['vehicle_type'] if r.get('vehicle_type') and r['vehicle_type'] != '?' else '')) if r.get('vehicle') else '-'})
        attrs = {'rows': out, 'counts': c, 'compare': promise_compare(rows), 'summary': promise_summary(c), 'updated': now.isoformat(timespec='seconds'),
                 'friendly_name': 'Bus promise log', 'icon': 'mdi:bus-double-decker'}
        if len(json.dumps(attrs)) <= PAYLOAD_MAX or n <= 1:
            return str(len(rows)), attrs
        n = n * 3 // 4


def schedule_payload(s):
    """(state, attributes): rows = {mon..sun: [[stop name, 'HH:MM'], ...]}, closed = [[from, to, reason]]."""
    rows = {d: [[s['stops'][x['stop']]['name'], x['time']] for x in v if x['stop'] in s['stops']] for d, v in (s.get('schedule') or {}).items()}
    if return_ready(s):
        ret = s['return_leg']
        for d in DAYS:
            rows.setdefault(d, []).extend([[s['return_row_prefix'] + ret['stops'][x['stop']]['name'], x['time']] for x in return_rules_day(s, d) if x['stop'] in ret['stops']])
    n = sum(len(v) for v in rows.values())
    return str(n), {'rows': rows, 'closed': [list(c) for c in s['closed']], 'friendly_name': 'Bus schedule', 'icon': 'mdi:calendar-clock'}


def publish_all(ctx, box, s, getbuses, now):
    """Publish the sensors and page data every publish_interval seconds (live: HA state API; dry: log only). -> ok."""
    names = ('publish_entity', 'morning_entity', 'promise_entity', 'schedule_entity')
    if not any(s[k] for k in names):
        return True
    last = box.load('publish').get('t')
    if last and (now - dt.datetime.fromisoformat(last)).total_seconds() < float(s['publish_interval']) - float(s['seconds']) / 2:
        return True
    items = []
    if s['publish_entity']:
        if return_ready(s):
            items.append((s['publish_entity'],) + sensor_payload(status(ctx, box, s, 'return', getbuses, now), s['publish_name'] or 'Bus home'))
        else:
            ctx.log('publish_entity set but the return journey is not configured (needs return_leg and return_route_stops)')
    if s['morning_entity']:
        items.append((s['morning_entity'],) + sensor_payload(status(ctx, box, s, 'morning', getbuses, now), s['morning_name'] or 'Bus'))
    if s['promise_entity']:
        pstate, pattrs = promise_payload(s, box.promise_rows(), now)
        pattrs.update(unknown_attrs(box.folder))
        items.append((s['promise_entity'], pstate, pattrs))
    if s['schedule_entity']:
        items.append((s['schedule_entity'],) + schedule_payload(s))
    ok = True
    for ent, state, attrs in items:
        if ctx.dry:
            ctx.log('[DRY] would publish %s: %s' % (ent, state))
            continue
        try:
            ctx.publish(ent, state, attrs)
            ctx.log('published %s: %s' % (ent, state))
        except Exception as e:
            ctx.log('publish %s failed: %s' % (ent, type(e).__name__))
            ok = False
    if ok:
        box.save('publish', {'t': now.isoformat()})
    return ok


def track(ctx, box, s, rs, sessions, now, getbuses, journey, poll_due=lambda: True):
    """Track the rules of one journey in order, one at a time (the body of the old morning loop). -> ok."""
    day = now.date()
    for r in rs:
        key = day.isoformat() + ('|' if journey == 'morning' else '|ret|') + '%s|%s' % (r['stop'], r['time'])
        u = dt.datetime.combine(day, dt.time.fromisoformat(r['time']), now.tzinfo)
        start, end = u - dt.timedelta(minutes=s['start_before_min']), u + dt.timedelta(minutes=s['shadow_after_min'])
        sess = sessions.get(key)
        if now >= end or (sess and sess['done']):
            if sess and not sess['recorded']:
                finish_rule(ctx, box, s, r, sess, now, journey)
            continue
        if now < start:
            continue
        if sess is None:
            sess = sessions[key] = new_session(now)
            if box.load('pruned').get('day') != day.isoformat():
                box.prune_shadow((day - dt.timedelta(days=int(s['keep_days']))).isoformat())
                box.save('pruned', {'day': day.isoformat()})
        if not poll_due():
            break
        box.save('poll', {'t': now.isoformat()})
        try:
            buses = [b for b in getbuses(s['stops'][r['stop']].get('code')) if b['dir'] == s['direction']]
        except Exception as e:
            ctx.log('feed failed: ' + type(e).__name__)
            return False
        poll_rule(ctx, box, s, r, sess, buses, now, journey)
        box.share_copy(s.get('share_dir'))
        if sess['done']:
            finish_rule(ctx, box, s, r, sess, now, journey)
        break   # one rule at a time, in order, like the old script
    return True


def load_cfg(ctx):
    s = dict(ctx.settings)
    old = ctx.state.load('config')
    for k in ('stops', 'schedule', 'closed', 'route_polyline'):
        if not s.get(k) and old.get(k):
            s[k] = old[k]
    if not s.get('route_stops'):
        s['route_stops'] = ctx.state.load('route_stops').get('stops') or []
    if not s.get('return_leg') and old.get('return'):
        s['return_leg'] = old['return']
    if not s.get('return_route_stops'):
        s['return_route_stops'] = ctx.state.load('route_stops_outbound').get('stops') or []
    return s


def run(ctx):
    s = load_cfg(ctx)
    need = [k for k in ('operator_ref', 'line_ref', 'stops', 'sweep_stop') if not s.get(k)]
    if need or not s['route_polyline']:
        ctx.log('not configured (needs %s in settings or plugin state)' % ', '.join(need + ([] if s['route_polyline'] else ['route_polyline'])))
        return False
    now = ctx.now
    box = Box(ctx)
    if not ctx.dry:
        jobs_db(ctx.state.folder, ctx.log).maintain()   # trash purge and a nightly snapshot of the add-on database; does nothing most passes
    day = now.date()
    sessions = box.load('sessions')
    sessions = {k: v for k, v in sessions.items() if k.startswith(day.isoformat() + '|')}
    why = closed_reason(s['closed'], day)
    rs = rules_today(s, now)
    college = bool(rs and not why and now.weekday() <= 4)
    feed = {}
    last_poll = box.load('poll').get('t')
    # the tracker asks the feed every poll_seconds (the old script's poll_seconds), whatever the pass interval; this is decided once per pass
    due = not last_poll or (now - dt.datetime.fromisoformat(last_poll)).total_seconds() >= float(s['poll_seconds']) - float(s['seconds']) / 2

    def getbuses(code=''):
        """All buses of the line, fetched at most once per pass and stop code: the ih_data hub first, else BODS (an error is remembered for the pass)."""
        k = 'hub:%s' % (code or '')
        if k not in feed:
            feed[k] = hub_buses(ctx, s, code or '')
        if feed[k] is not None:
            return feed[k]
        if 'err' in feed:
            raise feed['err']
        if 'b' not in feed:
            try:
                feed['b'] = parse(fetch(ctx, s))
            except Exception as e:
                feed['err'] = e
                raise
        return feed['b']
    ok = True
    try:
        if college:
            ok = track(ctx, box, s, rs, sessions, now, getbuses, 'morning', lambda: due)
        else:
            key = day.isoformat() + '|sweep'
            h0, m0 = (int(x) for x in s['sweep_start'].split(':'))
            h1, m1 = (int(x) for x in s['sweep_end'].split(':'))
            start, end = now.replace(hour=h0, minute=m0, second=0, microsecond=0), now.replace(hour=h1, minute=m1, second=0, microsecond=0)
            sess = sessions.get(key)
            if now >= end:
                if sess and not sess['recorded']:
                    finish_sweep(ctx, box, s, sess, now)
            elif now >= start:
                if sess is None:
                    sess = sessions[key] = new_session(now)
                if due:
                    box.save('poll', {'t': now.isoformat()})
                    try:
                        buses = [b for b in getbuses() if b['dir'] == s['direction']]
                        sweep_poll(ctx, s, sess, buses, now)
                    except Exception as e:
                        ctx.log('feed failed: ' + type(e).__name__)
                        ok = False
        if return_ready(s) and not why and now.weekday() <= 4:
            rrs = return_rules_day(s, DAYS[now.weekday()])
            if rrs:
                ok = track(ctx, box, journey_settings(s, 'return'), rrs, sessions, now, getbuses, 'return', lambda: due) and ok
    finally:
        box.save('sessions', sessions)
    try:
        ok = publish_all(ctx, box, s, getbuses, now) and ok
    except Exception as e:
        ctx.log('publish failed: ' + type(e).__name__)
        ok = False
    flush_webhook(ctx, box, s)
    return ok

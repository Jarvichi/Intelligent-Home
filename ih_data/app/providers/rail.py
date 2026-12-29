"""Rail provider (Realtime Trains): departures from a station, optionally only trains calling at a destination.

Clean port of ih_transport/app/rail.py: server-side token (never returned or logged), durable shared rate limits and cache in its own sqlite file,
last good answer served stale when the service fails. Fixed fields only (times, platform, destination, operator, cancelled).
params: from=<CRS code> (alias: station), to=<CRS code> optional, when=<ISO datetime> optional (earliest departure time).
"""
import json
import math
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime

TOPIC = 'rail'
DESCRIPTION = 'Train departures (Realtime Trains). params: from=<station code> (or station=), to=<station code> optional, when=<ISO datetime> optional.'
BASE = 'https://data.rtt.io'
CODE = re.compile(r'^[A-Z0-9]{3,12}$')
LIMITS = ((60, 9), (3600, 90), (86400, 900))  # reserve headroom for other clients
MAX_BODY = 2 * 1024 * 1024
USER_AGENT = 'IH-Data/0.2'


class RailError(Exception):
    pass


class AuthenticationError(RailError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Rail:
    def __init__(self, path, token, token_type='access', ttl=300, clock=time.time, opener=None):
        self.path, self.token, self.token_type = str(path), token or '', token_type
        self.ttl, self.clock = max(180, min(3600, int(ttl))), clock
        self.opener = opener or urllib.request.build_opener(NoRedirect())
        self.lock = threading.Lock()
        self.access, self.expires = '', 0
        with self.db() as db:
            db.executescript('CREATE TABLE IF NOT EXISTS rail_calls(ts REAL NOT NULL); CREATE INDEX IF NOT EXISTS rail_calls_ts ON rail_calls(ts); CREATE TABLE IF NOT EXISTS rail_cache(key TEXT PRIMARY KEY, at REAL NOT NULL, data TEXT NOT NULL); CREATE TABLE IF NOT EXISTS rail_meta(key TEXT PRIMARY KEY, value REAL NOT NULL);')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute('PRAGMA busy_timeout=5000')
            with db:
                yield db
        finally:
            db.close()

    def _reserve(self):
        now = self.clock()
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            hold = db.execute("SELECT value FROM rail_meta WHERE key='blocked_until'").fetchone()
            if hold and hold[0] > now:
                raise RailError('The train service asked us to wait before trying again.')
            for seconds, limit in LIMITS:
                count = db.execute('SELECT COUNT(*) FROM rail_calls WHERE ts>?', (now-seconds,)).fetchone()[0]
                if count >= limit:
                    raise RailError('Train request limit reached. Showing the last available results.')
            db.execute('DELETE FROM rail_calls WHERE ts<?', (now-86400,))
            db.execute('INSERT INTO rail_calls(ts) VALUES(?)', (now,))

    def _request(self, path, token, max_body=MAX_BODY):
        self._reserve()
        request = urllib.request.Request(BASE + path, headers={'Authorization':'Bearer '+token, 'Accept':'application/json', 'User-Agent':USER_AGENT})
        try:
            with self.opener.open(request, timeout=15) as response:
                if response.status == 204:
                    return {'services': []}
                raw = response.read(max_body+1)
                if len(raw) > max_body:
                    raise RailError('The train service returned too much data.')
                return json.loads(raw)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                try: wait = max(1, min(86400, int(e.headers.get('Retry-After', '60'))))
                except (TypeError, ValueError): wait = 60
                with self.db() as db:
                    db.execute("INSERT OR REPLACE INTO rail_meta(key,value) VALUES('blocked_until',?)", (self.clock()+wait,))
                raise RailError('The train service is rate limiting requests. Try again later.') from None
            if e.code == 401:
                raise AuthenticationError('Realtime Trains rejected the token. Check the token and token type in add-on settings.') from None
            if e.code == 403:
                raise RailError('Realtime Trains denied access to this feature. Check the account permissions.') from None
            raise RailError('Realtime Trains could not complete the request (HTTP %d).' % e.code) from None
        except (OSError, ValueError, json.JSONDecodeError):
            raise RailError('The train service is unavailable.') from None

    def _refresh_token(self):
        reply = self._request('/api/get_access_token', self.token)
        try:
            token = reply['token']; expires = datetime.fromisoformat(reply['validUntil'].replace('Z','+00:00')).timestamp()
            if not isinstance(token, str) or not token or not math.isfinite(expires) or expires <= self.clock(): raise ValueError()
        except (KeyError, TypeError, ValueError): raise RailError('The train service could not refresh its access token.') from None
        self.access, self.expires = token, expires
        return token

    def _token(self):
        if not self.token: raise RailError('Configure the Realtime Trains token in the add-on settings.')
        if self.access and self.clock() < self.expires - 60: return self.access
        if self.token_type == 'refresh': return self._refresh_token()
        return self.token

    def search(self, station, destination='', when=''):
        station, destination = str(station or '').strip().upper(), str(destination or '').strip().upper()
        if not CODE.fullmatch(station) or destination and not CODE.fullmatch(destination):
            raise ValueError('Enter valid station codes.')
        key = station + ':' + destination + ':' + when
        with self.lock:  # one request per account at a time, including token refresh
            with self.db() as db:
                row = db.execute('SELECT at,data FROM rail_cache WHERE key=?', (key,)).fetchone()
            old = json.loads(row[1]) if row else None
            if row and self.clock()-row[0] < self.ttl:
                return {'services': old, 'updated_at': row[0], 'stale': False, 'cached': True}
            try:
                params = {'code':station}
                if destination: params['filterTo'] = destination
                if when: params['timeFrom'] = when
                path = '/gb-nr/location?' + urllib.parse.urlencode(params)
                token = self._token()
                try:
                    data = self._request(path, token)
                except AuthenticationError:
                    # Some accounts supply a refresh token even when the default
                    # setting says access. Try the documented exchange once, and
                    # charge both calls to the same persistent budget.
                    if self.token_type != 'access' or token != self.token: raise
                    data = self._request(path, self._refresh_token())
                services = normalise(data)
                now = self.clock()
                with self.db() as db:
                    db.execute('INSERT OR REPLACE INTO rail_cache(key,at,data) VALUES(?,?,?)', (key, now, json.dumps(services)))
                return {'services': services, 'updated_at': now, 'stale': False, 'cached': False}
            except RailError as e:
                if row: return {'services': old, 'updated_at': row[0], 'stale': True, 'cached': True, 'notice': str(e)}
                raise


def normalise(data):
    # A search with no matching trains can come back as the query echo with no list.
    if isinstance(data, dict) and data.get('services') is None and isinstance(data.get('query'), dict): return []
    if not isinstance(data, dict) or not isinstance(data.get('services'), list): raise RailError('The train service returned an unexpected response.')
    out = []
    for service in data['services'][:100]:
        if not isinstance(service, dict): continue
        temporal = service.get('temporalData')
        if not isinstance(temporal, dict): continue
        departure = temporal.get('departure') or {}
        meta = service.get('locationMetadata') or {}; sched = service.get('scheduleMetadata') or {}
        destinations = service.get('destination') or []
        if not isinstance(departure, dict) or not isinstance(meta, dict) or not isinstance(sched, dict): continue
        if not isinstance(destinations, list): destinations = []
        platform = meta.get('platform') or {}
        if isinstance(platform, dict): platform = platform.get('actual') or platform.get('forecast') or platform.get('planned') or ''
        def text(value): return str(value)[:200] if value is not None else ''
        out.append({'scheduled':text(departure.get('scheduleAdvertised') or departure.get('scheduleWorking')), 'expected':text(departure.get('realtimeActual') or departure.get('realtimeForecast') or departure.get('realtimeEstimate')), 'platform':text(platform), 'destination':', '.join(text(((d.get('location') or {}).get('description') or (d.get('location') or {}).get('name')) if isinstance(d.get('location'), dict) else d.get('name')) for d in destinations if isinstance(d, dict)), 'operator':text((sched.get('operator') or {}).get('name') if isinstance(sched.get('operator'), dict) else ''), 'cancelled':bool(departure.get('isCancelled'))})
    return out


def get(rail, params, now):
    """Provider entry point -> dict; raises (RailError / ValueError) when there is no answer, so the hub serves its last good one."""
    station = params.get('from') or params.get('station') or ''
    dest = params.get('to') or ''
    when = str(params.get('when') or '').strip()
    if when:
        try:
            when = datetime.fromisoformat(when.replace('Z', '+00:00')).isoformat()
        except ValueError:
            raise ValueError('when must be an ISO date and time.') from None
    r = rail.search(station, dest, when)
    out = {'from': str(station).strip().upper(), 'to': str(dest).strip().upper(), 'services': r['services'], 'updated_at': r['updated_at'], 'stale': r['stale']}
    if r.get('notice'):
        out['notice'] = r['notice']
    return out


def text(d):
    lines = ['Trains from %s%s:' % (d['from'], ' to ' + d['to'] if d['to'] else '')]
    for s in d['services'][:10]:
        lines.append('%s%s to %s, platform %s%s' % (s['scheduled'][11:16] or '?', ' (exp %s)' % s['expected'][11:16] if s['expected'] and s['expected'] != s['scheduled'] else '',
                                                    s['destination'] or '?', s['platform'] or 'n/a', ', CANCELLED' if s['cancelled'] else ''))
    if not d['services']:
        lines.append('No services.')
    return '\n'.join(lines) + '\n'

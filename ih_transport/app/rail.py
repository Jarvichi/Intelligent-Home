"""Realtime Trains, with durable shared limits and a server-side token."""
import json
import csv
import io
from contextlib import contextmanager
import math
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

BASE = 'https://data.rtt.io'
CODE = re.compile(r'^[A-Z0-9]{3,12}$')
LIMITS = ((60, 9), (3600, 90), (86400, 900))  # reserve headroom for other clients
MAX_BODY = 2 * 1024 * 1024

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
        request = urllib.request.Request(BASE + path, headers={'Authorization':'Bearer '+token, 'Accept':'application/json', 'User-Agent':'IH-Transport/0.1'})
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

    def stations(self):
        # Download the public directory as a whole, without user searches or
        # credentials, and keep it locally for offline use after the first load.
        with self.lock:
            with self.db() as db:
                row = db.execute("SELECT at,data FROM rail_cache WHERE key='public-stations'").fetchone()
            if row and self.clock() - row[0] < 30 * 86400:
                return {'stations': json.loads(row[1]), 'stale': False}
            try:
                url = 'https://raw.githubusercontent.com/davwheat/uk-railway-stations/main/stations.csv'
                request = urllib.request.Request(url, headers={'User-Agent': 'IH-Transport/0.1'})
                with self.opener.open(request, timeout=15) as response:
                    raw = response.read(2 * 1024 * 1024 + 1)
                if len(raw) > 2 * 1024 * 1024: raise ValueError()
                rows = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
                stations = {}
                for entry in rows:
                    name = (entry.get('stationName') or '').strip()
                    code = (entry.get('crsCode') or '').strip().upper()
                    if name and re.fullmatch(r'[A-Z]{3}', code):
                        stations.setdefault(code, name[:120])
                if len(stations) < 1000: raise ValueError()
                result = [{'code': code, 'name': name} for code, name in sorted(stations.items(), key=lambda pair: (pair[1].casefold(), pair[0]))]
                with self.db() as db:
                    db.execute('INSERT OR REPLACE INTO rail_cache(key,at,data) VALUES(?,?,?)', ('public-stations', self.clock(), json.dumps(result)))
                return {'stations': result, 'stale': False}
            except (OSError, UnicodeError, ValueError, csv.Error):
                if row: return {'stations': json.loads(row[1]), 'stale': True}
                raise RailError('The station directory is unavailable. Try again when the add-on can reach the internet.') from None

    def search(self, station, destination=''):
        station, destination = str(station or '').strip().upper(), str(destination or '').strip().upper()
        if not CODE.fullmatch(station) or destination and not CODE.fullmatch(destination):
            raise ValueError('Enter valid station codes.')
        key = station + ':' + destination
        with self.lock:  # one request per account at a time, including token refresh
            with self.db() as db:
                row = db.execute('SELECT at,data FROM rail_cache WHERE key=?', (key,)).fetchone()
            old = json.loads(row[1]) if row else None
            if row and self.clock()-row[0] < self.ttl:
                return {'services': old, 'updated_at': row[0], 'stale': False, 'cached': True}
            try:
                params = {'code':station}
                if destination: params['filterTo'] = destination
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

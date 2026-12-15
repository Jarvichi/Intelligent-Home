"""Station directory for the Trains tab. Train departures are NOT fetched here: the ih_data hub serves them (main.Services.departures)."""
import json
import csv
import io
from contextlib import contextmanager
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

CODE = re.compile(r'^[A-Z0-9]{3,12}$')
MAX_BODY = 2 * 1024 * 1024

class RailError(Exception):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Rail:
    def __init__(self, path, clock=time.time, opener=None):
        self.path, self.clock = str(path), clock
        self.opener = opener or urllib.request.build_opener(NoRedirect())
        self.lock = threading.Lock()
        with self.db() as db:
            db.executescript('CREATE TABLE IF NOT EXISTS rail_cache(key TEXT PRIMARY KEY, at REAL NOT NULL, data TEXT NOT NULL);')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute('PRAGMA busy_timeout=5000')
            with db:
                yield db
        finally:
            db.close()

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

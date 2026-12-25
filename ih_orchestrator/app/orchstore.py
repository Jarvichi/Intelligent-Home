"""The orchestrator's stored state in <data>/ih.db (ihlib.db): pushed snapshot, facts, consumer progress, schedule state, traces, usage counts.
Secrets are NOT here: hub.json, the admin PIN, the approved secrets and options.json stay files.

Each kind of state is one table of key -> JSON. save() takes the whole dict and writes only the rows that changed.
The first open imports each old JSON file once and moves it to <data>/trash (purged after 30 days).
If ih.db cannot be used (damaged, or written by a newer version), <data>/degraded/ih.db takes over and starts empty."""
import json, os, threading, time

from ihlib import db

FOLDER_TRASH, FOLDER_BACKUP, FOLDER_DEGRADED = 'trash', 'backup', 'degraded'
SNAPSHOT_HOUR = 4                       # local time
TABLES = ('pushes', 'facts', 'progress', 'schedule', 'spans', 'usage')
MIGRATIONS = [(1, ''.join('CREATE TABLE %s(key TEXT PRIMARY KEY, json TEXT NOT NULL);\n' % t for t in TABLES))]
PROGRESS_FILE_VERSION = 1


class StoreError(OSError):
    """State could not be read or written. An OSError, so callers treat it like a failed file write."""


# ---- old JSON file -> {key: value} -------------------------------------------------------------
def _object(d):
    if not isinstance(d, dict):
        raise ValueError('not an object')
    return d


def _snapshot_rows(d):
    """The host's own push has the key ''; every module push has its source name."""
    d = _object(d)
    out = {}
    if isinstance(d.get('manifests'), list) and isinstance(d.get('status'), list):
        out[''] = {'manifests': d['manifests'], 'status': d['status'], 'received_at': d.get('received_at')}
    extra = d.get('extra') if isinstance(d.get('extra'), dict) else {}
    out.update({str(k): v for k, v in extra.items() if k and isinstance(v, dict)})
    return out


def _progress_rows(d):
    if _object(d).get('version') != PROGRESS_FILE_VERSION:
        raise ValueError('unknown checkpoint format')
    return _object(d.get('consumers'))


def _schedule_rows(d):
    return _object(_object(d).get('jobs'))


def span_key(span):
    return '%s/%s' % (span.get('trace_id'), span.get('span_id'))


def _span_rows(d):
    if not isinstance(d, list):
        raise ValueError('not a list')
    return {span_key(s): s for s in d if isinstance(s, dict)}


def usage_rows(days):
    """{day: {add-on: bucket}} -> {'day/add-on': bucket}"""
    return {'%s/%s' % (day, addon): bucket for day, per in days.items() if isinstance(per, dict) for addon, bucket in per.items()}


def _usage_file_rows(d):
    return usage_rows(_object(_object(d).get('days')))


LEGACY = (('pushes', 'snapshot.json', _snapshot_rows), ('facts', 'facts.json', _object),
          ('progress', 'consumer-progress.json', _progress_rows), ('schedule', 'schedule_state.json', _schedule_rows),
          ('spans', 'traces.json', _span_rows), ('usage', 'usage.json', _usage_file_rows))


class Table:
    def __init__(self, store, name):
        self.store, self.name = store, name
        self.lock = threading.RLock()
        self._texts = None              # what the database holds, as text: only changes are written

    def _read(self):
        if not self.store.db:
            raise StoreError('no database')
        try:
            return dict(self.store.db.query('SELECT key, json FROM %s ORDER BY rowid' % self.name))
        except Exception as e:
            raise StoreError('cannot read %s: %s' % (self.name, type(e).__name__)) from e

    def load(self):
        """-> {key: value}. Raises StoreError when the state cannot be read."""
        # A damaged progress file must be surfaced, not treated as "no checkpoints yet". The other kinds start empty, as they did before.
        if self.name == 'progress' and self.name in self.store.failed_imports:
            raise StoreError('the old progress file did not import')
        with self.lock:
            self._texts = self._read()
            out = {}
            for key, text in self._texts.items():
                try:
                    out[key] = json.loads(text)
                except ValueError:
                    continue
            return out

    def save(self, rows):
        """Make the table equal to `rows`, in one transaction. Raises StoreError; nothing is half written."""
        if not self.store.db:
            raise StoreError('no database')
        with self.lock:
            if self._texts is None:
                self._texts = self._read()
            new = {str(k): json.dumps(v, separators=(',', ':')) for k, v in rows.items()}
            gone = [(k,) for k in self._texts if k not in new]
            changed = [(k, t) for k, t in new.items() if self._texts.get(k) != t]
            if not gone and not changed:
                return
            try:
                with self.store.db.tx() as con:
                    con.executemany('DELETE FROM %s WHERE key = ?' % self.name, gone)
                    con.executemany('INSERT INTO %s(key, json) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET json=excluded.json' % self.name, changed)
            except Exception as e:
                self.store.write_errors += 1
                raise StoreError('cannot write %s: %s' % (self.name, type(e).__name__)) from e
            self._texts = new


class Store:
    """Opening never raises: a failure is logged and shown in status(), and Table calls raise StoreError."""

    def __init__(self, data, log=None):
        self.data = data
        self.log = log or (lambda m: print(m, flush=True))
        self.trash = os.path.join(data, FOLDER_TRASH)
        self.backup = os.path.join(data, FOLDER_BACKUP)
        self.degraded, self.error, self.import_errors, self.write_errors = False, None, [], 0
        self.failed_imports = set()
        self.last_snapshot, self.last_check = None, None
        self._tables, self._lock = {}, threading.Lock()
        self.version = None
        self.db = self._open()
        if self.db:
            self.version = self.db.schema_version()
            if not self.degraded:
                self._import_legacy()
        self.purge()

    def _open(self):
        if not os.path.isdir(self.data):        # /data always exists in the add-on: never make a data folder somewhere else
            return None
        try:
            return db.open_db(os.path.join(self.data, db.DB_FILE_NAME), MIGRATIONS, snapshot_dir=self.backup)
        except Exception as e:
            self.degraded, self.error = True, type(e).__name__
            self.log('database unavailable (%s): stored state starts empty' % type(e).__name__)
        try:
            return db.open_db(os.path.join(self.data, FOLDER_DEGRADED, db.DB_FILE_NAME), MIGRATIONS, accept_fresh=True)
        except Exception as e:
            self.log('no database at all (%s): state is kept in memory only' % type(e).__name__)
            return None

    def _import_legacy(self):
        for table, name, convert in LEGACY:
            def target(con, data, table=table, convert=convert):
                rows = [(str(k), json.dumps(v, separators=(',', ':'))) for k, v in convert(data).items()]
                con.executemany('INSERT OR REPLACE INTO %s(key, json) VALUES(?, ?)' % table, rows)
                return len(rows)
            try:
                r = db.import_legacy_json(self.db, os.path.join(self.data, name), target, self.trash)
            except Exception as e:
                self.failed_imports.add(table)
                self.import_errors.append(name)
                self.log('import of %s failed, file left in place (%s)' % (name, type(e).__name__))
                continue
            if r['status'] == 'imported':
                self.log('imported %s (%d rows)' % (name, r['rows']))

    def table(self, name):
        if name not in TABLES:
            raise ValueError('unknown table')
        with self._lock:
            if name not in self._tables:
                self._tables[name] = Table(self, name)
            return self._tables[name]

    # ---- upkeep ----
    def purge(self):
        try:
            db.purge_trash(self.trash)
        except OSError:
            self.log('trash purge failed')

    def snapshot(self):
        """Take a snapshot and check it. Never raises. Not in degraded mode (it would push out good snapshots)."""
        if self.degraded or not self.db:
            return
        try:
            path = db.snapshot(self.db.path, self.backup)
            check = db.restore_check(path)
            self.last_snapshot, self.last_check = os.path.basename(path), 'ok' if check['ok'] else 'failed'
            self.log('snapshot %s: restore check %s' % (self.last_snapshot, self.last_check.upper()))
        except Exception as e:
            self.last_check = 'failed'
            self.log('snapshot failed (%s)' % type(e).__name__)

    def upkeep_forever(self, sleep=time.sleep):
        """Snapshot at start, then every night at SNAPSHOT_HOUR (with the trash purge)."""
        while True:
            self.snapshot()
            sleep(seconds_until(SNAPSHOT_HOUR, time.time()))
            self.purge()

    def status(self):
        return {'degraded': self.degraded, 'error': self.error, 'schema_version': self.version, 'import_errors': list(self.import_errors),
                'write_errors': self.write_errors, 'snapshot': self.last_snapshot, 'restore_check': self.last_check}


_STORES, _STORES_LOCK = {}, threading.Lock()


def get(data_dir, log=None):
    """The one Store of a data folder."""
    path = os.path.abspath(data_dir or '.')
    with _STORES_LOCK:
        if path not in _STORES:
            _STORES[path] = Store(path, log=log)
        return _STORES[path]


def peek(data_dir):
    """The Store of a data folder if it is already open, else None."""
    with _STORES_LOCK:
        return _STORES.get(os.path.abspath(data_dir or '.'))


def seconds_until(hour, now):
    t = time.localtime(now)
    target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hour, 0, 0, 0, 0, -1))
    if target <= now:
        target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, hour, 0, 0, 0, 0, -1))
    return target - now

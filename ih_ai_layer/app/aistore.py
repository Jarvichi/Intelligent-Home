"""The AI layer's stored state in <data>/ih.db (ihlib.db): usage log, job history and notes, scores, trust history,
per-provider counters and search caches. Tokens (token.json) and options.json stay files and never enter the database.

The first open imports the old JSON files once and moves them to <data>/trash (purged after 30 days).
If ih.db cannot be used (damaged, or written by a newer version), an empty <data>/degraded/ih.db takes over so requests
keep working; status shows it and paid calls are refused, because the paid-call counter is not available then."""
import fcntl, json, os, threading, time

from ihlib import db

FOLDER_TRASH, FOLDER_BACKUP, FOLDER_DEGRADED, FOLDER_PROVIDERS = 'trash', 'backup', 'degraded', 'providers'
OPEN_LOCK_FILE = '.ih-db-open.lock'     # main.py and ui_server.py are two processes; only one imports at a time
SNAPSHOT_HOUR = 4                       # local time
USAGE_KEEP = 2000
SCORES_NS, TRUST_NS = 'scores', 'trust'
PROVIDER_FILES = ('usage.json', 'paid.json', 'cache.json')   # NOT token.json

MIGRATIONS = [(1, """
CREATE TABLE usage_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, json TEXT NOT NULL);
CREATE TABLE jobs(id TEXT PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE job_notes(id TEXT PRIMARY KEY, json TEXT NOT NULL);
""")]

_STORES = {}
_STORES_LOCK = threading.Lock()


def provider_namespace(name):
    return 'provider/' + name


def get(data, log=None):
    """-> the one AIStore of this data folder (opened, imported and purged on first use)."""
    key = os.path.abspath(data)
    with _STORES_LOCK:
        s = _STORES.get(key)
        if s is None:
            s = _STORES[key] = AIStore(key, log)
        return s


class AIStore:
    def __init__(self, data, log=None):
        self.data = data
        self.log = log or (lambda m: None)
        self.trash = os.path.join(data, FOLDER_TRASH)
        self.backup = os.path.join(data, FOLDER_BACKUP)
        self.degraded, self.error, self.import_errors = False, None, []
        self.last_snapshot, self.last_check = None, None
        os.makedirs(data, exist_ok=True)
        with open(os.path.join(data, OPEN_LOCK_FILE), 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.db = self._open()
            self.scores = db.KV(self.db, SCORES_NS)
            self.trust = db.KV(self.db, TRUST_NS)
            if not self.degraded:
                self._import_legacy()
        self._purge()

    def _open(self):
        try:
            return db.open_db(os.path.join(self.data, db.DB_FILE_NAME), MIGRATIONS, snapshot_dir=self.backup)
        except (db.DBError, OSError) as e:
            self.degraded, self.error = True, type(e).__name__
            self.log('database unavailable (%s): %s. Using an empty one in degraded/; paid calls are refused.' % (type(e).__name__, e))
            return db.open_db(os.path.join(self.data, FOLDER_DEGRADED, db.DB_FILE_NAME), MIGRATIONS, accept_fresh=True)

    def kv(self, namespace):
        return db.KV(self.db, namespace)

    # ---- usage log ----
    def add_usage(self, entry, keep=USAGE_KEEP):
        with self.db.tx() as con:
            seq = con.execute('INSERT INTO usage_log(ts, json) VALUES(?, ?)', (entry.get('ts', 0), json.dumps(entry))).lastrowid
            con.execute('DELETE FROM usage_log WHERE seq <= ?', (seq - keep,))

    def usage(self, since=0.0, limit=USAGE_KEEP):
        rows = self.db.query('SELECT json FROM usage_log WHERE ts > ? ORDER BY seq DESC LIMIT ?', (since, limit))
        return [json.loads(r[0]) for r in reversed(rows)]

    # ---- one-off import of the old files ----
    def _import(self, path, target, trash=None, skip_bad_lines=False):
        try:
            r = db.import_legacy_json(self.db, path, target, trash or self.trash, skip_bad_lines=skip_bad_lines)
        except (db.DBError, OSError) as e:
            self.import_errors.append(os.path.relpath(path, self.data))
            self.log('import of %s failed, file left in place: %s' % (os.path.basename(path), type(e).__name__))
            return
        if r['status'] == 'imported':
            self.log('imported %s (%d rows)' % (os.path.basename(path), r['rows']))

    def _import_legacy(self):
        def usage(con, rows):
            rows = [r for r in rows if isinstance(r, dict)][-USAGE_KEEP:]
            con.executemany('INSERT INTO usage_log(ts, json) VALUES(?, ?)',
                            [(r['ts'] if isinstance(r.get('ts'), (int, float)) else 0, json.dumps(r)) for r in rows])
            return len(rows)

        def jobs(con, rows):
            latest = {r['id']: r for r in rows if isinstance(r, dict) and isinstance(r.get('id'), str) and r['id']}
            con.executemany('INSERT OR IGNORE INTO jobs(id, json) VALUES(?, ?)', [(k, json.dumps(v)) for k, v in latest.items()])
            return len(latest)

        def notes(con, d):
            d = d if isinstance(d, dict) else {}
            con.executemany('INSERT OR IGNORE INTO job_notes(id, json) VALUES(?, ?)',
                            [(k, json.dumps(v)) for k, v in d.items() if isinstance(v, dict)])
            return len(d)

        def value(namespace, name, kind):
            def put(con, v):
                if not isinstance(v, kind):
                    return 0
                return con.execute('INSERT OR IGNORE INTO kv(namespace, name, json, updated_at) VALUES(?, ?, ?, ?)',
                                   (namespace, name, json.dumps(v), time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime()))).rowcount
            return put

        def path(name):
            return os.path.join(self.data, name)

        self._import(path('usage.jsonl'), usage, skip_bad_lines=True)
        self._import(path('jobs.jsonl'), jobs, skip_bad_lines=True)
        self._import(path('notes.json'), notes)
        self._import(path('scores.json'), value(SCORES_NS, 'scores', dict))
        self._import(path('trust_pushed.json'), value(TRUST_NS, 'history', list))
        root = path(FOLDER_PROVIDERS)
        for provider in sorted(os.listdir(root)) if os.path.isdir(root) else []:
            for name in PROVIDER_FILES:
                # one trash folder per provider: they all use the same file names
                self._import(os.path.join(root, provider, name), value(provider_namespace(provider), name, dict),
                             trash=os.path.join(self.trash, provider))

    # ---- upkeep ----
    def _purge(self):
        folders = [self.trash]
        try:
            folders += [e.path for e in os.scandir(self.trash) if e.is_dir(follow_symlinks=False)]
        except OSError:
            pass
        for folder in folders:
            try:
                db.purge_trash(folder)
            except OSError:
                self.log('trash purge failed')

    def snapshot(self):
        """Take a snapshot and check it. Never raises. Not in degraded mode (it would push out good snapshots)."""
        if self.degraded:
            return
        try:
            path = db.snapshot(self.db.path, self.backup)
            check = db.restore_check(path)
            self.last_snapshot, self.last_check = os.path.basename(path), 'ok' if check['ok'] else 'failed'
            self.log('snapshot %s: restore check %s' % (self.last_snapshot, self.last_check.upper()))
        except (db.DBError, OSError) as e:
            self.last_check = 'failed'
            self.log('snapshot failed: %s' % type(e).__name__)

    def has_snapshot(self):
        try:
            return any(n.endswith(db.SNAPSHOT_SUFFIX) and not n.startswith('.') for n in os.listdir(self.backup))
        except OSError:
            return False

    def upkeep_forever(self, sleep=time.sleep):
        """Snapshot now if there is none yet, then every night at SNAPSHOT_HOUR (with the trash purge)."""
        if not self.has_snapshot():
            self.snapshot()
        while True:
            sleep(seconds_until(SNAPSHOT_HOUR, time.time()))
            self.snapshot()
            self._purge()

    def status(self):
        try:
            version = self.db.schema_version()
        except Exception:
            version = None
        return {'degraded': self.degraded, 'error': self.error, 'schema_version': version, 'import_errors': list(self.import_errors),
                'snapshot': self.last_snapshot, 'restore_check': self.last_check}


def seconds_until(hour, now):
    t = time.localtime(now)
    target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hour, 0, 0, 0, 0, -1))
    if target <= now:
        target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, hour, 0, 0, 0, 0, -1))
    return target - now

"""The transport's stored state in <data>/ih.db (ihlib.db): journal, cursors, bus state (ownership, watches, op answers, acks, replay
memory), created channels and admin quotas, open approvals, inbox positions and the admin audit. Tokens, keys and options.json stay files
and never enter the database. The STOP_*, ADMIN_LOCK_* and CURSOR_TO_NOW switch files stay files too.

The first open imports the old files once and moves them to <data>/trash (purged after 30 days).
If ih.db cannot be used (damaged, or written by a newer version), <data>/degraded/ih.db takes over so messages keep flowing: channels
start at the newest message, and channel admin and approvals are off (their real state is in the database that cannot be read).
An old file that cannot be imported is left in place; if it holds created channels or approvals, that feature stays off too."""
import json, os, sqlite3, threading, time

import bus_client as B
import inbox_events
from ihlib import db

FOLDER_TRASH, FOLDER_BACKUP, FOLDER_DEGRADED = 'trash', 'backup', 'degraded'
SNAPSHOT_HOUR = 4                  # local time
AUDIT_KEEP_DAYS = 365
ADMIN_FILES = ('created_channels.json', 'admin_state.json')
APPROVAL_FILES = ('approvals_open.json',)
ADMIN_NS, ADMIN_NAME = 'admin', 'state'
BUS_NS = 'bus'
INBOX_NS, INBOX_NAME = 'inbox_events', 'state'
REPLAY_FILE = 'bus_replay.log'
# name in the `maps` table -> old file (a JSON object, one row per key)
MAP_FILES = {'ownership': 'ownership.json', 'watches': 'watches.json', 'bus_ops': 'bus_ops.json',
             'created': 'created_channels.json', 'approvals': 'approvals_open.json'}

MIGRATIONS = [(1, """
CREATE TABLE journal(seq INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, msg_id TEXT NOT NULL, channel_key TEXT NOT NULL,
                     done INTEGER NOT NULL DEFAULT 0, json TEXT NOT NULL);
CREATE INDEX journal_msg ON journal(msg_id);
CREATE TABLE cursors(channel_key TEXT PRIMARY KEY, channel_id TEXT NOT NULL, last TEXT NOT NULL);
CREATE TABLE maps(name TEXT NOT NULL, key TEXT NOT NULL, json TEXT NOT NULL, PRIMARY KEY(name, key)) WITHOUT ROWID;
CREATE TABLE replay(key TEXT PRIMARY KEY, ts REAL NOT NULL);
CREATE TABLE audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, t INTEGER NOT NULL, module TEXT, op TEXT, channel_key TEXT,
                   discord_id TEXT, code TEXT);
CREATE INDEX audit_t ON audit(t)
""")]

_STORES = {}
_STORES_LOCK = threading.Lock()


def get(data, log=None):
    """-> the one Store of this data folder (opened, imported and purged on first use)."""
    key = os.path.abspath(data)
    with _STORES_LOCK:
        s = _STORES.get(key)
        if s is None:
            s = _STORES[key] = Store(key, log)
        return s


def insert_journal(con, entry, now):
    con.execute('INSERT INTO journal(t, msg_id, channel_key, json) VALUES(?, ?, ?, ?)',
                (entry.get('t', now), str(entry['id']), str(entry.get('channel_key', '')), json.dumps(entry, ensure_ascii=False, sort_keys=True)))


class MapTable:
    """A dict kept as one row per key. save() writes only the rows that changed since the last load() or save()."""
    def __init__(self, database, name, log=None):
        self.db, self.name, self.log = database, name, log or (lambda m: None)
        self.lock, self.cache = threading.Lock(), {}

    def load(self):
        with self.lock:
            rows = self.db.query('SELECT key, json FROM maps WHERE name=?', (self.name,))
            self.cache = dict(rows)
            return {k: json.loads(v) for k, v in rows}

    def save(self, d):
        """-> False when the write failed (logged; the next save tries again)."""
        with self.lock:
            try:
                new = {str(k): json.dumps(v) for k, v in list(d.items())}
                changed = [(self.name, k, v) for k, v in new.items() if self.cache.get(k) != v]
                gone = [(self.name, k) for k in self.cache if k not in new]
                if changed or gone:
                    with self.db.tx() as con:
                        con.executemany('INSERT OR REPLACE INTO maps(name, key, json) VALUES(?, ?, ?)', changed)
                        con.executemany('DELETE FROM maps WHERE name=? AND key=?', gone)
                self.cache = new
                return True
            except (sqlite3.Error, db.DBError, OSError) as e:
                self.log('database write of %s failed (%s)' % (self.name, type(e).__name__))
                return False


class ReplayGuard(B.ReplayGuard):
    """bus_client.ReplayGuard with its memory in the database instead of an append-only file."""
    def __init__(self, database, ttl=B.REPLAY_TTL_S, max_entries=2000, clock=time.time):
        super().__init__(None, ttl, max_entries, clock)
        self.db = database
        for key, ts in self.db.query('SELECT key, ts FROM replay WHERE ts >= ? ORDER BY ts DESC LIMIT ?', (clock() - ttl, max_entries))[::-1]:
            self.d[key] = ts

    def add(self, key):
        if not super().add(key):
            return False
        now = self.clock()
        try:
            with self.db.tx() as con:
                con.execute('INSERT OR REPLACE INTO replay(key, ts) VALUES(?, ?)', (key, now))
                con.execute('DELETE FROM replay WHERE ts < ?', (now - self.ttl,))
        except (sqlite3.Error, db.DBError):
            pass   # still remembered in memory until the next restart
        return True


class InboxEvents(inbox_events.InboxEvents):
    """inbox_events (a file shared with ih_assistant, so not edited here) with its positions in the database."""
    def __init__(self, store, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.kv = db.KV(store.db, INBOX_NS)

    def _load(self):
        return self.kv.load(INBOX_NAME)

    def _save(self, d):
        self.kv.save(INBOX_NAME, d)


class Store:
    def __init__(self, data, log=None):
        self.data = data
        self.log = log or (lambda m: None)
        self.trash = os.path.join(data, FOLDER_TRASH)
        self.backup = os.path.join(data, FOLDER_BACKUP)
        self.degraded, self.error, self.import_errors = False, None, []
        self.last_snapshot, self.last_check = None, None
        os.makedirs(data, exist_ok=True)
        self.db = self._open()
        if not self.degraded:
            self._import_legacy()
        self.purge()

    def _open(self):
        try:
            return db.open_db(os.path.join(self.data, db.DB_FILE_NAME), MIGRATIONS, snapshot_dir=self.backup)
        except (db.DBError, OSError) as e:
            self.degraded, self.error = True, type(e).__name__
            self.log('database unavailable (%s): %s. Using degraded/; channel admin and approvals are off.' % (type(e).__name__, e))
            return db.open_db(os.path.join(self.data, FOLDER_DEGRADED, db.DB_FILE_NAME), MIGRATIONS, accept_fresh=True)

    def table(self, name):
        return MapTable(self.db, name, self.log)

    def kv(self, namespace):
        return db.KV(self.db, namespace)

    # ---- features that must not run without their real state ----
    def _blocked(self, files):
        return self.degraded or any(f in self.import_errors for f in files)

    def admin_blocked(self):
        return self._blocked(ADMIN_FILES)

    def approvals_blocked(self):
        return self._blocked(APPROVAL_FILES)

    # ---- audit (no text, no topic text, no tokens) ----
    def add_audit(self, t, module, op, channel_key, discord_id, code):
        try:
            self.db.execute('INSERT INTO audit(t, module, op, channel_key, discord_id, code) VALUES(?, ?, ?, ?, ?, ?)',
                            (int(t), module, op, channel_key, None if discord_id is None else str(discord_id), code))
        except (sqlite3.Error, db.DBError):
            self.log('audit write failed')

    # ---- one-off import of the old files ----
    def _import(self, name, target, skip_bad_lines=False):
        path = os.path.join(self.data, name)
        try:
            r = db.import_legacy_json(self.db, path, target, self.trash, skip_bad_lines=skip_bad_lines)
        except (db.DBError, OSError) as e:
            self._import_failed(name, e)
            return
        if r['status'] == 'imported':
            self.log('imported %s (%d rows)' % (name, r['rows']))

    def _import_failed(self, name, e):
        self.import_errors.append(name)
        self.log('import of %s failed, file left in place: %s' % (name, type(e).__name__))

    def _import_legacy(self):
        def objects(value):
            if not isinstance(value, dict):
                raise ValueError('not a JSON object')   # keep the file: do not treat it as empty
            return value

        def mapping(name):
            def put(con, d):
                rows = [(name, str(k), json.dumps(v)) for k, v in objects(d).items() if isinstance(v, dict)]
                con.executemany('INSERT OR IGNORE INTO maps(name, key, json) VALUES(?, ?, ?)', rows)
                return len(rows)
            return put

        def value(namespace, name):
            def put(con, v):
                return con.execute('INSERT OR IGNORE INTO kv(namespace, name, json, updated_at) VALUES(?, ?, ?, ?)',
                                   (namespace, name, json.dumps(objects(v)), time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime()))).rowcount
            return put

        def journal(con, rows):
            rows = [r for r in rows if isinstance(r, dict)]
            done = [(str(r['done']),) for r in rows if 'done' in r]
            entries = [r for r in rows if 'id' in r]
            now = time.time()
            for r in entries:
                insert_journal(con, r, now)
            con.executemany('UPDATE journal SET done=1 WHERE msg_id=?', done)
            return len(entries)

        def cursors(con, d):
            rows = [(str(k), str(v.get('id')), str(v['last'])) for k, v in objects(d).items() if isinstance(v, dict) and 'last' in v]
            con.executemany('INSERT OR IGNORE INTO cursors(channel_key, channel_id, last) VALUES(?, ?, ?)', rows)
            return len(rows)

        def audit(con, rows):
            rows = [(int(r['t']), r.get('module'), r.get('op'), r.get('channel_key'),
                     None if r.get('discord_id') is None else str(r['discord_id']), r.get('code'))
                    for r in rows if isinstance(r, dict) and isinstance(r.get('t'), (int, float))]
            con.executemany('INSERT INTO audit(t, module, op, channel_key, discord_id, code) VALUES(?, ?, ?, ?, ?, ?)', rows)
            return len(rows)

        db.KV(self.db, BUS_NS)   # makes the kv table before the imports write into it
        self._import('journal.jsonl', journal, skip_bad_lines=True)
        self._import('audit.jsonl', audit, skip_bad_lines=True)
        self._import('cursor.json', cursors)
        for name, filename in MAP_FILES.items():
            self._import(filename, mapping(name))
        self._import('admin_state.json', value(ADMIN_NS, ADMIN_NAME))
        self._import('bus_state.json', value(BUS_NS, 'state'))
        self._import('inbox_events.json', value(INBOX_NS, INBOX_NAME))
        self._import_replay()

    def _import_replay(self):
        """The replay memory is 'time<TAB>key' lines, not JSON."""
        path = os.path.join(self.data, REPLAY_FILE)
        if not os.path.isfile(path):
            return
        try:
            rows = []
            with open(path, encoding='utf-8', errors='replace') as f:
                for line in f:
                    ts, _, key = line.rstrip('\n').partition('\t')
                    try:
                        rows.append((key, float(ts)))
                    except ValueError:
                        continue
            with self.db.tx() as con:
                con.executemany('INSERT OR REPLACE INTO replay(key, ts) VALUES(?, ?)', [r for r in rows if r[0]])
            db.move_to_trash(path, self.trash)
        except (sqlite3.Error, db.DBError, OSError) as e:
            self._import_failed(REPLAY_FILE, e)

    # ---- upkeep ----
    def purge(self):
        try:
            db.purge_trash(self.trash)
            self.db.execute('DELETE FROM audit WHERE t < ?', (int(time.time() - AUDIT_KEEP_DAYS * db.SECONDS_PER_DAY),))
        except (sqlite3.Error, db.DBError, OSError):
            self.log('purge failed')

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
        """Snapshot now if there is none yet, then every night at SNAPSHOT_HOUR (with the purge)."""
        if not self.has_snapshot():
            self.snapshot()
        while True:
            sleep(seconds_until(SNAPSHOT_HOUR, time.time()))
            self.snapshot()
            self.purge()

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

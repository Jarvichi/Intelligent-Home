"""The bot's stored state in <data>/ih.db (ihlib.db): the message ids already taken and the answers watched for thumbs up / down.
Ids only, never message text. options.json and the STOP files stay files.

The first open imports seen.json and reacted.json once and moves them to <data>/trash (purged after 30 days).
If ih.db cannot be used (damaged, or written by a newer version), <data>/degraded/ih.db takes over. `history_unknown` is then true,
as it is when seen.json cannot be imported: the caller must not answer messages sent before it started."""
import json, os, time

from ihlib import db

FOLDER_TRASH, FOLDER_BACKUP, FOLDER_DEGRADED = 'trash', 'backup', 'degraded'
SNAPSHOT_HOUR = 4                       # local time
SEEN_FILE, REACTED_FILE = 'seen.json', 'reacted.json'
MAX_USERS = 50                          # voters remembered per answer

MIGRATIONS = [(1, """
CREATE TABLE seen(seq INTEGER PRIMARY KEY AUTOINCREMENT, msg_id TEXT NOT NULL UNIQUE);
CREATE TABLE reacted(seq INTEGER PRIMARY KEY AUTOINCREMENT, msg_id TEXT NOT NULL UNIQUE, rid TEXT NOT NULL, users TEXT NOT NULL);
""")]

_PUT_SEEN = 'INSERT OR IGNORE INTO seen(msg_id) VALUES(?)'
_PUT_REACTED = ('INSERT INTO reacted(msg_id, rid, users) VALUES(?, ?, ?) '
                'ON CONFLICT(msg_id) DO UPDATE SET rid=excluded.rid, users=excluded.users')


def _trim(con, table, keep):
    """Keep the newest `keep` rows. `table` is one of this module's own table names."""
    con.execute('DELETE FROM %s WHERE seq <= (SELECT seq FROM %s ORDER BY seq DESC LIMIT 1 OFFSET ?)' % (table, table), (keep,))


class BotStore:
    """No method raises because of the database: a failure is logged, counted and shown in status()."""

    def __init__(self, data, seen_max, react_max, log=None):
        self.data, self.seen_max, self.react_max = data, seen_max, react_max
        self.log = log or (lambda m: None)
        self.trash = os.path.join(data, FOLDER_TRASH)
        self.backup = os.path.join(data, FOLDER_BACKUP)
        self.degraded, self.error, self.import_errors, self.write_errors = False, None, [], 0
        self.last_snapshot, self.last_check = None, None
        self.db = self._open()
        if self.db and not self.degraded:
            self._import_legacy()
        self.purge()

    @property
    def history_unknown(self):
        return self.degraded or SEEN_FILE in self.import_errors

    def _open(self):
        try:
            return db.open_db(os.path.join(self.data, db.DB_FILE_NAME), MIGRATIONS, snapshot_dir=self.backup)
        except Exception as e:
            self.degraded, self.error = True, type(e).__name__
            self.log('database unavailable (%s): messages sent before this start are not answered' % type(e).__name__)
        try:
            return db.open_db(os.path.join(self.data, FOLDER_DEGRADED, db.DB_FILE_NAME), MIGRATIONS, accept_fresh=True)
        except Exception as e:
            self.log('no database at all (%s): state is kept in memory only' % type(e).__name__)
            return None

    # ---- one-off import of the old files ----
    def _import_legacy(self):
        def seen(con, ids):
            if not isinstance(ids, list):
                raise ValueError('not a list')
            ids = [str(m) for m in ids][-self.seen_max:]
            con.executemany(_PUT_SEEN, [(m,) for m in ids])
            return len(ids)

        def reacted(con, d):
            if not isinstance(d, dict):
                raise ValueError('not an object')
            rows = []
            for k, v in d.items():
                if isinstance(v, dict) and isinstance(v.get('rid'), str):
                    users = v.get('users') if isinstance(v.get('users'), list) else []
                    rows.append((str(k), v['rid'], json.dumps([str(u) for u in users][:MAX_USERS])))
            con.executemany(_PUT_REACTED, rows[-self.react_max:])
            return len(rows[-self.react_max:])

        for name, target in ((SEEN_FILE, seen), (REACTED_FILE, reacted)):
            try:
                r = db.import_legacy_json(self.db, os.path.join(self.data, name), target, self.trash)
            except Exception as e:
                self.import_errors.append(name)
                self.log('import of %s failed, file left in place (%s)' % (name, type(e).__name__))
                continue
            if r['status'] == 'imported':
                self.log('imported %s (%d rows)' % (name, r['rows']))

    # ---- reads ----
    def _query(self, sql):
        if not self.db:
            return []
        try:
            return self.db.query(sql)
        except Exception as e:
            self.degraded, self.error = True, type(e).__name__
            self.log('database read failed (%s)' % type(e).__name__)
            return []

    def seen(self):
        """-> message ids, oldest first."""
        return [r[0] for r in self._query('SELECT msg_id FROM seen ORDER BY seq')]

    def reacted(self):
        """-> [(answer message id, request id, [user ids])], oldest first."""
        out = []
        for mid, rid, users in self._query('SELECT msg_id, rid, users FROM reacted ORDER BY seq'):
            try:
                out.append((mid, rid, list(json.loads(users))))
            except (ValueError, TypeError):
                out.append((mid, rid, []))
        return out

    # ---- writes ----
    def _write(self, what, sql, params, table, keep):
        if not self.db:
            return
        try:
            with self.db.tx() as con:
                con.execute(sql, params)
                _trim(con, table, keep)
        except Exception as e:
            self.write_errors += 1
            self.log('%s not saved (%s)' % (what, type(e).__name__))

    def add_seen(self, mid):
        self._write('seen list', _PUT_SEEN, (mid,), 'seen', self.seen_max)

    def put_reacted(self, mid, rid, users):
        self._write('reaction list', _PUT_REACTED, (mid, rid, json.dumps(users[:MAX_USERS])), 'reacted', self.react_max)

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
        try:
            version = self.db.schema_version()
        except Exception:
            version = None
        return {'degraded': self.degraded, 'error': self.error, 'schema_version': version, 'import_errors': list(self.import_errors),
                'write_errors': self.write_errors, 'snapshot': self.last_snapshot, 'restore_check': self.last_check}


def seconds_until(hour, now):
    t = time.localtime(now)
    target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hour, 0, 0, 0, 0, -1))
    if target <= now:
        target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, hour, 0, 0, 0, 0, -1))
    return target - now

"""The module's stored state in <data>/ih.db (ihlib.db): the tracked task channels, the last cleanup time and the log of
deleted channels. options.json and the STOP files stay files.

The first open imports state.json and cleanup_log.jsonl once and moves them to <data>/trash (purged after 30 days).
If ih.db cannot be used, or state.json cannot be imported, `ok` is False. The module then changes no channels: with an
empty list it would make a second channel for a task that already has one."""
import json, os, time

from ihlib import db

FOLDER_TRASH, FOLDER_BACKUP = 'trash', 'backup'
SNAPSHOT_HOUR = 4                       # local time
STATE_FILE = 'state.json'
LOG_FILE = 'cleanup_log.jsonl'

MIGRATIONS = [(1, """
CREATE TABLE tasks(slug TEXT PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE meta(name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE cleanup_log(n INTEGER PRIMARY KEY, at INTEGER, task TEXT, key TEXT, created INTEGER, done INTEGER, summary TEXT);
""")]

_PUT_TASK = 'INSERT INTO tasks(slug, json) VALUES(?, ?) ON CONFLICT(slug) DO UPDATE SET json=excluded.json'
_PUT_META = 'INSERT INTO meta(name, value) VALUES(?, ?) ON CONFLICT(name) DO UPDATE SET value=excluded.value'
_PUT_LOG = 'INSERT INTO cleanup_log(at, task, key, created, done, summary) VALUES(:at, :task, :key, :created, :done, :summary)'
LAST_CLEANUP = 'last_cleanup'


def _valid(tasks):
    return {k: v for k, v in tasks.items() if isinstance(v, dict) and v.get('key')} if isinstance(tasks, dict) else {}


def _number(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


class TaskStore:
    """No method raises because of the database: a failure is logged, counted and shown in status()."""

    def __init__(self, data, log=None):
        self.data = data
        self.log = log or (lambda m: None)
        self.trash = os.path.join(data, FOLDER_TRASH)
        self.backup = os.path.join(data, FOLDER_BACKUP)
        self.ok, self.error, self.import_errors, self.write_errors = True, None, [], 0
        self.last_snapshot, self.last_check = None, None
        self._tasks, self._cleanup = {}, 0.0   # what the database holds: only changes are written
        self.db, self.version = None, None
        try:
            self.db = db.open_db(os.path.join(data, db.DB_FILE_NAME), MIGRATIONS, snapshot_dir=self.backup)
            self.version = self.db.schema_version()
        except Exception as e:
            self._fail(e, 'database unavailable')
        if self.db:
            self._import_legacy()
        self.purge()

    def _fail(self, e, what):
        self.ok, self.error = False, type(e).__name__
        self.log('%s (%s): no channel is created, moved or deleted until this is fixed' % (what, type(e).__name__))

    def _import_legacy(self):
        """One-off import of state.json (needed to work) and cleanup_log.jsonl (history only)."""
        def state(con, d):
            if not isinstance(d, dict) or not isinstance(d.get('tasks'), dict):
                raise ValueError('no task list')
            tasks = _valid(d['tasks'])
            for slug, task in tasks.items():
                con.execute(_PUT_TASK, (slug, json.dumps(task)))
            con.execute(_PUT_META, (LAST_CLEANUP, json.dumps(_number(d.get(LAST_CLEANUP)))))
            return len(tasks)

        for name, target in ((STATE_FILE, state), (LOG_FILE, 'cleanup_log')):
            try:
                r = db.import_legacy_json(self.db, os.path.join(self.data, name), target, self.trash, skip_bad_lines=True)
            except Exception as e:
                self.import_errors.append(name)
                if name == STATE_FILE:
                    self._fail(e, 'import of %s failed, file left in place' % name)
                else:
                    self.log('import of %s failed, file left in place (%s)' % (name, type(e).__name__))
                continue
            if r['status'] == 'imported':
                self.log('imported %s (%d rows)' % (name, r['rows']))

    def load(self):
        """-> ({slug: task}, last cleanup time). Empty when the store is not ok."""
        if not self.ok:
            return {}, 0.0
        try:
            rows = self.db.query('SELECT slug, json FROM tasks ORDER BY rowid')
            meta = self.db.query('SELECT value FROM meta WHERE name = ?', (LAST_CLEANUP,))
            tasks = {slug: json.loads(text) for slug, text in rows}
            last = _number(json.loads(meta[0][0])) if meta else 0.0
        except Exception as e:
            self._fail(e, 'database read failed')
            return {}, 0.0
        self._tasks, self._cleanup = dict(rows), last
        return _valid(tasks), last

    def save(self, tasks, last_cleanup):
        """Write what changed since the last save, in one transaction."""
        if not self.ok:
            return
        new = {slug: json.dumps(task) for slug, task in tasks.items()}
        if new == self._tasks and last_cleanup == self._cleanup:
            return
        try:
            with self.db.tx() as con:
                for slug in self._tasks:
                    if slug not in new:
                        con.execute('DELETE FROM tasks WHERE slug = ?', (slug,))
                for slug, text in new.items():
                    if self._tasks.get(slug) != text:
                        con.execute(_PUT_TASK, (slug, text))
                if last_cleanup != self._cleanup:
                    con.execute(_PUT_META, (LAST_CLEANUP, json.dumps(last_cleanup)))
        except Exception as e:
            self.write_errors += 1
            self.log('state not saved (%s)' % type(e).__name__)
            return
        self._tasks, self._cleanup = new, last_cleanup

    def log_deleted(self, row):
        """row: at, task, key, created, done, summary."""
        if not self.ok:
            return
        try:
            self.db.execute(_PUT_LOG, row)
        except Exception as e:
            self.write_errors += 1
            self.log('cleanup log not saved (%s)' % type(e).__name__)

    # ---- upkeep ----
    def purge(self):
        try:
            db.purge_trash(self.trash)
        except OSError:
            self.log('trash purge failed')

    def snapshot(self):
        """Take a snapshot and check it. Never raises. Not when the store is not ok (it would push out good snapshots)."""
        if not self.ok:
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
        return {'degraded': not self.ok, 'error': self.error, 'schema_version': self.version, 'import_errors': list(self.import_errors),
                'write_errors': self.write_errors, 'snapshot': self.last_snapshot, 'restore_check': self.last_check}


def seconds_until(hour, now):
    t = time.localtime(now)
    target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hour, 0, 0, 0, 0, -1))
    if target <= now:
        target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, hour, 0, 0, 0, 0, -1))
    return target - now

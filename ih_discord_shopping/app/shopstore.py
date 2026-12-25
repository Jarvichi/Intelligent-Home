"""The module's stored state in <data>/ih.db (ihlib.db): the open 'Which list?' question and the checklist messages.
options.json and the STOP files stay files.

The first open imports state.json once and moves it to <data>/trash (purged after 30 days).
If ih.db cannot be used (damaged, or written by a newer version), <data>/degraded/ih.db takes over and starts empty."""
import json, os, time

from ihlib import db

FOLDER_TRASH, FOLDER_BACKUP, FOLDER_DEGRADED = 'trash', 'backup', 'degraded'
SNAPSHOT_HOUR = 4                       # local time
STATE_FILE = 'state.json'

MIGRATIONS = [(1, """
CREATE TABLE pending(id INTEGER PRIMARY KEY CHECK (id = 1), json TEXT NOT NULL);
CREATE TABLE checklists(msg_id TEXT PRIMARY KEY, json TEXT NOT NULL);
""")]

_PUT_PEND = 'INSERT INTO pending(id, json) VALUES(1, ?) ON CONFLICT(id) DO UPDATE SET json=excluded.json'
_PUT_LIST = 'INSERT INTO checklists(msg_id, json) VALUES(?, ?) ON CONFLICT(msg_id) DO UPDATE SET json=excluded.json'


def _valid_pend(p):
    return p if isinstance(p, dict) and p.get('id') else None


class ShopStore:
    """No method raises because of the database: a failure is logged, counted and shown in status()."""

    def __init__(self, data, log=None):
        self.data = data
        self.log = log or (lambda m: None)
        self.trash = os.path.join(data, FOLDER_TRASH)
        self.backup = os.path.join(data, FOLDER_BACKUP)
        self.degraded, self.error, self.import_errors, self.write_errors = False, None, [], 0
        self.last_snapshot, self.last_check = None, None
        self._pend, self._lists = None, {}   # what the database holds, as text: only changes are written
        self.version = None
        self.db = self._open()
        if self.db:
            self.version = self.db.schema_version()
            if not self.degraded:
                self._import_legacy()
        self.purge()

    def _open(self):
        try:
            return db.open_db(os.path.join(self.data, db.DB_FILE_NAME), MIGRATIONS, snapshot_dir=self.backup)
        except Exception as e:
            self.degraded, self.error = True, type(e).__name__
            self.log('database unavailable (%s): old checklists are not restored' % type(e).__name__)
        try:
            return db.open_db(os.path.join(self.data, FOLDER_DEGRADED, db.DB_FILE_NAME), MIGRATIONS, accept_fresh=True)
        except Exception as e:
            self.log('no database at all (%s): state is kept in memory only' % type(e).__name__)
            return None

    def _import_legacy(self):
        """One-off import of state.json."""
        def state(con, d):
            if not isinstance(d, dict):
                raise ValueError('not an object')
            rows = 0
            if _valid_pend(d.get('pend')):
                con.execute(_PUT_PEND, (json.dumps(d['pend']),))
                rows += 1
            lists = d.get('lists') if isinstance(d.get('lists'), dict) else {}
            for mid, entry in lists.items():
                con.execute(_PUT_LIST, (str(mid), json.dumps(entry)))
            return rows + len(lists)

        try:
            r = db.import_legacy_json(self.db, os.path.join(self.data, STATE_FILE), state, self.trash)
        except Exception as e:
            self.import_errors.append(STATE_FILE)
            self.log('import of %s failed, file left in place (%s)' % (STATE_FILE, type(e).__name__))
            return
        if r['status'] == 'imported':
            self.log('imported %s (%d rows)' % (STATE_FILE, r['rows']))

    def load(self):
        """-> (pending question or None, {checklist message id: entry})."""
        if not self.db:
            return None, {}
        try:
            pend = self.db.query('SELECT json FROM pending WHERE id = 1')
            rows = self.db.query('SELECT msg_id, json FROM checklists ORDER BY rowid')
        except Exception as e:
            self.degraded, self.error = True, type(e).__name__
            self.log('database read failed (%s)' % type(e).__name__)
            return None, {}
        self._pend = pend[0][0] if pend else None
        self._lists = dict(rows)
        lists = {}
        for mid, text in rows:
            try:
                entry = json.loads(text)
            except ValueError:
                continue
            if isinstance(entry, dict):
                lists[mid] = entry
        try:
            p = json.loads(self._pend) if self._pend else None
        except ValueError:
            p = None
        return _valid_pend(p), lists

    def save(self, pend, lists):
        """Write what changed since the last save, in one transaction."""
        if not self.db:
            return
        p = json.dumps(pend) if pend else None
        new = {str(mid): json.dumps(entry) for mid, entry in lists.items()}
        if p == self._pend and new == self._lists:
            return
        try:
            with self.db.tx() as con:
                if p != self._pend:
                    if p is None:
                        con.execute('DELETE FROM pending')
                    else:
                        con.execute(_PUT_PEND, (p,))
                for mid in self._lists:
                    if mid not in new:
                        con.execute('DELETE FROM checklists WHERE msg_id = ?', (mid,))
                for mid, text in new.items():
                    if self._lists.get(mid) != text:
                        con.execute(_PUT_LIST, (mid, text))
        except Exception as e:
            self.write_errors += 1
            self.log('state not saved (%s)' % type(e).__name__)
            return
        self._pend, self._lists = p, new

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


def seconds_until(hour, now):
    t = time.localtime(now)
    target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hour, 0, 0, 0, 0, -1))
    if target <= now:
        target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + 1, hour, 0, 0, 0, 0, -1))
    return target - now

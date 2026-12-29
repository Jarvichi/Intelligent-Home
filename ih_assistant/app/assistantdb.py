"""Storage for the assistant's own working data: one SQLite file (/data/ih.db) through the shared ihlib.db helper.

What is stored where (full decision table in DOCS.md):
  KV namespace <persona key>, name 'state'    <- old /data/personas/<key>/state.json   (reminders, plans, dates done, notice texts...)
  KV namespace <persona key>, name 'profile'  <- old /data/personas/<key>/profile.json
  table outbox_log (one row per entry)        <- old /data/personas/<key>/outbox.jsonl (kind, time and lengths only, never text)
Everything else stays a file: options.json (config and secrets), STOP / STOP_AUTOREPLY (kill switches), the add-on log,
the GIF cache and the GIF pictures (rebuildable), and each persona's inbox.jsonl (the people's message text, see DOCS.md).

Rules this module keeps:
  - Old JSON files are COPIED into the database and verified inside the import transaction. Only after the commit does ihlib move
    the file to /data/trash/<persona key>/ (purged after ihdb.TRASH_KEEP_DAYS). A file that fails the check stays where it is.
  - If the database is damaged, too new, or cannot be opened, the add-on keeps running in DEGRADED mode on plain files in
    /data/degraded/personas/<key>/ (seeded from the newest snapshot). The database is never recreated. After it is restored, the next
    start imports /data/degraded/ again.
  - A database call that fails while the database is open is NOT redirected to files (that would split the data in two): the call
    raises, the caller's own error handling runs, and status shows the error.
  - All database work runs on ONE long-lived worker thread (ihlib keeps one connection per thread; the HTTP threads are short-lived).
  - Status shows counts only: never message or reminder text."""
import json, logging, os, re, sqlite3, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import quote
from ihlib import db as ihdb

DB_NAME = ihdb.DB_FILE_NAME
TRASH_DIR = 'trash'                  # old JSON files wait here (one folder per persona), purged after ihdb.TRASH_KEEP_DAYS
BACKUP_DIR = 'backup'                # nightly snapshots, newest ihdb.SNAPSHOT_KEEP kept
DEGRADED_DIR = 'degraded'            # plain files written while the database is unusable
PERSONAS_DIR = 'personas'            # old layout: <data>/personas/<key>/...
DOC_NAMES = ('profile', 'state')     # the two JSON documents per persona (KV names, and file stems)
OUTBOX_FILE = 'outbox.jsonl'
DOC_SUFFIX = '.json'
OUTBOX_KEEP = 1000                   # outbox rows kept per persona (same limit as the old file)
SNAPSHOT_HOUR = 4                    # local hour from which the nightly snapshot may be taken (before the HA backup at about 05:00)
SNAPSHOT_MIN_AGE_S = 20 * 3600       # a snapshot younger than this counts as "done for tonight"
MAINTENANCE_CHECK_S = 600            # how often the maintenance thread looks at the clock
CALL_TIMEOUT_S = 30                  # longest wait for the database worker thread
HEALTH_TIMEOUT_S = 5                 # status must answer fast even when the worker is busy
READ_ONLY_TIMEOUT_S = 2              # reading a snapshot for degraded mode
ERROR_TEXT_MAX = 300
MAX_IMPORT_ERRORS = 10
TS_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
KEY_RE = re.compile(r'^[a-z][a-z0-9_]{1,20}$')    # same rule as store.KEY_RE

MIGRATIONS = [
    (1, 'CREATE TABLE outbox_log(id INTEGER PRIMARY KEY AUTOINCREMENT, persona TEXT NOT NULL, ts TEXT NOT NULL, kind TEXT, entry TEXT NOT NULL);'
        'CREATE INDEX outbox_log_persona_kind ON outbox_log(persona, kind, id)'),
    (2, 'CREATE TABLE clara_questions(id INTEGER PRIMARY KEY AUTOINCREMENT, number INTEGER NOT NULL UNIQUE, text TEXT NOT NULL, why TEXT NOT NULL DEFAULT \'\', '
        'status TEXT NOT NULL DEFAULT \'open\', status_date TEXT, answer_link TEXT);'
        'CREATE TABLE clara_orders(id INTEGER PRIMARY KEY AUTOINCREMENT, item TEXT NOT NULL, status TEXT NOT NULL DEFAULT \'ordered\', eta TEXT, '
        'next_step TEXT, delivered TEXT, updated TEXT NOT NULL)'),
    (3, 'CREATE TABLE diary_private(id INTEGER PRIMARY KEY AUTOINCREMENT, persona TEXT NOT NULL, line_id TEXT NOT NULL, day TEXT NOT NULL, hhmm TEXT NOT NULL, '
        'kind TEXT NOT NULL, text TEXT NOT NULL, topic TEXT, status TEXT, superseded_by TEXT, reason TEXT);'
        'CREATE UNIQUE INDEX diary_private_line ON diary_private(persona, line_id);'
        'CREATE INDEX diary_private_day ON diary_private(persona, day)'),
    (4, 'CREATE TABLE journal(id INTEGER PRIMARY KEY AUTOINCREMENT, persona TEXT NOT NULL, day TEXT NOT NULL, hhmm TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL);'
        'CREATE INDEX journal_persona ON journal(persona, id)'),
    (5, 'CREATE TABLE chat(id INTEGER PRIMARY KEY AUTOINCREMENT, persona TEXT NOT NULL, ts TEXT NOT NULL, who TEXT NOT NULL, msg_id TEXT, text TEXT NOT NULL);'
        'CREATE UNIQUE INDEX chat_msg ON chat(persona, msg_id);'
        'CREATE INDEX chat_time ON chat(persona, ts);'
        "CREATE VIRTUAL TABLE chat_fts USING fts5(text, content='chat', content_rowid='id', tokenize='porter unicode61 remove_diacritics 2');"
        'CREATE TRIGGER chat_fts_add AFTER INSERT ON chat BEGIN INSERT INTO chat_fts(rowid, text) VALUES (new.id, new.text); END;'
        "CREATE TRIGGER chat_fts_del AFTER DELETE ON chat BEGIN INSERT INTO chat_fts(chat_fts, rowid, text) VALUES ('delete', old.id, old.text); END;"
        'CREATE TABLE promises(id INTEGER PRIMARY KEY AUTOINCREMENT, persona TEXT NOT NULL, who TEXT NOT NULL, what TEXT NOT NULL, made TEXT NOT NULL, due TEXT, done TEXT, note TEXT)'),
]
DIARY_FIELDS = ('line_id', 'day', 'hhmm', 'kind', 'text', 'topic', 'status', 'superseded_by', 'reason')
QUESTION_STATUS = ('open', 'later', 'answered')
ORDER_STATUS = ('ordered', 'shipped', 'delayed', 'delivered', 'cancelled')
QUESTION_FIELDS = ('number', 'text', 'why', 'status', 'status_date', 'answer_link')
ORDER_FIELDS = ('id', 'item', 'status', 'eta', 'next_step', 'delivered', 'updated')
TEXT_MAX = 1000
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
EXPECTED_SCHEMA = MIGRATIONS[-1][0]

_LOG = logging.getLogger('ih_assistant')


class DatabaseUnavailable(Exception):
    pass


def _short(e):
    return ('%s: %s' % (type(e).__name__, e))[:ERROR_TEXT_MAX]


def _read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            return [ln for ln in f.read().split('\n') if ln.strip()]
    except OSError:
        return []


def _ts_to_epoch(text):
    import calendar
    return calendar.timegm(time.strptime(text, TS_FORMAT))


class AssistantDB:
    def __init__(self, data_dir, clock=time.time, log=None):
        self.data_dir, self.clock = data_dir, clock
        self.log = log or _LOG.info
        self.path = os.path.join(data_dir, DB_NAME)
        self.trash_dir = os.path.join(data_dir, TRASH_DIR)
        self.backup_dir = os.path.join(data_dir, BACKUP_DIR)
        self.degraded_dir = os.path.join(data_dir, DEGRADED_DIR)
        self.db = None
        self._kvs = {}                   # namespace -> KV (made on the worker thread)
        self.degraded = None             # text when the database cannot be used at all
        self.runtime_error = None        # last failed database call while the file was open
        self.import_errors = []
        self.imported = 0                # files moved to the trash by this process
        self.last_check = None           # restore_check result of the newest snapshot (counts only)
        self.last_purge_day = None
        self.last_maintenance_error = None
        self._imported_keys = set()
        self._ex = ThreadPoolExecutor(max_workers=1, thread_name_prefix='assistantdb')
        self._health = None
        self._stop = threading.Event()
        self._seed_lock = threading.Lock()

    # ---- run on the one database thread
    def _call(self, fn, timeout=CALL_TIMEOUT_S):
        try:
            return self._ex.submit(fn).result(timeout)
        except Exception as e:                                       # includes FutureTimeout
            if self.db is not None:
                self.runtime_error = _short(e)
                self.log('assistant: DATABASE CALL FAILED: %s' % self.runtime_error)
            raise

    def open(self):
        """Open, migrate. Never raises: failure -> degraded mode."""
        try:
            self._call(self._open)
        except Exception as e:
            self._set_degraded(e)
        return self

    def _set_degraded(self, e):
        self.degraded = _short(e)
        self.runtime_error = None
        self.db = None
        self._kvs = {}
        self.log('assistant: DATABASE DEGRADED, running on plain files in %s: %s' % (self.degraded_dir, self.degraded))

    def _open(self):
        db = ihdb.open(self.path, MIGRATIONS, snapshot_dir=self.backup_dir, clock=self.clock)
        self.db = db
        self.maintain()

    def close(self):
        self._stop.set()
        try:
            self._call(lambda: self.db and self.db.close(), HEALTH_TIMEOUT_S)
        except Exception:
            pass
        self._ex.shutdown(wait=False)

    def _kv(self, ns):
        kv = self._kvs.get(ns)
        if kv is None:
            kv = self._kvs[ns] = ihdb.KV(self.db, ns)
        return kv

    # ---- documents (profile, state)
    def _legacy_path(self, key, which):
        return os.path.join(self.data_dir, PERSONAS_DIR, key, which + DOC_SUFFIX)

    def _degraded_path(self, key, name):
        return os.path.join(self.degraded_dir, PERSONAS_DIR, key, name)

    def read_doc(self, key, which):
        """-> the stored dict, or None when there is none yet."""
        if self.db is not None:
            v = self._call(lambda: self._kv(key).get(which))
            if v is None:
                v = _read_json(self._legacy_path(key, which))   # not imported (import failed) or a persona with no row yet
            return v if isinstance(v, dict) else None
        v = _read_json(self._degraded_path(key, which + DOC_SUFFIX))
        if v is None:
            v = _read_json(self._legacy_path(key, which))
        if v is None:
            v = self._seed_from_snapshot(key, which)
        return v if isinstance(v, dict) else None

    def write_doc(self, key, which, obj):
        json.dumps(obj)                      # a value that cannot be stored fails here, before anything changes
        if self.db is not None:
            self._call(lambda: self._kv(key).set(which, obj))
            return
        _write_json(self._degraded_path(key, which + DOC_SUFFIX), obj)

    def _seed_from_snapshot(self, key, which):
        """Degraded mode only: the last good copy of this document from the newest snapshot (read-only). Written to the degraded
        file at once so it is read from the snapshot only once."""
        with self._seed_lock:
            path = self._newest_snapshot()
            if not path:
                return None
            con = None
            try:
                con = sqlite3.connect('file:%s?mode=ro&immutable=1' % quote(os.path.abspath(path)), uri=True, timeout=READ_ONLY_TIMEOUT_S)
                row = con.execute('SELECT json FROM kv WHERE namespace=? AND name=?', (key, which)).fetchone()
                value = json.loads(row[0]) if row else None
            except (sqlite3.Error, ValueError):
                return None
            finally:
                if con is not None:
                    con.close()
            if isinstance(value, dict):
                _write_json(self._degraded_path(key, which + DOC_SUFFIX), value)
            return value

    # ---- outbox log (kind, time, lengths: never text)
    def outbox_add(self, key, entry, keep=OUTBOX_KEEP):
        text = json.dumps(entry, ensure_ascii=False)
        if self.db is not None:
            def add():
                with self.db.tx() as con:
                    con.execute('INSERT INTO outbox_log(persona, ts, kind, entry) VALUES(?, ?, ?, ?)',
                                (key, str(entry.get('ts') or ''), entry.get('kind') if isinstance(entry.get('kind'), str) else None, text))
                    self._trim_outbox(con, key, keep)
            self._call(add)
            return
        path = self._degraded_path(key, OUTBOX_FILE)
        lines = _lines(path) + [text]
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        tmp = path + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines[-keep:]) + '\n')
        os.replace(tmp, path)

    @staticmethod
    def _trim_outbox(con, key, keep):
        con.execute('DELETE FROM outbox_log WHERE persona=? AND id NOT IN '
                    '(SELECT id FROM outbox_log WHERE persona=? ORDER BY id DESC LIMIT ?)', (key, key, keep))

    def outbox_count(self, key):
        if self.db is not None:
            return self._call(lambda: self.db.query('SELECT COUNT(*) FROM outbox_log WHERE persona=?', (key,))[0][0])
        return len(_lines(self._degraded_path(key, OUTBOX_FILE)))

    def outbox_last_ts(self, key, kinds, skip_auto=False):
        """Unix time of the newest outbox entry whose kind is in `kinds` (None if none). Reads only times and kinds.
        skip_auto: ignore entries marked auto (replies to automated reminder events)."""
        kinds = list(kinds)
        best = None
        def is_auto(text):
            try:
                return bool(json.loads(text).get('auto'))
            except (ValueError, TypeError, AttributeError):
                return False
        if self.db is not None:
            marks = ','.join('?' * len(kinds))
            rows = self._call(lambda: self.db.query('SELECT ts, entry FROM outbox_log WHERE persona=? AND kind IN (%s)' % marks, [key] + kinds)) if kinds else []
            stamps = [r[0] for r in rows if not (skip_auto and is_auto(r[1]))]
        else:
            stamps = []
            for ln in _lines(self._degraded_path(key, OUTBOX_FILE)):
                try:
                    e = json.loads(ln)
                    if e.get('kind') in kinds and not (skip_auto and e.get('auto')):
                        stamps.append(e['ts'])
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        for s in stamps:
            try:
                t = _ts_to_epoch(s)
            except (ValueError, TypeError, OverflowError):
                continue
            best = t if best is None else max(best, t)
        return best

    def outbox_recent(self, key, kinds, limit=10):
        """The newest `limit` outbox entries (dicts, newest first) whose kind is in `kinds`. Entries hold lengths only, never text."""
        kinds = list(kinds)
        if not kinds:
            return []
        if self.db is not None:
            marks = ','.join('?' * len(kinds))
            raw = [r[0] for r in self._call(lambda: self.db.query(
                'SELECT entry FROM outbox_log WHERE persona=? AND kind IN (%s) ORDER BY id DESC LIMIT ?' % marks, [key] + kinds + [int(limit)]))]
        else:
            raw = list(reversed(_lines(self._degraded_path(key, OUTBOX_FILE))))
        out = []
        for ln in raw:
            try:
                e = json.loads(ln)
            except (ValueError, TypeError):
                continue
            if isinstance(e, dict) and e.get('kind') in kinds:
                out.append(e)
            if len(out) >= limit:
                break
        return out

    def outbox_stamps(self, key, kinds):
        """Unix times of all outbox entries whose kind is in `kinds`, oldest first. Reads only times and kinds, never text."""
        kinds = list(kinds)
        if self.db is not None:
            marks = ','.join('?' * len(kinds))
            raw = [r[0] for r in self._call(lambda: self.db.query('SELECT ts FROM outbox_log WHERE persona=? AND kind IN (%s)' % marks, [key] + kinds))] if kinds else []
        else:
            raw = []
            for ln in _lines(self._degraded_path(key, OUTBOX_FILE)):
                try:
                    e = json.loads(ln)
                    if e.get('kind') in kinds:
                        raw.append(e['ts'])
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        out = []
        for s in raw:
            try:
                out.append(_ts_to_epoch(s))
            except (ValueError, TypeError, OverflowError):
                continue
        return sorted(out)

    # ---- legacy import (copy, verify, then trash)
    def import_persona(self, key, folder):
        """Import this persona's old files once per process. Never raises."""
        if self.db is None or key in self._imported_keys:
            return
        self._imported_keys.add(key)
        try:
            self._call(lambda: self._import_persona(key, folder))
        except Exception as e:
            self._import_failed(folder, e)

    def _import_persona(self, key, folder):
        trash = os.path.join(self.trash_dir, key)
        self.db.con.execute(ihdb._LEGACY_SQL)
        before = self.imported
        for base, replace in ((folder, False), (os.path.join(self.degraded_dir, PERSONAS_DIR, key), True)):
            sources = [(os.path.join(base, w + DOC_SUFFIX), self._put_doc(key, w, replace)) for w in DOC_NAMES]
            sources.append((os.path.join(base, OUTBOX_FILE), self._put_outbox(key)))
            for path, target in sources:
                if not os.path.isfile(path):
                    continue
                if replace:
                    # a degraded file at an old path must be imported again, so forget the earlier marker of that path
                    self.db.execute('DELETE FROM ih_legacy_import WHERE source=?', (os.path.abspath(path),))
                try:
                    r = ihdb.import_legacy_json(self.db, path, target, trash, skip_bad_lines=True)
                except ihdb.LegacyImportError as e:
                    self._import_failed(path, e)
                    continue
                if r['status'] == 'imported':
                    self.imported += 1
                    self.log('assistant: imported %s (%d row) into the database, old file moved to trash' % (os.path.basename(path), r['rows']))
        if self.imported != before:
            self._snapshot_and_check()           # a safety copy right after files moved to the trash

    def _import_failed(self, path, e):
        shown = os.path.relpath(path, self.data_dir) if isinstance(path, str) and path.startswith(self.data_dir) else 'persona folder'
        msg = '%s: %s' % (shown, _short(e))
        self.log('assistant: legacy import FAILED, file left in place: %s' % msg)
        if msg not in self.import_errors and len(self.import_errors) < MAX_IMPORT_ERRORS:
            self.import_errors.append(msg)

    def _put_doc(self, key, which, replace):
        def put(con, data):
            if not isinstance(data, dict):
                raise ValueError('%s file is not an object' % which)
            kv = self._kv(key)
            wrote = replace or kv.get(which) is None
            if wrote:
                kv.set(which, data)
            stored = kv.get(which)                                   # verify before the commit (and so before the move)
            if stored is None or (wrote and stored != data):
                raise ValueError('verify failed: %s row differs' % which)
            return 1
        return put

    def _put_outbox(self, key):
        def put(con, data):
            rows = [e for e in data if isinstance(e, dict)]
            count = lambda: con.execute('SELECT COUNT(*) FROM outbox_log WHERE persona=?', (key,)).fetchone()[0]
            before = count()
            for e in rows:
                con.execute('INSERT INTO outbox_log(persona, ts, kind, entry) VALUES(?, ?, ?, ?)',
                            (key, str(e.get('ts') or ''), e.get('kind') if isinstance(e.get('kind'), str) else None, json.dumps(e, ensure_ascii=False)))
            self._trim_outbox(con, key, OUTBOX_KEEP)
            if count() != min(before + len(rows), OUTBOX_KEEP):
                raise ValueError('verify failed: outbox row counts')
            return len(rows)
        return put

    # ---- nightly work: trash purge, snapshot, restore check
    def _newest_snapshot(self):
        names = ihdb._snapshot_names(self.backup_dir, os.path.splitext(DB_NAME)[0])
        return os.path.join(self.backup_dir, names[-1]) if names else None

    def _snapshot_age_s(self):
        p = self._newest_snapshot()
        if not p:
            return None
        stamp = re.search(r'-(\d{8}T\d{6}Z)\.db$', p)
        try:
            t = datetime.strptime(stamp.group(1), ihdb.STAMP_FORMAT).replace(tzinfo=timezone.utc).timestamp()
        except (AttributeError, ValueError):
            t = os.path.getmtime(p)
        return self.clock() - t

    def _purge_trash(self):
        gone = ihdb.purge_trash(self.trash_dir, clock=self.clock)
        try:
            subs = [e.path for e in os.scandir(self.trash_dir) if e.is_dir(follow_symlinks=False)]
        except OSError:
            subs = []
        for sub in subs:
            gone += ihdb.purge_trash(sub, clock=self.clock)
            try:
                os.rmdir(sub)                      # only succeeds when empty
            except OSError:
                pass
        return gone

    def maintain(self, local_hour=None):
        """Purge the trash once a day; take a snapshot once a night (from SNAPSHOT_HOUR) and check it can be restored.
        local_hour None = no hour gate (used at start only for the purge). Never raises."""
        if self.db is None:
            return
        try:
            day = datetime.fromtimestamp(self.clock(), timezone.utc).date()
            if self.last_purge_day != day:
                gone = self._purge_trash()
                self.last_purge_day = day
                if gone:
                    self.log('assistant: trash purge removed %d old file(s)' % len(gone))
            age = self._snapshot_age_s()
            if local_hour is not None and local_hour >= SNAPSHOT_HOUR and (age is None or age > SNAPSHOT_MIN_AGE_S):
                self._snapshot_and_check()
            self.last_maintenance_error = None
        except Exception as e:
            self.last_maintenance_error = _short(e)
            self.log('assistant: nightly maintenance FAILED: %s' % self.last_maintenance_error)

    def _snapshot_and_check(self):
        snap = ihdb.snapshot(self.path, self.backup_dir, clock=self.clock)
        chk = ihdb.restore_check(snap)
        live = self.db.table_counts()
        self.last_check = {'at': ihdb._iso(self.clock()), 'ok': chk['ok'], 'schema_version': chk['schema_version'], 'rows': chk['tables'],
                           'rows_match_live': chk['tables'] == live, 'error': chk['error']}
        self.log('assistant: snapshot taken, restore check %s, schema %s, rows %s%s' % (
            'OK' if chk['ok'] else 'FAILED', chk['schema_version'], json.dumps(chk['tables'], sort_keys=True),
            '' if self.last_check['rows_match_live'] else ' (differs from live)'))

    def maintain_now(self, local_hour):
        """Run maintain() on the database thread."""
        try:
            self._ex.submit(lambda: self.maintain(local_hour)).result(CALL_TIMEOUT_S)
        except Exception as e:
            self.last_maintenance_error = _short(e)

    def start_maintenance(self, tz_name='Europe/London'):
        """Daemon thread: wakes every MAINTENANCE_CHECK_S, runs maintain() with the local hour."""
        from zoneinfo import ZoneInfo
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = timezone.utc

        def loop():
            while not self._stop.wait(MAINTENANCE_CHECK_S):
                self.maintain_now(datetime.fromtimestamp(self.clock(), tz).hour)
        t = threading.Thread(target=loop, daemon=True, name='assistantdb-maint')
        t.start()
        return t

    # ---- Clara's question list and orders (database only: no file fallback, so degraded mode raises DatabaseUnavailable)
    def _need_db(self):
        if self.db is None:
            raise DatabaseUnavailable(self.degraded or 'database not open')

    @staticmethod
    def _clean(v, limit=TEXT_MAX):
        return v.strip()[:limit] if isinstance(v, str) and v.strip() else None

    # ---- private notes (task #737 P1): each person's private chat note and the family gift ideas, in the add-on's own database
    NOTES_NS = 'private_notes'

    def note_get(self, name):
        """-> the note text, or None when there is none."""
        self._need_db()
        v = self._call(lambda: self._kv(self.NOTES_NS).get(name))
        return v.get('text') if isinstance(v, dict) and isinstance(v.get('text'), str) else None

    def note_set(self, name, text):
        self._need_db()
        doc = {'text': text, 'updated': self.clock()}
        self._call(lambda: self._kv(self.NOTES_NS).set(name, doc))

    NOTES_ARCHIVE_NS = 'private_notes_archive'

    def note_append(self, name, text, limit, keep_head, keep_tail):
        """Add `text` on a new line at the end (the note is made if it is missing). A note that would grow past
        `limit` keeps its first `keep_head` characters and about the last `keep_tail` (cut at a line start); the
        part between moves to the archive. One transaction. -> (new length, characters archived)."""
        self._need_db()
        def put():
            with self.db.tx():
                kv = self._kv(self.NOTES_NS)
                v = kv.get(name)
                cur = v['text'] if isinstance(v, dict) and isinstance(v.get('text'), str) else ''
                new = (cur.rstrip('\n') + '\n' if cur else '') + text.rstrip('\n') + '\n'
                moved = 0
                if len(new) > limit:
                    cut = max(keep_head, len(new) - keep_tail)
                    line = new.find('\n', cut - 1) + 1
                    if 0 < line and len(new) - line >= keep_tail // 2:   # one very long line: cut inside it
                        cut = line
                    middle, head = new[keep_head:cut], new[:keep_head]
                    if middle:
                        self._note_archive(name, middle)
                        new = head + ('' if head.endswith('\n') else '\n') + new[cut:]
                        moved = len(middle)
                kv.set(name, {'text': new, 'updated': self.clock()})
                return len(new), moved
        return self._call(put)

    def _note_archive(self, name, text):
        """Database thread only, inside the caller's transaction. A new entry each time; none is overwritten."""
        kv = self._kv(self.NOTES_ARCHIVE_NS)
        base = '%s.%s' % (name[:40], time.strftime('%Y%m%d-%H%M%S', time.gmtime(self.clock())))
        key, n = base, 1
        while kv.get(key) is not None:
            n += 1
            key = '%s-%d' % (base, n)
        kv.set(key, {'text': text, 'note': name, 'archived': self.clock()})

    # ---- private diary (task #566): per person, never sent to the shared brain
    def diary_rows(self, persona):
        self._need_db()
        rows = self._call(lambda: self.db.query('SELECT %s FROM diary_private WHERE persona=? ORDER BY day, hhmm, id' % ', '.join(DIARY_FIELDS), (persona,)))
        return [dict(zip(DIARY_FIELDS, r)) for r in rows]

    def diary_insert(self, persona, row):
        self._need_db()
        def put():
            with self.db.tx() as con:
                con.execute('INSERT INTO diary_private(persona, %s) VALUES(?,%s)' % (', '.join(DIARY_FIELDS), ','.join('?' * len(DIARY_FIELDS))),
                            (persona,) + tuple(row.get(f) for f in DIARY_FIELDS))
        self._call(put)

    def diary_set_status(self, persona, line_id, status=None, superseded_by=None, reason=None):
        """Only the status columns change; the text never does. -> True if a line without a status was marked."""
        self._need_db()
        def put():
            with self.db.tx() as con:
                return con.execute('UPDATE diary_private SET status=?, superseded_by=?, reason=? WHERE persona=? AND line_id=? AND status IS NULL',
                                   (status, superseded_by, reason, persona, line_id)).rowcount > 0
        return self._call(put)

    # ---- a persona's own journal (task #761): read back by that persona only, never sent anywhere
    def journal_insert(self, persona, day, hhmm, kind, text):
        self._need_db()
        def put():
            with self.db.tx() as con:
                return con.execute('INSERT INTO journal(persona, day, hhmm, kind, text) VALUES(?,?,?,?,?)', (persona, day, hhmm, kind, text)).lastrowid
        return self._call(put)

    def journal_rows(self, persona, limit, before=None, kind=None):
        """Newest first. before = only entries with a smaller id."""
        self._need_db()
        sql, args = 'SELECT id, day, hhmm, kind, text FROM journal WHERE persona=?', [persona]
        if before is not None:
            sql += ' AND id<?'; args.append(before)
        if kind:
            sql += ' AND kind=?'; args.append(kind)
        rows = self._call(lambda: self.db.query(sql + ' ORDER BY id DESC LIMIT ?', args + [limit]))
        return [dict(zip(('id', 'day', 'time', 'kind', 'text'), r)) for r in rows]

    def journal_count(self, persona, day=None):
        self._need_db()
        sql, args = 'SELECT COUNT(*) FROM journal WHERE persona=?', [persona]
        if day:
            sql += ' AND day=?'; args.append(day)
        return self._call(lambda: self.db.query(sql, args))[0][0]

    # ---- joined-up memory (task #759): the chat and the open promises of one persona, never another's
    def chat_insert(self, persona, ts, who, text, msg_id=None):
        self._need_db()
        def put():
            with self.db.tx() as con:
                con.execute('INSERT OR IGNORE INTO chat(persona, ts, who, msg_id, text) VALUES(?,?,?,?,?)', (persona, ts, who, msg_id, text))
        self._call(put)

    def _chat_rows(self, sql, args):
        self._need_db()
        return self._call(lambda: [dict(zip(('id', 'ts', 'who', 'text'), r)) for r in self.db.query(sql, args)])

    def chat_search(self, persona, match, first, last, limit):
        """The newest `limit` messages that match (FTS query or None) inside the dates."""
        sql, args = 'SELECT c.id, c.ts, c.who, c.text FROM chat c', []
        if match:
            sql += ' JOIN chat_fts f ON f.rowid = c.id WHERE chat_fts MATCH ? AND'
            args.append(match)
        else:
            sql += ' WHERE'
        sql += ' c.persona=?'
        args.append(persona)
        if first:
            sql += ' AND c.ts>=?'; args.append(first)
        if last:
            sql += ' AND c.ts<=?'; args.append(last)
        return self._chat_rows(sql + ' ORDER BY c.ts DESC, c.id DESC LIMIT ?', args + [limit])

    def chat_around(self, persona, number, n):
        if not self._chat_rows('SELECT id, ts, who, text FROM chat WHERE persona=? AND id=?', (persona, number)):
            return []
        before = self._chat_rows('SELECT id, ts, who, text FROM chat WHERE persona=? AND id<=? ORDER BY id DESC LIMIT ?', (persona, number, n + 1))
        after = self._chat_rows('SELECT id, ts, who, text FROM chat WHERE persona=? AND id>? ORDER BY id LIMIT ?', (persona, number, n))
        return before[::-1] + after

    def promises_open(self, persona):
        self._need_db()
        return self._call(lambda: [dict(zip(('id', 'who', 'what', 'made', 'due'), r)) for r in self.db.query(
            'SELECT id, who, what, made, due FROM promises WHERE persona=? AND done IS NULL ORDER BY id', (persona,))])

    def promise_insert(self, persona, who, what, made, due):
        self._need_db()
        def put():
            with self.db.tx() as con:
                return con.execute('INSERT INTO promises(persona, who, what, made, due) VALUES(?,?,?,?,?)', (persona, who, what, made, due)).lastrowid
        return self._call(put)

    def promise_close(self, persona, number, day, note):
        self._need_db()
        def put():
            with self.db.tx() as con:
                return con.execute('UPDATE promises SET done=?, note=? WHERE persona=? AND id=? AND done IS NULL', (day, note, persona, number)).rowcount
        return bool(self._call(put))

    def chat_forget(self, persona, messages, promises):
        """-> (messages deleted, list entries deleted). secure_delete and the index rebuild overwrite the old text in the file."""
        self._need_db()
        def put():
            self.db.query('PRAGMA secure_delete=ON')
            with self.db.tx() as con:
                n = sum(con.execute('DELETE FROM chat WHERE persona=? AND id=?', (persona, i)).rowcount for i in messages)
                m = sum(con.execute('DELETE FROM promises WHERE persona=? AND id=?', (persona, i)).rowcount for i in promises)
                if n:
                    con.execute("INSERT INTO chat_fts(chat_fts) VALUES('rebuild')")
            return n, m
        return self._call(put)

    def questions_list(self, status=None):
        self._need_db()
        sql, args = 'SELECT %s FROM clara_questions' % ', '.join(QUESTION_FIELDS), []
        if status:
            sql += ' WHERE status=?'; args.append(status)
        rows = self._call(lambda: self.db.query(sql + ' ORDER BY number', args))
        return [dict(zip(QUESTION_FIELDS, r)) for r in rows]

    def questions_import(self, rows):
        """Seed the list from [{number, text, why, status, status_date, answer_link}]. Only into an EMPTY table (one-time import).
        -> number of rows added (0 when the table already has rows)."""
        self._need_db()
        clean = []
        for r in rows:
            if not isinstance(r, dict) or not isinstance(r.get('number'), int) or isinstance(r.get('number'), bool) or not self._clean(r.get('text')):
                raise ValueError('each row needs a number and text')
            st = r.get('status') or 'open'
            if st not in QUESTION_STATUS:
                raise ValueError('status: %s' % '/'.join(QUESTION_STATUS))
            clean.append((r['number'], self._clean(r['text']), self._clean(r.get('why')) or '', st, self._clean(r.get('status_date'), 10), self._clean(r.get('answer_link'), 200)))
        if len({c[0] for c in clean}) != len(clean):
            raise ValueError('duplicate number')
        def put():
            with self.db.tx() as con:
                if con.execute('SELECT COUNT(*) FROM clara_questions').fetchone()[0]:
                    return 0
                con.executemany('INSERT INTO clara_questions(number, text, why, status, status_date, answer_link) VALUES(?,?,?,?,?,?)', clean)
                return len(clean)
        return self._call(put)

    def question_add(self, text, why=''):
        self._need_db()
        text = self._clean(text)
        if not text:
            raise ValueError('text required')
        def put():
            with self.db.tx() as con:
                n = con.execute('SELECT COALESCE(MAX(number), 0) + 1 FROM clara_questions').fetchone()[0]
                con.execute('INSERT INTO clara_questions(number, text, why) VALUES(?,?,?)', (n, text, self._clean(why) or ''))
                return n
        return self._call(put)

    def question_update(self, number, status, date=None, link=None):
        """-> True if the question exists."""
        self._need_db()
        if status not in QUESTION_STATUS:
            raise ValueError('status: %s' % '/'.join(QUESTION_STATUS))
        if date is not None and not (isinstance(date, str) and DATE_RE.match(date)):
            raise ValueError('date: YYYY-MM-DD')
        def put():
            with self.db.tx() as con:
                cur = con.execute('UPDATE clara_questions SET status=?, status_date=?, answer_link=? WHERE number=?',
                                  (status, date, self._clean(link, 200), number))
                return cur.rowcount > 0
        return self._call(put)

    def orders_list(self, open_only=False):
        self._need_db()
        sql = 'SELECT %s FROM clara_orders' % ', '.join(ORDER_FIELDS)
        if open_only:
            sql += " WHERE status NOT IN ('delivered', 'cancelled')"
        return [dict(zip(ORDER_FIELDS, r)) for r in self._call(lambda: self.db.query(sql + ' ORDER BY id'))]

    def _order_fields(self, body, creating):
        out = {}
        if 'item' in body or creating:
            out['item'] = self._clean(body.get('item'))
            if not out['item']:
                raise ValueError('item required')
        if 'status' in body:
            if body['status'] not in ORDER_STATUS:
                raise ValueError('status: %s' % '/'.join(ORDER_STATUS))
            out['status'] = body['status']
        for k in ('eta', 'delivered'):
            if k in body and body[k] is not None:
                if not (isinstance(body[k], str) and DATE_RE.match(body[k])):
                    raise ValueError('%s: YYYY-MM-DD' % k)
                out[k] = body[k]
        if 'next_step' in body:
            out['next_step'] = self._clean(body.get('next_step'))
        if out.get('status') == 'delivered' and 'delivered' not in out:
            out['delivered'] = datetime.fromtimestamp(self.clock(), timezone.utc).strftime('%Y-%m-%d')
        return out

    def order_add(self, body):
        self._need_db()
        f = self._order_fields(body, True)
        f['updated'] = ihdb._iso(self.clock())
        def put():
            with self.db.tx() as con:
                cur = con.execute('INSERT INTO clara_orders(%s) VALUES(%s)' % (', '.join(f), ', '.join('?' * len(f))), list(f.values()))
                return cur.lastrowid
        return self._call(put)

    def order_update(self, oid, body):
        """-> True if the order exists."""
        self._need_db()
        f = self._order_fields(body, False)
        if not f:
            raise ValueError('nothing to change')
        f['updated'] = ihdb._iso(self.clock())
        def put():
            with self.db.tx() as con:
                cur = con.execute('UPDATE clara_orders SET %s WHERE id=?' % ', '.join(k + '=?' for k in f), list(f.values()) + [oid])
                return cur.rowcount > 0
        return self._call(put)

    # ---- status (counts only)
    def _health_now(self):
        return {'schema_version': self.db.schema_version(), 'rows': self.db.table_counts()}

    def health(self):
        h = {'engine': 'sqlite', 'file': DB_NAME, 'schema_version': None, 'expected_schema_version': EXPECTED_SCHEMA, 'rows': {}}
        if self.db is not None:
            try:
                got = self._ex.submit(self._health_now).result(HEALTH_TIMEOUT_S)
                self._health = got
            except Exception as e:
                got = dict(self._health or {})
                h['status_error'] = _short(e)
            h.update(got)
        h['degraded'] = self.degraded is not None
        h['error'] = self.degraded or self.runtime_error
        if self.degraded:
            h['WARNING'] = 'DATABASE NOT IN USE: state is kept in plain files in /data/%s until the database is restored' % DEGRADED_DIR
        h['last_snapshot'] = None
        age = self._snapshot_age_s()
        if age is not None:
            h['last_snapshot'] = ihdb._iso(self.clock() - age)
        try:
            h['snapshots'] = len(ihdb._snapshot_names(self.backup_dir, os.path.splitext(DB_NAME)[0]))
        except OSError:
            h['snapshots'] = 0
        h['last_restore_check'] = self.last_check
        files = _scan(self.trash_dir)
        h['trash'] = {'files': len(files), 'bytes': sum(s for _, s in files)}
        h['legacy_import_errors'] = list(self.import_errors)
        h['maintenance_error'] = self.last_maintenance_error
        h['corrupt_copies'] = len(ihdb.quarantined(self.path))
        return h


def _scan(folder):
    out = []
    try:
        for e in os.scandir(folder):
            if e.is_file(follow_symlinks=False):
                out.append((e.name, e.stat(follow_symlinks=False).st_size))
            elif e.is_dir(follow_symlinks=False):
                out += _scan(e.path)
    except OSError:
        pass
    return out


_stores, _lock = {}, threading.Lock()


def get(data_dir, clock=time.time, log=None):
    """The database of this data folder, opened once per process (re-opened when its file has been deleted, as tests do)."""
    key = os.path.abspath(data_dir)
    with _lock:
        s = _stores.get(key)
        if s is not None and s.degraded is None and not os.path.exists(s.path):
            _stores.pop(key).close()
            s = None
        if s is None:
            s = _stores[key] = AssistantDB(key, clock=clock, log=log)
            s.open()
        return s


def forget(data_dir):
    """Close and drop the cached database (tests, restart simulation)."""
    with _lock:
        s = _stores.pop(os.path.abspath(data_dir), None)
    if s:
        s.close()

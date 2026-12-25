"""ih_games stored state in /data/ih.db (ihlib.db). Callers keep the old file PATH: it is only the key now.
Tables: docs (one JSON value per old .json file), logs (one row per old .jsonl line). Images and rebuildable caches
(artwork/, trophy_lists/, cache/, notes/) stay files and never come here. No credentials in the database.

The database opens on the first call for a data folder. The old files are imported then, once each, and moved to
/data/trash (kept 30 days). Errors are never OSError/ValueError on purpose: a broken database must not look like
"no data yet" (that would repeat messages and overwrite the library). A file that failed to import stays in place; the
message logs and the library then raise on every use until it is fixed."""
import datetime, fnmatch, glob, hashlib, json, os, threading

from ihlib import db

# folders under /data that hold state: the feeds and the game tools' progress
SUBDIRS = ("feeds", "arc", "cyberpunk", "dow", "gta_vi", "minecraft", "monkey_island", "phasmophobia", "re7",
           "total_war_wh3", "tribes_of_midgard", "two_point_hospital", "xcom2", "xenoraid")
LEGACY_DOCS = ("library.json", "outbox_acked.json", "presence_*.json", "psn_playtime_*.json", "state_*.json", "feeds/*.json") + \
    tuple(d + "/state_*.json" for d in SUBDIRS if d != "feeds")
LEGACY_LOGS = ("messages.jsonl", "outbox.jsonl", "trophy_history_*.jsonl", "steam_achievement_history_*.jsonl")
# losing sight of these would repeat messages or start an empty library, so a failed import blocks them.
# Anything else reads as "nothing stored yet" (as a broken file did before); its file stays in place.
PROTECTED = ("library.json", "messages.jsonl", "outbox.jsonl", "outbox_acked.json", "*history*.jsonl")
SNAPSHOT_HOUR = 4
TOKEN_NAMESPACE, TOKEN_NAME = "npsso", "ha_sync"

_lock = threading.RLock()
_handles = {}     # data folder -> {"db": DB, "errors": {key: text}, "snapshot_at", "snapshot_day", "restore_check"}
_failures = {}    # data folder -> text of the last failed open


class StoreError(Exception):
    """A stored value cannot be used safely (its old file could not be imported)."""


def fingerprint(token):
    """Tells whether the PlayStation token changed, without storing it."""
    return hashlib.sha256(str(token).encode()).hexdigest()


def _split(path):
    """-> (data folder, key). The key is the path below the data folder."""
    path = os.path.abspath(path)
    folder, name = os.path.split(path)
    if os.path.basename(folder) in SUBDIRS:
        return os.path.dirname(folder), os.path.basename(folder) + "/" + name
    return folder, name


def _scrub_token(con):
    """Older versions kept the PlayStation token in the kv table: keep only its fingerprint and dates."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kv'").fetchone():
        return
    row = con.execute("SELECT json FROM kv WHERE namespace=? AND name=?", (TOKEN_NAMESPACE, TOKEN_NAME)).fetchone()
    if not row:
        return
    con.execute("PRAGMA secure_delete=ON")
    value = json.loads(row[0])
    token = value.pop("npsso", "")
    value.pop("backed_up", None)
    if token:
        value["fingerprint"] = fingerprint(token)
    con.execute("UPDATE kv SET json=? WHERE namespace=? AND name=?", (json.dumps(value), TOKEN_NAMESPACE, TOKEN_NAME))


MIGRATIONS = [
    (1, "CREATE TABLE docs(name TEXT PRIMARY KEY, json TEXT NOT NULL, updated_at TEXT NOT NULL) WITHOUT ROWID;"
        "CREATE TABLE logs(seq INTEGER PRIMARY KEY AUTOINCREMENT, stream TEXT NOT NULL, json TEXT NOT NULL);"
        "CREATE INDEX logs_stream ON logs(stream, seq)"),
    (2, _scrub_token),
]


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _trash(root):
    return os.path.join(root, "trash")


def _put(con, key, text):
    con.execute("INSERT INTO docs(name, json, updated_at) VALUES(?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET json=excluded.json, updated_at=excluded.updated_at", (key, text, _now()))


def _import(handle, root):
    d = handle["db"]
    for patterns, is_log in ((LEGACY_DOCS, False), (LEGACY_LOGS, True)):
        for pattern in patterns:
            for path in sorted(glob.glob(os.path.join(glob.escape(root), pattern))):
                key = _split(path)[1]

                def target(con, data, key=key, is_log=is_log):
                    if is_log:
                        con.executemany("INSERT INTO logs(stream, json) VALUES(?, ?)", [(key, json.dumps(x)) for x in data])
                        return len(data)
                    _put(con, key, json.dumps(data))
                    return 1
                try:
                    db.import_legacy_json(d, path, target, _trash(root), skip_bad_lines=is_log)
                except Exception as ex:
                    handle["errors"][key] = type(ex).__name__


def _open(root):
    with _lock:
        handle = _handles.get(root)
        if handle and os.path.exists(handle["db"].path):
            return handle
        path = os.path.join(root, db.DB_FILE_NAME)
        try:
            # a first upgrade takes no snapshot (schema 0), so the old token never reaches one
            d = db.open_db(path, MIGRATIONS, snapshot_dir=os.path.join(root, "backup"))
            d.con.execute("PRAGMA wal_checkpoint(TRUNCATE)")   # so a scrubbed value does not linger in the -wal file
        except Exception as ex:
            _failures[root] = "%s" % type(ex).__name__
            raise
        _failures.pop(root, None)
        handle = {"db": d, "errors": {}, "snapshot_at": None, "snapshot_day": None, "restore_check": None}
        _import(handle, root)
        db.purge_trash(_trash(root))
        _handles[root] = handle
        return handle


def _at(path):
    root, key = _split(path)
    handle = _open(root)
    if key in handle["errors"] and any(fnmatch.fnmatch(key, p) for p in PROTECTED):
        raise StoreError("%s could not be imported; fix or remove the file and restart" % key)
    return handle["db"], key


def load(path, default=None):
    """-> the stored value of this path, or `default` when there is none."""
    d, key = _at(path)
    rows = d.query("SELECT json FROM docs WHERE name=?", (key,))
    return json.loads(rows[0][0]) if rows else default


def exists(path):
    d, key = _at(path)
    return bool(d.query("SELECT 1 FROM docs WHERE name=?", (key,)))


def save(path, value):
    """Store the value. An unchanged value is not written again."""
    d, key = _at(path)
    text = json.dumps(value)
    with d.tx() as con:
        row = con.execute("SELECT json FROM docs WHERE name=?", (key,)).fetchone()
        if not row or row[0] != text:
            _put(con, key, text)


def append(path, entry):
    d, key = _at(path)
    d.execute("INSERT INTO logs(stream, json) VALUES(?, ?)", (key, json.dumps(entry)))


def rows(path):
    """-> the log entries of this path, oldest first."""
    d, key = _at(path)
    return [json.loads(r[0]) for r in d.query("SELECT json FROM logs WHERE stream=? ORDER BY seq", (key,))]


def names(data_dir, folder):
    """-> sorted file-like names stored under data_dir/folder."""
    d = _open(os.path.abspath(data_dir))["db"]
    prefix = folder + "/"
    return [r[0][len(prefix):] for r in d.query("SELECT name FROM docs WHERE substr(name, 1, ?) = ? ORDER BY name", (len(prefix), prefix))]


def kv(data_dir, namespace):
    return db.KV(_open(os.path.abspath(data_dir))["db"], namespace)


def peek(path, default=None):
    """Read one value without migrating, importing or writing: for the second process (ui_server)."""
    root, key = _split(path)
    try:
        con = db.sqlite3.connect("file:%s?mode=ro" % db.quote(os.path.join(root, db.DB_FILE_NAME)), uri=True,
                                 timeout=db.BUSY_TIMEOUT_MS / db.MS_PER_SECOND)
        try:
            row = con.execute("SELECT json FROM docs WHERE name=?", (key,)).fetchone()
        finally:
            con.close()
        return json.loads(row[0]) if row else default
    except (db.sqlite3.Error, ValueError):
        return default


def maintain(data_dir, now=None):
    """Once a day from SNAPSHOT_HOUR (and on the first call after a start): snapshot, check it, empty old trash."""
    root = os.path.abspath(data_dir)
    handle = _open(root)
    now = now or datetime.datetime.now().astimezone()
    today = now.date().isoformat()
    if handle["snapshot_day"] is not None and (handle["snapshot_day"] == today or now.hour < SNAPSHOT_HOUR):
        return False
    handle["snapshot_day"] = today
    path = db.snapshot(handle["db"].path, os.path.join(root, "backup"))
    check = db.restore_check(path)
    handle["snapshot_at"], handle["restore_check"] = _now(), "ok" if check["ok"] else "failed"
    db.purge_trash(_trash(root))
    return True


def status(data_dir):
    """The `db` block of /status. Never raises; names and counts only."""
    root = os.path.abspath(data_dir)
    try:
        handle = _open(root)
        d = handle["db"]
        return {"degraded": False, "error": None, "schema_version": d.schema_version(), "import_errors": dict(handle["errors"]),
                "docs": d.query("SELECT COUNT(*) FROM docs")[0][0], "log_rows": d.query("SELECT COUNT(*) FROM logs")[0][0],
                "snapshot_at": handle["snapshot_at"], "restore_check": handle["restore_check"]}
    except Exception as ex:
        return {"degraded": True, "error": _failures.get(root) or type(ex).__name__}

"""apple_music: receives the owner's playlists from an iPhone Shortcut (task 664). An `event` plugin: no timer.
The Shortcut POSTs one JSON object to /plugin/apple_music/event (Authorization: Bearer <files_token>, same Wi-Fi):
  {"playlist": "<name>", "songs": "Title || Artist\\nTitle || Artist"}   (songs may also be a list of such lines)
Each line is split ONCE on '||' (spaces around it are optional) into title and artist (a title may contain '|'; the artist may be missing).
The playlist is stored whole (replaced on each send) in the plugin's own database /data/apple_music/apple_music.db.
Nothing leaves the house. Dry: logs the counts only, stores nothing. Counts only in logs: never song or playlist names.
Settings: max_playlists [200], max_songs [5000]."""
import os

from ihlib import db as ihdb

NAME = 'apple_music'
SCHEDULE = {'kind': 'event'}
DEFAULTS = {'max_playlists': 200, 'max_songs': 5000}
EVENT_MAX = 2000000   # a long playlist is well over the 16 KB default (the owner's first full send: 'body too large')
SEP = '||'   # the Shortcut's text often loses the space before it: 'Title|| Artist' (owner, 15 Dec 2026)
DB_NAME = 'apple_music.db'
MIGRATIONS = [
    (1, 'CREATE TABLE playlists(name TEXT PRIMARY KEY, updated REAL NOT NULL, songs INTEGER NOT NULL)'),
    (2, 'CREATE TABLE songs(playlist TEXT NOT NULL, pos INTEGER NOT NULL, title TEXT NOT NULL, artist TEXT NOT NULL DEFAULT "", PRIMARY KEY(playlist, pos))'),
    (3, 'CREATE TABLE queue(id INTEGER PRIMARY KEY CHECK(id = 1), name TEXT NOT NULL, songs TEXT NOT NULL, added REAL NOT NULL)'),
]
_DBS = {}


def run(ctx):
    return True


def parse_songs(songs, limit=5000):
    """-> [(title, artist)]; blank lines skipped; split once on ' || '."""
    lines = songs if isinstance(songs, list) else str(songs or '').splitlines()
    out = []
    for ln in lines[:limit]:
        ln = str(ln).strip()
        if not ln:
            continue
        title, _, artist = ln.partition(SEP)
        title, artist = title.strip()[:300], artist.strip()[:300]
        if title:
            out.append((title, artist))
    return out


def _db(folder):
    if folder not in _DBS:
        os.makedirs(folder, exist_ok=True)
        _DBS[folder] = ihdb.DB(os.path.join(folder, DB_NAME), MIGRATIONS, accept_fresh=True)
    return _DBS[folder]


def read_playlists(folder, with_songs=False, max_songs=500):
    """Read-only list for the Jobs page: [{name, songs, updated}] newest first (+ 'tracks': [[title, artist]] when with_songs). Never creates the database."""
    path = os.path.join(folder, DB_NAME)
    if not os.path.exists(path):
        return []
    import sqlite3
    con = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    try:
        out = [{'name': n, 'songs': int(c), 'updated': float(u)} for n, c, u in con.execute('SELECT name, songs, updated FROM playlists ORDER BY updated DESC LIMIT 200')]
        if with_songs:
            for r in out:
                r['tracks'] = [[t, a] for t, a in con.execute('SELECT title, artist FROM songs WHERE playlist = ? ORDER BY pos LIMIT ?', (r['name'], max_songs))]
        return out
    except sqlite3.Error:
        return []
    finally:
        con.close()


def read_tracks(folder, name, offset=0, limit=50):
    """Read-only: (total songs, [[title, artist]] in playlist order from offset) for one playlist name. Never creates the database."""
    path = os.path.join(folder, DB_NAME)
    if not os.path.exists(path):
        return 0, []
    import sqlite3
    con = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    try:
        total = con.execute('SELECT songs FROM playlists WHERE name = ?', (name,)).fetchone()
        rows = con.execute('SELECT title, artist FROM songs WHERE playlist = ? ORDER BY pos LIMIT ? OFFSET ?', (name, max(1, min(int(limit), 5000)), max(0, int(offset)))).fetchall()
        return (int(total[0]) if total else 0), [[t, a] for t, a in rows]
    except sqlite3.Error:
        return 0, []
    finally:
        con.close()


def http_playlists(folder, rest, query):
    """GET /plugin/apple_music/playlists[/<name>] -> (code, obj). Read-only; never creates the database; never logs names."""
    from urllib.parse import unquote
    if rest == ['playlists']:
        return 200, {'playlists': read_playlists(folder)}
    if len(rest) != 2:
        return 404, {'ok': False, 'why': 'not found'}
    name = unquote(rest[1])
    if not name or len(name) > 200:
        return 400, {'ok': False, 'why': 'bad name'}
    try:
        offset = max(0, int(query.get('offset', 0)))
        limit = max(1, min(int(query.get('limit', 50)), 500))
    except (TypeError, ValueError):
        return 400, {'ok': False, 'why': 'bad offset or limit'}
    total, tracks = read_tracks(folder, name, offset, limit)
    if not total and not tracks:
        return 404, {'ok': False, 'why': 'unknown playlist'}
    return 200, {'name': name, 'total': total, 'tracks': tracks}


def queue_set(folder, name, songs, now, limit=500):
    """Store ONE pending 'make this playlist' list (replaces any older one). songs: text lines or list. -> number of songs, 0 when nothing valid."""
    name = str(name or '').strip()[:200]
    parsed = parse_songs(songs, limit)
    if not name or not parsed:
        return 0
    text = '\n'.join('%s %s %s' % (t, SEP, a) if a else t for t, a in parsed)
    con = _db(folder)
    with con.tx() as c:
        c.execute('INSERT OR REPLACE INTO queue(id, name, songs, added) VALUES (1,?,?,?)', (name, text, float(now)))
    return len(parsed)


def queue_take(folder):
    """Return the pending list as {name, count, songs: 'Title || Artist' lines} and clear it; None when nothing waits. Never creates the database."""
    if not os.path.exists(os.path.join(folder, DB_NAME)):
        return None
    con = _db(folder)
    with con.tx() as c:
        row = c.execute('SELECT name, songs FROM queue WHERE id = 1').fetchone()
        if not row:
            return None
        c.execute('DELETE FROM queue WHERE id = 1')
    return {'name': row[0], 'count': len([x for x in row[1].splitlines() if x.strip()]), 'songs': row[1]}


def queue_peek(folder):
    """-> (name, song count) of the pending list or None. Read-only."""
    path = os.path.join(folder, DB_NAME)
    if not os.path.exists(path):
        return None
    import sqlite3
    con = sqlite3.connect('file:%s?mode=ro' % path, uri=True)
    try:
        r = con.execute('SELECT name, songs FROM queue WHERE id = 1').fetchone()
        return (r[0], len(r[1].splitlines())) if r else None
    except sqlite3.Error:
        return None
    finally:
        con.close()


def delete_playlist(folder, name):
    """Remove one playlist and its songs (Remove button on the Jobs page). True when it existed. Never creates the database."""
    if not os.path.exists(os.path.join(folder, DB_NAME)):
        return False
    db = _db(folder)
    with db.tx() as c:
        found = c.execute('SELECT 1 FROM playlists WHERE name = ?', (name,)).fetchone() is not None
        c.execute('DELETE FROM songs WHERE playlist = ?', (name,))
        c.execute('DELETE FROM playlists WHERE name = ?', (name,))
    return found


def event(ctx, body):
    name = str(body.get('playlist') or '').strip()[:200]
    songs = parse_songs(body.get('songs'), int(ctx.settings.get('max_songs', 5000)))
    if not name or not songs:
        ctx.log('ignored: playlist name %s, %d song lines; body fields: %s' % ('present' if name else 'EMPTY', len(songs), ', '.join(sorted(str(k)[:20] for k in list(body)[:8])) or 'none'))
        return False
    if ctx.dry:
        ctx.log('[DRY] would store 1 playlist, %d songs' % len(songs))
        return True
    db = _db(ctx.state.folder)
    con = db.con
    count = con.execute('SELECT COUNT(*) FROM playlists WHERE name != ?', (name,)).fetchone()[0]
    if count >= int(ctx.settings.get('max_playlists', 200)):
        ctx.log('ignored: playlist limit reached')
        return False
    with db.tx() as c:
        c.execute('DELETE FROM songs WHERE playlist = ?', (name,))
        c.executemany('INSERT INTO songs(playlist, pos, title, artist) VALUES (?,?,?,?)', [(name, i, t, a) for i, (t, a) in enumerate(songs)])
        c.execute('INSERT OR REPLACE INTO playlists(name, updated, songs) VALUES (?,?,?)', (name, ctx.now.timestamp(), len(songs)))
    ctx.log('stored 1 playlist, %d songs' % len(songs))
    return True

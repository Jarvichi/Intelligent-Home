"""apple_music: receives Andrew's playlists from an iPhone Shortcut (task 664). An `event` plugin: no timer.
The Shortcut POSTs one JSON object to /plugin/apple_music/event (Authorization: Bearer <files_token>, same Wi-Fi):
  {"playlist": "<name>", "songs": "Title || Artist\\nTitle || Artist"}   (songs may also be a list of such lines)
Each line is split ONCE on ' || ' into title and artist (a title may contain '|'; the artist may be missing).
The playlist is stored whole (replaced on each send) in the plugin's own database /data/apple_music/apple_music.db.
Nothing leaves the house. Dry: logs the counts only, stores nothing. Counts only in logs: never song or playlist names.
Settings: max_playlists [200], max_songs [5000]."""
import os

from ihlib import db as ihdb

NAME = 'apple_music'
SCHEDULE = {'kind': 'event'}
DEFAULTS = {'max_playlists': 200, 'max_songs': 5000}
SEP = ' || '
DB_NAME = 'apple_music.db'
MIGRATIONS = [
    (1, 'CREATE TABLE playlists(name TEXT PRIMARY KEY, updated REAL NOT NULL, songs INTEGER NOT NULL)'),
    (2, 'CREATE TABLE songs(playlist TEXT NOT NULL, pos INTEGER NOT NULL, title TEXT NOT NULL, artist TEXT NOT NULL DEFAULT "", PRIMARY KEY(playlist, pos))'),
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


def event(ctx, body):
    name = str(body.get('playlist') or '').strip()[:200]
    songs = parse_songs(body.get('songs'), int(ctx.settings.get('max_songs', 5000)))
    if not name or not songs:
        ctx.log('ignored: no playlist name or no songs')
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

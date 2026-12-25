"""Journal and cursor store of the Discord transport (generic: no deployment details). Both live in <data>/ih.db (see dbstore.py).
A message is journaled BEFORE its channel cursor moves, so a restart resumes from the cursor with nothing lost and nothing fetched twice.
"done" marks "routed", so recover() can re-route a message that was journaled but not routed when the process died.
Rotation keeps the last 24 h and a row cap."""
import json, sqlite3, threading, time
from contextlib import contextmanager

import dbstore
from ihlib import db

KEEP_S = 24 * 3600
MAX_LINES = 5000
CHECK_EVERY = 200


@contextmanager
def _os_errors():
    """The router handles a failed write as OSError (it then does not move the cursor)."""
    try:
        yield
    except (sqlite3.Error, db.DBError) as e:
        raise OSError('database: %s' % type(e).__name__) from e


class Cursors:
    """channel key -> (channel id, newest message id handled). A changed channel id counts as a new channel (first run)."""
    def __init__(self, database):
        self.db = database

    def get(self, key, chan_id):
        with _os_errors():
            rows = self.db.query('SELECT channel_id, last FROM cursors WHERE channel_key=?', (key,))
        return rows[0][1] if rows and rows[0][0] == str(chan_id) else None

    def set(self, key, chan_id, last):
        with _os_errors():
            self.db.execute('INSERT OR REPLACE INTO cursors(channel_key, channel_id, last) VALUES(?, ?, ?)', (key, str(chan_id), str(last)))

    def drop(self, key):
        """Forget one channel key (a channel deleted by an admin op)."""
        with _os_errors():
            self.db.execute('DELETE FROM cursors WHERE channel_key=?', (key,))

    def reset(self):
        with _os_errors():
            self.db.execute('DELETE FROM cursors')


class Journal:
    def __init__(self, database, clock=time.time, keep_s=KEEP_S, max_lines=MAX_LINES):
        self.db, self.clock, self.keep_s, self.max_lines = database, clock, keep_s, max_lines
        self.lock, self.n = threading.Lock(), 0
        self.rotate()

    def append(self, entry):
        """Store one message. Returns when it is safe to move the cursor. Raises OSError if the write failed."""
        # Discord image URLs are signed bearer links. Keep them in memory only;
        # the opted-in module receives them over the encrypted bus.
        e = dict(entry); e.pop('images', None); e.setdefault('t', int(self.clock()))
        with _os_errors(), self.db.tx() as con:
            dbstore.insert_journal(con, e, e['t'])
        with self.lock:
            self.n += 1
            due = self.n >= CHECK_EVERY
            if due:
                self.n = 0
        if due:
            self.rotate()

    def mark_done(self, mid):
        with _os_errors():
            self.db.execute('UPDATE journal SET done=1 WHERE msg_id=?', (str(mid),))

    def _rows(self, where='1', params=()):
        with _os_errors():
            return [json.loads(r[0]) for r in self.db.query('SELECT json FROM journal WHERE %s ORDER BY seq' % where, params)]

    def read(self):
        return self._rows()

    def drop_channel(self, channel_key):
        """Remove the journal entries of one channel key. -> number of message entries removed."""
        with _os_errors():
            return self.db.execute('DELETE FROM journal WHERE channel_key=?', (channel_key,)).rowcount

    def rotate(self):
        with _os_errors(), self.db.tx() as con:
            con.execute('DELETE FROM journal WHERE t < ?', (self.clock() - self.keep_s,))
            con.execute('DELETE FROM journal WHERE seq NOT IN (SELECT seq FROM journal ORDER BY seq DESC LIMIT ?)', (self.max_lines,))

    def pending(self, max_age_s, now=None):
        """Message entries not marked done and not skipped, younger than max_age_s, oldest first (for recovery after a crash)."""
        now = self.clock() if now is None else now
        return [r for r in self._rows('done=0') if not r.get('skipped') and now - r.get('msg_ts', r.get('t', now)) <= max_age_s]

    def since(self, channel_key, after_id, max_age_s, now=None):
        """Routable message entries of one channel key with id > after_id and young enough (for redelivery to a returning module)."""
        now = self.clock() if now is None else now
        try:
            a = int(after_id or 0)
        except ValueError:
            a = 0
        return [r for r in self._rows('channel_key=?', (channel_key,)) if not r.get('skipped')
                and int(r['id']) > a and now - r.get('msg_ts', r.get('t', now)) <= max_age_s]

    def count(self):
        with _os_errors():
            return self.db.query('SELECT COUNT(*) FROM journal')[0][0]

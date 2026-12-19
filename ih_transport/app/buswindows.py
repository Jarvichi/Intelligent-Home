"""Bus windows: when the ih_data hub may ask the bus feed. Rows are kept here (transport.sqlite, table bus_windows) and the whole list is sent to the hub
(PUT <data_url>/data/bus/windows {"windows": [lines]}). A line is `[STOP:]days@HH:MM-HH:MM` (sweep) or `[STOP:]days@HH:MM[-B][+A]` (usual time, minutes before/after).
A save is sent to the hub first; nothing is stored here when the hub rejects it, so the two lists cannot drift."""
import json, re, sqlite3, uuid
from contextlib import contextmanager

DAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
TIME = re.compile(r'([01]\d|2[0-3]):[0-5]\d')
ADJ = re.compile(r'(?:-\d{1,3}(?:\+\d{1,3})?|\+\d{1,3}(?:-\d{1,3})?)?')
STOP = re.compile(r'[A-Za-z0-9_.-]{1,40}')
LINE = re.compile(r'(?:(?P<stop>[A-Za-z0-9_.-]{1,40}):)?(?P<days>[a-z]{3}(?:,[a-z]{3}){0,6})@(?P<start>\d\d:\d\d)(?:-(?P<end>\d\d:\d\d)|(?P<adj>(?:-\d{1,3}(?:\+\d{1,3})?|\+\d{1,3}(?:-\d{1,3})?)?))')
MAX_ROWS = 60


class Invalid(ValueError):
    pass


class HubRefused(Invalid):
    """The ih_data hub did not accept the list (message is shown on the page; `bad` lists the lines it rejected)."""
    def __init__(self, message, bad=None):
        super().__init__(message)
        self.bad = list(bad or [])


def clean_row(row):
    if not isinstance(row, dict):
        raise Invalid('Check the bus window fields.')
    stop = str(row.get('stop') or '').strip()
    if stop and not STOP.fullmatch(stop):
        raise Invalid('Stop code: letters, digits and . _ - only (or leave empty for all stops).')
    days = row.get('days')
    if not isinstance(days, list) or not days or any(d not in DAYS for d in days):
        raise Invalid('Choose at least one day.')
    days = [d for d in DAYS if d in days]
    start, end, adj = str(row.get('start') or ''), str(row.get('end') or ''), str(row.get('adj') or '')
    if not TIME.fullmatch(start):
        raise Invalid('Enter the From time as HH:MM.')
    if end and not TIME.fullmatch(end):
        raise Invalid('Enter the To time as HH:MM.')
    if end and end <= start:
        raise Invalid('To must be later than From.')
    if end and adj:
        adj = ''
    if adj and not ADJ.fullmatch(adj):
        raise Invalid('Check the minutes before/after.')
    return {'stop': stop, 'days': days, 'start': start, 'end': end, 'adj': adj}


def line(row):
    tail = row['start'] + ('-' + row['end'] if row['end'] else row.get('adj', ''))
    return ('%s:' % row['stop'] if row['stop'] else '') + ','.join(row['days']) + '@' + tail


def parse_line(text):
    """A hub line back into a row, or None when it is not understood."""
    m = LINE.fullmatch(str(text).strip())
    if not m:
        return None
    try:
        return clean_row({'stop': m.group('stop') or '', 'days': m.group('days').split(','), 'start': m.group('start'), 'end': m.group('end') or '', 'adj': m.group('adj') or ''})
    except Invalid:
        return None


class BusWindows:
    def __init__(self, path):
        self.path = str(path)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS bus_windows (id TEXT PRIMARY KEY, pos INTEGER NOT NULL, data TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS bus_windows_meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute('PRAGMA busy_timeout=5000')
            with db:
                yield db
        finally:
            db.close()

    def list(self):
        with self.db() as db:
            return [dict(json.loads(d), id=i) for i, d in db.execute('SELECT id,data FROM bus_windows ORDER BY pos')]

    def seeded(self):
        with self.db() as db:
            return bool(db.execute("SELECT 1 FROM bus_windows_meta WHERE k='seeded'").fetchone())

    def lines(self, rows=None):
        return [line(r) for r in (self.list() if rows is None else rows)]

    def replace(self, rows):
        """Store exactly these rows (already validated), in order, and mark the table as seeded."""
        with self.db() as db:
            db.execute('DELETE FROM bus_windows')
            for pos, r in enumerate(rows):
                db.execute('INSERT INTO bus_windows(id,pos,data) VALUES(?,?,?)', (r.get('id') or uuid.uuid4().hex, pos, json.dumps({k: r[k] for k in ('stop', 'days', 'start', 'end', 'adj')})))
            db.execute("INSERT OR REPLACE INTO bus_windows_meta(k,v) VALUES('seeded','1')")

    def proposed(self, op, row=None, ident=None):
        """The row list after an add / edit / delete, without storing it."""
        rows = self.list()
        if op == 'delete':
            if not any(r['id'] == ident for r in rows):
                raise Invalid('Window not found.')
            return [r for r in rows if r['id'] != ident]
        new = clean_row(row)
        if op == 'add':
            if len(rows) >= MAX_ROWS:
                raise Invalid('Too many windows.')
            return rows + [dict(new, id=uuid.uuid4().hex)]
        if not any(r['id'] == ident for r in rows):
            raise Invalid('Window not found.')
        return [dict(new, id=ident) if r['id'] == ident else r for r in rows]

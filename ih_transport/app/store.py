"""Local user-configured transport items. Credentials stay in add-on options."""
import json
from contextlib import contextmanager
import re
import sqlite3
import uuid
import flightdate

ENTITY = re.compile(r'^[a-z_]+\.[a-z0-9_]+$')
FIELDS = {
    'vehicle': ('status','battery','range','odometer','fuel','charging'),
    'flight': (),   # flights are a callsign and an optional date; the old Home Assistant entity fields were removed (0.14.0)
    'bus': ('outbound','return','promise','schedule'),
    'rail': ('origin','destination'),
}

class Invalid(ValueError): pass

class Store:
    def __init__(self, path):
        self.path = str(path)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL)')
    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute('PRAGMA busy_timeout=5000')
            with db:
                yield db
        finally:
            db.close()
    @staticmethod
    def callsign(value):
        """A saved flight is a callsign (BAW123) or flight number (BA123): letters and digits, 3 to 8, spaces and dashes dropped, upper case. Empty is allowed here (old entity-only flights); saving a flight requires one."""
        if not isinstance(value, str): raise Invalid('Callsign must be text.')
        text = re.sub(r'[\s-]+', '', value).upper()
        if text and not re.fullmatch(r'[A-Z0-9]{3,8}', text): raise Invalid('Enter a callsign such as BAW123 or a flight number such as BA123.')
        return text
    @staticmethod
    def date(value):
        """Optional flight date: '' or a real yyyy-mm-dd."""
        if not isinstance(value, str): raise Invalid('Date must be text.')
        text = value.strip()
        if not text: return ''
        try: flightdate.parse(text)
        except ValueError as e: raise Invalid(str(e)) from None
        return text
    def validate(self, data):
        if not isinstance(data, dict) or not {'kind','name'} <= set(data) <= {'kind','name','entities','callsign','date'}: raise Invalid('Check the item fields.')
        kind, name = data['kind'], data['name']; entities = data.get('entities', {})
        if kind != 'flight' and 'entities' not in data: raise Invalid('Check the item fields.')
        if kind != 'flight' and ('callsign' in data or 'date' in data): raise Invalid('Check the item fields.')
        callsign = self.callsign(data['callsign']) if 'callsign' in data and kind == 'flight' else ''
        fdate = self.date(data['date']) if 'date' in data and kind == 'flight' else ''
        if not isinstance(kind, str) or kind not in FIELDS or not isinstance(name, str) or not name.strip() or len(name.strip()) > 80 or any(ord(c)<32 for c in name): raise Invalid('Choose a type and name.')
        if not isinstance(entities, dict) or (kind != 'flight' and any(k not in FIELDS[kind] for k in entities)): raise Invalid('Check the entity fields.')
        clean = {}
        for key, value in (entities.items() if kind != 'flight' else ()):   # flights take no entities: an old client that still sends some is ignored
            if not isinstance(value, str): raise Invalid('Entity IDs must be text.')
            value = value.strip().upper() if kind == 'rail' else value.strip().lower()
            if value and not (re.fullmatch(r'[A-Z0-9]{3,12}', value) if kind == 'rail' else ENTITY.fullmatch(value)): raise Invalid('Enter a valid station code.' if kind == 'rail' else 'Enter a valid Home Assistant entity ID.')
            if value: clean[key] = value
        if kind == 'rail' and not clean.get('origin'): raise Invalid('Enter a departure station code.')
        if kind == 'flight' and not callsign: raise Invalid('Enter a callsign such as BAW123 or a flight number such as BA123.')
        if kind != 'flight' and not clean: raise Invalid('Add at least one Home Assistant entity.')
        doc = {'kind':kind,'name':name.strip(),'entities':clean}
        if callsign: doc['callsign'] = callsign
        if fdate: doc['date'] = fdate
        return doc
    @staticmethod
    def migrate(doc):
        """Flights saved before 0.14.0 carried Home Assistant entities: drop them on read (the stored row is rewritten on the next save). A flight with no callsign stays listed so nothing is lost."""
        if doc.get('kind') == 'flight': doc['entities'] = {}
        return doc
    def list(self):
        with self.db() as db:
            return [dict(self.migrate(json.loads(data)), id=ident) for ident,data in db.execute('SELECT id,data FROM items ORDER BY name COLLATE NOCASE')]
    def save(self, data, ident=None):
        doc = self.validate(data)
        creating = ident is None
        if creating: ident = uuid.uuid4().hex
        elif not re.fullmatch(r'[a-f0-9]{32}', ident): raise Invalid('Invalid item ID.')
        with self.db() as db:
            if db.execute('SELECT 1 FROM items WHERE id=?',(ident,)).fetchone():
                db.execute('UPDATE items SET kind=?,name=?,data=? WHERE id=?',(doc['kind'],doc['name'],json.dumps(doc),ident))
            elif creating:
                db.execute('INSERT INTO items(id,kind,name,data) VALUES(?,?,?,?)',(ident,doc['kind'],doc['name'],json.dumps(doc)))
            else: raise Invalid('Item not found.')
        return dict(doc,id=ident)
    def delete(self, ident):
        if not re.fullmatch(r'[a-f0-9]{32}', str(ident)): raise Invalid('Invalid item ID.')
        with self.db() as db:
            return bool(db.execute('DELETE FROM items WHERE id=?',(ident,)).rowcount)

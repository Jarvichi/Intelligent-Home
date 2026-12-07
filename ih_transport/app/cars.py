"""Cars inside Transport: the common car format (contract version 1), the car list, and suggestions from the source modules.
How to add a car or a source: DOCS.md, section Cars."""
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

ENTITY = re.compile(r'^[a-z_]+\.[a-z0-9_]+$')
FIELDS = ('battery','fuel','range','odometer','location','charging','lock_state','doors','windows','boot','bonnet','cable','charge_limit','time_to_full','voltage_12v','service_due','oil_level','history','tyre_fl','tyre_fr','tyre_rl','tyre_rr','image','top_image',
          # added in 0.3.0, all optional: per-door / per-window open sensors, tyre target pressures, maintenance and a short status text
          'door_fl','door_fr','door_rl','door_rr','window_fl','window_fr','window_rl','window_rr','doors_secured','tyre_target_fl','tyre_target_fr','tyre_target_rl','tyre_target_rr','since_refuel','oil_change_in','service_in','status',
          # added in 0.4.0: lease mileage allowed to date (attributes odometer, lease_end_allowance, annual_allowance are passed on when present)
          'allowed_mileage')
ACTION_FIELDS = {'lock':'lock', 'preheat':'button', 'cool':'button'}
TYPES = ('electric','petrol','diesel','hybrid','unknown')

import car_sources
SOURCES = car_sources.load()

class Invalid(ValueError): pass

MAX_ALLOWANCE=200000   # miles; far above any real lease

def allowance_number(value, message):
    """None when empty, else a positive number of miles up to MAX_ALLOWANCE (numeric text is accepted)."""
    if value is None or (isinstance(value,str) and not value.strip()): return None
    if isinstance(value,str):
        try: value=float(value.strip().replace(',',''))
        except ValueError: raise Invalid(message)
    if isinstance(value,bool) or not isinstance(value,(int,float)) or value!=value or not 0<value<=MAX_ALLOWANCE: raise Invalid(message)
    return int(value) if float(value).is_integer() else round(float(value),1)

def validate(doc):
    if not isinstance(doc, dict) or set(doc) - {'name','fuel_type','entities','actions','images','plate','source','enabled','annual_allowance','lease_end_allowance','lease_id'} or not {'name','fuel_type','entities','actions'} <= set(doc): raise Invalid('Check the vehicle settings.')
    name, fuel, fields, actions = doc['name'], doc['fuel_type'], doc['entities'], doc['actions']
    if not isinstance(name,str) or not name.strip() or len(name.strip())>80 or any(ord(c)<32 for c in name): raise Invalid('Enter a vehicle name.')
    plate=doc.get('plate','')
    if not isinstance(plate,str) or len(plate.strip())>24 or any(ord(c)<32 for c in plate): raise Invalid('Check the registration.')
    if fuel not in TYPES or not isinstance(fields,dict) or not isinstance(actions,dict): raise Invalid('Check the vehicle settings.')
    if set(fields)-set(FIELDS) or set(actions)-set(ACTION_FIELDS): raise Invalid('Check the vehicle settings.')
    images = doc.get('images', {})
    if not isinstance(images,dict) or set(images)-{'image','top_image'}: raise Invalid('Check the image settings.')
    clean, commands, pictures = {}, {}, {}
    for key,value in images.items():
        if not isinstance(value,str): raise Invalid('Enter a local image path.')
        value=value.strip()
        if value and (not value.startswith('/local/') or '..' in value.split('/') or len(value)>500): raise Invalid('Images must use a local Home Assistant path.')
        if value: pictures[key]=value
    for key,value in fields.items():
        if not isinstance(value,str): raise Invalid('Choose a valid entity.')
        value=value.strip().lower()
        if value and not ENTITY.fullmatch(value): raise Invalid('Choose a valid entity.')
        if value: clean[key]=value
    for key,value in actions.items():
        if not isinstance(value,str): raise Invalid('Choose a valid control entity.')
        value=value.strip().lower()
        if value and (not ENTITY.fullmatch(value) or value.split('.')[0]!=ACTION_FIELDS[key]): raise Invalid('Choose a compatible control entity.')
        if value: commands[key]=value
    enabled=doc.get('enabled',True)
    if not isinstance(enabled,bool): raise Invalid('Check the vehicle settings.')
    source=doc.get('source','ha_entities')
    if source not in SOURCES: raise Invalid('Choose a source for this car.')
    out={'enabled':enabled,'source':source,'name':name.strip(),'plate':plate.strip(),'fuel_type':fuel,'entities':clean,'actions':commands,'images':pictures}
    for key,label in (('annual_allowance','yearly'),('lease_end_allowance','total')):
        number=allowance_number(doc.get(key),'Enter the %s lease mileage as a number of miles, or leave it empty.'%label)
        if number is not None: out[key]=number
    lease=doc.get('lease_id')
    if lease is not None and not isinstance(lease,str): raise Invalid('Check the lease setting.')
    if lease is not None and lease.strip():
        lease=lease.strip()
        if len(lease)>80 or any(ord(c)<32 for c in lease): raise Invalid('Check the lease setting.')
        out['lease_id']=lease
    return out

LEASE_SENSOR='sensor.lifestyle_money_contracts'

def _number(value):
    """A finite number from a number or numeric text, else None."""
    if isinstance(value,bool): return None
    if isinstance(value,str):
        try: value=float(value.strip().replace(',',''))
        except ValueError: return None
    if isinstance(value,(int,float)) and value==value and abs(value)!=float('inf'): return float(value)
    return None

def _date(value):
    try: return datetime.strptime(str(value)[:10],'%Y-%m-%d').date()
    except ValueError: return None

def lease_rows(states):
    """The Money car-lease rows (id, name) published by the Money add-on; empty when the sensor is missing."""
    for row in states or []:
        if isinstance(row,dict) and row.get('entity_id')==LEASE_SENSOR:
            rows=(row.get('attributes') or {}).get('rows') if isinstance(row.get('attributes'),dict) else None
            return [{'id':str(r['id']),'name':str(r.get('name') or r['id'])[:80]} for r in rows or [] if isinstance(r,dict) and r.get('id') is not None and r.get('kind')=='car lease']
    return []

def lease_metric(row, today):
    """The allowed_mileage metric from a Money row, or None when it lacks a start date or miles a year. Same rule as Money: miles a year x days since start / 365, and it stops growing at the collection date."""
    yearly,start=_number(row.get('miles_per_year')),_date(row.get('start'))
    if not yearly or yearly<=0 or not start: return None
    collect=_date(row.get('collection_date'))
    days=max(0,((min(today,collect) if collect else today)-start).days)
    value={'state':str(int(yearly*days/365+0.5)),'unit':'mi','updated':'','annual_allowance':yearly,'lease_name':str(row.get('name') or '')[:80]}
    end=_date(row.get('end'))
    if end and end>start: value['lease_end_allowance']=int(yearly*(end-start).days/365+0.5)
    pence=_number(row.get('excess_mile_pence'))
    if pence is not None and pence>0: value['excess_pence']=pence
    return value

def build(kind, config, states, now=None, hub=None):
    """One car in the common format. `kind` is the car's id. `hub` = {field: {state, unit, updated}} from the ih_data hub: those fields replace the Home Assistant reading, every other field still comes from the car's entities."""
    index={row.get('entity_id'):row for row in states if isinstance(row,dict) and isinstance(row.get('entity_id'),str)}
    metrics={}
    fixture=False
    for key,entity in config['entities'].items():
        row=index.get(entity)
        if not isinstance(row,dict) or row.get('state') in (None,'unknown','unavailable'): continue
        attributes=row.get('attributes') if isinstance(row.get('attributes'),dict) else {}
        if attributes.get('fixture') is True: fixture=True
        value={'state':str(row['state'])[:150], 'unit':str(attributes.get('unit_of_measurement') or '')[:20], 'updated':str(row.get('last_updated') or '')[:40]}
        if key in ('image','top_image'):
            picture=attributes.get('entity_picture')
            if isinstance(picture,str) and (picture.startswith('/local/') or picture.startswith('/api/image_proxy/')): value['picture']=picture
        if key == 'history' and isinstance(attributes.get('rows'),list):
            safe = ('t','date','p','label','kwh','litres','cost','cost_gbp','off','dur','odometer','full')
            value['rows'] = [{k:(v[:150] if isinstance(v,str) else v) for k,v in entry.items() if k in safe and isinstance(v,(str,int,float,bool))} for entry in attributes['rows'][:50] if isinstance(entry,dict)]
        if key == 'history' and isinstance(attributes.get('last'), dict):   # the old house card's attribute: the latest session {t,p,kwh,cost,off,dur}
            value['last'] = {k:(v[:150] if isinstance(v,str) else v) for k,v in attributes['last'].items() if k in ('t','date','p','label','kwh','litres','cost','cost_gbp','off','dur','odometer','full','ppl') and isinstance(v,(str,int,float,bool))}
        if key=='allowed_mileage':
            for name in ('odometer','lease_end_allowance','annual_allowance'):
                number=attributes.get(name)
                if isinstance(number,str):   # the lease sensor stores its attributes as text ("24000")
                    try: number=float(number)
                    except ValueError: continue
                if isinstance(number,(int,float)) and not isinstance(number,bool) and number==number: value[name]=number
            for name in ('lease_end_allowance','annual_allowance'):   # the car's own setting fills in what the sensor does not give; the sensor wins
                if name not in value and config.get(name): value[name]=config[name]
        if key=='location':
            lat,lon=attributes.get('latitude'),attributes.get('longitude')
            if isinstance(lat,(int,float)) and isinstance(lon,(int,float)) and -90<=lat<=90 and -180<=lon<=180: value['latitude'],value['longitude']=lat,lon
        metrics[key]=value
    for key,value in (hub or {}).items():
        if key in config['entities'] and key in FIELDS and key not in ('image','top_image','history','location','allowed_mileage'): metrics[key]=value
    lease_id=config.get('lease_id')
    if lease_id:   # a linked Money lease wins over the sensor and the manual fields; a missing or deleted lease changes nothing
        sensor=index.get(LEASE_SENSOR)
        rows=(sensor.get('attributes') or {}).get('rows') if isinstance(sensor,dict) and isinstance(sensor.get('attributes'),dict) else None
        row=next((r for r in rows or [] if isinstance(r,dict) and str(r.get('id'))==lease_id and r.get('kind')=='car lease'),None)
        value=lease_metric(row,(now or datetime.now(timezone.utc)).date()) if row else None
        if value: metrics['allowed_mileage']=value
    for key,path in config.get('images',{}).items():
        if key not in metrics or not metrics[key].get('picture'):
            metrics[key]={'state':'available','unit':'','updated':'','picture':path}
    adapt=getattr(SOURCES.get(config.get('source')),'adapt',None)
    if adapt: metrics=adapt(metrics)
    actions=[]
    for key,entity in config['actions'].items():
        row=index.get(entity)
        if not row or row.get('state') in (None,'unavailable'): continue
        if key=='lock':
            actions.extend([{'id':'lock','entity':entity,'domain':'lock','service':'lock'}, {'id':'unlock','entity':entity,'domain':'lock','service':'unlock'}])
        elif key in ('preheat','cool'):
            actions.append({'id':key,'entity':entity,'domain':'button','service':'press'})
    return {'version':1,'id':kind,'name':config['name'],'plate':config.get('plate',''),'fuel_type':config['fuel_type'],'metrics':metrics,'actions':actions,'updated_at':(now or datetime.now(timezone.utc)).isoformat(),'valid_for_seconds':120,'fixture':fixture}


def history_entity(config):
    """The entity whose recent values make the 48 h graph: battery for an electric car, else fuel."""
    return config['entities'].get('battery') or config['entities'].get('fuel') or ''

def history_points(rows, start_ms, end_ms):
    """[[ms, value], ...] from HA history rows (minimal response); anything not numeric or outside the window is dropped."""
    out=[]
    for row in rows or []:
        if not isinstance(row,dict): continue
        stamp=row.get('last_changed') or row.get('last_updated')
        try:
            t=int(datetime.fromisoformat(str(stamp).replace('Z','+00:00')).timestamp()*1000); v=float(row.get('state'))
        except (TypeError,ValueError): continue
        if v==v and abs(v)!=float('inf') and t<=end_ms: out.append([max(t,start_ms),round(v,1)])
    return out

def build_all(cars, states, now=None, hub=None):
    return [build(c['id'], c, states, now, hub.metrics(c['name']) if hub else None) for c in cars if c.get('enabled', True)]

def suggest(source, states, contains=''):
    """{entities:{field:entity}, actions:{action:entity}} guessed from the source's patterns. `contains` narrows the match to one car (for example 't_roc')."""
    mod = SOURCES.get(source)
    if not mod: raise Invalid('Choose a source for this car.')
    ids = sorted(r['entity_id'] for r in states if isinstance(r, dict) and isinstance(r.get('entity_id'), str) and ENTITY.fullmatch(r['entity_id']))
    needle = re.sub(r'[^a-z0-9_]', '', str(contains).lower())
    if needle: ids = [i for i in ids if needle in i]
    def first(patterns):
        for pattern in patterns:
            for entity in ids:
                if re.search(pattern, entity, re.I): return entity
        return ''
    return {'entities': {k: v for k, v in ((f, first(p)) for f, p in mod.HINTS.items()) if v},
            'actions': {k: v for k, v in ((a, first(p)) for a, p in mod.ACTIONS.items()) if v}}

def source_list():
    return [{'id': m.NAME, 'label': m.LABEL, 'where': m.WHERE, 'fuel_type': m.FUEL, 'confirmed': bool(getattr(m, 'CONFIRMED', False)), 'suggests': sorted(m.HINTS)} for m in sorted(SOURCES.values(), key=lambda m: m.LABEL)]

class CarStore:
    """The car list, in Transport's own database (table cars). Each row is a validated car document."""
    def __init__(self, path):
        self.path = str(path)
        with self.db() as db: db.execute('CREATE TABLE IF NOT EXISTS cars (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute('PRAGMA busy_timeout=5000')
            with db: yield db
        finally: db.close()
    def list(self):
        with self.db() as db:
            return sorted((dict(json.loads(data), id=ident) for ident, data in db.execute('SELECT id,data FROM cars')), key=lambda c: c['name'].casefold())
    def save(self, doc, ident=None):
        clean = validate(doc)
        if ident is not None and not re.fullmatch(r'[a-f0-9]{32}', ident): raise Invalid('Invalid car ID.')
        with self.db() as db:
            if ident is None:
                ident = uuid.uuid4().hex
                db.execute('INSERT INTO cars(id,data) VALUES(?,?)', (ident, json.dumps(clean)))
            elif db.execute('SELECT 1 FROM cars WHERE id=?', (ident,)).fetchone():
                db.execute('UPDATE cars SET data=? WHERE id=?', (json.dumps(clean), ident))
            else: raise Invalid('Car not found.')
        return dict(clean, id=ident)
    def delete(self, ident):
        if not re.fullmatch(r'[a-f0-9]{32}', str(ident)): raise Invalid('Invalid car ID.')
        with self.db() as db: return bool(db.execute('DELETE FROM cars WHERE id=?', (ident,)).rowcount)

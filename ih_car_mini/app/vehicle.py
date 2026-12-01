"""Versioned IH vehicle contract backed by selected Home Assistant entities."""
import re
from datetime import datetime, timezone

ENTITY = re.compile(r'^[a-z_]+\.[a-z0-9_]+$')
FIELDS = ('battery','fuel','range','odometer','location','charging','lock_state','doors','windows','boot','bonnet','cable','charge_limit','time_to_full','voltage_12v','service_due','oil_level','history','tyre_fl','tyre_fr','tyre_rl','tyre_rr','image','top_image')
ACTION_FIELDS = {'lock':'lock', 'preheat':'button', 'cool':'button'}
TYPES = ('electric','petrol','diesel','hybrid','unknown')

class Invalid(ValueError): pass

def validate(doc):
    if not isinstance(doc, dict) or set(doc) - {'name','fuel_type','entities','actions','images','plate'} or not {'name','fuel_type','entities','actions'} <= set(doc): raise Invalid('Check the vehicle settings.')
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
    return {'name':name.strip(),'plate':plate.strip(),'fuel_type':fuel,'entities':clean,'actions':commands,'images':pictures}

def build(kind, config, states, now=None):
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
        if key=='location':
            lat,lon=attributes.get('latitude'),attributes.get('longitude')
            if isinstance(lat,(int,float)) and isinstance(lon,(int,float)) and -90<=lat<=90 and -180<=lon<=180: value['latitude'],value['longitude']=lat,lon
        metrics[key]=value
    for key,path in config.get('images',{}).items():
        if key not in metrics or not metrics[key].get('picture'):
            metrics[key]={'state':'available','unit':'','updated':'','picture':path}
    actions=[]
    for key,entity in config['actions'].items():
        row=index.get(entity)
        if not row or row.get('state') in (None,'unavailable'): continue
        if key=='lock':
            actions.extend([{'id':'lock','entity':entity,'domain':'lock','service':'lock'}, {'id':'unlock','entity':entity,'domain':'lock','service':'unlock'}])
        elif key in ('preheat','cool'):
            actions.append({'id':key,'entity':entity,'domain':'button','service':'press'})
    return {'version':1,'id':kind,'name':config['name'],'plate':config.get('plate',''),'fuel_type':config['fuel_type'],'metrics':metrics,'actions':actions,'updated_at':(now or datetime.now(timezone.utc)).isoformat(),'valid_for_seconds':120,'fixture':fixture}

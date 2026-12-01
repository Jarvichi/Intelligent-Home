"""Read only selected HA entities. Never report arbitrary entity attributes."""
import re

ENTITY_ID = re.compile(r'^[a-z_]+\.[a-z0-9_]+$')

def directory(ha):
    rows = ha.get('states')
    if not isinstance(rows, list): raise ValueError('Home Assistant entity list is unavailable.')
    result = []
    for row in rows:
        if not isinstance(row, dict): continue
        entity_id = row.get('entity_id')
        if not isinstance(entity_id, str) or not ENTITY_ID.fullmatch(entity_id): continue
        attributes = row.get('attributes') if isinstance(row.get('attributes'), dict) else {}
        name = attributes.get('friendly_name')
        if not isinstance(name, str) or not name.strip(): name = entity_id
        state = row.get('state')
        result.append({'id': entity_id, 'name': name[:150], 'state': str(state)[:100] if state is not None else ''})
    return sorted(result, key=lambda item: (item['name'].casefold(), item['id']))

BUS_KEYS = ('stop','usual','arrives','eta_min','vehicle','deck','note','summary','compare','rows','unknown_codes')

def read(items, ha):
    try:
        rows = ha.get('states')
        if not isinstance(rows, list): raise ValueError()
        states = {r.get('entity_id'):r for r in rows if isinstance(r,dict)}
    except Exception:
        return {'available':False,'items':[],'error':'Home Assistant is unavailable.'}
    out = []
    for item in items:
        if item['kind'] == 'rail': continue
        values = {}
        for key, entity in item['entities'].items():
            st = states.get(entity)
            if not isinstance(st,dict) or st.get('state') in (None,'unavailable','unknown'):
                values[key] = {'available':False}; continue
            a = st.get('attributes') if isinstance(st.get('attributes'),dict) else {}
            value = {'available':True,'state':str(st['state'])[:200], 'unit':str(a.get('unit_of_measurement') or '')[:24], 'updated':st.get('last_updated')}
            if item['kind'] == 'bus':
                value['details'] = {k:a[k] for k in BUS_KEYS if k in a and isinstance(a[k],(str,int,float,list,dict,bool,type(None)))}
            values[key] = value
        out.append({'id':item['id'],'kind':item['kind'],'name':item['name'],'values':values})
    return {'available':True,'items':out}

VEHICLE_FIELDS = frozenset(('battery','fuel','range','odometer','location','charging','lock_state','doors','windows','boot','bonnet','cable','charge_limit','time_to_full','voltage_12v','service_due','oil_level','history','tyre_fl','tyre_fr','tyre_rl','tyre_rr','image','top_image'))
VEHICLE_ACTIONS = {('lock','lock','lock'), ('unlock','lock','unlock'), ('preheat','button','press'), ('cool','button','press')}

def vehicles(ha):
    """Read versioned, adapter-published vehicle documents; never expose other attributes."""
    rows = ha.get('states')
    if not isinstance(rows,list): raise ValueError('Home Assistant is unavailable.')
    result = []
    seen = set()
    for row in rows:
        if not isinstance(row,dict) or row.get('state') != 'ready': continue
        attrs = row.get('attributes') if isinstance(row.get('attributes'),dict) else {}
        doc = attrs.get('ih_vehicle')
        if not isinstance(doc,dict) or type(doc.get('version')) is not int or doc.get('version') != 1: continue
        ident, name = doc.get('id'), doc.get('name')
        if not isinstance(ident,str) or not re.fullmatch(r'[a-z0-9_]{1,40}',ident) or ident in seen or row.get('entity_id') != 'sensor.ih_vehicle_'+ident: continue
        if not isinstance(name,str) or not name.strip(): continue
        source = doc.get('metrics') if isinstance(doc.get('metrics'),dict) else {}
        metrics = {}
        for key,value in source.items():
            if key not in VEHICLE_FIELDS or not isinstance(value,dict): continue
            state=value.get('state'); unit=value.get('unit'); updated=value.get('updated')
            if not isinstance(state,str): continue
            item={'state':state[:150], 'unit':unit[:20] if isinstance(unit,str) else '', 'updated':updated[:40] if isinstance(updated,str) else ''}
            if key=='history' and isinstance(value.get('rows'),list):
                allowed=('t','date','p','label','kwh','litres','cost','cost_gbp','off','dur','odometer','full')
                item['rows']=[{k:(v[:150] if isinstance(v,str) else v) for k,v in entry.items() if k in allowed and isinstance(v,(str,int,float,bool))} for entry in value['rows'][:50] if isinstance(entry,dict)]
            picture=value.get('picture')
            if key in ('image','top_image') and isinstance(picture,str) and (picture.startswith('/local/') or picture.startswith('/api/image_proxy/')): item['picture']=picture[:2048]
            lat,lon=value.get('latitude'),value.get('longitude')
            if key=='location' and isinstance(lat,(int,float)) and isinstance(lon,(int,float)) and -90<=lat<=90 and -180<=lon<=180: item.update(latitude=lat,longitude=lon)
            metrics[key]=item
        actions=[]
        for action in doc.get('actions',[]) if isinstance(doc.get('actions'),list) else []:
            if not isinstance(action,dict): continue
            action_id,domain,service,entity=action.get('id'),action.get('domain'),action.get('service'),action.get('entity')
            if not all(isinstance(x,str) for x in (action_id,domain,service)) or (action_id,domain,service) not in VEHICLE_ACTIONS or not isinstance(entity,str) or not ENTITY_ID.fullmatch(entity) or not entity.startswith(domain+'.'): continue
            actions.append({'id':action_id,'domain':domain,'service':service,'entity':entity})
        fuel=doc.get('fuel_type'); updated=doc.get('updated_at')
        ttl=doc.get('valid_for_seconds'); ttl=max(30,min(86400,ttl)) if type(ttl) is int else 1800
        plate=doc.get('plate'); plate=plate.strip()[:24] if isinstance(plate,str) and not any(ord(c)<32 for c in plate) else ''
        result.append({'id':ident,'name':name.strip()[:80], 'plate':plate, 'fuel_type':fuel if fuel in ('electric','petrol','diesel','hybrid','unknown') else 'unknown', 'metrics':metrics,'actions':actions,'updated_at':updated[:40] if isinstance(updated,str) else '', 'valid_for_seconds':ttl, 'fixture':doc.get('fixture') is True})
        seen.add(ident)
    return sorted(result,key=lambda item:item['name'].casefold())

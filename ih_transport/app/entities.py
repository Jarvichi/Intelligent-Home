"""Read only selected HA entities. Never report arbitrary entity attributes."""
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

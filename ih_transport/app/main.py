"""IH Transport: admin ingress, private read-only API and isolated bus/rail services."""
import hmac
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import parse_qs, urlparse

import brokerlookup
import bus
import busplan
import buswindows
import cars
import datahub
import entities
import flightdate
import fuel
import maptiles
import rail
import store
from ihlib import ha as ha_lib, state as state_lib

ROOT = Path(__file__).parent / 'ui'
ASSETS = {'/':('index.html','text/html'),'/ih-ui.css':('ih-ui.css','text/css'),'/ih-ui.js':('ih-ui.js','text/javascript'),'/ih-patterns.css':('ih-patterns.css','text/css'),'/ih-elements.js':('ih-elements.js','text/javascript'),'/ih-elements.css':('ih-elements.css','text/css'),'/ih-entity-picker.js':('ih-entity-picker.js','text/javascript'),'/ih-entity-picker.css':('ih-entity-picker.css','text/css'),'/ui.css':('ui.css','text/css'),'/ui.js':('ui.js','text/javascript'),'/cars-dashboard.js':('cars-dashboard.js','text/javascript'),'/vehicle-panel.js':('vehicle-panel.js','text/javascript'),'/car-settings.js':('car-settings.js','text/javascript'),'/bus-dashboard.js':('bus-dashboard.js','text/javascript'),'/flight-date.js':('flight-date.js','text/javascript'),'/flight-schedule.js':('flight-schedule.js','text/javascript'),'/ui.json':('ui.json','application/json')}
PEER = '172.30.32.2'
BUS_FIELDS = ('operator_ref','line_ref','sweep_stop','promise_stop','direction','morning_entity','publish_entity','promise_entity','schedule_entity')

class Services:
    def __init__(self, root, opts, ha=None, rail_opener=None, jobs_opener=None):
        self.root, self.opts = Path(root), opts
        self.root.mkdir(parents=True,exist_ok=True)
        self.tiles = maptiles.Tiles(self.root, str(opts.get('map_tile_url') or ''))
        self.ha = ha or ha_lib.HA()
        self.store = store.Store(self.root / 'transport.sqlite')
        self.cars = cars.CarStore(self.root / 'transport.sqlite')
        self.rail = rail.Rail(self.root / 'transport.sqlite', opener=rail_opener)
        self.history_cache={}
        self.hub = datahub.Hub(opts.get('data_url'), opts.get('data_token'))   # car state from ih_data when both options are set
        self.bus = bus.Bus(self.root, opts, self.ha, opener=jobs_opener)
        self.windows = buswindows.BusWindows(self.root / 'transport.sqlite')
        self.windows_lock = threading.Lock(); self.windows_note = ''; self.windows_synced = False
        self.fuel = fuel.FuelLog(self.root, legacy_dir=str(self.bus.folder))   # shares the add-on database /data/ih.db with the bus deck answers
    def departures(self, station, destination=''):
        """Train departures, only from the ih_data hub (it holds the Realtime Trains token). Raises ValueError for bad codes, rail.RailError when the hub is not set or cannot answer."""
        station, destination = str(station or '').strip().upper(), str(destination or '').strip().upper()
        if not rail.CODE.fullmatch(station) or destination and not rail.CODE.fullmatch(destination):
            raise ValueError('Enter valid station codes.')
        if not self.hub.enabled:
            raise rail.RailError('Train departures need the ih_data hub. Set data_url and data_token in the add-on settings.')
        answer = self.hub.rail(station, destination)
        if answer is None:
            raise rail.RailError('The train service (ih_data hub) is not answering. Try again later.')
        return answer
    def flight_status(self, callsign, date='', now=None):
        """One flight from the ih_data hub. Returns {configured, available, flight, schedule, schedule_available, date, phase, days_until}:
        `flight` is the OpenSky live position (asked only on the flight day and the day after, or with no date; `available` says whether it answered), `schedule` is the scheduled
        times, terminal, gate and status (asked as soon as a date is set, up to the day after the flight, see flightdate.windows; `schedule_available` says whether it answered).
        `configured` false = the hub is not set here. Past flights and flights not yet in a window cause no hub call."""
        phase, days = flightdate.phase(date, now)
        win = flightdate.windows(date, now)
        configured = self.hub.enabled
        flight = self.hub.flight(callsign) if configured and win['live'] else None
        schedule = self.hub.flight_schedule(callsign, date) if configured and win['schedule'] else None
        return {'configured': configured, 'available': flight is not None, 'flight': flight, 'schedule': schedule, 'schedule_available': schedule is not None,
                'date': date or '', 'phase': phase, 'days_until': days}
    def flights(self, now=None):
        """Saved flights that have a callsign, each with its date, phase and live status (the hub caches per callsign for 30 s, so repeated calls do not repeat requests)."""
        out = []
        for item in self.store.list():
            if item['kind'] != 'flight' or not item.get('callsign'): continue
            out.append(dict(id=item['id'], name=item['name'], callsign=item['callsign'], **self.flight_status(item['callsign'], item.get('date', ''), now)))
        return {'configured': self.hub.enabled, 'flights': out}
    def overview(self):
        items=self.store.list()
        result=entities.read(items,self.ha)
        result['rail_routes']=[{'id':i['id'],'name':i['name'],'origin':i['entities']['origin'],'destination':i['entities'].get('destination','')} for i in items if i['kind']=='rail']
        result['bus']={'state':self.bus.last.get('state','disabled'),'reason':self.bus.last.get('reason','')}
        result['rail_configured']=self.hub.enabled
        return result
    def car_history(self, ident, hours=48):
        """Read-only: the last `hours` of the car's battery (or fuel) level for the graph, cached for 10 minutes. Returns {points, limit, hours}."""
        hours=max(1,min(168,int(hours)))
        key=(ident,hours); hit=self.history_cache.get(key)
        if hit and time.time()-hit[0]<600: return hit[1]
        car=next((c for c in self.cars.list() if c['id']==ident and c.get('enabled',True)),None)
        if not car: raise ValueError('Car not found.')
        entity=cars.history_entity(car)
        points=[]
        if entity:
            end=datetime.now(timezone.utc); span=hours
            while True:
                start=end-timedelta(hours=span)
                path='history/period/%s?end_time=%s&filter_entity_id=%s&minimal_response&no_attributes'%(start.strftime('%Y-%m-%dT%H:%M:%SZ'),end.strftime('%Y-%m-%dT%H:%M:%SZ'),entity)
                rows=(self.ha.get(path,60) or [[]])[0]
                points=cars.history_points(rows,int(start.timestamp()*1000),int(end.timestamp()*1000))
                if len(points)==1: points.append([int(end.timestamp()*1000),points[0][1]])   # unchanged sensor: flat line to now
                if len(points)>=2 or span<=6: break
                span=max(6,span//2)   # a young recorder can return nothing for a long window: retry shorter
        limit=None
        limit_entity=car['entities'].get('charge_limit')
        if limit_entity:
            try: limit=float(next((r.get('state') for r in (self.ha.get('states') or []) if r.get('entity_id')==limit_entity),None))
            except (TypeError,ValueError): limit=None
        result={'points':points[-400:],'limit':limit,'hours':hours}
        self.history_cache[key]=(time.time(),result)
        return result
    def car_fuel(self, ident):
        if not any(c['id']==ident for c in self.cars.list()): raise ValueError('Car not found.')
        return self.fuel.stats(ident)
    def bus_settings(self):
        settings=self.bus.settings()
        return {k:settings.get(k,'') for k in BUS_FIELDS}
    def bus_page(self):
        """Read-only: the four entities bus_watch publishes (morning, home, promise, schedule) for the native Buses tab. A missing entity gives state None."""
        settings=self.bus.settings(); page={}
        for key,field in (('morning','morning_entity'),('home','publish_entity'),('promise','promise_entity'),('schedule','schedule_entity')):
            entity=str(settings.get(field) or '').strip(); item={'entity':entity,'state':None,'attributes':{}}
            if entity:
                try:
                    row=self.ha.get('states/'+entity) or {}
                    item['state']=row.get('state'); item['attributes']=row.get('attributes') or {}
                except Exception: pass
            page[key]=item
        return page
    def bus_watch_state(self):
        """Read-only: the saved watches, the stops they can use and the settings entities (for the Watches form)."""
        cfg=self.bus.config()
        return {'watches':busplan.watches(cfg),'stops':busplan.stop_options(cfg),'days':[[d,busplan.DAY_LABELS[d]] for d in busplan.DAYS]}
    def save_bus_watch(self, value, ident=None):
        self.bus.save_local(busplan.apply_watch(self.bus.config(),value,ident))
        return self.bus_watch_state()
    def delete_bus_watch(self, ident):
        self.bus.save_local(busplan.delete_watch(self.bus.config(),ident))
        return self.bus_watch_state()
    def windows_state(self):
        return {'rows':self.windows.list(),'days':[[d,busplan.DAY_LABELS[d]] for d in buswindows.DAYS],'stops':busplan.stop_options(self.bus.config()),'hub':self.hub.enabled,'note':self.windows_note,'synced':self.windows_synced}
    def windows_sync(self):
        """Start-up (and retry from the page): first time, seed the rows from the hub's current lines; afterwards re-send the stored list so the hub and this add-on agree. Never raises; the outcome is in `windows_note`."""
        with self.windows_lock:
            if not self.hub.enabled:
                self.windows_note='The ih_data hub is not set (data_url and data_token in the Transport settings): bus windows are kept here but not sent.'; self.windows_synced=False; return
            if not self.windows.seeded():
                got,why=self.hub.windows_get()
                if got is None: self.windows_note=why; self.windows_synced=False; return
                rows=[buswindows.parse_line(x) for x in got['windows']]
                if any(r is None for r in rows): self.windows_note='The hub holds a bus window line this page cannot show, so nothing was copied. Fix it in ih_data.'; self.windows_synced=False; return
                self.windows.replace(rows); self.windows_note='Copied %d bus window line(s) from the ih_data hub (%s).'%(len(rows),got['source'] or 'unknown source'); self.windows_synced=True; return
            try: self.hub.windows_put(self.windows.lines()); self.windows_note=''; self.windows_synced=True
            except buswindows.Invalid as e: self.windows_note=str(e); self.windows_synced=False
    def windows_change(self, op, row=None, ident=None):
        with self.windows_lock:
            if not self.windows.seeded(): raise buswindows.Invalid('Bus windows are not loaded yet: '+(self.windows_note or 'try again in a moment.'))
            rows=self.windows.proposed(op,row,ident)
            self.hub.windows_put(self.windows.lines(rows))   # raises when the hub says no: nothing is stored
            self.windows.replace(rows); self.windows_note=''; self.windows_synced=True
        return self.windows_state()
    def bus_lookup(self, stop='', route='', journey='', now=None):
        """Read-only: usual buses from the saved schedule (else the published schedule sensor) and, when the ih_data hub answers, live buses on the line. Never calls BODS itself."""
        cfg=self.bus.config(); settings=self.bus.settings(); now=now or datetime.now(ZoneInfo(str(self.opts.get('timezone') or 'Europe/London')))
        fallback=[]
        if not busplan.rule_rows(cfg):
            try: fallback=busplan.entity_rows({'attributes':(self.ha.get('states/'+settings['schedule_entity']) or {}).get('attributes') or {}})
            except Exception: fallback=[]
        rows=busplan.rule_rows(cfg,fallback)
        names=sorted({(r['stop'] if 'stop' in r else r['stop_name'],r['stop_name']) for r in rows})
        stops=[{'key':k,'name':n} for k,n in names]
        stop_row=next((r for r in rows if stop and (r.get('stop')==stop or r['stop_name']==stop)),None)
        out={'stops':stops,'next':busplan.next_buses(rows,now,stop,journey,8,cfg.get('closed') or []),'live':None,'live_note':''}
        line=re.sub(r'[^A-Za-z0-9]','',str(route or settings.get('line_ref') or ''))[:12]
        if not self.hub.enabled: out['live_note']='Live buses need the ih_data hub (data_url and data_token in the Transport settings).'
        elif not line: out['live_note']='Enter a route number to see the live buses.'
        else:
            code=''
            for leg_stops in (cfg.get('stops') or {},(cfg.get('return_leg') or {}).get('stops') or {}):
                for k,v in leg_stops.items():
                    if stop_row and k==stop_row.get('stop') and isinstance(v,dict): code=str(v.get('code') or '')
            out['live']=self.hub.bus(line,code)
            if out['live'] is None: out['live_note']='The ih_data hub could not give live buses (is the Bus Open Data key set there?).'
            else: out['live']['route']=line
        return out
    def save_bus_settings(self, value):
        if not isinstance(value,dict) or set(value) - set(BUS_FIELDS): raise bus.BusError('Check the bus settings.')
        if any(not isinstance(v,str) or len(v)>200 or any(ord(c)<32 for c in v) for v in value.values()): raise bus.BusError('Check the bus settings.')
        current=state_lib.Store(str(self.bus.folder)).load('transport_settings',{})
        if not isinstance(current,dict): current={}
        current.update({k:v.strip() for k,v in value.items()})
        state_lib.Store(str(self.bus.folder)).save('transport_settings',current)
        return self.bus_settings()

class Handler(BaseHTTPRequestHandler):
    timeout=20
    def reply(self, code, obj, typ='application/json; charset=utf-8'):
        data=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','private, max-age=86400' if typ=='image/png' else 'no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(data)
    def body(self, limit=65536):
        if self.headers.get('Content-Type','').split(';',1)[0].strip().lower()!='application/json': raise ValueError('Use JSON.')
        size=int(self.headers.get('Content-Length','0'))
        if not 0<size<=limit: raise ValueError('Invalid request size.')
        value=json.loads(self.rfile.read(size))
        if not isinstance(value,dict): raise ValueError('Invalid request.')
        return value
    def run(self, method):
        parsed=urlparse(self.path); path=parsed.path; admin=self.ingress
        if not self.ingress:
            if method=='GET' and path=='/healthz': return self.reply(200,{'ok':True})
            sent=self.headers.get('Authorization','').encode()
            token=self.svc.opts.get('api_token') or ''; admin_token=self.svc.opts.get('api_admin_token') or ''
            if admin_token and hmac.compare_digest(sent,('Bearer '+admin_token).encode()): admin=True
            elif not token or not hmac.compare_digest(sent,('Bearer '+token).encode()): return self.reply(401,{'error':'Unauthorised.'})
            elif method!='GET': return self.reply(405,{'error':'Read-only API.'})
        else:
            if self.client_address[0]!=self.peer: return self.reply(403,{'error':'Forbidden.'})
            if method=='GET' and path in ASSETS:
                name,kind=ASSETS[path]; return self.reply(200,(ROOT/name).read_bytes(),kind+'; charset=utf-8')
            if not path.startswith('/api/'): return self.reply(404,{'error':'Not found.'})
            path=path[4:]
        try:
            if method=='GET' and path=='/overview': return self.reply(200,self.svc.overview())
            match=re.fullmatch(r'/map/tile/(\d{1,2})/(\d{1,6})/(\d{1,6})',path)
            if match and method=='GET':
                if not self.svc.opts.get('map_enabled',True): return self.reply(404,{'error':'Map is off.'})
                data=self.svc.tiles.get(int(match.group(1)),int(match.group(2)),int(match.group(3)))
                if data is None: return self.reply(503,{'error':'Map tile unavailable.'})
                return self.reply(200,data,'image/png')
            if method=='GET' and path=='/cars': return self.reply(200,{'cars':cars.build_all(self.svc.cars.list(),self.svc.ha.get('states') or [],hub=self.svc.hub)})
            match=re.fullmatch(r'/cars/([a-f0-9]{32})/history',path)
            if match and method=='GET':
                query=parse_qs(parsed.query); return self.reply(200,self.svc.car_history(match.group(1),int((query.get('hours') or ['48'])[0])))
            match=re.fullmatch(r'/cars/([a-f0-9]{32})/fuel',path)
            if match and method=='GET': return self.reply(200,self.svc.car_fuel(match.group(1)))
            if match and admin and method=='POST':
                self.svc.car_fuel(match.group(1)); self.svc.fuel.add(match.group(1),self.body()); return self.reply(201,self.svc.car_fuel(match.group(1)))
            match=re.fullmatch(r'/cars/([a-f0-9]{32})/fuel/(\d{1,12})',path)
            if match and admin and method=='DELETE':
                self.svc.car_fuel(match.group(1)); return self.reply(200,{'removed':self.svc.fuel.delete(match.group(1),match.group(2))})
            match=re.fullmatch(r'/cars/([a-f0-9]{32})/fuel/import',path)
            if match and admin and method=='POST':
                self.svc.car_fuel(match.group(1)); return self.reply(200,self.svc.fuel.import_rows(match.group(1),self.body(512*1024).get('rows')))
            if method=='GET' and path=='/cars/config' and admin: return self.reply(200,{'cars':self.svc.cars.list(),'sources':cars.source_list()})
            if method=='GET' and path=='/cars/suggest' and admin:
                query=parse_qs(parsed.query); return self.reply(200,cars.suggest((query.get('source') or [''])[0],self.svc.ha.get('states') or [],(query.get('contains') or [''])[0]))
            if method=='GET' and path=='/cars/leases' and admin: return self.reply(200,{'leases':cars.lease_rows(self.svc.ha.get('states') or [])})
            if method=='POST' and path=='/cars/config' and admin: return self.reply(201,self.svc.cars.save(self.body()))
            match=re.fullmatch(r'/cars/config/([a-f0-9]{32})',path)
            if match and admin and method=='PUT': return self.reply(200,self.svc.cars.save(self.body(),match.group(1)))
            if match and admin and method=='DELETE': return self.reply(200,{'removed':self.svc.cars.delete(match.group(1))})
            if method=='GET' and path=='/entities' and admin: return self.reply(200,{'entities':entities.directory(self.svc.ha)})
            if method=='GET' and path=='/items': return self.reply(200,{'items':self.svc.store.list()})
            if method=='POST' and path=='/items' and admin: return self.reply(201,self.svc.store.save(self.body()))
            match=re.fullmatch(r'/items/([a-f0-9]{32})',path)
            if match and admin and method=='PUT': return self.reply(200,self.svc.store.save(self.body(),match.group(1)))
            if match and admin and method=='DELETE': return self.reply(200,{'removed':self.svc.store.delete(match.group(1))})
            if method=='GET' and path=='/flights': return self.reply(200,self.svc.flights())
            if method=='GET' and path=='/flights/status':
                query=parse_qs(parsed.query); code=re.sub(r'[\s-]+','',(query.get('callsign') or [''])[0]).upper()
                if not re.fullmatch(r'[A-Z0-9]{3,8}',code): raise ValueError('Enter a callsign such as BAW123 or a flight number such as BA123.')
                try: day=store.Store.date((query.get('date') or [''])[0])
                except store.Invalid as e: raise ValueError(str(e))
                return self.reply(200,self.svc.flight_status(code,day))
            if method=='GET' and path=='/rail/stations': return self.reply(200,self.svc.rail.stations())
            if method=='GET' and path=='/rail/departures':
                query=parse_qs(parsed.query); return self.reply(200,self.svc.departures((query.get('from') or [''])[0],(query.get('to') or [''])[0]))
            if method=='GET' and path=='/bus/settings' and admin: return self.reply(200,self.svc.bus_settings())
            if method=='GET' and path=='/bus/page' and admin: return self.reply(200,self.svc.bus_page())
            if method=='GET' and path=='/bus/watch' and admin: return self.reply(200,self.svc.bus_watch_state())
            if method=='POST' and path=='/bus/watch' and admin: return self.reply(201,self.svc.save_bus_watch(self.body()))
            match=re.fullmatch(r'/bus/watch/([a-f0-9]{16})',path)
            if match and admin and method=='PUT': return self.reply(200,self.svc.save_bus_watch(self.body(),match.group(1)))
            if match and admin and method=='DELETE': return self.reply(200,self.svc.delete_bus_watch(match.group(1)))
            if method=='GET' and path=='/bus/windows' and admin:
                if not self.svc.windows_synced: self.svc.windows_sync()
                return self.reply(200,self.svc.windows_state())
            if method=='POST' and path=='/bus/windows' and admin: return self.reply(201,self.svc.windows_change('add',self.body()))
            match=re.fullmatch(r'/bus/windows/([a-f0-9]{32})',path)
            if match and admin and method=='PUT': return self.reply(200,self.svc.windows_change('edit',self.body(),match.group(1)))
            if match and admin and method=='DELETE': return self.reply(200,self.svc.windows_change('delete',None,match.group(1)))
            if method=='GET' and path=='/bus/lookup' and admin:
                q=parse_qs(parsed.query); g=lambda k:(q.get(k) or [''])[0][:80]
                return self.reply(200,self.svc.bus_lookup(g('stop'),g('route'),g('journey') if g('journey') in busplan.JOURNEYS else ''))
            if method=='PUT' and path=='/bus/settings' and admin: return self.reply(200,self.svc.save_bus_settings(self.body()))
            if method=='POST' and path=='/bus/import' and admin: return self.reply(200,self.svc.bus.migrate(self.body().get('settings',{})))
            if path=='/bus/types' and admin:
                if self.svc.opts.get('bus_mode','disabled') in ('disabled','preview'):
                    if method=='GET':
                        data=json.loads(self.svc.bus._get('/plugin/bus_watch/overrides',True,max_bytes=1024*1024));return self.reply(200,data)
                    if method=='POST': return self.reply(200,self.svc.bus.set_job_override(self.body()))
                if method in ('GET','POST'):
                    with self.svc.bus.lock:
                        code,value=bus.bus_watch.http_overrides(str(self.svc.bus.folder),method,self.body() if method=='POST' else None)
                    return self.reply(code,value)
            return self.reply(404,{'error':'Not found.'})
        except buswindows.HubRefused as e:
            return self.reply(400,{'error':str(e),'bad':e.bad})
        except (ValueError,busplan.Invalid,store.Invalid,cars.Invalid,fuel.Invalid,rail.RailError,bus.BusError) as e:
            return self.reply(400,{'error':str(e)})
        except Exception:
            return self.reply(503,{'error':'Transport data is temporarily unavailable.'})
    def do_GET(self): self.run('GET')
    def do_POST(self): self.run('POST')
    def do_PUT(self): self.run('PUT')
    def do_DELETE(self): self.run('DELETE')
    def log_message(self,*args): pass

def make_handler(svc, ingress=False, peer=PEER):
    class H(Handler): pass
    H.svc,H.ingress,H.peer=svc,ingress,peer
    return H

def main():
    root=Path(os.environ.get('IHT_DATA','/data'))
    try:
        opts=json.loads((root/'options.json').read_text())
        if not isinstance(opts,dict): opts={}
    except (OSError,ValueError): opts={}
    link=brokerlookup.Lookup(opts,lambda line: print(line,flush=True))
    link.refresh()   # updates opts in place before anything is built: broker first, own options as fallback
    svc=Services(root,opts)
    if link.configured: threading.Thread(target=link.follow,daemon=True,name='broker').start()
    threading.Thread(target=svc.windows_sync,daemon=True,name='bus-windows').start()
    threading.Thread(target=svc.bus.loop,daemon=True,name='bus').start()
    threading.Thread(target=ThreadingHTTPServer(('0.0.0.0',8865),make_handler(svc,True)).serve_forever,daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0',8864),make_handler(svc)).serve_forever()

if __name__=='__main__': main()

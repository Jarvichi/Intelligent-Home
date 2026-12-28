"""Admin ingress plus a separate read-only bearer API for display adapters."""
import hmac
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import profiles
import messages
import dishwasher
import collection_tasks
import free_power
import robot_tasks
import health_tasks
import registry_snapshot
import battery_tasks
import household_tasks
import alerts
import bus_alert
import dashboard_gen
import last_good
from urllib.parse import parse_qs

ROOT = Path(__file__).parent / 'ui'
ASSETS = {'/': ('index.html','text/html'), '/ih-ui.css': ('ih-ui.css','text/css'), '/ih-ui.js': ('ih-ui.js','text/javascript'), '/ih-elements.js': ('ih-elements.js','text/javascript'), '/ih-elements.css': ('ih-elements.css','text/css'), '/ui.css': ('ui.css','text/css'), '/ui.js': ('ui.js','text/javascript'), '/ui.json': ('ui.json','application/json'), '/dashgen.js': ('dashgen.js','text/javascript')}
PEER = '172.30.32.2'

def make_handler(db_path, token, ingress=False, peer=PEER, message_feed=None, task_feed=None, alert_feed=None, dashgen=None, status_feed=None):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, data, kind='application/json'):
            body = data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
            self.send_response(status); self.send_header('Content-Type',kind+'; charset=utf-8'); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(body)
        def run(self, method):
            path=urlparse(self.path).path
            if ingress:
                if self.client_address[0] != peer: return self.reply(403,{'error':'Forbidden.'})
                if method=='GET' and path in ASSETS:
                    filename,kind=ASSETS[path]
                    return self.reply(200,(ROOT/filename).read_bytes(),kind)
                if not path.startswith('/api/'): return self.reply(404,{'error':'Not found.'})
                path=path[4:]
            else:
                if path=='/healthz' and method=='GET': return self.reply(200,{'ok':True})
                if not token or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+token): return self.reply(401,{'error':'Unauthorised.'})
                if method!='GET': return self.reply(405,{'error':'Read-only API.'})
            if ingress and path.startswith('/dashgen/'):
                if not dashgen: return self.reply(503,{'error':'Dashboard generators unavailable.'})
                if method=='GET' and path=='/dashgen/config':
                    value=dashgen.read(); return self.reply(200,{'configured':value is not None,'config':value})
                if method=='POST' and path=='/dashgen/import':
                    try:
                        if self.headers.get('Content-Type','').split(';',1)[0].strip().lower()!='application/json': raise ValueError()
                        n=int(self.headers.get('Content-Length','0'))
                        if not 0<n<=dashboard_gen.MAX_BYTES: raise ValueError()
                        value=json.loads(self.rfile.read(n)); dashgen.save(value)
                        return self.reply(200,{'ok':True,'views':dashboard_gen.paths(value)})
                    except (OSError,ValueError,TypeError,UnicodeError): return self.reply(400,{'error':'Invalid dashboard config.'})
                if method=='GET' and path in ('/dashgen/status','/dashgen/preview','/dashgen/assets'):
                    value=dashgen.read()
                    if value is None: return self.reply(404,{'error':'No dashboard config imported.'})
                    if path.endswith('status'): return self.reply(200,{'ok':True,'views':dashboard_gen.paths(value)})
                    name=(parse_qs(urlparse(self.path).query).get('name') or [''])[0]
                    try: return self.reply(200,(dashboard_gen.assets if path.endswith('assets') else dashboard_gen.build)(value,name))
                    except ValueError: return self.reply(404,{'error':'Unknown generator.'})
                return self.reply(404,{'error':'Not found.'})
            body=None
            if method in ('POST','PUT','DELETE'):
                try:
                    if self.headers.get('Content-Type','').split(';',1)[0].strip().lower()!='application/json': raise ValueError()
                    n=int(self.headers.get('Content-Length','0'))
                    if not 0<n<=16384: raise ValueError()
                    body=json.loads(self.rfile.read(n))
                    if not isinstance(body,dict): raise ValueError()
                except (ValueError,UnicodeError): return self.reply(400,{'error':'Invalid request.'})
            if path=='/v1/message-tasks' and method=='GET':return self.reply(200,message_feed.read() if message_feed else {'configured':False,'complete':True,'items':[]})
            if path=='/v1/tasks' and method=='GET':return self.reply(200,task_feed.read() if task_feed else {'configured':False,'complete':True,'items':[]})
            if path=='/v1/status' and method=='GET':return self.reply(200,status_feed() if status_feed else {})
            if path=='/v1/alerts' and method=='GET':return self.reply(200,alert_feed.read() if alert_feed else {'configured':False,'complete':False,'alerts':[]})
            db=profiles.connect(db_path)
            try:
                if path=='/v1/profiles' and method=='GET': return self.reply(200,{'profiles':profiles.listing(db)})
                if path=='/v1/profiles' and method=='POST' and ingress: return self.reply(201,profiles.create(db,body))
                if path.startswith('/v1/profiles/'):
                    ident=path[len('/v1/profiles/'):]
                    if method=='GET': return self.reply(200,profiles.get(db,ident))
                    if method=='PUT' and ingress:
                        if set(body)!={'profile','revision'}: raise profiles.Invalid('Invalid request.')
                        return self.reply(200,profiles.update(db,ident,body['profile'],body['revision']))
                    if method=='DELETE' and ingress:
                        if set(body)!={'revision'}: raise profiles.Invalid('Invalid request.')
                        profiles.delete(db,ident,body['revision']); return self.reply(200,{'ok':True})
                return self.reply(404,{'error':'Not found.'})
            except profiles.Missing: return self.reply(404,{'error':'Not found.'})
            except profiles.Conflict as e: return self.reply(409,{'error':str(e)})
            except profiles.Invalid as e: return self.reply(400,{'error':str(e)})
            finally: db.close()
        def do_GET(self): self.run('GET')
        def do_POST(self): self.run('POST')
        def do_PUT(self): self.run('PUT')
        def do_DELETE(self): self.run('DELETE')
        def log_message(self,*args): pass
    return Handler

def main():
    data=Path(os.environ.get('IHA_DATA','/data')); data.mkdir(parents=True,exist_ok=True)
    try: opts=json.loads((data/'options.json').read_text())
    except (OSError,ValueError): opts={}
    db_path=str(data/'displays.db'); db=profiles.connect(db_path); db.close()
    feed=messages.Messages(opts.get('message_entities',[]),os.environ.get('SUPERVISOR_TOKEN',''))
    dish=dishwasher.Dishwasher(opts.get('dishwasher_pending_entity',''),opts.get('dishwasher_finished_entity',''),os.environ.get('SUPERVISOR_TOKEN',''))
    bins=collection_tasks.Collections(opts.get('collection_sources',[]),opts.get('collection_calendar',''),dish._get,cache=last_good.open_cache(str(data/'ih.db')),seed=opts.get('collection_seed',[]))
    power=free_power.FreePower(opts.get('free_power_event',''),dish._get)
    robots=robot_tasks.Robots(opts.get('robots',[]),opts.get('robot_weather_entity',''),opts.get('robot_forecast_entity',''),opts.get('robot_recent_rain_entity',''),opts.get('robot_mower_stored_entity',''),dish._get,forecast_fallback=opts.get('robot_forecast_fallback_entity',''))
    health=health_tasks.Health({key:opts.get('health_'+key+'_entity','') for key in health_tasks.FIELDS},opts.get('health_display_name','Display'),dish._get)
    snapshots=registry_snapshot.Snapshot(os.environ.get('SUPERVISOR_TOKEN',''))
    battery=battery_tasks.BatteryMaintenance(opts,snapshots.read)
    energy=household_tasks.EnergyReminders(opts.get('booking_status_entity',''),opts.get('wheel_result_entity',''),opts.get('oven_clean_entity',''),opts.get('free_power_event',''),dish._get,provider=opts.get('energy_provider_name','Energy'))
    tomorrow=household_tasks.Tomorrow(opts.get('tomorrow_event_entity',''),dish._get)
    tasks=dishwasher.Combined(feed,dish,power,energy,robots,health,battery,tomorrow,bins,groups=('message','task','task','task','task','task','task','task','collection'))
    warning=alerts.Alerts(opts.get('alerts_enabled',False),opts.get('alert_smoke_entities',[]),opts.get('alert_co_entity',''),opts.get('robots',[]),opts.get('robot_mower_stored_entity',''),opts.get('alert_saving_calendar',''),opts.get('free_power_event',''),opts.get('alert_dismissed_entity',''),dish._get,bus=bus_alert.Bus(opts.get('alert_bus_url',''),opts.get('alert_bus_token',''),opts.get('alert_bus_route',''),opts.get('alert_bus_stops',[])))
    dashgen=dashboard_gen.DashboardConfig(data/'dashboard-gen-config.json')
    ingress=ThreadingHTTPServer(('0.0.0.0',8827),make_handler(db_path,opts.get('api_token') or '',True,message_feed=feed,task_feed=tasks,alert_feed=warning,dashgen=dashgen,status_feed=lambda:{'collections':bins.status()}))
    threading.Thread(target=ingress.serve_forever,daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0',8805),make_handler(db_path,opts.get('api_token') or '',message_feed=feed,task_feed=tasks,alert_feed=warning,status_feed=lambda:{'collections':bins.status()})).serve_forever()

if __name__=='__main__': main()

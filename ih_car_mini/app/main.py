"""Home Assistant-backed vehicle adapter; UI is restricted to HA ingress."""
import json, os, re, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from ihlib.ha import HA
import vehicle

ROOT=Path(__file__).parent/'ui'; DATA=Path(os.environ.get('IH_VEHICLE_DATA','/data')); KIND=os.environ.get('IH_VEHICLE_KIND','vehicle')
ASSETS={'/':('index.html','text/html'),'/ui.js':('ui.js','text/javascript'),'/ui.css':('ui.css','text/css'),'/ih-ui.js':('ih-ui.js','text/javascript'),'/ih-ui.css':('ih-ui.css','text/css'),'/ih-entity-picker.js':('ih-entity-picker.js','text/javascript'),'/ih-entity-picker.css':('ih-entity-picker.css','text/css')}

class Adapter:
    def __init__(self, root, ha, kind): self.root,self.ha,self.kind=Path(root),ha,kind; self.lock=threading.Lock(); self.status={'state':'not_configured'}
    def config(self):
        try: return vehicle.validate(json.loads((self.root/'vehicle.json').read_text()))
        except (OSError,ValueError,vehicle.Invalid): return None
    def save(self, doc):
        clean=vehicle.validate(doc); self.root.mkdir(parents=True,exist_ok=True)
        with self.lock:
            path=self.root/'vehicle.json'; tmp=self.root/'vehicle.json.tmp'
            with open(tmp,'w',encoding='utf-8') as f: json.dump(clean,f); f.flush(); os.fsync(f.fileno())
            os.chmod(tmp,0o600); os.replace(tmp,path)
        return clean
    def entries(self):
        rows=self.ha.get('states'); out=[]
        if not isinstance(rows,list): raise ValueError('Home Assistant is unavailable.')
        for row in rows:
            if not isinstance(row,dict): continue
            entity=row.get('entity_id'); a=row.get('attributes') if isinstance(row.get('attributes'),dict) else {}
            if not isinstance(entity,str) or not vehicle.ENTITY.fullmatch(entity): continue
            name=a.get('friendly_name') if isinstance(a.get('friendly_name'),str) else entity
            out.append({'id':entity,'name':name[:150],'state':str(row.get('state') or '')[:100]})
        return sorted(out,key=lambda e:e['name'].casefold())
    def run_once(self):
        config=self.config()
        if not config: self.status={'state':'not_configured'}; return False
        rows=self.ha.get('states')
        if not isinstance(rows,list): raise ValueError('Home Assistant is unavailable.')
        payload=vehicle.build(self.kind,config,rows)
        self.ha.post('states/sensor.ih_vehicle_'+self.kind,{'state':'ready','attributes':{'friendly_name':config['name'],'ih_vehicle':payload}})
        self.status={'state':'ready','updated_at':payload['updated_at']}
        return True

class Handler(BaseHTTPRequestHandler):
    def respond(self,code,data,ctype='application/json'):
        payload=data if isinstance(data,bytes) else json.dumps(data).encode();self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(payload)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload)
    def do_GET(self):
        if self.client_address[0]!='172.30.32.2': return self.respond(403,{'error':'Forbidden.'})
        path=self.path.split('?',1)[0]
        if path in ASSETS:
            name,ctype=ASSETS[path];return self.respond(200,(ROOT/name).read_bytes(),ctype+'; charset=utf-8')
        try:
            if path=='/api/status': return self.respond(200,self.adapter.status)
            if path=='/api/config': return self.respond(200,{'config':self.adapter.config(),'kind':self.adapter.kind})
            if path=='/api/entities': return self.respond(200,{'entities':self.adapter.entries()})
        except Exception: return self.respond(503,{'error':'Home Assistant is unavailable.'})
        return self.respond(404,{'error':'Not found.'})
    def do_PUT(self):
        if self.client_address[0]!='172.30.32.2': return self.respond(403,{'error':'Forbidden.'})
        if self.path!='/api/config': return self.respond(404,{'error':'Not found.'})
        try:
            if self.headers.get('Content-Type','').split(';')[0]!='application/json': raise ValueError()
            size=int(self.headers.get('Content-Length','0'))
            if size<1 or size>65536: raise ValueError()
            doc=self.adapter.save(json.loads(self.rfile.read(size)))
            return self.respond(200,{'config':doc})
        except vehicle.Invalid as e: return self.respond(400,{'error':str(e)})
        except (ValueError,TypeError): return self.respond(400,{'error':'Invalid settings.'})
        except OSError: return self.respond(503,{'error':'Could not save settings.'})
    def log_message(self,*args): pass

def main():
    if not re.fullmatch(r'[a-z0-9_]{1,40}',KIND): raise ValueError('Invalid adapter identity.')
    adapter=Adapter(DATA,HA(),KIND); Handler.adapter=adapter
    def loop():
        while True:
            try: adapter.run_once()
            except Exception: adapter.status={'state':'error','message':'Could not read or publish Home Assistant vehicle data.'}
            time.sleep(30)
    threading.Thread(target=loop,daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0',8811),Handler).serve_forever()
if __name__=='__main__': main()

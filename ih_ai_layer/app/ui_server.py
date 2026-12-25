"""Admin-only ingress UI and local health probe for this add-on."""
import json, os, re, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).with_name('ui'); INFO=json.loads((ROOT/'ui.json').read_text()); PEER='172.30.32.2'
ASSETS={'/':'index.html','/index.html':'index.html','/ui.css':'ui.css','/ui.js':'ui.js','/history.js':'history.js','/ih-ui.css':'ih-ui.css','/ih-ui.js':'ih-ui.js','/ih-patterns.css':'ih-patterns.css','/ih-elements.js':'ih-elements.js','/ih-elements.css':'ih-elements.css'}
import job_history
STORE=job_history.Store(os.environ.get('IHA_DATA','/data'))
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.client_address[0]!=PEER: return self.send_error(403)
  path=self.path.split('?',1)[0]
  if path=='/api/status':
   healthy=False; detail='Health check failed'
   try:
    req=urllib.request.Request('http://127.0.0.1:%d%s'%(INFO['health_port'],INFO['health_path']),headers={'Accept':'text/plain'})
    with urllib.request.urlopen(req,timeout=2) as response: healthy=200<=response.status<400; detail='Health endpoint responded'
   except Exception as e: detail=type(e).__name__
   body=json.dumps({'healthy':healthy,'detail':detail,'checked_at':time.time()}).encode(); return self.reply(200,body,'application/json; charset=utf-8')
  if path=='/api/today':
   try:
    import today
    data=today.today()
   except Exception: data=None
   if data is None: return self.send_error(404)
   return self.reply(200,json.dumps(data).encode(),'application/json; charset=utf-8')
  if path=='/api/scores':
   try:
    import scores_view
    data=scores_view.scores()
   except Exception: data=None
   if data is None: return self.send_error(404)
   return self.reply(200,json.dumps(data).encode(),'application/json; charset=utf-8')
  if path=='/api/jobs':
   q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query); f=q.get('flag',[''])[0]
   rows=STORE.list(flag=True if f=='1' else None, include_closed=q.get('closed',['1'])[0]!='0')
   return self.reply(200,json.dumps({'jobs':rows[:500]}).encode(),'application/json; charset=utf-8')
  m=re.match(r'^/api/jobs/([A-Za-z0-9_.-]{1,64})$',path)
  if m:
   d=STORE.detail(m.group(1))
   if d is None: return self.send_error(404)
   return self.reply(200,json.dumps(d).encode(),'application/json; charset=utf-8')
  if path=='/ui.json':
   body=json.dumps({k:INFO.get(k) for k in ('title','purpose','description','navigation','access')}).encode(); return self.reply(200,body,'application/json; charset=utf-8')
  name=ASSETS.get(path)
  if not name:return self.send_error(404)
  try: body=(ROOT/name).read_bytes()
  except OSError:return self.send_error(404)
  typ='text/html; charset=utf-8' if name.endswith('.html') else 'text/css; charset=utf-8' if name.endswith('.css') else 'text/javascript; charset=utf-8'
  self.reply(200,body,typ)
 def do_POST(self):
  if self.client_address[0]!=PEER: return self.send_error(403)
  m=re.match(r'^/api/jobs/([A-Za-z0-9_.-]{1,64})/(note|flag|close)$',self.path.split('?',1)[0])
  if not m: return self.send_error(404)
  n=int(self.headers.get('Content-Length') or 0)
  if n>8192: return self.send_error(413)
  try:
   obj=json.loads(self.rfile.read(n) or b'{}'); assert isinstance(obj,dict)
  except Exception: return self.send_error(400)
  jid,what=m.groups()
  kw={'note':{'note':obj.get('note') if isinstance(obj.get('note'),str) else ''},'flag':{'flagged':bool(obj.get('value'))},'close':{'closed':bool(obj.get('value',True))}}[what]
  if not STORE.update(jid,**kw): return self.send_error(404)
  self.reply(200,b'{"ok":true}','application/json; charset=utf-8')
 def reply(self,code,body,typ):
  self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
 def log_message(self,*args):pass
if __name__=='__main__': ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('IH_UI_PORT','8811'))),Handler).serve_forever()

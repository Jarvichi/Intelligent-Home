"""Admin-only ingress UI and local health probe for this add-on.
0.35.0: also a small "Message a person" box. The page talks only to this server; this server calls the add-on's own API on
127.0.0.1 with the add-on's api_token (read from its own options file, never sent to the browser)."""
import json, os, re, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import journal
ROOT=Path(__file__).with_name('ui'); INFO=json.loads((ROOT/'ui.json').read_text()); PEER='172.30.32.2'
ASSETS={'/':'index.html','/index.html':'index.html','/ui.css':'ui.css','/ui.js':'ui.js','/ih-ui.css':'ih-ui.css','/ih-ui.js':'ih-ui.js','/ih-patterns.css':'ih-patterns.css','/owner.js':'owner.js','/owner.css':'owner.css','/diary.js':'diary.js','/journal.js':'journal.js','/world.js':'world.js','/parcel.js':'parcel.js','/ih-elements.js':'ih-elements.js','/ih-elements.css':'ih-elements.css'}
BODY_MAX=20000
PICTURE_BODY_MAX=1700000   # an imported place picture, base64, on /api/world only
PARCEL_BODY_MAX=6000000    # a book and a picture, base64, on /api/parcel only
PICTURE_RE=re.compile(r'/api/picture/(own-[0-9a-f]{12}|[a-z]+(?:-[a-z]+)*)\.png')
def picture(path):
 """-> the bytes of a place picture (the game's own, or an imported one from /data), or None. The pattern allows no other file."""
 m=PICTURE_RE.fullmatch(path)
 if not m: return None
 folder=Path(os.environ.get('IHP_DATA','/data'))/'nook_places' if m[1].startswith('own-') else Path(__file__).with_name('places')
 try: return (folder/(m[1]+'.png')).read_bytes()
 except OSError: return None
def api_base(): return 'http://127.0.0.1:%d'%int(os.environ.get('IHP_PORT',INFO['health_port']))
def api_token():
 try: return str(json.loads((Path(os.environ.get('IHP_DATA','/data'))/'options.json').read_text()).get('api_token') or '')
 except (OSError,ValueError): return ''
def call(method,path,body=None):
 """-> (status, parsed json). The add-on API answers with its own status codes; a dead add-on gives 502."""
 data=None if body is None else json.dumps(body).encode()
 req=urllib.request.Request(api_base()+path,data=data,method=method,headers={'Authorization':'Bearer '+api_token(),'Content-Type':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=10) as r: return r.status,json.loads(r.read() or b'{}')
 except urllib.error.HTTPError as e:
  try: return e.code,json.loads(e.read() or b'{}')
  except ValueError: return e.code,{'ok':False,'why':'error %d'%e.code}
 except Exception: return 502,{'ok':False,'why':'the assistant service did not answer'}
def personas():
 code,j=call('GET','/status')
 if code!=200: return code,j
 return 200,{'ok':True,'personas':[{'key':k,'live':bool(v.get('live'))} for k,v in sorted((j.get('personas') or {}).items())]}
def valid_key(k): return isinstance(k,str) and 0<len(k)<=40 and all(c.isalnum() or c in '_-' for c in k)
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.client_address[0]!=PEER: return self.send_error(403)
  path,_,query=self.path.partition('?')
  if path=='/api/status':
   healthy=False; detail='Health check failed'
   try:
    req=urllib.request.Request('http://127.0.0.1:%d%s'%(INFO['health_port'],INFO['health_path']),headers={'Accept':'text/plain'})
    with urllib.request.urlopen(req,timeout=2) as response: healthy=200<=response.status<400; detail='Health endpoint responded'
   except Exception as e: detail=type(e).__name__
   body=json.dumps({'healthy':healthy,'detail':detail,'checked_at':time.time()}).encode(); return self.reply(200,body,'application/json; charset=utf-8')
  if path=='/api/personas': return self.json(*personas())
  if path=='/api/owner_messages':
   key=dict(p.partition('=')[::2] for p in query.split('&') if p).get('persona','')
   if not valid_key(key): return self.json(400,{'ok':False,'why':'persona missing'})
   return self.json(*call('GET','/persona/%s/owner_messages'%key))
  if path=='/api/diary':
   key=dict(p.partition('=')[::2] for p in query.split('&') if p).get('persona','')
   if not valid_key(key): return self.json(400,{'ok':False,'why':'persona missing'})
   return self.json(*call('GET','/persona/%s/diary?private=1&history=1'%key))
  if path=='/api/parcels': return self.json(*call('GET','/persona/clara/parcels'))
  if path=='/api/world': return self.json(*call('GET','/persona/clara/world'))   # read only; only her game has a map
  if path=='/api/journal':   # read only, and only the one journal the owner may see: the persona is fixed here, never taken from the request
   before=dict(p.partition('=')[::2] for p in query.split('&') if p).get('before','')
   return self.json(*call('GET','/persona/%s/journal?limit=200%s'%(journal.OWNER_VIEW,'&before='+before if before.isdigit() else '')))
  if path.startswith('/api/picture/'):
   body=picture(path)
   return self.reply(200,body,'image/png','private, max-age=3600') if body else self.send_error(404)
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
  path=self.path.split('?',1)[0]
  if path not in ('/api/owner_message','/api/parcel','/api/world'): return self.send_error(404)
  if not (self.headers.get('Content-Type') or '').startswith('application/json'): return self.json(415,{'ok':False,'why':'json only'})
  try: n=int(self.headers.get('Content-Length') or 0)
  except ValueError: n=-1
  if n<=0 or n>{'/api/world':PICTURE_BODY_MAX,'/api/parcel':PARCEL_BODY_MAX}.get(path,BODY_MAX): return self.json(400,{'ok':False,'why':'body too large or missing'})
  try: b=json.loads(self.rfile.read(n))
  except ValueError: return self.json(400,{'ok':False,'why':'bad json'})
  if path=='/api/parcel': return self.json(*call('POST','/persona/clara/parcels',b))   # only her world takes parcels
  if path=='/api/world': return self.json(*call('POST','/persona/clara/world',b))   # the owner's places and links on the map
  if not isinstance(b,dict) or not valid_key(b.get('persona')) or not isinstance(b.get('text'),str): return self.json(400,{'ok':False,'why':'persona and text needed'})
  self.json(*call('POST','/persona/%s/owner_message'%b['persona'],{'text':b['text']}))
 def json(self,code,obj): self.reply(code,json.dumps(obj).encode(),'application/json; charset=utf-8')
 def reply(self,code,body,typ,cache='no-store'):
  self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control',cache);self.end_headers();self.wfile.write(body)
 def log_message(self,*args):pass
if __name__=='__main__': ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('IH_UI_PORT','8811'))),Handler).serve_forever()

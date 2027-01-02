"""Admin-only ingress UI and local health probe for this add-on."""
import json, os, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).with_name('ui'); INFO=json.loads((ROOT/'ui.json').read_text()); PEER='172.30.32.2'
ASSETS={'/ih-patterns.css':'ih-patterns.css','/':'index.html','/index.html':'index.html','/batteries.css':'batteries.css','/ih-elements.js':'ih-elements.js','/ih-elements.css':'ih-elements.css','/ui.js':'ui.js','/batteries':'batteries.html','/job':'job.html','/job.html':'job.html','/job.js':'job.js','/batteries.html':'batteries.html','/batteries.js':'batteries.js','/jobs-logic.js':'jobs-logic.js','/ih-ui.css':'ih-ui.css','/ih-ui.js':'ih-ui.js', '/ih-section-tabs.js': 'ih-section-tabs.js', '/ih-section-tabs.css': 'ih-section-tabs.css'}

DATA=os.environ.get('IHJ_DATA','/data')
def trust_payload(data_dir=None):
 """AI trust test card: newest month and the score per AI, read-only from the plugin's own database. Counts and names only, never question or answer text."""
 try:
  from plugins import trust
  r=trust.status_line(os.path.join(data_dir or DATA,'trust'))
 except Exception: return {'available':False}
 rows=[{'name':str(x.get('name') or '')[:40],'test':x['test'] if isinstance(x.get('test'),(int,float)) and not isinstance(x.get('test'),bool) else None,
  'scored':x.get('scored') if isinstance(x.get('scored'),int) else 0,'unscored':x.get('unscored') if isinstance(x.get('unscored'),int) else 0,'invented':x.get('invented') is True} for x in r.get('rows') or [] if isinstance(x,dict)]
 return {'available':bool(r.get('month')),'month':str(r.get('month') or '')[:7],'dry':r.get('dry') is True,'rows':rows}
def github_payload(data_dir=None):
 """GitHub issues job card: last run and the issue-to-task map, read-only from the plugin's own folder. Numbers only."""
 try:
  from plugins import github_issues
  from ihlib import state
  folder=os.path.join(data_dir or DATA,'github_issues')
  last=state.Store(folder).load('last_run'); rows=github_issues.read_links(folder)
 except Exception: return {'available':False}
 ok=isinstance(last,dict) and last.get('at')
 out_last={'at':str(last['at'])[:25],'dry':last.get('dry') is True,'open':last.get('open') if isinstance(last.get('open'),int) else 0,
  'created':last.get('created') if isinstance(last.get('created'),int) else 0,'problems':last.get('problems') if isinstance(last.get('problems'),int) else 0} if ok else None
 return {'available':bool(ok or rows),'last':out_last,'rows':rows}
def playlists_payload(data_dir=None):
 """Apple Music card: playlists the iPhone Shortcut has sent, read-only from the plugin's own database."""
 try:
  from plugins import apple_music
  rows=apple_music.read_playlists(os.path.join(data_dir or DATA,'apple_music'))
 except Exception: return {'available':False}
 return {'available':bool(rows),'rows':[{'name':str(r['name'])[:200],'songs':int(r['songs']),'updated':float(r['updated'])} for r in rows]}
def playlist_remove(body,data_dir=None):
 """POST /api/playlist/remove {name}: delete one stored playlist and its songs. Returns (http_code, dict)."""
 name=str((body or {}).get('name') or '')[:200] if isinstance(body,dict) else ''
 if not name: return 400,{'ok':False,'error':'Bad request.'}
 try:
  from plugins import apple_music
  found=apple_music.delete_playlist(os.path.join(data_dir or DATA,'apple_music'),name)
 except Exception: return 503,{'ok':False,'error':'Could not remove the playlist.'}
 return (200,{'ok':True}) if found else (404,{'ok':False,'error':'No such playlist.'})

def playlist_queue(body,data_dir=None):
 """POST /api/playlist/queue {name, songs}: keep ONE pending list for the iPhone's second Shortcut to fetch. Returns (http_code, dict)."""
 if not isinstance(body,dict): return 400,{'ok':False,'error':'Bad request.'}
 try:
  from plugins import apple_music
  n=apple_music.queue_set(os.path.join(data_dir or DATA,'apple_music'),body.get('name'),body.get('songs'),time.time())
 except Exception: return 503,{'ok':False,'error':'Could not save the list.'}
 return (200,{'ok':True,'songs':n}) if n else (400,{'ok':False,'error':'Give a name and at least one song.'})
def plan_check_payload(data_dir=None):
 """Outside-AI plan check card: per AI and month, how many plans named something that does not exist. Counts only."""
 try:
  from plugins import plan_check
  rows=plan_check.read_matrix(os.path.join(data_dir or DATA,'plan_check'))
 except Exception: return {'available':False}
 return {'available':bool(rows),'rows':rows}
def octopus_payload(data_dir=None):
 """Octopus free-hour booking card: the last decision and the last notes. Names and statuses only (no entity ids, codes or tokens)."""
 try:
  from plugins import octopus_booking
  st=octopus_booking.read_state(os.path.join(data_dir or DATA,'octopus_booking'))
 except Exception: return {'available':False}
 last=st.get('last') or {}
 if not last: return {'available':False}
 rows=[{'id':'mode','item':'Mode','status':str(last.get('mode',''))[:10]},{'id':'tokens','item':'Tokens banked','status':str(last.get('tokens','unknown'))[:10]},
  {'id':'decision','item':'Decision','status':str(last.get('reason',''))[:160]}]
 for i,pr in enumerate(last.get('pairs') or []): rows.append({'id':'pair%d'%i,'item':'Pair %d'%(i+1),'status':str(pr.get('text',''))[:60]})
 for i,e in enumerate((st.get('log') or [])[:10]): rows.append({'id':'log%d'%i,'item':str(e.get('time',''))[:19].replace('T',' '),'status':str(e.get('text',''))[:160]})
 if st.get('last_error'): rows.append({'id':'err','item':'Last error','status':str(st['last_error'])[:160]})
 return {'available':True,'rows':rows}
def playlist_payload(name,offset=0,limit=50,data_dir=None):
 """One playlist's songs, one page at a time: title and artist, in playlist order. Read-only."""
 try:
  from plugins import apple_music
  total,tracks=apple_music.read_tracks(os.path.join(data_dir or DATA,'apple_music'),str(name)[:200],offset,limit)
 except Exception: return {'available':False}
 return {'available':total>0,'name':str(name)[:200],'songs':total,'offset':max(0,int(offset)),'tracks':[[str(t)[:300],str(a)[:300]] for t,a in tracks]}
PROPERTY_ERR={'ok':False,'error':'Property alert is not available.'}
def _prop_folder(data_dir=None): return os.path.join(data_dir or DATA,'property_alert')
def property_payload(data_dir=None):
 """GET /api/property: the property_alert saved search, pause switch and last fetched listings, read from the plugin's own database only (never calls the hub)."""
 try:
  from plugins import property_alert as pa
  snap=pa.read_snapshot(_prop_folder(data_dir))
 except Exception: return {'available':False}
 rows=[{'id':str(r.get('id') or '')[:12],'address':str(r.get('address') or '')[:160],'price':r['price'] if isinstance(r.get('price'),int) and not isinstance(r.get('price'),bool) else None,
  'price_text':str(r.get('price_text') or '')[:30],'beds':r['beds'] if isinstance(r.get('beds'),int) and not isinstance(r.get('beds'),bool) else None,'type':str(r.get('type') or '')[:40],
  'added':str(r.get('added') or '')[:10],'status':r['state'] if r.get('state') in ('new','price_cut','listed','alerted') else 'listed','url':str(r.get('url') or '')[:120],
  'source':'Zoopla' if r.get('source')=='zoopla' else 'Rightmove'} for r in snap['rows']]
 return {'available':True,'search':snap['search'],'paused':snap['paused'],'radii':list(pa.RADII),'added_choices':list(pa.ADDED_DAYS),'fetched_at':snap['fetched_at'],'cached':snap['cached'],'rows':rows}
def property_search(body,data_dir=None):
 """POST /api/property/search {area, min_price, max_price, min_beds, radius, added_days}: validate and save the search. Returns (http_code, dict). The area is never logged or echoed."""
 try:
  from plugins import property_alert as pa
  o=pa.save_search(_prop_folder(data_dir),body)
 except ValueError as e: return 400,{'ok':False,'error':str(e)[:160]}
 except Exception: return 503,PROPERTY_ERR
 return 200,{'ok':True,'search':o}
def property_pause(body,data_dir=None):
 """POST /api/property/pause {paused: true|false}. Returns (http_code, dict)."""
 v=body.get('paused') if isinstance(body,dict) else None
 if not isinstance(v,bool): return 400,{'ok':False,'error':'Bad request.'}
 try:
  from plugins import property_alert as pa
  pa.set_paused(_prop_folder(data_dir),v)
 except Exception: return 503,PROPERTY_ERR
 return 200,{'ok':True,'paused':v}
def property_refresh(body=None,data_dir=None,http=None,options=None,now=None):
 """POST /api/property/refresh: fetch the saved search once (the hub caches), store the snapshot. Sends no DMs. Returns (http_code, dict)."""
 from types import SimpleNamespace
 from datetime import datetime,timezone
 try:
  from plugins import property_alert as pa
  if not os.path.exists(os.path.join(_prop_folder(data_dir),pa.DB_NAME)) or not pa.read_search(pa.get_meta(pa._db(_prop_folder(data_dir)))):
   return 400,{'ok':False,'error':'No search saved yet. Enter the area and save to start the alert.'}
  if http is None:
   from ihlib.http import Http
   http=Http()
  if options is None:
   with open(os.environ.get('IHJ_OPTIONS','/data/options.json')) as f: options=json.load(f)
  ctx=SimpleNamespace(http=http,option=lambda n:'' if (options or {}).get(n) is None else str(options[n]),log=lambda *a:None,now=now or datetime.now(timezone.utc),
   state=SimpleNamespace(folder=_prop_folder(data_dir)),dry=False)
  ok,n=pa.refresh(ctx)
 except Exception: return 503,PROPERTY_ERR
 return (200,{'ok':True,'count':n}) if ok else (502,{'ok':False,'error':'The data hub did not give an answer. Showing the last saved results.'})
SCHEDULE_KINDS=('daily','every','service','event')
def clean_schedule(value):
 """Keep only the plain schedule fields the page shows."""
 if not isinstance(value,dict) or value.get('kind') not in SCHEDULE_KINDS: return None
 out={'kind':value['kind']}
 at=value.get('at')
 if isinstance(at,str) and len(at)<=5: out['at']=at
 for key in ('minutes','seconds'):
  n=value.get(key)
  if isinstance(n,int) and not isinstance(n,bool) and 0<n<=10**6: out[key]=n
 return out
def clean_children(value):
 """Child add-ons as /status already reports them: name, mode, running, version. Nothing else is passed on."""
 out=[]
 for key,c in (value or {}).items() if isinstance(value,dict) else []:
  if not isinstance(c,dict): continue
  seen=c.get('seen_s_ago')
  out.append({'key':str(key)[:40],'title':str(c.get('title') or '')[:80],'version':str(c.get('version') or '')[:20],
   'mode':'live' if c.get('mode')=='live' else 'dry','up':c.get('up') is True,'healthy':c.get('healthy') is True,
   'seen_s_ago':seen if isinstance(seen,(int,float)) and not isinstance(seen,bool) else None})
 return out
def plugin_live_settings(options=None):
 """{plugin name: True/False} from the add-on's own options (the Mode setting, not what is running). Names and flags only; settings text is never read out."""
 try: opts=json.load(open(options or os.environ.get('IHJ_OPTIONS','/data/options.json')))
 except Exception: return {}
 return {str(r.get('name')).strip():r.get('live') is True for r in (opts.get('plugins') or []) if isinstance(r,dict) and str(r.get('name') or '').strip()}
def jobs_payload(data,now,live_set=None):
 """Read-only job list for the page. Same rows as before, plus each job's schedule and the child add-ons."""
 rows=[]
 for kind in ('jobs','plugins'):
  for name,item in (data.get(kind) or {}).items():
   if not isinstance(item,dict): continue
   row={key:item.get(key) for key in ('mode','runs','errors','last_ok','last_run','last_run_s','next_run','last_mode','last_error','why','last_success','last_success_mode')}
   if kind=='plugins': row['live_set']=(live_set or {}).get(name)
   row.update(name=name,kind='Plugin' if kind=='plugins' else 'Built-in job',schedule=clean_schedule(item.get('schedule')))
   rows.append(row)
 return {'available':True,'checked_at':now,'jobs':rows,'children':clean_children(data.get('children'))}
STOCK_PREFIX='input_number.battery_stock_'
BATT_DUE_DAYS=21; BATT_DUE_PCT=25
def _num(v):
 try:
  n=float(v)
 except (TypeError,ValueError): return None
 return n if n==n and not isinstance(v,bool) else None
def battery_audit_rows(rows):
 """Shape sensor.battery_audit `rows` (one per battery type). Odd data gives an empty list."""
 out=[]
 for r in (rows if isinstance(rows,list) else []):
  if not isinstance(r,dict): continue
  ent=str(r.get('entity') or '')
  if not ent.startswith(STOCK_PREFIX): continue
  n=lambda k:int(_num(r.get(k)) or 0)
  out.append({'type':str(r.get('type') or '')[:20],'entity':ent[:80],'devices':n('devices'),'cells':n('cells'),'stock':n('stock'),'soon':n('soon'),'buy':n('buy'),
   'status':str(r.get('status') or '')[:12],'list':str(r.get('list') or '')[:600],'soon_list':str(r.get('soon_list') or '')[:600]})
 return out
def battery_payload(forecast,rows,mode,today,audit=None):
 """Shape sensor.battery_forecast `forecast` and sensor.battery_swap_log `rows` for the Batteries page. today = datetime.date. Missing or odd data gives empty lists, never an error."""
 from datetime import date
 out=[]
 for eid,v in (forecast.items() if isinstance(forecast,dict) else []):
  if not isinstance(v,dict): continue
  pct=_num(v.get('p')); change=str(v.get('c') or '')[:10]; empty=str(v.get('e') or '')[:10]
  try: left=(date.fromisoformat(change)-today).days
  except ValueError: change=''; left=None
  due=(left is not None and left<=BATT_DUE_DAYS) or (pct is not None and pct<=BATT_DUE_PCT)
  out.append({'id':str(eid)[:80],'name':str(v.get('n') or eid)[:80],'area':str(v.get('a') or '')[:40],'kind':str(v.get('k') or '')[:40],'type':str(v.get('b') or '')[:60],
   'pct':pct,'change':change,'empty':empty,'days_to_change':left,'due':bool(due),'blind':bool(v.get('s'))})
 out.sort(key=lambda r:(r['change']=='',r['change'],r['pct'] if r['pct'] is not None else 101,r['name'].lower()))
 log=[]
 for r in (rows if isinstance(rows,list) else []):
  t=r.get('line') if isinstance(r,dict) else r
  if isinstance(t,str) and t.strip(): log.append(t.strip()[:200])
 return {'available':True,'mode':mode if mode in ('live','dry') else 'unknown','forecast':out,'swap_log':log[-10:][::-1],'audit':battery_audit_rows(audit)}
def battery_live():
 """Read the two sensors through the add-on's HA client, and the plugin mode from the local /status."""
 from datetime import date
 from ihlib.ha import HA
 ha=HA(); fc=rows=None
 try: fc=((ha.get('states/sensor.battery_forecast') or {}).get('attributes') or {}).get('forecast')
 except Exception: pass
 try: rows=((ha.get('states/sensor.battery_swap_log') or {}).get('attributes') or {}).get('rows')
 except Exception: pass
 au=None
 try: au=((ha.get('states/sensor.battery_audit') or {}).get('attributes') or {}).get('rows')
 except Exception: pass
 mode=None
 try:
  req=urllib.request.Request('http://127.0.0.1:%d/status'%INFO['health_port'],headers={'Accept':'application/json'})
  with urllib.request.urlopen(req,timeout=3) as r: mode=(((json.loads(r.read(1024*1024)).get('plugins') or {}).get('battery_watch')) or {}).get('mode')
 except Exception: pass
 return battery_payload(fc,rows,mode,date.today(),au)
def stock_change(body,ha=None):
 """POST /api/battery/stock {type, delta}: move input_number.battery_stock_<type> by delta (an int, -50..50), never below 0 or above the helper's max. Returns (http_code, dict)."""
 import re
 t=str((body or {}).get('type') or '').lower() if isinstance(body,dict) else ''
 d=body.get('delta') if isinstance(body,dict) else None
 if not re.fullmatch(r'[a-z0-9_]{1,20}',t) or isinstance(d,bool) or not isinstance(d,int) or d==0 or abs(d)>50: return 400,{'ok':False,'error':'Bad request.'}
 ent=STOCK_PREFIX+t
 if ha is None:
  from ihlib.ha import HA
  ha=HA()
 try:
  st=ha.get('states/'+ent) or {}
  cur=_num(st.get('state')); mx=_num((st.get('attributes') or {}).get('max'))
  if cur is None: return 404,{'ok':False,'error':'Unknown stock helper.'}
  new=max(0,cur+d)
  if mx is not None: new=min(new,mx)
  ha.call_service('input_number','set_value',{'entity_id':ent,'value':new})
  return 200,{'ok':True,'type':t,'stock':int(new)}
 except Exception: return 502,{'ok':False,'error':'Home Assistant did not accept the change.'}
def run_job(body,opener=None,options=None):
 """POST /api/run {job}: run one job now through the add-on's own POST /run/<job> (files_token read here, never sent to the browser). Returns (http_code, dict)."""
 import re
 j=str((body or {}).get('job') or '') if isinstance(body,dict) else ''
 if not re.fullmatch(r'[A-Za-z0-9_\-]{1,60}',j): return 400,{'ok':False,'error':'Bad request.'}
 try:
  tok=str(json.load(open(options or os.environ.get('IHJ_OPTIONS','/data/options.json'))).get('files_token') or '').strip()
 except Exception: tok=''
 if not tok: return 503,{'ok':False,'error':'Run now is not set up (no files_token).'}
 req=urllib.request.Request('http://127.0.0.1:%d/run/%s'%(INFO['health_port'],j),data=b'{}',method='POST',headers={'Authorization':'Bearer '+tok,'Content-Type':'application/json'})
 try:
  with (opener or urllib.request.urlopen)(req,timeout=60) as r: out=json.loads(r.read(4096)); code=r.status
 except urllib.error.HTTPError as e:
  try: out=json.loads(e.read(4096)); code=e.code
  except Exception: return 502,{'ok':False,'error':'The job runner did not answer.'}
 except Exception: return 502,{'ok':False,'error':'The job runner did not answer.'}
 return code,{'ok':out.get('ok') is True,'job':j,'mode':str(out.get('mode') or '')[:20],'why':str(out.get('why') or '')[:120]}
SUP='http://supervisor'
MODE_BACKUP='mode_backup.json'
def _sup(method,path,body=None,timeout=20):
 """One Supervisor call. Only /addons/self/... is ever used: the add-on's own options and restart, no other add-on."""
 req=urllib.request.Request(SUP+path,data=json.dumps(body).encode() if body is not None else None,method=method,
  headers={'Authorization':'Bearer '+os.environ.get('SUPERVISOR_TOKEN',''),'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=timeout) as r: return json.loads(r.read(2*1024*1024) or b'{}')
def _restart_soon(sup=None):
 """Restart this add-on one second later so the answer reaches the browser first."""
 import threading
 threading.Timer(1.0,lambda:(sup or _sup)('POST','/addons/self/restart')).start()
def set_mode(body,sup=None,restart=None,data_dir=None):
 """POST /api/job-mode {name, live} or {undo:true}: change one plugin's live flag in THIS add-on's options (read the full options, change one flag, write them back), keep the old options in a private file first, then restart only this add-on. Never returns options. -> (http_code, dict)"""
 sup=sup or _sup; restart=restart or _restart_soon
 folder=data_dir or DATA; keep=os.path.join(folder,MODE_BACKUP)
 if not isinstance(body,dict): return 400,{'ok':False,'error':'Bad request.'}
 undo=body.get('undo') is True
 if not undo:
  import re
  name=str(body.get('name') or ''); live=body.get('live')
  if not re.fullmatch(r'[A-Za-z0-9_\-]{1,60}',name) or not isinstance(live,bool): return 400,{'ok':False,'error':'Bad request.'}
 try:
  if undo:
   try: old=json.load(open(keep))
   except Exception: return 404,{'ok':False,'error':'There is no earlier setting to go back to.'}
   if not isinstance(old,dict): return 404,{'ok':False,'error':'There is no earlier setting to go back to.'}
   sup('POST','/addons/self/options',{'options':old}); os.remove(keep); restart()
   return 200,{'ok':True,'undone':True}
  info=sup('GET','/addons/self/info'); opts=(info.get('data') if isinstance(info.get('data'),dict) else info).get('options')
  if not isinstance(opts,dict): return 502,{'ok':False,'error':'Could not read the add-on settings.'}
  plist=[dict(r) if isinstance(r,dict) else r for r in opts.get('plugins') or []]
  hit=[r for r in plist if isinstance(r,dict) and str(r.get('name') or '').strip()==name]
  if not hit: return 404,{'ok':False,'error':'That job has no mode setting here (only plugins can be switched).'}
  if hit[0].get('live') is live: return 200,{'ok':True,'name':name,'live':live,'changed':False}
  fd=os.open(keep,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
  with os.fdopen(fd,'w') as f: json.dump(opts,f)
  hit[0]['live']=live; new=dict(opts); new['plugins']=plist
  sup('POST','/addons/self/options',{'options':new}); restart()
 except Exception: return 502,{'ok':False,'error':'The Supervisor did not accept the change. Nothing was restarted.'}
 return 200,{'ok':True,'name':name,'live':live,'changed':True}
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
  if path=='/api/jobs':
   try:
    req=urllib.request.Request('http://127.0.0.1:%d/status'%INFO['health_port'],headers={'Accept':'application/json'})
    with urllib.request.urlopen(req,timeout=3) as response:
     raw=response.read(1024*1024+1)
    if len(raw)>1024*1024: raise ValueError('status too large')
    body=jobs_payload(json.loads(raw),time.time(),plugin_live_settings())
    return self.reply(200,json.dumps(body).encode(),'application/json; charset=utf-8')
   except Exception:
    return self.reply(503,b'{"available":false,"error":"Job results are temporarily unavailable."}','application/json; charset=utf-8')
  if path=='/api/trust':
   out=trust_payload(); return self.reply(200,json.dumps(out).encode(),'application/json; charset=utf-8')
  if path=='/api/battery':
   return self.reply(200,json.dumps(battery_live()).encode(),'application/json; charset=utf-8')
  if path=='/api/github-issues':
   out=github_payload(); return self.reply(200,json.dumps(out).encode(),'application/json; charset=utf-8')
  if path=='/api/playlist':
   from urllib.parse import urlparse,parse_qs
   q=parse_qs(urlparse(self.path).query)
   def num(k,d):
    try: return int((q.get(k) or [d])[0])
    except ValueError: return d
   out=playlist_payload((q.get('name') or [''])[0],num('offset',0),num('limit',50)); return self.reply(200,json.dumps(out).encode(),'application/json; charset=utf-8')
  if path=='/api/playlists':
   out=playlists_payload(); return self.reply(200,json.dumps(out).encode(),'application/json; charset=utf-8')
  if path=='/api/property':
   out=property_payload(); return self.reply(200,json.dumps(out).encode(),'application/json; charset=utf-8')
  if path=='/api/octopus':
   out=octopus_payload(); return self.reply(200,json.dumps(out).encode(),'application/json; charset=utf-8')
  if path=='/api/plan-check':
   out=plan_check_payload(); return self.reply(200,json.dumps(out).encode(),'application/json; charset=utf-8')
  name=ASSETS.get(path)
  if not name:return self.send_error(404)
  try: body=(ROOT/name).read_bytes()
  except OSError:return self.send_error(404)
  typ='text/html; charset=utf-8' if name.endswith('.html') else 'text/css; charset=utf-8' if name.endswith('.css') else 'text/javascript; charset=utf-8'
  self.reply(200,body,typ)
 def do_POST(self):
  if self.client_address[0]!=PEER: return self.send_error(403)
  route=self.path.split('?',1)[0]
  big={'/api/playlist/remove','/api/playlist/queue','/api/property/search','/api/property/pause','/api/property/refresh','/api/run','/api/job-mode'}
  if route!='/api/battery/stock' and route not in big: return self.send_error(404)
  try:
   n=int(self.headers.get('Content-Length') or 0)
   if n<=0 or n>(40000 if route=='/api/playlist/queue' else 4096 if route in big else 1024): raise ValueError
   body=json.loads(self.rfile.read(n))
  except Exception: return self.reply(400,b'{"ok":false,"error":"Bad request."}','application/json; charset=utf-8')
  fn={'/api/playlist/remove':playlist_remove,'/api/playlist/queue':playlist_queue,'/api/property/search':property_search,'/api/property/pause':property_pause,'/api/property/refresh':property_refresh,'/api/run':run_job,'/api/job-mode':set_mode}.get(route,stock_change)
  code,out=fn(body)
  self.reply(code,json.dumps(out).encode(),'application/json; charset=utf-8')
 def reply(self,code,body,typ):
  self.send_response(code);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
 def log_message(self,*args):pass
if __name__=='__main__': ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('IH_UI_PORT','8811'))),Handler).serve_forever()

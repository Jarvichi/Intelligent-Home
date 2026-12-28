"""Read-only administrator preview of the existing Kindle picture."""
import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse,parse_qs,urlsplit,urlunsplit
import frames
import render
import kindle_render
import kindle_html
import source_settings
import profile_client
import device_state
import cooking_client
import popup_render
import device_frames
import device_http
import device_surface
import kindle_actions
import screens_html
import template_editor
import news_client
import jobs_client
import news_pages
import news_speaker
import house_floors
import brokerlookup

ROOT=Path(__file__).parent/'ui'
PEER='172.30.32.2'
HOST_PEERS=('127.0.0.1','172.30.32.1')   # the Home Assistant host only; exact match
SCREENS=('main','dinner','home','birthdays','menu','cooking','loading','tyres','news','story')
SAMPLE_COOKING={'title':'Sample dinner','eat':'18:30','oven_target':180,'next':[{'at':'18:00','text':'Put the tray in'}],'steps':[{'at':'17:45','text':'Heat the oven','done':True},{'at':'18:00','text':'Put the tray in'}],'prep':[{'text':'Chop the onions'}]}
SAMPLE_TYRES={'fl':32,'tfl':35,'fr':33,'tfr':35,'rl':24,'trl':35,'rr':34,'trr':35}
SAMPLE_STORIES=[{'id':i,'title':'Sample headline number '+str(i),'summary':'A short sample summary of the story, shown under the headline.','source':'Sample','has_image':False,'seen':i>1} for i in range(1,8)]
ASSETS={'/':('index.html','text/html'),'/ih-ui.css':('ih-ui.css','text/css'),'/ih-ui.js':('ih-ui.js','text/javascript'),'/ih-elements.js':('ih-elements.js','text/javascript'),'/ih-elements.css':('ih-elements.css','text/css'),'/ui.css':('ui.css','text/css'),'/ui.js':('ui.js','text/javascript')}

def png(data):
    result=subprocess.run(['rsvg-convert','--format=png'],input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10,check=True)
    if len(result.stdout)>8*1024*1024 or not result.stdout.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('Invalid image')
    return grey(result.stdout)

def grey(data):
    # rsvg-convert writes an RGB PNG. The Kindle's eips reads 8-bit greyscale, so an RGB picture shows stretched to about double width (28 Nov 2026).
    try:
        from PIL import Image
        import io
        with Image.open(io.BytesIO(data)) as image:
            out=io.BytesIO();image.convert('L').save(out,'PNG',optimize=True)
        value=out.getvalue()
        return value if value.startswith(b'\x89PNG\r\n\x1a\n') else data
    except Exception:
        return data

def make_handler(store,ingress=False,peer=PEER,sources=None,snapshot=None,alerts=None,png_encoder=png,variants=None,menu=None,html=None,editor=None,news=None,render_only=False):
    def main_picture(data,alert_data):
        if html:
            value=html.png(data,alert_data)
            if value:return value
        return kindle_render.svg(data,alert_data)
    def popup(name,payload):
        if html:
            value=html.screen(name,payload,None)
            if value:return value
        return popup_render.svg(name,payload)
    def page_html(screen,page=0):
        """The page source for one screen with the live data (sample values for the cooking screen and the tyre card)."""
        if screen=='dinner':return screens_html.dinner(menu(page) if menu else None)
        if screen=='menu':return screens_html.menu({'news':True} if news and news.enabled() else None)
        if screen=='loading':return screens_html.loading()
        if screen=='cooking':return screens_html.cooking(SAMPLE_COOKING)
        if screen=='tyres':return screens_html.tyres(SAMPLE_TYRES)
        if screen in ('news','story'):   # the live stories when the news add-on is set up, otherwise sample ones
            stories=(news.stories() if news and news.enabled() else []) or SAMPLE_STORIES
            if screen=='news':return screens_html.news_list({'stories':stories,'page':page})
            return screens_html.news_story(news_pages.story_payload(news if news and news.enabled() else None,stories,page,0))
        if not snapshot:raise ValueError('Live data is not available.')
        data=snapshot()
        if screen=='home':return screens_html.home(next((x for x in data.get('panels',[]) if x.get('label')=='Home'),None))
        if screen=='birthdays':return screens_html.birthdays(data.get('birthdays'))
        if screen=='main':return kindle_html.page(data,alerts() if alerts else {'configured':False,'complete':False,'alerts':[]})
        raise ValueError('Unknown screen.')
    def draft_picture(name,text,screen,page=0):
        """(png bytes, None) or (None, error text): the screen drawn with the unsaved text. Nothing is written."""
        if screen not in SCREENS:return None,'Unknown screen.'
        try:
            with kindle_html.draft({name:text}):source=page_html(screen,page)
        except Exception as exc:return None,type(exc).__name__+': '+str(exc)[:300]
        html.last_error=''
        value=html.shoot(source,screens_html.TYRES_SIZE if screen=='tyres' else None)
        return (value,None) if value else (None,html.last_error or 'Chromium did not produce a picture.')
    def test_save(name,text):
        screen=template_editor.SCREEN_OF.get(name) or 'main'
        value,error=draft_picture(name,text,screen)
        if name in ('base.html','kindle.css') and not error:   # shared by every screen: the others must still draw
            for other in ('dinner','menu','news','story'):
                value,error=draft_picture(name,text,other)
                if error:return other+' screen: '+error
        return error
    def body(self):
        if self.headers.get('Content-Type','').split(';',1)[0].strip().lower()!='application/json':raise ValueError()
        size=int(self.headers.get('Content-Length','0'))
        if not 0<size<=131072:raise ValueError()
        value=json.loads(self.rfile.read(size))
        if not isinstance(value,dict):raise ValueError()
        return value
    class Handler(BaseHTTPRequestHandler):
        def reply(self,code,body,kind='application/json'):
            raw=body if isinstance(body,bytes) else json.dumps(body).encode()
            self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(raw)
        def run(self,method):
            parsed=urlparse(self.path);path=parsed.path;query=parse_qs(parsed.query);screen=(query.get('screen') or ['main'])[0]
            if not ingress:
                if method=='GET' and path=='/healthz':return self.reply(200,{'ok':True})
                return self.reply(404,{'error':'Not found.'})
            if self.client_address[0] not in ((peer,) if isinstance(peer,str) else tuple(peer)):return self.reply(403,{'error':'Forbidden.'})
            if render_only and not (method=='GET' and path=='/api/render.png'):return self.reply(404,{'error':'Not found.'})
            if method=='GET' and path in ASSETS:
                name,kind=ASSETS[path];return self.reply(200,(ROOT/name).read_bytes(),kind)
            if method=='POST' and path=='/api/sources/import':
                if not sources:return self.reply(503,{'error':'Source import unavailable.'})
                try:
                    if self.headers.get('Content-Type','').split(';',1)[0].strip().lower()!='application/json':raise ValueError()
                    size=int(self.headers.get('Content-Length','0'))
                    if not 0<size<=65536:raise ValueError()
                    value=json.loads(self.rfile.read(size));sources.save(value)
                    return self.reply(200,{'ok':True,'updated':len(value)})
                except (OSError,ValueError,TypeError,UnicodeError):return self.reply(400,{'error':'Invalid source mappings.'})
            if path.startswith('/api/templates'):return self.templates(method,path,query)
            if method=='GET' and path=='/api/render.png':
                if not snapshot:return self.reply(503,{'error':'Preview unavailable.'})
                if screen not in ('main','dinner','home','birthdays'):return self.reply(400,{'error':'Invalid preview screen.'})
                try:
                    if screen=='dinner':
                        page=int((query.get('page') or ['0'])[0]);picture=popup('dinner',menu(page) if menu else None)
                    else:
                        data=snapshot()
                        if screen=='home':picture=popup('home',next((x for x in data.get('panels',[]) if x.get('label')=='Home'),None))
                        elif screen=='birthdays':picture=popup('birthdays',data.get('birthdays'))
                        else:picture=main_picture(data,alerts() if alerts else {'configured':False,'complete':False,'alerts':[]})
                    return self.reply(200,picture if picture[:8]==b'\x89PNG\r\n\x1a\n' else png_encoder(picture),'image/png')
                except (OSError,ValueError,TypeError,subprocess.SubprocessError):return self.reply(503,{'error':'Preview unavailable.'})
            selected=store if screen=='main' else (variants or {}).get(screen)
            if method=='GET' and path=='/api/status':return self.reply(200,selected.status() if selected else {'state':'not_configured','has_frame':False})
            if method=='POST' and path=='/api/refresh':return self.reply(200,selected.refresh() if selected else {'state':'not_configured','has_frame':False})
            if method=='GET' and path=='/api/frame':
                if not selected:return self.reply(503,{'error':'Picture unavailable.'})
                data,kind=selected.frame()
                if data is None:return self.reply(503,{'error':'Picture unavailable.'})
                return self.reply(200,data,kind)
            return self.reply(404,{'error':'Not found.'})
        def templates(self,method,path,query):
            if not editor or not html:return self.reply(503,{'error':'The template editor needs the html renderer (set renderer to html in the add-on options).'})
            try:
                if method=='GET' and path=='/api/templates':return self.reply(200,{'files':editor.listing(),'screens':list(SCREENS)})
                if method=='GET' and path=='/api/templates/file':return self.reply(200,editor.read((query.get('name') or [''])[0]))
                if method!='POST':return self.reply(404,{'error':'Not found.'})
                try:value=body(self)
                except (ValueError,TypeError,UnicodeError):return self.reply(400,{'error':'Invalid request.'})
                name,text,screen=value.get('name'),value.get('text'),value.get('screen')
                if not isinstance(screen,str):screen=template_editor.SCREEN_OF.get(name) if isinstance(name,str) else None
                screen=screen or 'main'
                if path=='/api/templates/preview':
                    editor.check_name(name);editor.check_text(name,text)
                    page=value.get('page');page=page if type(page) is int and 0<=page<1000 else 0
                    picture,error=draft_picture(name,text,screen,page)
                    if error:return self.reply(422,{'error':'The preview failed: '+error})
                    return self.reply(200,picture,'image/png')
                if path=='/api/templates/save':return self.reply(200,editor.save(name,text,test_save))
                if path=='/api/templates/reset':return self.reply(200,editor.reset(name))
                if path=='/api/templates/restore':return self.reply(200,editor.restore(name))
                return self.reply(404,{'error':'Not found.'})
            except template_editor.EditorError as exc:return self.reply(400,{'error':str(exc)})
            except OSError:return self.reply(500,{'error':'Could not read or write the template file.'})
        def do_GET(self):self.run('GET')
        def do_POST(self):self.run('POST')
        def log_message(self,*args):pass
    return Handler

def main():
    try:opts=json.loads((Path(os.environ.get('IHA_DATA','/data'))/'options.json').read_text())
    except (OSError,ValueError):opts={}
    source=opts.get('source_url','');store=frames.Frames(source);variants={}
    if frames.valid_url(source):
        parts=urlsplit(source)
        if parts.path in ('','/','/1') and not parts.query:
            for name,path in (('dinner','/3'),('home','/4'),('birthdays','/5')):
                variants[name]=frames.Frames(urlunsplit((parts.scheme,parts.netloc,path,'','')))
    data=Path(os.environ.get('IHA_DATA','/data'));sources=source_settings.SourceSettings(data/'kindle-source-overrides.json')
    ha=render.HA(os.environ.get('SUPERVISOR_TOKEN',''))
    link=brokerlookup.Lookup(opts,lambda text:print(text,flush=True))
    link.refresh()   # updates opts in place: broker first, own options as fallback
    cooking=cooking_client.CookingClient(opts.get('cooking_url',''),opts.get('cooking_token',''))
    news=news_client.NewsClient(opts.get('news_url',''),opts.get('news_token',''))
    house=house_floors.HouseFloors(opts.get('house_url',''),opts.get('house_token',''))   # the floor plans behind the ALARM, DOORS and HEAT tiles (off without both)
    speaker=news_speaker.NewsSpeaker(opts.get('speaker_url',''),opts.get('speaker_token',''),opts.get('news_voice','en_gb-jarvis-high'),opts.get('news_persona','hearth'))
    jobs=jobs_client.JobsClient(opts.get('jobs_url',''),opts.get('jobs_token',''))   # birthdays from the ih_jobs data source (off without both)
    shared=profile_client.ProfileClient(opts.get('displays_url',''),opts.get('displays_token',''),'')
    if link.configured:
        def apply_broker(now):brokerlookup.apply(now,cooking=cooking,displays=shared,news=news,speaker=speaker)
        threading.Thread(target=link.follow,args=(apply_broker,),daemon=True).start()
    def snapshot():
        cfg=sources.read()
        result=ha.snapshot(cfg.get('render_entities',[]),'','',shared.message_tasks if opts.get('render_shared_messages') is True else None,cfg.get('weather_forecast_entity',''),cfg.get('weather_forecast_fallback_entity',''),cfg.get('render_media_entities',[]),cfg.get('render_overlay_entities',[]),cfg.get('render_cooking_entity',''),{'alert':cfg.get('render_intrusion_alert',''),'log':cfg.get('render_intrusion_log',''),'presence':cfg.get('render_intrusion_presence',[])},{'boiler':cfg.get('render_heat_boiler',''),'thermostat':cfg.get('render_heat_thermostat',''),'floors':cfg.get('render_heat_floors',[])},cfg.get('render_doors',[]),cfg.get('render_energy',{}),cfg.get('render_alarm',''),cfg.get('render_presence',[]),cfg.get('render_lights',[]),cfg.get('render_game_entities',[]),cfg.get('weather_current_entity',''),None,cfg.get('render_rooms',[]),cfg.get('render_sun_entity',''),'light',{'birthdays':cfg.get('render_birthdays_entity',''),'halloween':cfg.get('render_halloween_entity',''),'fixed':cfg.get('render_birthdays_fixed',[])})
        result['device']=device_state.read(ha,cfg.get('kindle_battery_entity',''),cfg.get('kindle_last_seen_entity',''),cfg.get('kindle_page_entity',''))
        result['cooking']=cooking.read()
        unseen=news.unseen() if news.enabled() else None
        if unseen is not None:result['news']={'unseen':unseen}   # the NEWS pill on the main screen (absent = feature off or the add-on is down)
        halloween=ha.optional_state(cfg.get('render_halloween_entity','')) if cfg.get('render_halloween_entity') else None
        result['halloween_mode']=halloween.get('state') if isinstance(halloween,dict) and halloween.get('state') in ('on','off') else None
        result['birthdays']=device_state.birthdays(jobs.birthdays())
        presence=next((p for p in result.get('panels',[]) if p.get('label')=='Home'),None)
        times=ha.optional_state(cfg.get('kindle_presence_times_entity','')) if cfg.get('kindle_presence_times_entity') else None
        attrs=times.get('attributes',{}) if isinstance(times,dict) and isinstance(times.get('attributes'),dict) else {}
        if presence:
            for person in presence.get('members',[]):
                key=person.get('presence_key','');person['transition']=attrs.get(key+('_arrived' if person.get('home') is True else '_left')) if key else None
        return result
    html=None;editor=None
    if opts.get('renderer')=='html':   # every screen as an HTML page; anything it cannot draw falls back to the SVG
        mine=Path('/config/templates')   # the add-on's own config folder: your template files here are used before the built-in ones
        try:mine.mkdir(parents=True,exist_ok=True)
        except OSError:pass
        kindle_html.configure(mine if mine.is_dir() else None)
        try:
            reference=mine/'default';reference.mkdir(parents=True,exist_ok=True)
            for source in kindle_html.BUILTIN.iterdir():(reference/source.name).write_bytes(source.read_bytes())   # a fresh copy to start from
        except OSError:pass
        html=kindle_html.Renderer()
        editor=template_editor.Editor(mine,kindle_html.BUILTIN,kindle_html.reload) if mine.is_dir() else None
    alert_reader=shared.alerts if opts.get('render_shared_alerts') is True else None
    ingress=ThreadingHTTPServer(('0.0.0.0',8840),make_handler(store,True,sources=sources,snapshot=snapshot,alerts=alert_reader,variants=variants,menu=cooking.menu,html=html,editor=editor,news=news))
    threading.Thread(target=ingress.serve_forever,daemon=True).start()
    if opts.get('device_enabled') is True:
        # The device client obtains a new owner snapshot after this action.
        actions=kindle_actions.KindleActions(ha,sources.read,alerts=alert_reader,refresh=lambda:None)
        surface=device_surface.DeviceSurface(snapshot,alert_reader or (lambda:None),cooking.menu,cooking,actions,png,ha,sources.read,html=html,news=news,speaker=speaker,house=house)
        device_store=device_frames.DeviceFrames(surface.dispatch,dispatch_many=surface.dispatch_many)
        handler=device_http.make_handler(device_store,surface.build,opts.get('device_token',''),(html.card if html else None),surface.prefetch_screens)
        render_cls=make_handler(store,True,HOST_PEERS,snapshot=snapshot,alerts=alert_reader,menu=cooking.menu,render_only=True)
        class DeviceHandler(handler,render_cls):
            def do_GET(self):
                if self.path=='/healthz':return self.send(200,'{"ok":true}','application/json')
                if urlparse(self.path).path=='/api/render.png':return render_cls.run(self,'GET')   # host-only picture for safe_deploy, no token
                return super().do_GET()
        ThreadingHTTPServer(('0.0.0.0',8841),DeviceHandler).serve_forever()
    else:ThreadingHTTPServer(('0.0.0.0',8841),make_handler(store)).serve_forever()

if __name__=='__main__':main()

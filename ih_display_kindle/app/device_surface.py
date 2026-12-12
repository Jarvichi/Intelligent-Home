"""Build matching pictures and zones from one captured owner snapshot."""
import datetime
import re
import secrets
import threading
import time

import device_state
import device_menu
import kindle_render
import popup_render
import news_pages
import news_speaker
import house_floors

BATCH_ACTIONS=('done','did','ack','early','delay','tick')
BATCH_KINDS=('message','dishwasher','wheel','lights','refresh','alert','halloween')   # taps that do not change the screen: held on the Kindle and sent together (navigation and paging stay instant)
TILE_ALARM,TILE_DOORS,TILE_HEAT=[15,726,263,866],[545,726,792,866],[810,726,1057,866]   # the main screen tiles (kindle.css .tile: left 15 + 264.7 per tile, 247.7 x 140)
EATS={'asap':'ASAP','1230':'12:30','1330':'13:30','1830':'18:30'}

class DeviceSurface:
    def __init__(self,snapshot,alerts,menu,cooking,actions,png,ha,settings,clock=time.time,html=None,news=None,speaker=None,house=None):
        self.house=house
        self.snapshot=snapshot;self.alerts=alerts;self.menu=menu;self.cooking=cooking
        self.actions=actions;self.png=png;self.ha=ha;self.settings=settings;self.clock=clock;self.html=html;self.news=news;self.speaker=speaker;self.started=None   # when a meal was last picked: the main screen says 'Getting your recipe' until the cooking screen is up

    def main_picture(self,data,alerts,now):
        """The main screen: the HTML page when it is switched on and can draw this state, otherwise the SVG picture."""
        if self.html:
            cook=data.get('cooking')
            value=self.html.screen('cooking',cook,alerts,now) if isinstance(cook,dict) and cook.get('running') is True else self.html.png(data,alerts,now)
            if value:return value
        return kindle_render.svg(data,alerts,now=now)

    def screen_picture(self,name,payload):
        """A popup screen: HTML when switched on, otherwise (or if Chromium fails) the SVG picture."""
        if self.html:
            value=self.html.screen(name,payload,None)
            if value:return value
        return device_menu.svg() if name=='menu' else popup_render.svg(name,payload)

    def encode(self,image):
        return image if image[:8]==b'\x89PNG\r\n\x1a\n' else self.png(image)   # the SVG picture is bytes too, so check the PNG signature

    def charging(self):
        cfg=self.settings()
        return device_state.read(self.ha,cfg.get('kindle_battery_entity',''),cfg.get('kindle_last_seen_entity',''),now=self.clock()).get('charging') is True

    def build(self,screen,page,eat):
        now=self.clock();data=self.snapshot();alerts=self.alerts();zones=[]
        powered=isinstance(data.get('device'),dict) and data['device'].get('charging') is True
        def add(box,descriptor):
            if descriptor:
                power='battery' if descriptor.get('kind') in ('cook','dishwasher','alert') else 'mains'
                target=descriptor.get('screen') if descriptor.get('kind')=='navigate' else None
                preview=target if (target in ('dinner','home','birthdays') or house_floors.parse(target)) and target!=screen else 'none'
                if (descriptor.get('kind')=='cook' and descriptor.get('action') in BATCH_ACTIONS) or descriptor.get('kind') in BATCH_KINDS:preview='batch'   # the Kindle holds these taps for a few seconds and sends them together
                zones.append({'box':box,'action':descriptor,'power':power,'preview':preview})
        def nav(box,target,page=0,eat='asap'):
            if powered:add(box,{'kind':'navigate','screen':target,'page':page,'eat':eat})
        if screen=='main':
            warning=kindle_render.dismissible_alert(data,alerts,now)
            dismiss=self.actions.describe('alert',alert=warning) if warning else None
            data=dict(data);data['allow_alert_dismiss']=bool(dismiss)
            date=datetime.datetime.fromtimestamp(now).astimezone()
            halloween=self.actions.describe('halloween') if powered and (date.month,date.day)==(10,31) else None
            data['allow_halloween_toggle']=bool(halloween)
            if halloween:data['halloween_mode']=(halloween.get('expected') or {}).get('state')
            cook=data.get('cooking')
            if self.started is not None and 0<=now-self.started<150 and not (isinstance(cook,dict) and cook.get('running') is True):
                image=self.html.screen('loading',None) if self.html else None
                if image:return self.encode(image),zones   # nothing to tap until the cooking screen is up
            if not isinstance(data.get('cooking'),dict):
                # Do not offer household controls while an active cook may be hidden.
                data['cooking_unavailable']=True
                data['device']=dict(data.get('device') or {},charging=False)
                image=self.main_picture(data,alerts,now)
                add([894,612,1047,664],dismiss)
                return self.encode(image),zones
            image=self.main_picture(data,alerts,now)
            cook=data.get('cooking')
            if isinstance(cook,dict) and cook.get('running') is True:
                revision=cook.get('revision')
                def action(box,name,item=None):
                    if isinstance(revision,str) and re.fullmatch(r'[a-f0-9]{64}',revision):
                        add(box,{'kind':'cook','revision':revision,'action':name,'item_id':item})
                action([354,116,598,174],'stop')
                for i,row in enumerate(cook.get('next',[])[:3]):
                    if not isinstance(row,dict) or not isinstance(row.get('id'),str) or row.get('done') is True:continue
                    y=278+i*60
                    # The first matching zone wins; keep narrower controls ahead
                    # of the whole-row DONE fallback.
                    for x0,x1,kind in ((956,1024,'delay'),(884,952,'early'),(792,884,'ack'),(692,792,'did'),(48,1024,'done')):action([x0,y,x1,y+58],kind,row['id'])
                for i,row in enumerate(cook.get('prep',[])[:5]):
                    if isinstance(row,dict) and isinstance(row.get('id'),str):action([48,1046+i*75,1024,1107+i*75],'tick',row['id'])
            else:
                add([894,612,1047,664],dismiss)
                if powered:
                    nav([276,726,528,866],'home');nav([904,884,1057,924],'menu')
                    dinner_tile=isinstance(cook,dict) and 16<=datetime.datetime.fromtimestamp(now).astimezone().hour<19
                    if dinner_tile:nav([15,726,263,866],'dinner')
                    floors=self.house.floors() if self.html and self.house else []   # the ALARM, DOORS and HEAT tiles open the first floor; nothing is added when ih_house is not set up or does not answer
                    if floors:
                        first=floors[0][0]
                        if not dinner_tile:nav(TILE_ALARM,house_floors.screen_id('alarm',first))   # the COOK DINNER button covers the ALARM tile 16:00-19:00
                        nav(TILE_DOORS,house_floors.screen_id('doors',first));nav(TILE_HEAT,house_floors.screen_id('heat',first))
                    add([252,884,401,924],self.actions.describe('lights'))
                    if self.html and self.news and type((data.get('news') or {}).get('unseen')) is int:nav([560,884,710,924],'news')   # drawn by main.html only when this is true
                    add([729,882,886,922],halloween)
                    add([929,16,1057,116],self.actions.describe('refresh'))   # 120x100 around the icon (was 39x40, easy to miss)
                tasks=data.get('tasks');offset=data.get('device',{}).get('page_offset',0)
                rows,_,pages,grouped=kindle_render.task_page(tasks,offset if type(offset) is int else 0,now)
                if grouped:   # rows keep their taps when a source is down: dispatch rechecks the exact entity state, so a shifted row cannot clear the wrong thing
                    for i,row in enumerate(rows[:5]):
                        if not isinstance(row,dict):continue
                        kind=row.get('action_kind');source=row.get('action_source');source_identity=row.get('action_identity')
                        if not isinstance(source,str):continue
                        descriptor=self.actions.message_for(row.get('title',''),row.get('detail',''),source=source,source_identity=source_identity) if kind=='message' else self.actions.describe(kind,source=source,source_identity=source_identity) if kind in ('dishwasher','wheel') else None
                        if len(rows)<=2:box=[15+i*527,1150,530+i*527,1294]
                        else:
                            h,pitch={3:(87,99),4:(61,75),5:(50,59)}[len(rows)];box=[15,1150+i*pitch,1057,1150+i*pitch+h]
                        add(box,descriptor)
                if powered and grouped and pages>1 and data.get('tasks_partial') is not True:
                    add([818,1106,933,1142],self.actions.describe('page',delta=-1));add([942,1106,1057,1142],self.actions.describe('page',delta=1))
        elif screen=='menu':
            # A NEWS row sits above BACK (BACK moves down one row) only when the HTML menu with that row was really drawn.
            image=self.html.screen('menu',{'news':True},None) if self.html and self.news and self.news.enabled() else None
            news=bool(image)
            if not news:image=self.screen_picture('menu',None)
            nav([140,300,932,416],'dinner');nav([140,440,932,556],'home')
            if powered:
                add([140,580,932,696],self.actions.describe('lights'));add([140,720,932,836],self.actions.describe('refresh'))
            nav([140,860,932,976],'wifi');nav([140,1000,932,1116],'birthdays')
            if news:nav([140,1140,932,1256],'news');nav([140,1280,932,1396],'main')
            else:nav([140,1140,932,1256],'main')
        elif screen in ('news','story'):
            stories=self.news.stories() if self.html and self.news and self.news.enabled() else []
            if not stories:return self.build('main',0,eat)   # nothing to show (or no HTML renderer): stay on the main screen
            if screen=='news':
                per=news_speaker.NEWS_PER_PAGE;pages=news_speaker.news_pages(len(stories));current=min(page,pages-1);rows=stories[current*per:(current+1)*per]
                image=self.html.screen('news',{'stories':stories,'page':current},None)
                if not image:return self.build('main',0,eat)
                self.prepare_news(rows[:3])   # the first three stories get their speech made ahead (background, never blocks the frame)
                if powered:
                    for i,row in enumerate(rows):add([48,124+i*236,1024,360+i*236],{'kind':'news_open','id':row['id'],'page':news_pages.encode(current*per+i)})
                if pages>1:
                    nav([48,1328,268,1432],'news',(current-1)%pages);nav([292,1328,780,1432],'main');nav([804,1328,1024,1432],'news',(current+1)%pages)
                else:nav([48,1328,1024,1432],'main')
            else:
                chosen=self.speaker.chosen if self.speaker else 0
                view=news_pages.story_payload(self.news,stories,page,chosen)   # the article text is fetched (cached) and paged here and in the template
                count=view['count'];index=view['index'];apage=view['apage'];apages=view['apages'];story=view['story'];here=news_pages.encode(index,apage)
                image=self.html.screen('story',view,None)
                if not image:return self.build('main',0,eat)
                if apage==0 and self.speaker:self.speaker.prepare({'title':story['title'],'summary':news_pages.lead(view['paragraphs'],story.get('summary'))})   # same text a READ ALOUD tap sends
                if powered:
                    if self.speaker:   # a small glyph and the speaker name at the top right; the touch areas are bigger than what is drawn
                        add([860,0,970,120],{'kind':'news_read','title':story['title'],'summary':news_pages.lead(view['paragraphs'],story.get('summary')),'speaker':chosen,'page':here})
                        add([650,0,860,120],{'kind':'news_cycle','page':here})
                    if count>1 or apages>1:
                        # PREV / NEXT turn the page of the article; before the first or after the last page they go to the previous / next story (its first page).
                        # One story only: NEXT after the last page goes back to page 1 and PREV on page 1 to the last page.
                        if apage>0:before=(index,apage-1)
                        elif count>1:before=((index-1)%count,0)
                        else:before=(index,apages-1)
                        if apage<apages-1:after=(index,apage+1)
                        elif count>1:after=((index+1)%count,0)
                        else:after=(index,0)
                        for box,(go,ap) in (([48,1328,268,1432],before),([804,1328,1024,1432],after)):
                            add(box,{'kind':'news_page' if go==index else 'news_open','id':stories[go]['id'],'page':news_pages.encode(go,ap)})
                        nav([292,1328,780,1432],'news',index//news_speaker.NEWS_PER_PAGE)
                    else:nav([48,1328,1024,1432],'news',0)
        elif screen=='dinner':
            menu=self.menu(page)
            if isinstance(menu,dict):
                menu=dict(menu);menu['selected_eat']=EATS[eat]
                current=menu.get('page',0);pages=menu.get('pages',1)
                for i in range(4):nav([48+i*247,112,283+i*247,176],'dinner',current,tuple(EATS)[i])
                for i,row in enumerate(menu.get('items',[])[:8]):
                    if not powered or not isinstance(row,dict):continue
                    slug=row.get('slug');revision=row.get('revision');ready=row.get('eat')
                    if not isinstance(slug,str) or not isinstance(revision,str) or not isinstance(ready,str):continue
                    selected=EATS[eat];effective=max(ready,selected) if selected!='ASAP' else ready
                    add([48,200+i*128,1024,304+i*128],{'kind':'start_cook','slug':slug,'recipe_revision':revision,'eat':effective,'request_id':secrets.token_hex(16),'lead':row.get('lead')})
                if type(pages) is int and pages>1:
                    nav([48,1240,288,1344],'dinner',(current-1)%pages,eat);nav([312,1240,760,1344],'main');nav([784,1240,1024,1344],'dinner',(current+1)%pages,eat)
                else:nav([48,1240,1024,1344],'main')
            else:nav([48,1240,1024,1344],'main')
            image=self.screen_picture('dinner',menu)
        elif house_floors.parse(screen):
            mode,slug=house_floors.parse(screen)
            floors=self.house.floors() if self.html and self.house else []
            raw=self.house.picture(mode,slug,self.html) if slug in [s for s,_ in floors] else None
            image=house_floors.compose(raw,floors,mode,slug) if raw else None
            if not image:return self.build('main',0,eat)   # no picture: stay on the main screen
            for i,(other,_) in enumerate(floors):
                if other!=slug:nav(house_floors.slot_box(i),house_floors.screen_id(mode,other))   # the floor you are on has no zone; it is drawn inverted
            nav(house_floors.slot_box(3),'main')
        elif screen=='home':
            image=self.screen_picture('home',next((p for p in data.get('panels',[]) if p.get('label')=='Home'),None));nav([140,1010,932,1114],'main')
        elif screen=='birthdays':
            image=self.screen_picture('birthdays',data.get('birthdays'));nav([48,1240,1024,1344],'main')
        else:raise ValueError('invalid screen')
        return self.encode(image),zones

    def prefetch_screens(self):
        """Screens the Kindle keeps as cached pictures while charging, so taps on them are instant: the popups, then every floor of every mode."""
        floors=self.house.floors() if self.html and self.house else []
        return ['dinner','home','birthdays']+[house_floors.screen_id(m,s) for m in house_floors.MODES for s,_ in floors]

    def prepare_news(self,rows):
        """Make the speech of these list rows ahead of a tap. The article text is fetched and sent to ih_speaker in a background thread. Never raises."""
        speaker=self.speaker;news=self.news
        if not speaker or not news or speaker.dry() or not rows:return
        rows=list(rows)
        def run():
            for row in rows:
                try:
                    paragraphs=news_pages.clean(news.story_text(row['id'])) or news_pages.clean([row.get('summary')])
                    speaker.prepare({'title':row.get('title'),'summary':news_pages.lead(paragraphs,row.get('summary'))})
                except Exception:pass
        try:
            if speaker.background:threading.Thread(target=run,daemon=True).start()
            else:run()
        except Exception:pass

    def dispatch_many(self,descriptors):
        """Taps held on the Kindle and sent together. Row taps on one cooking picture go to the cooking add-on as one request;
        anything else is done one by one in order."""
        # Cooking rows go to the cooking add-on as one request; other taps (rows, lights, refresh, dismiss) are done one by one, each rechecked against its exact entity state.
        cooks=[d for d in descriptors if d.get('kind')=='cook' and d.get('action') in BATCH_ACTIONS]
        if len(cooks)==len(descriptors) and len({d.get('revision') for d in cooks})==1:
            return self.cooking.post('/cook/display-actions',{'revision':cooks[0]['revision'],'actions':[{'action':d['action'],'item_id':d['item_id']} for d in cooks]})
        results=[self.dispatch(d) for d in descriptors]
        return {'ok':any(isinstance(r,dict) and r.get('ok') is True for r in results)}

    def dispatch(self,descriptor):
        kind=descriptor.get('kind')
        if kind=='navigate':
            if not self.charging():return {'ok':False}
            return {'ok':True,'navigate':{'screen':descriptor['screen'],'page':descriptor['page'],'eat':descriptor['eat']}}
        if kind in ('news_open','news_page','news_cycle','news_read'):
            if not self.charging():return {'ok':False}
            go={'ok':True,'navigate':{'screen':'story','page':descriptor.get('page',0),'eat':'asap'}}
            if kind=='news_read':   # the tap is handled either way: the device redraws the SAME story (an ok answer without navigate sends it to main)
                if not self.speaker:return {'ok':False}
                result=self.speaker.read({'title':descriptor.get('title'),'summary':descriptor.get('summary')},descriptor.get('speaker'))
                return dict(go,read=result)
            if kind=='news_cycle':   # the name label: Kitchen > Dining > Snug > Bedroom > Kitchen
                if self.speaker:self.speaker.choose((self.speaker.chosen+1)%len(news_speaker.HOMEPODS))
                return go if self.speaker else {'ok':False}
            if kind=='news_page':return go   # a page turn inside the same story
            if self.news:self.news.mark_seen([descriptor.get('id')])   # the story was picked: the NEWS dot goes when none are unseen
            return go
        if kind=='cook':
            return self.cooking.post('/cook/display-action',{k:descriptor[k] for k in ('revision','action','item_id')})
        if kind=='start_cook':
            if not self.charging():return {'ok':False}
            # Never silently start later than the time captured on the picture.
            try:
                now=datetime.datetime.fromtimestamp(self.clock()).astimezone();lead=descriptor['lead']
                if type(lead) is not int or not 0<=lead<=1440:return {'ok':False}
                earliest=((now.hour*60+now.minute+lead+6)//5)*5
                if earliest>=1440 or earliest>int(descriptor['eat'][:2])*60+int(descriptor['eat'][3:]):return {'ok':False}
            except (KeyError,ValueError,TypeError,OverflowError):return {'ok':False}
            result=self.cooking.post('/cook/menu-start',{k:descriptor[k] for k in ('slug','recipe_revision','eat','request_id')})
            if isinstance(result,dict) and result.get('ok') is True:self.started=self.clock()
            return result
        return self.actions.dispatch(descriptor)

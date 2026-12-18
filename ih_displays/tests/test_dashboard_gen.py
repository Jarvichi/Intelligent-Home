import copy
import base64
import http.client
import json
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import HTTPServer

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import dashboard_gen as g
import main
import profiles

PNG=base64.b64encode(g.PNG+b'x'*20).decode()
CONFIG={'generators':{
    'assets':{'title':'Assets','path':'assets','icon':'mdi:treasure-chest','low_entity':'sensor.example_low','high_entity':'sensor.example_high'},
    'family':{'title':'Photos','path':'photos','icon':'mdi:image-multiple','root':'albums/example'},
    'spend':{'title':'Spend','path':'spend','icon':'mdi:chart-bar','spend_entity':'sensor.example_spend','due_entity':'sensor.example_due','price_entity':'sensor.example_prices'},
    'share':{'title':'Share','path':'share','icon':'mdi:qrcode','wifi_png_base64':PNG,'wifi_name':'Example','family_png_base64':PNG},
    'recipes':{'title':'Recipes','path':'recipes','icon':'mdi:chef-hat','recipe_entity':'sensor.example_recipe','eat_entity':'input_datetime.example_eat','plan_entity':'sensor.example_plan','select_entity':'input_select.example_recipe','start_script':'script.example_start','stop_script':'script.example_stop','refresh_script':'script.example_refresh','manager_url':'/local/example.html'},
    'meal_plan':{'title':'Meals','path':'meals','icon':'mdi:calendar-week','day_entities':['input_select.example_d%d'%i for i in range(7)],'shopping_script':'script.example_shop','staples':[{'name':'Basics','entity':'input_boolean.example_basics','items':['Milk','Bread']}]},
    'games':{'app_slug':'abc123_example_games','players':[{'key':'alpha','name':'Alpha'},{'key':'beta','name':'Beta'}]},
    'heating_tabs':{'nav_base':'/example-home','asset_base':'/local/example','version':2,'tabs':[
        {'path':'heat','title':'Overview','icon':'mdi:radiator','sections':[{'type':'grid','cards':[{'type':'markdown','content':'x'}]}]},
        {'path':'heat-race','title':'Race','icon':'mdi:flag','view_title':'Heat: Race'},
        {'path':'heat-up','title':'Up','icon':'mdi:home'}]},
    'sections_view':{'title':'Health','path':'health','icon':'mdi:heart-pulse','max_columns':3,'sections':[
        {'heading':'At a glance','icon':'mdi:shield-home','cards':[{'kind':'tile','entity':'switch.example_one','name':'One'},{'kind':'gauge','entity':'sensor.example_cpu','name':'CPU','severity':{'green':0,'yellow':65,'red':80},'min':20,'max':90},{'kind':'history','title':'Day','entities':['switch.example_one']}]},
        {'heading':'Table','icon':'mdi:table','column_span':2,'cards':[{'kind':'table','config':{'entity':'sensor.example_table','attribute':'rows','columns':[{'key':'a','label':'A'}]}},{'kind':'markdown','content':'hi'},{'kind':'raw','config':{'type':'custom:example-card','x':1}}]}]},
    'static_view':{'view':{'title':'Guide','path':'guide','type':'sections','sections':[]}}}}

class Tests(unittest.TestCase):
    def test_valid_and_views(self):
        self.assertTrue(g.validate(CONFIG))
        self.assertEqual(g.paths(CONFIG),{'assets':'assets','family':'photos','spend':'spend','share':'share','sections_view':'health','static_view':'guide','recipes':'recipes','meal_plan':'meals','games':'alpha,beta,research','heating_tabs':'heat,heat-race,heat-up'})
    def test_assets_uses_config_entities(self):
        text=json.dumps(g.build(CONFIG,'assets'))
        self.assertIn('sensor.example_low',text);self.assertIn('sensor.example_high',text)
        card=g.build(CONFIG,'assets')['sections'][0]['cards'][3]
        self.assertEqual(card['entities'],['sensor.example_low','sensor.example_high']);self.assertEqual(card['days_to_show'],90)
    def test_spend_templates_filled(self):
        text=json.dumps(g.build(CONFIG,'spend'))
        self.assertNotIn('@SPEND@',text);self.assertNotIn('@DUE@',text);self.assertNotIn('@PRICE@',text)
        self.assertIn("state_attr('sensor.example_due', 'items')",text.replace('\\n',' '))
    def test_family_and_share(self):
        self.assertEqual(g.build(CONFIG,'family')['sections'][0]['cards'][0]['root'],'albums/example')
        self.assertEqual(len(g.build(CONFIG,'share')['sections']),2)
        only=json.loads(json.dumps(CONFIG));del only['generators']['share']['wifi_png_base64']
        self.assertEqual(len(g.build(only,'share')['sections']),1)
    def test_recipes_and_meal_plan(self):
        r=g.build(CONFIG,'recipes');text=json.dumps(r)
        for k in ('@RECIPE@','@EAT@','@PLAN@'):self.assertNotIn(k,text)
        self.assertIn('sensor.example_recipe',text);self.assertIn('script.example_start',text)
        self.assertEqual([t['title'] for t in r['sections'][0]['cards'][0]['tabs']],['Recipe list','Cook and timeline'])
        m=g.build(CONFIG,'meal_plan');tabs=m['sections'][0]['cards'][0]['tabs']
        self.assertEqual([t['title'] for t in tabs],['This week','Staples'])
        self.assertEqual(tabs[1]['cards'][3]['rows'][0]['items'],'- Milk\n- Bread')
        self.assertIn('input_select.example_d6',json.dumps(m))
        no=json.loads(json.dumps(CONFIG));del no['generators']['meal_plan']['staples']
        self.assertEqual(len(g.build(no,'meal_plan')['sections'][0]['cards'][0]['tabs']),1)
    def test_games_views(self):
        v=g.build(CONFIG,'games')['views']
        self.assertEqual([x['path'] for x in v],['alpha','beta','research'])
        self.assertEqual(v[0]['sections'][0]['cards'][0]['target'],'/app/abc123_example_games/alpha')
        self.assertEqual(v[2]['icon'],'mdi:flask-outline');self.assertNotIn('icon',v[0])
        no=json.loads(json.dumps(CONFIG));no['generators']['games']['research']=False
        self.assertEqual(len(g.build(no,'games')['views']),2)
    def test_heating_tabs(self):
        ht=CONFIG['generators']['heating_tabs'];v=g.build(CONFIG,'heating_tabs')['views']
        self.assertEqual([x['title'] for x in v],['Overview','Heat: Race','Up'])
        self.assertNotIn('visible',v[0]);self.assertFalse(v[1]['visible']);self.assertFalse(v[2]['visible'])
        self.assertEqual(len(v[0]['sections']),2);self.assertEqual(len(v[1]['sections']),1)
        cfg=v[1]['sections'][0]['cards'][0]['config']
        self.assertEqual(cfg['image']['location'],'/local/example/heattabs-heat-race.svg?v=2')
        self.assertEqual([r['tap_action']['navigation_path'] for r in cfg['rules']],['/example-home/heat','/example-home/heat-race','/example-home/heat-up'])
        a=g.heating_tabs_assets(ht)
        self.assertEqual(sorted(a),['heattabs-heat-race.svg','heattabs-heat-up.svg','heattabs-heat.svg','heattabs.css'])
        self.assertEqual(a['heattabs-heat-race.svg'].count('seg on'),1);self.assertIn('id="tab_heat_race" class="seg on"',a['heattabs-heat-race.svg'])
    def test_rejects_bad_games_and_tabs(self):
        def bad(mod):
            c=json.loads(json.dumps(CONFIG));mod(c['generators']);self.assertFalse(g.validate(c))
        bad(lambda x:x['games'].update(app_slug='../x'))
        bad(lambda x:x['games'].update(players=[]))
        bad(lambda x:x['games'].update(players=[{'key':'research','name':'R'}]))
        bad(lambda x:x['games'].update(players=[{'key':'a','name':'A'},{'key':'a','name':'B'}]))
        bad(lambda x:x['games'].update(card_type='script'))
        bad(lambda x:x['heating_tabs'].update(tabs=x['heating_tabs']['tabs'][:1]))
        bad(lambda x:x['heating_tabs'].update(asset_base='/local/../x'))
        bad(lambda x:x['heating_tabs'].update(nav_base='house'))
        bad(lambda x:x['heating_tabs']['tabs'][1].update(path='heat'))
        bad(lambda x:x['heating_tabs'].update(file_prefix='a/b'))
    def test_rejects_bad_recipes_and_meals(self):
        def bad(mod):
            c=json.loads(json.dumps(CONFIG));mod(c['generators']);self.assertFalse(g.validate(c))
        bad(lambda x:x['recipes'].update(manager_url='http://elsewhere/x'))
        bad(lambda x:x['recipes'].update(manager_url='/local/../x'))
        bad(lambda x:x['recipes'].update(start_script='nope'))
        bad(lambda x:x['meal_plan'].update(day_entities=['input_select.a']))
        bad(lambda x:x['meal_plan'].update(staples=[{'name':'x','entity':'bad','items':[]}]))
        bad(lambda x:x['meal_plan'].update(staples=[{'name':'x','entity':'input_boolean.a','items':[],'extra':1}]))
    def test_rejects_bad_config(self):
        def bad(mod):
            c=json.loads(json.dumps(CONFIG));mod(c['generators']);self.assertFalse(g.validate(c))
        bad(lambda x:x['assets'].update(low_entity='not an entity'))
        bad(lambda x:x['assets'].update(extra=1))
        bad(lambda x:x['assets'].update(path='Bad Path'))
        bad(lambda x:x['assets'].update(days=True))
        bad(lambda x:x['family'].update(root='../etc'))
        bad(lambda x:x['share'].update(wifi_png_base64='AAAA'))
        bad(lambda x:x['share'].update(wifi_name='a**b'))
        bad(lambda x:x['static_view'].update(view={'title':'x'}))
        bad(lambda x:x.update(unknown={}))
        self.assertFalse(g.validate({'generators':{}}));self.assertFalse(g.validate([]))
        with self.assertRaises(ValueError):g.build(CONFIG,'nope')
    def test_store_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            store=g.DashboardConfig(pathlib.Path(t)/'sub'/'c.json');self.assertIsNone(store.read())
            with self.assertRaises(ValueError):store.save({'generators':{'assets':{}}})
            store.save(CONFIG);self.assertEqual(store.read(),CONFIG)

class SectionsView(unittest.TestCase):
    def test_build(self):
        v=g.build(CONFIG,'sections_view');self.assertEqual(v['path'],'health');self.assertEqual(v['max_columns'],3)
        a,b=v['sections'];self.assertEqual(a['cards'][0]['heading'],'At a glance');self.assertNotIn('column_span',a);self.assertEqual(b['column_span'],2)
        self.assertEqual(a['cards'][2],{'type':'gauge','entity':'sensor.example_cpu','name':'CPU','min':20,'max':90,'needle':False,'severity':{'green':0,'yellow':65,'red':80}})
        self.assertEqual(a['cards'][3]['type'],'history-graph');self.assertEqual(b['cards'][1]['type'],'custom:house-table-card');self.assertEqual(b['cards'][3]['type'],'custom:example-card')
    def test_rejects(self):
        def bad(fn):
            c=copy.deepcopy(CONFIG);fn(c['generators']['sections_view']);self.assertFalse(g.validate(c))
        bad(lambda x:x['sections'][0]['cards'][0].update(entity='bad id'))
        bad(lambda x:x['sections'][0]['cards'].append({'kind':'nope'}))
        bad(lambda x:x['sections'][0]['cards'][1].update(min=100,max=1))
        bad(lambda x:x['sections'][1]['cards'][0]['config'].update(type='x'))
        bad(lambda x:x['sections'][1]['cards'][2]['config'].update(type='Bad Type'))
        bad(lambda x:x['sections'][0].update(column_span=9))
        bad(lambda x:x.update(sections=[]))
        bad(lambda x:x.update(max_columns=True))

class Api(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        db=str(pathlib.Path(self.tmp.name)/'db.sqlite');profiles.connect(db).close()
        self.store=g.DashboardConfig(pathlib.Path(self.tmp.name)/'c.json')
    def port(self,ingress=True,store=True):
        s=HTTPServer(('127.0.0.1',0),main.make_handler(str(pathlib.Path(self.tmp.name)/'db.sqlite'),'example-token',ingress,'127.0.0.1',dashgen=self.store if store else None))
        threading.Thread(target=s.serve_forever,daemon=True).start();self.addCleanup(s.server_close);self.addCleanup(s.shutdown);return s.server_port
    def req(self,port,method,path,body=None,raw=None):
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=3);self.addCleanup(c.close);h={}
        data=raw
        if body is not None:data=json.dumps(body);h['Content-Type']='application/json'
        c.request(method,path,data,h);r=c.getresponse();return r.status,json.loads(r.read())
    def test_flow(self):
        p=self.port()
        self.assertEqual(self.req(p,'GET','/api/dashgen/config')[1],{'configured':False,'config':None})
        self.assertEqual(self.req(p,'GET','/api/dashgen/status')[0],404)
        self.assertEqual(self.req(p,'POST','/api/dashgen/import',{'generators':{'assets':{}}})[0],400)
        code,body=self.req(p,'POST','/api/dashgen/import',CONFIG);self.assertEqual(code,200);self.assertEqual(body['views']['family'],'photos')
        self.assertEqual(self.req(p,'GET','/api/dashgen/preview?name=assets')[1]['path'],'assets')
        self.assertEqual(self.req(p,'GET','/api/dashgen/preview?name=zzz')[0],404)
        self.assertTrue(self.req(p,'GET','/api/dashgen/config')[1]['configured'])
    def test_not_on_token_api_and_unavailable(self):
        self.assertEqual(self.req(self.port(False),'GET','/dashgen/config')[0],401)
        self.assertEqual(self.req(self.port(True,False),'GET','/api/dashgen/config')[0],503)

if __name__=='__main__':unittest.main()

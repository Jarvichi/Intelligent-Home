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
    'static_view':{'view':{'title':'Guide','path':'guide','type':'sections','sections':[]}}}}

class Tests(unittest.TestCase):
    def test_valid_and_views(self):
        self.assertTrue(g.validate(CONFIG))
        self.assertEqual(g.paths(CONFIG),{'assets':'assets','family':'photos','spend':'spend','share':'share','static_view':'guide','recipes':'recipes','meal_plan':'meals'})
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

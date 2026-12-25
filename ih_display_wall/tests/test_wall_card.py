import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import main
import wall_card

def config():
    return {'rules_text':{'k_day':{'e':'sensor.example_day','b':"return 'Mon';"},'k_date':{'e':None,'b':"return '1 Jan';"}},
            'rules_class':{'k_head':{'e':'sun.sun','b':"return 'head';"}},
            'people':[{'name':'Sam','entity':'switch.example_home'}],'rooms':['Hall','Study'],
            'actions':{'warning_dismissed':'input_text.example_warning','msg_prefix':'input_text.example_msg_','dishwasher':'input_boolean.example_dish','wheel':'input_text.example_wheel'}}

class Tests(unittest.TestCase):
    def test_build_fills_every_marker(self):
        js=wall_card.build(config(),'v1')
        for marker in ('__RULES__','__CLASSES__','__SLUG__','__PEOPLE__','__ACTIONS__','__ROOMS__','__BUILD__'):self.assertNotIn(marker,js)
        self.assertIn('"switch.example_home"',js);self.assertIn('ACT.dishwasher',js);self.assertIn('Build: v1',js)

    def test_template_has_no_house_ids(self):
        text=wall_card.TEMPLATE.read_text()
        for word in ('input_text.','input_boolean.','switch.'):self.assertNotIn(word,text)

    def test_close_script_text_is_escaped_and_version_cleaned(self):
        c=config();c['rules_text']['k_day']['b']="return '</script>';"
        js=wall_card.build(c,'a b/../c');self.assertNotIn('</script>',js);self.assertIn('Build: ab..c',js)

    def test_invalid_configs_are_refused(self):
        bad=[]
        c=config();c['extra']=1;bad.append(c)
        c=config();c['rules_text']['K Bad']={'e':None,'b':''};bad.append(c)
        c=config();c['rules_text']['k_day']['e']='not an entity';bad.append(c)
        c=config();c['rules_text']['k_day']['b']='x'*(wall_card.MAX_BODY+1);bad.append(c)
        c=config();c['people'][0]['entity']='http://example.test';bad.append(c)
        c=config();c['people']=[{'name':'A','entity':'switch.a'}]*11;bad.append(c)
        c=config();del c['actions']['wheel'];bad.append(c)
        c=config();c['rooms']=['x']*11;bad.append(c)
        c=config();c['rooms']=[3];bad.append(c)
        c=config();c['actions']['dishwasher']='nope';bad.append(c)
        for c in bad:
            self.assertFalse(wall_card.validate(c))
            with self.assertRaises(ValueError):wall_card.build(c,'x')
        self.assertFalse(wall_card.validate([]))

    def test_old_script_keys_are_accepted_and_ignored(self):
        c=config();c['todo_js']='var OLD_TODO=1;';c['urgent_js']='var OLD_URGENT=1;'
        self.assertTrue(wall_card.validate(c));js=wall_card.build(c,'x')
        self.assertNotIn('OLD_TODO',js);self.assertNotIn('OLD_URGENT',js)

    def test_slug_is_filled_in(self):
        self.assertIn('var SLUG = "abc_ih_display_wall";',wall_card.build(config(),'x','abc_ih_display_wall'))

    def test_missing_lists_unfilled_rules(self):
        m=wall_card.missing(config());self.assertIn('k_alarm_v',m);self.assertNotIn('k_day',m);self.assertNotIn('k_head',m)

    def test_store_saves_privately_and_ignores_damage(self):
        with tempfile.TemporaryDirectory() as d:
            path=pathlib.Path(d)/'c.json';s=wall_card.WallCardConfig(path)
            self.assertIsNone(s.read());s.save(config());self.assertEqual(s.read(),config());self.assertEqual(os.stat(path).st_mode&0o777,0o600)
            before=path.read_bytes()
            with self.assertRaises(ValueError):s.save({'rules_text':{}})
            self.assertEqual(path.read_bytes(),before)
            path.write_text('{bad');self.assertIsNone(s.read())

    def test_http_import_preview_and_admin_only(self):
        class Store:
            def status(self):return {}
        with tempfile.TemporaryDirectory() as d:
            store=wall_card.WallCardConfig(pathlib.Path(d)/'c.json')
            handler=main.make_handler(Store(),True,peer='127.0.0.1',wallcard=store)
            server=ThreadingHTTPServer(('127.0.0.1',0),handler);threading.Thread(target=server.serve_forever,daemon=True).start()
            base='http://127.0.0.1:%d'%server.server_address[1]
            def call(path,body=None,kind='application/json'):
                req=urllib.request.Request(base+path,data=body,headers={'Content-Type':kind} if body is not None else {})
                try:
                    with urllib.request.urlopen(req) as r:return r.status,r.read()
                except urllib.error.HTTPError as e:return e.code,e.read()
            try:
                self.assertEqual(call('/api/wallcard/preview.js')[0],404)
                self.assertEqual(call('/api/wallcard/import',b'{"x":1}')[0],400)
                self.assertEqual(call('/api/wallcard/import',json.dumps(config()).encode(),'text/plain')[0],400)
                code,body=call('/api/wallcard/import',json.dumps(config()).encode());self.assertEqual(code,200);self.assertIn('k_alarm_v',json.loads(body)['missing'])
                self.assertEqual(json.loads(call('/api/wallcard/config')[1])['config'],config())
                code,body=call('/api/wallcard/preview.js?v=t9');self.assertEqual(code,200);self.assertIn(b'Build: t9',body)
                self.assertEqual(call('/api/wallcard/status')[0],200);self.assertEqual(call('/api/wallcard/nope')[0],404)
            finally:server.shutdown()
        # a caller that is not the ingress peer is refused
        handler=main.make_handler(Store(),True,peer='10.9.9.9',wallcard=wall_card.WallCardConfig('/nonexistent/c.json'))
        server=ThreadingHTTPServer(('127.0.0.1',0),handler);threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with self.assertRaises(urllib.error.HTTPError) as cm:urllib.request.urlopen('http://127.0.0.1:%d/api/wallcard/config'%server.server_address[1])
            self.assertEqual(cm.exception.code,403)
        finally:server.shutdown()

if __name__=='__main__':unittest.main()

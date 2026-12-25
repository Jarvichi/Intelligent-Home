import http.client
import json
import pathlib
import sys
import threading
import unittest
from http.server import HTTPServer

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import frames
import main

TASKS={'configured':True,'complete':True,'items':[{'title':'Bins','detail':'Tonight','priority':'high'}]}
ALERTS={'configured':True,'complete':True,'alerts':[{'kind':'smoke','title':'Smoke','short':'Smoke','dismissible':False}]}

class Profile:
    def __init__(self,tasks=TASKS,alerts=ALERTS):self.t=tasks;self.a=alerts
    def message_tasks(self):return self.t
    def alerts(self):return self.a

class TestRowsRoute(unittest.TestCase):
    def get(self,ingress,peer,profile,path='/api/rows'):
        s=HTTPServer(('127.0.0.1',0),main.make_handler(frames.Frames(''),ingress,peer,profile))
        threading.Thread(target=s.serve_forever,daemon=True).start();self.addCleanup(s.server_close);self.addCleanup(s.shutdown)
        c=http.client.HTTPConnection('127.0.0.1',s.server_port);c.request('GET',path);r=c.getresponse();body=r.read();c.close()
        return r.status,body
    def test_rows_served_without_token(self):
        status,body=self.get(True,'127.0.0.1',Profile())
        self.assertEqual(status,200)
        data=json.loads(body)
        self.assertEqual(data['tasks'],TASKS);self.assertEqual(data['alerts'],ALERTS)
        self.assertNotIn(b'oken',body)
    def test_partial_ok(self):
        status,body=self.get(True,'127.0.0.1',Profile(None,ALERTS))
        self.assertEqual(status,200);self.assertIsNone(json.loads(body)['tasks'])
    def test_both_missing_is_503(self):
        self.assertEqual(self.get(True,'127.0.0.1',Profile(None,None))[0],503)
    def test_no_profile_is_503(self):
        self.assertEqual(self.get(True,'127.0.0.1',None)[0],503)
    def test_wrong_peer_forbidden(self):
        self.assertEqual(self.get(True,'10.9.9.9',Profile())[0],403)
    def test_not_on_public_port(self):
        self.assertEqual(self.get(False,'127.0.0.1',Profile())[0],404)

if __name__=='__main__':unittest.main()

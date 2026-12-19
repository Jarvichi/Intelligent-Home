import http.client
import pathlib
import sys
import threading
import unittest
from http.server import HTTPServer
from urllib.parse import urlparse

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'app'))
import frames
import main

PNG=b'\x89PNG\r\n\x1a\nexample'

class Tests(unittest.TestCase):
    def start(self,peers):
        h=main.make_handler(frames.Frames(''),True,peers,snapshot=lambda:{'panels':[],'birthdays':[]},png_encoder=lambda x:PNG,render_only=True)
        s=HTTPServer(('127.0.0.1',0),h);threading.Thread(target=s.serve_forever,daemon=True).start();self.addCleanup(s.server_close);self.addCleanup(s.shutdown);return s.server_port
    def get(self,port,method,path):
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=3);self.addCleanup(c.close);c.request(method,path);r=c.getresponse();return r.status,r.read()
    def test_host_gets_picture(self):
        s=self.start(main.HOST_PEERS)
        self.assertEqual(self.get(s,'GET','/api/render.png?screen=birthdays')[0],200)
    def test_other_address_is_refused(self):
        s=self.start(('172.30.33.5','172.30.32.2'))
        self.assertEqual(self.get(s,'GET','/api/render.png?screen=main')[0],403)
    def test_unknown_screen_is_400(self):
        s=self.start(main.HOST_PEERS)
        self.assertEqual(self.get(s,'GET','/api/render.png?screen=zzz')[0],400)
    def test_only_the_picture_is_served(self):
        s=self.start(main.HOST_PEERS)
        self.assertEqual(self.get(s,'GET','/api/templates')[0],404)
        self.assertEqual(self.get(s,'POST','/api/sources/import')[0],404)
    def test_host_peers_are_exact(self):
        self.assertEqual(main.HOST_PEERS,('127.0.0.1','172.30.32.1'))

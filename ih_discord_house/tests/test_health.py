import http.server, json, pathlib, sys, threading, time, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
from features import house as H
import settings as ST

TOKEN = 'health-key-123'
LINE = 'All checked areas are working. Voice (speaker): OK, checked 5 s ago.'


class Fake(http.server.BaseHTTPRequestHandler):
    seen = []
    def log_message(self, *a): pass
    def do_GET(self):
        Fake.seen.append(self.path)
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            self.send_response(401); self.end_headers(); return
        b = json.dumps({'overall': 'OK', 'areas': [], 'line': LINE}).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(b)


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(('127.0.0.1', 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d' % cls.srv.server_port
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()

    def cfg(self, **kw): return ST.merge(dict({'health_url': self.url, 'health_token': TOKEN}, **kw))

    def test_ok(self):
        self.assertEqual(H.health_reply(self.cfg()), LINE)
        self.assertEqual(Fake.seen[-1], '/health/summary')

    def test_bad_token_no_leak(self):
        r = H.health_reply(self.cfg(health_token='wrong'))
        self.assertTrue(r.startswith('UNKNOWN')); self.assertNotIn('wrong', r)

    def test_unreachable(self):
        self.assertTrue(H.health_reply(self.cfg(health_url='http://127.0.0.1:1')).startswith('UNKNOWN'))

    def test_off_by_default(self):
        self.assertIn('not set up', H.health_reply(ST.merge({})))
        self.assertNotIn('system status', H.help_text(ST.merge({})))
        class Ctx: cfg = ST.merge({}); ha = None; discord = None; now = staticmethod(time.time)
        with self.assertRaises(AttributeError):   # falls through to the normal HA lookup (ha is None here): not intercepted
            H.Feature(Ctx()).reply_for('system status', None)

    def test_route_and_help(self):
        class Ctx: ha = None; discord = None; now = staticmethod(time.time)
        c = Ctx(); c.cfg = self.cfg()
        for t in ('system status', 'Health?', 'system'):
            self.assertEqual(H.Feature(c).reply_for(t, None), (LINE, None))
        self.assertIn('system status', H.help_text(c.cfg))


if __name__ == '__main__':
    unittest.main()

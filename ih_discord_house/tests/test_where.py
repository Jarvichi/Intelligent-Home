import http.server, json, pathlib, sys, threading, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
from features import house as H
import settings as ST

TOKEN = 'secret-token-123'
ANSWERS = {'andrew': 'Andrew is home, probably in the kitchen.', 'claire': 'Claire is out.', 'rob': 'Rob is home, room unknown.'}


class Fake(http.server.BaseHTTPRequestHandler):
    seen = []
    def log_message(self, *a): pass
    def do_GET(self):
        Fake.seen.append(self.path)
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            self.send_response(401); self.end_headers(); return
        p = self.path.split('person=')[-1]
        if p not in ANSWERS:
            self.send_response(404); self.end_headers(); return
        b = json.dumps({'person': p, 'home': True, 'room': 'kitchen', 'confidence': 'likely', 'evidence': [], 'age_s': 5, 'text': ANSWERS[p]}).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(b)


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(('127.0.0.1', 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d' % cls.srv.server_port
    @classmethod
    def tearDownClass(cls): cls.srv.shutdown()

    def cfg(self, **kw): return ST.merge(dict({'where_url': self.url, 'where_token': TOKEN}, **kw))

    def test_parse(self):
        for t in ("where is andrew", "Where's Claire?", "wheres rob", "where is Rob?!"):
            self.assertEqual(len(H.where_names(t)), 1, t)
        for t in ("who is where", "Who's where?", "where is everyone"):
            self.assertEqual(H.where_names(t), ['andrew', 'claire', 'rob'])
        for t in ("where is the bin", "status", "is andrew home", "where is andrew going"):
            self.assertIsNone(H.where_names(t), t)

    def test_one(self):
        self.assertEqual(H.where_reply(self.cfg(), ['claire']), ANSWERS['claire'])
        self.assertIn('/where?person=claire', Fake.seen[-1])

    def test_everyone(self):
        self.assertEqual(H.where_reply(self.cfg(), list(H.WHERE_NAMES)), "\n".join(ANSWERS[n] for n in H.WHERE_NAMES))

    def test_bad_token_no_leak(self):
        r = H.where_reply(self.cfg(where_token='wrong'), ['andrew'])
        self.assertIn("can't reach", r); self.assertIn('refused', r); self.assertNotIn('wrong', r)

    def test_unreachable(self):
        r = H.where_reply(self.cfg(where_url='http://127.0.0.1:1'), ['andrew', 'rob'])
        self.assertIn("can't reach the location service", r); self.assertEqual(r.count("can't reach"), 1)
        self.assertNotIn(TOKEN, r)

    def test_not_set_up(self):
        self.assertIn('not set up', H.where_reply(ST.merge({}), ['andrew']))

    def test_feature_route_and_help(self):
        import time
        class Ctx: cfg = None; ha = None; discord = None; now = staticmethod(time.time)
        c = Ctx(); c.cfg = self.cfg()
        f = H.Feature(c)
        self.assertEqual(f.reply_for('where is rob', None), (ANSWERS['rob'], None))
        self.assertIn('where is andrew', H.help_text(c.cfg))
        self.assertNotIn('where is andrew', H.help_text(ST.merge({})))

    def test_options_mapping(self):
        import main
        c = main.settings_from_options({'where_url': ' http://x:8862/ ', 'where_token': ' t '})
        self.assertEqual((c['where_url'], c['where_token']), ('http://x:8862', 't'))

if __name__ == '__main__': unittest.main()

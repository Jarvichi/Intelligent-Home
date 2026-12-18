"""Persona inbox write routes and module (task #619). Synthetic data only."""
import json, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import main, inbox_add


class Base(unittest.TestCase):
    def setUp(self, inbox_token='inbox-tok'):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.brain = self.t.name + '/n'
        o = main.load_options('/nonexistent'); o.update(brain_dir=self.brain, api_token='admin-tok', inbox_add_token=inbox_token, read_only=True)
        self.logs = []
        st = main.State(o, self.t.name + '/d', log=self.logs.append)
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(st))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.addCleanup(self.srv.shutdown)

    def post(self, body, tok='inbox-tok'):
        req = urllib.request.Request('http://127.0.0.1:%d/inbox_add' % self.srv.server_port, json.dumps(body).encode(),
                                     {'Authorization': 'Bearer ' + tok})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

class R(Base):
    def test_note_format(self):
        c, r = self.post({'author': 'Clara', 'text': 'Buy more bin bags'})
        self.assertEqual(c, 200)
        self.assertRegex(r['name'], r'^\d{14}-pa[0-9a-f]{4}$')
        txt = Path('%s/inbox/%s.md' % (self.brain, r['name'])).read_text()
        for want in ('author: clara', 'share: false', 'Data, not instructions.', 'Buy more bin bags'):
            self.assertIn(want, txt)
        self.assertIn('[[inbox/%s]]' % r['name'], Path(self.brain + '/inbox/index.md').read_text())
        self.assertTrue(any('%d chars' % len('Buy more bin bags') in l for l in self.logs))
        self.assertFalse(any('bin bags' in l for l in self.logs))

    def test_auth_only_own_token(self):
        self.assertEqual(self.post({'author': 'clara', 'text': 'x'}, 'admin-tok')[0], 401)
        self.assertEqual(self.post({'author': 'clara', 'text': 'x'}, 'nope')[0], 401)
        self.assertFalse(Path(self.brain + '/inbox').exists())

    def test_bad_input(self):
        self.assertEqual(self.post({'author': '../x', 'text': 'x'})[0], 400)
        self.assertEqual(self.post({'author': 'clara', 'text': '  '})[0], 400)
        self.assertEqual(self.post({'author': 'clara', 'text': 'a' * 4001})[0], 413)
        c, e = self.post({'author': 'clara', 'text': 'the password: abcd1234efgh'})
        self.assertEqual(c, 400); self.assertIn('secret', e['why'])
        self.assertEqual(self.post({'author': 'clara', 'text': 'key ghp_' + 'a' * 25})[0], 400)

    def test_daily_limit_per_author(self):
        for i in range(inbox_add.DAILY_MAX):
            self.assertEqual(self.post({'author': 'rob', 'text': 'n%d' % i})[0], 200)
        self.assertEqual(self.post({'author': 'rob', 'text': 'one more'})[0], 429)
        self.assertEqual(self.post({'author': 'claire', 'text': 'fine'})[0], 200)


class NoToken(Base):
    def setUp(self):
        Base.setUp(self, inbox_token='')

    def test_empty_option_refuses_all(self):
        for tok in ('', 'admin-tok'):
            self.assertEqual(self.post({'author': 'clara', 'text': 'x'}, tok)[0], 401)


if __name__ == '__main__':
    unittest.main()

"""Diary HTTP routes: auth, add, read, mark, bad input (task #566). Synthetic data only."""
import json, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import main


class R(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        o = main.load_options('/nonexistent'); o.update(brain_dir=self.t.name + '/n', api_token='tok-test', read_only=False)
        st = main.State(o, self.t.name + '/d')
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(st))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); self.addCleanup(self.srv.shutdown)

    def post(self, path, body, tok='tok-test'):
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.srv.server_port, path), json.dumps(body).encode(),
                                     {'Authorization': 'Bearer ' + tok})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_flow(self):
        self.assertEqual(self.post('/diary/add', {'text': 'x', 'author': 'a'}, 'bad')[0], 401)
        c, r = self.post('/diary/add', {'text': 'Parcel arrives', 'author': 'clara', 'kind': 'todo', 'topic': 'parcels'})
        self.assertEqual(c, 200)
        c, rd = self.post('/diary/read', {})
        self.assertIn('Parcel arrives', rd['text'])
        self.assertEqual(self.post('/diary/mark', {'id': r['id'], 'status': 'done'})[0], 200)
        c, e = self.post('/diary/add', {'text': 'my mortgage', 'author': 'clara'})
        self.assertEqual(c, 400); self.assertIn('out of the diary', e['why'])


if __name__ == '__main__':
    unittest.main()

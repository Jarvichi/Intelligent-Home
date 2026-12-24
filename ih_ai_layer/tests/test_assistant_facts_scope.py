"""assistant_facts token: may send /request with current_facts only (fake layer, local HTTP server)."""
import json, os, sys, threading, unittest, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from http.server import ThreadingHTTPServer
import ailayer, main


class FakeLayer:
    opts = {'api_token': 'adm', 'assistant_facts_token': 'fct'}
    data = '/tmp'
    def __init__(self): self.seen = []
    auth_scope = ailayer.Layer.auth_scope
    def stopped(self): return False
    def rate_ok(self): return True
    def request(self, obj): self.seen.append(obj); return 200, {'ok': True}
    def feedback(self, obj): return 200, {'ok': True}
    def ask_many(self, obj): return 200, {'ok': True}


class T(unittest.TestCase):
    def setUp(self):
        self.layer = FakeLayer()
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(self.layer))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def tearDown(self): self.srv.shutdown(); self.srv.server_close()

    def post(self, path, body, tok='fct'):
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.srv.server_port, path), json.dumps(body).encode(), {'Authorization': 'Bearer ' + tok})
        try:
            with urllib.request.urlopen(req) as r: return r.status
        except urllib.error.HTTPError as e: return e.code

    def test_current_facts_passes_and_is_cut(self):
        self.assertEqual(self.post('/request', {'capability': 'current_facts', 'text': 'x' * 500, 'caller': 'evil'}), 200)
        o = self.layer.seen[0]
        self.assertEqual(len(o['text']), 120); self.assertEqual(o['caller'], 'ih_assistant')

    def test_other_capability_refused(self):
        self.assertEqual(self.post('/request', {'capability': 'general_qa', 'text': 'hi'}), 403)
        self.assertEqual(self.post('/request', {'capability': 'current_facts', 'text': 'hi', 'model': 'x'}), 403)
        self.assertEqual(self.layer.seen, [])

    def test_other_paths_refused(self):
        for p in ('/feedback', '/ask_many', '/trust', '/jobs/ingest'):
            self.assertEqual(self.post(p, {'capability': 'current_facts'}), 403, p)

    def test_wrong_token(self):
        self.assertEqual(self.post('/request', {'capability': 'current_facts', 'text': 'a'}, 'nope'), 401)


if __name__ == '__main__':
    unittest.main()

import json, os, sys, tempfile, threading, unittest, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import main
import ui_server


class FakeStore:
    def __init__(self): self.log = []
    def log_outbox(self, e): self.log.append(e)
    def outbox_recent(self, kinds, limit=10): return [e for e in reversed(self.log) if e['kind'] in kinds][:limit]


class FakeApp:
    def __init__(self, live):
        self.stores = {'p1': FakeStore()}; self.got = []; self._live = live
    def is_live(self, k): return self._live
    def log(self, m): pass
    def remember_chat(self, k, who, text, msg_id=None, utc_ts=None): pass
    def event(self, k, b): self.got.append(b); return 200, {'ok': True, 'id': len(self.got)}


class Logic(unittest.TestCase):
    def test_live_splits_and_logs_lengths_only(self):
        a = FakeApp(True)
        code, r = main.Assistant.owner_message(a, 'p1', {'text': 'word ' * 400})
        self.assertEqual((code, r['sent'], r['parts']), (200, True, 3))
        self.assertEqual(a.got[0]['source'], 'owner_message')
        e = a.stores['p1'].log[-1]
        self.assertEqual((e['kind'], e['parts'], e['mode'], e['ok']), ('owner_message', 3, 'live', True))
        self.assertNotIn('text', e)

    def test_dry_hands_nothing_over(self):
        a = FakeApp(False)
        code, r = main.Assistant.owner_message(a, 'p1', {'text': 'hello'})
        self.assertEqual((code, r['dry'], r['sent']), (200, True, False))
        self.assertEqual(a.got, [])
        self.assertEqual(a.stores['p1'].log[-1]['mode'], 'dry')

    def test_empty_unknown_and_too_long(self):
        a = FakeApp(True)
        self.assertEqual(main.Assistant.owner_message(a, 'p1', {'text': '   '})[0], 400)
        self.assertEqual(main.Assistant.owner_message(a, 'zz', {'text': 'a'})[0], 404)
        code, r = main.Assistant.owner_message(a, 'p1', {'text': 'y' * 9000})
        self.assertEqual(code, 200)      # capped at 4000 characters, not refused
        self.assertEqual(r['chars'] <= 4000 + 40 * r['parts'], True)

    def test_event_limit_stops_partway(self):
        a = FakeApp(True)
        a.event = lambda k, b: (429, {'ok': False, 'why': 'limit'})
        code, r = main.Assistant.owner_message(a, 'p1', {'text': 'hi'})
        self.assertEqual((code, r['ok']), (429, False))

    def test_list_has_no_text(self):
        a = FakeApp(True); a.is_live = lambda k: True
        main.Assistant.owner_message(a, 'p1', {'text': 'secret words'})
        code, r = main.Assistant.owner_messages(a, 'p1')
        self.assertEqual(code, 200)
        self.assertEqual(len(r['messages']), 1)
        self.assertNotIn('secret', json.dumps(r))


class Api(BaseHTTPRequestHandler):
    seen = []
    def _go(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n)) if n else None
        Api.seen.append((self.command, self.path, self.headers.get('Authorization'), body))
        if self.path == '/status':
            out = {'ok': True, 'personas': {'b': {'live': False}, 'a': {'live': True}}}
        elif self.path.endswith('/owner_message'):
            out = {'ok': True, 'sent': True, 'parts': 1}
        else:
            out = {'ok': True, 'messages': []}
        b = json.dumps(out).encode()
        self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    do_GET = do_POST = _go
    def log_message(self, *a): pass


class UiServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = ThreadingHTTPServer(('127.0.0.1', 0), Api)
        threading.Thread(target=cls.api.serve_forever, daemon=True).start()
        cls.tmp = tempfile.TemporaryDirectory()
        with open(os.path.join(cls.tmp.name, 'options.json'), 'w') as f:
            json.dump({'api_token': 'tok-123'}, f)
        os.environ['IHP_DATA'] = cls.tmp.name
        os.environ['IHP_PORT'] = str(cls.api.server_address[1])
        ui_server.PEER = '127.0.0.1'
        cls.ui = ThreadingHTTPServer(('127.0.0.1', 0), ui_server.Handler)
        threading.Thread(target=cls.ui.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d' % cls.ui.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.api.shutdown(); cls.ui.shutdown(); cls.tmp.cleanup()

    def req(self, path, body=None, ctype='application/json'):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request(self.url + path, data=data, headers={'Content-Type': ctype} if data else {})
        try:
            with urllib.request.urlopen(r) as x: return x.status, json.loads(x.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b'{}') if e.headers.get('Content-Type', '').startswith('application/json') else {}

    def test_personas_sorted_and_token_added_server_side(self):
        Api.seen.clear()
        code, j = self.req('/api/personas')
        self.assertEqual([p['key'] for p in j['personas']], ['a', 'b'])
        self.assertEqual(Api.seen[-1][2], 'Bearer tok-123')
        self.assertNotIn('tok-123', json.dumps(j))

    def test_send_passes_text_to_persona_route(self):
        Api.seen.clear()
        code, j = self.req('/api/owner_message', {'persona': 'a', 'text': 'hi there'})
        self.assertEqual((code, j['ok']), (200, True))
        cmd, path, _, body = Api.seen[-1]
        self.assertEqual((cmd, path, body), ('POST', '/persona/a/owner_message', {'text': 'hi there'}))

    def test_bad_requests(self):
        self.assertEqual(self.req('/api/owner_message', {'persona': '../x', 'text': 'a'})[0], 400)
        self.assertEqual(self.req('/api/owner_message', {'persona': 'a'})[0], 400)
        self.assertEqual(self.req('/api/owner_message', {'persona': 'a', 'text': 'a'}, ctype='text/plain')[0], 415)
        self.assertEqual(self.req('/api/owner_messages?persona=a%2Fb')[0], 400)
        self.assertEqual(self.req('/api/owner_messages?persona=a')[0], 200)

    def test_only_ingress_peer(self):
        ui_server.PEER = '10.9.9.9'
        try:
            self.assertEqual(self.req('/api/personas')[0], 403)
            self.assertEqual(self.req('/api/owner_message', {'persona': 'a', 'text': 'a'})[0], 403)
        finally:
            ui_server.PEER = '127.0.0.1'

    def test_no_api_means_502_not_crash(self):
        old = os.environ['IHP_PORT']; os.environ['IHP_PORT'] = '1'
        try:
            self.assertEqual(self.req('/api/personas')[0], 502)
        finally:
            os.environ['IHP_PORT'] = old


if __name__ == '__main__':
    unittest.main()

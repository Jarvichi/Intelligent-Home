"""The ingress page: UI files, the threaded server, /api/status and /api/try (model stubbed)."""
import http.client, importlib.util, io, json, os, re, socket, sys, threading, unittest, wave
from pathlib import Path

ADDON = Path(__file__).resolve().parents[1]
UI = ADDON / 'app' / 'ui'
ROOT = ADDON.parent
sys.path.insert(0, str(ADDON / 'app'))
import ui_server  # noqa: E402

HUB = '/app/32c8114c_ih_orchestrator'


def ctx(**kw):
    stats = ui_server.Stats()
    stats.loaded()
    calls = []

    def synth(text, voice):
        calls.append((text, voice))
        return b'\x00\x01' * 2400, 24000
    c = {'version': '0.2.0', 'stats': stats, 'voices': {'bm_george': 'en-gb', 'af_heart': 'en-us'}, 'default_voice': 'bm_george',
         'speed': 1.0, 'wyoming_port': 10210, 'synth': synth, 'try_gap': 5.0, 'calls': calls}
    c.update(kw)
    return c


class Served:
    def __init__(self, c, peer='127.0.0.1'):
        self.c = c
        self.srv = ui_server.make_server(c, port=0, peer=peer, host='127.0.0.1')
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        h = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body) if not isinstance(body, (str, bytes)) else body
            h.setdefault('Content-Type', 'application/json')
        conn.request(method, path, body=data, headers=h)
        r = conn.getresponse()
        out = r.status, r.read(), r.getheader('Content-Type')
        conn.close()
        return out

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class UiFiles(unittest.TestCase):
    def test_files_exist_and_nav(self):
        for f in ('index.html', 'ui.js', 'ui.css', 'ui.json', 'ih-ui.js', 'ih-ui.css'):
            self.assertTrue((UI / f).is_file(), f)
        page = (UI / 'index.html').read_text()
        self.assertIn('<ih-nav data-home-href="%s"' % HUB, page)
        self.assertEqual((UI / 'ih-ui.js').read_text(), (ROOT / 'ih_ui' / 'components.js').read_text())
        self.assertEqual((UI / 'ih-ui.css').read_text(), (ROOT / 'ih_ui' / 'tokens.css').read_text())

    def test_no_external_urls_and_relative_assets(self):
        for f in ('index.html', 'ui.js', 'ui.css'):
            text = (UI / f).read_text()
            self.assertNotRegex(text, r'https?://', f)
            self.assertNotRegex(text, r'\s(src|href)="/', f)
        js = (UI / 'ui.js').read_text()
        self.assertNotRegex(js, r"fetch\('/")
        for bad in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'eval('):
            self.assertNotIn(bad, js)

    def test_ui_json(self):
        j = json.loads((UI / 'ui.json').read_text())
        for k in ('title', 'purpose', 'navigation', 'access'):
            self.assertTrue(j.get(k), k)

    def test_config_and_versions(self):
        cfg = (ADDON / 'config.yaml').read_text()
        version = re.search(r'^version: "([^"]+)"', cfg, re.M).group(1)
        for line in ('ingress: true', 'ingress_port: 8099', 'panel_admin: true', 'boot: manual'):
            self.assertRegex(cfg, r'(?m)^%s$' % re.escape(line))
        self.assertRegex(cfg, r'(?m)^panel_title: "IH · Kokoro"$')
        self.assertIn('## [%s]' % version, (ADDON / 'CHANGELOG.md').read_text())
        self.assertIn('VERSION = "%s"' % version, (ADDON / 'app' / 'server.py').read_text())


class Server(unittest.TestCase):
    def setUp(self):
        self.c = ctx()
        self.s = Served(self.c)
        self.addCleanup(self.s.close)

    def test_page_and_assets(self):
        code, body, ct = self.s.req('GET', '/')
        self.assertEqual((code, ct), (200, 'text/html; charset=utf-8'))
        self.assertIn(b'<ih-nav', body)
        for p in ('/ui.js', '/ui.css', '/ih-ui.js', '/ih-ui.css', '/ui.json'):
            self.assertEqual(self.s.req('GET', p)[0], 200, p)
        self.assertEqual(self.s.req('GET', '/nope')[0], 404)

    def test_idle_connection_does_not_block(self):
        idle = socket.create_connection(('127.0.0.1', self.s.port))      # connects and says nothing
        try:
            code, body, _ = self.s.req('GET', '/api/status')
            self.assertEqual(code, 200)
        finally:
            idle.close()

    def test_status_data(self):
        self.c['stats'].record('af_heart')
        code, body, _ = self.s.req('GET', '/api/status')
        d = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual((d['version'], d['model_loaded'], d['wyoming_port'], d['default_voice'], d['requests'], d['last_voice']),
                         ('0.2.0', True, 10210, 'bm_george', 1, 'af_heart'))
        self.assertEqual(d['voices'], [{'name': 'af_heart', 'language': 'en-us'}, {'name': 'bm_george', 'language': 'en-gb'}])
        self.assertIsNotNone(d['last_request'])
        self.assertNotRegex(body.decode().lower(), r'token|password|secret')

    def test_status_before_load(self):
        c = ctx()
        c['stats'] = ui_server.Stats()
        s = Served(c)
        self.addCleanup(s.close)
        d = json.loads(s.req('GET', '/api/status')[1])
        self.assertFalse(d['model_loaded'])
        self.assertIsNone(d['last_request'])
        self.assertEqual(s.req('POST', '/api/try', {'text': 'hi', 'voice': 'bm_george'})[0], 503)

    def test_try_returns_a_wav(self):
        code, body, ct = self.s.req('POST', '/api/try', {'text': 'Hello', 'voice': 'af_heart'})
        self.assertEqual((code, ct), (200, 'audio/wav'))
        with wave.open(io.BytesIO(body)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, 24000))
        self.assertEqual(self.c['calls'], [('Hello', 'af_heart')])
        self.assertEqual(json.loads(self.s.req('GET', '/api/status')[1])['tries'], 1)

    def test_try_rejects_bad_input(self):
        for body in ({'text': 'hi', 'voice': '../etc/passwd'}, {'text': 'hi', 'voice': 'zz_nope'}, {'text': 'hi'},
                     {'text': 'x' * 201, 'voice': 'bm_george'}, {'text': '   ', 'voice': 'bm_george'}, {'text': 5, 'voice': 'bm_george'}):
            self.assertEqual(self.s.req('POST', '/api/try', body)[0], 400, body)
        self.assertEqual(self.s.req('POST', '/api/try', 'not json')[0], 400)
        self.assertEqual(self.s.req('POST', '/api/try', '{"text":"hi"}', {'Content-Type': 'text/plain'})[0], 400)
        self.assertEqual(self.c['calls'], [])

    def test_try_text_at_the_limit_is_ok(self):
        self.assertEqual(self.s.req('POST', '/api/try', {'text': 'x' * 200, 'voice': 'bm_george'})[0], 200)

    def test_try_rate_limit(self):
        ok = {'text': 'one', 'voice': 'bm_george'}
        self.assertEqual(self.s.req('POST', '/api/try', ok)[0], 200)
        code, body, _ = self.s.req('POST', '/api/try', ok)
        self.assertEqual(code, 429)
        self.assertEqual(len(self.c['calls']), 1)

    def test_try_failure_is_a_generic_500(self):
        def boom(text, voice):
            raise RuntimeError('secret detail')
        s = Served(ctx(synth=boom))
        self.addCleanup(s.close)
        code, body, _ = s.req('POST', '/api/try', {'text': 'hi', 'voice': 'bm_george'})
        self.assertEqual(code, 500)
        self.assertNotIn(b'secret', body)


class Gateway(unittest.TestCase):
    def test_other_callers_get_403(self):
        s = Served(ctx(), peer='172.30.32.2')       # this test client is 127.0.0.1, not the gateway
        self.addCleanup(s.close)
        for method, path, body in (('GET', '/', None), ('GET', '/api/status', None), ('GET', '/ui.js', None),
                                   ('POST', '/api/try', {'text': 'hi', 'voice': 'bm_george'})):
            self.assertEqual(s.req(method, path, body)[0], 403, path)
        self.assertEqual(s.c['calls'], [])

    def test_default_peer_is_the_ingress_gateway(self):
        self.assertEqual(ui_server.INGRESS_PEER, '172.30.32.2')


if __name__ == '__main__':
    unittest.main()

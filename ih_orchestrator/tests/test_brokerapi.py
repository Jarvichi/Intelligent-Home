"""Tests for the secrets / settings / lookup broker (app/brokerapi.py, main.py routes) and its client (ihlib/broker.py).
Fake Supervisor, fake clock, temp folder, loopback HTTP server only. run: python3 ih_orchestrator/tests/test_brokerapi.py"""
import io, json, os, sys, tempfile, threading, unittest, urllib.error
from http.server import ThreadingHTTPServer
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'ih_orchestrator', 'app'))
sys.path.insert(0, ROOT)
import brokerapi
from ihlib import broker as client

SECRET = 'S3CR3T-VALUE-xyz'   # test value only
KEY = 'module-key-for-tests'
PREFIX = 'abc12345'
OPTS = {
    'enable_broker_api': True,
    'module_keys': [{'module': 'ih_work_runner', 'key': KEY}, {'module': 'other_mod', 'key': 'k2'}, {'module': 'ih_x', 'key': 'k3'}],
    'broker_secrets': [{'name': 'usage_trace_api_token', 'from': 'ih_usage_trace.api_token', 'allow': 'ih_work_runner'},
                       {'name': 'declared_by_nobody', 'from': 'ih_usage_trace.api_token', 'allow': 'ih_work_runner, other_mod'}],
    'broker_settings': [{'name': 'ha_note', 'value': 'plain'}],
}
MANIFESTS = [{'name': 'ih_work_runner', 'declares_secrets': ['usage_trace_api_token']},
             {'name': 'other_mod', 'declares_secrets': ['usage_trace_api_token']},      # declared but NOT allowed
             {'name': 'ih_usage_trace', 'port': 8848}]


def fake_sup(calls):
    def sup(method, path):
        calls.append((method, path))
        if path == '/addons/self/info':
            return {'slug': PREFIX + '_ih_orchestrator', 'repository': 'repo1'}
        if path == '/addons':
            return {'addons': [{'slug': PREFIX + '_ih_usage_trace', 'repository': 'repo1', 'state': 'started', 'version': '1.0'},
                               {'slug': PREFIX + '_ih_off', 'repository': 'repo1', 'state': 'stopped', 'version': '1.0'},
                               {'slug': 'zzz_ih_foreign', 'repository': 'repo2', 'state': 'started'}]}
        if path == '/addons/%s_ih_usage_trace/info' % PREFIX:
            return {'name': 'Usage Trace', 'options': {'api_token': SECRET}, 'network': {'8848/tcp': 8848}, 'ingress_port': 8849}
        if path == '/addons/%s_ih_off/info' % PREFIX:
            return {'name': 'Off', 'options': {}, 'ingress_port': 7000}
        raise RuntimeError('boom')
    return sup


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.t = [1000.0]
        self.calls, self.logs = [], []
        self.s = self.make(OPTS)

    def make(self, opts, sup=None):
        return brokerapi.Service(opts, sup or fake_sup(self.calls), lambda: MANIFESTS, health=lambda n: 'OK' if n == 'ih_usage_trace' else None,
                                 audit_path=os.path.join(self.tmp, 'audit.log'), log=self.logs.append, clock=lambda: self.t[0])

    def get(self, path, module='ih_work_runner', key=KEY, ip='127.0.0.1'):
        return self.s.handle(ip, module, brokerapi.token_for(module, key), path)

    # ---- secrets
    def test_secret_ok(self):
        c, b = self.get('/broker/secret/usage_trace_api_token')
        self.assertEqual((c, b['value']), (200, SECRET))

    def test_secret_needs_allow_and_declaration(self):
        self.assertEqual(self.get('/broker/secret/usage_trace_api_token', 'other_mod', 'k2')[0], 403)   # declared, not allowed
        self.assertEqual(self.get('/broker/secret/declared_by_nobody')[0], 403)                          # allowed, not declared
        self.assertEqual(self.get('/broker/secret/nope')[0], 403)                                        # unknown looks the same
        self.assertEqual(self.get('/broker/secret/usage_trace_api_token', 'ih_x', 'k3')[0], 403)         # key fine, nothing granted

    def test_secret_source_missing_or_supervisor_down(self):
        self.s = self.make(OPTS, sup=lambda m, p: (_ for _ in ()).throw(RuntimeError('x')))
        self.assertEqual(self.get('/broker/secret/usage_trace_api_token')[0], 503)

    def test_secret_empty_source(self):
        def sup(m, p):
            d = fake_sup([])(m, p)
            if p.endswith('_ih_usage_trace/info'):
                d['options'] = {'api_token': ''}
            return d
        self.s = self.make(OPTS, sup=sup)
        self.assertEqual(self.get('/broker/secret/usage_trace_api_token')[0], 503)

    def test_declares_must_be_a_list(self):
        self.s.manifests = lambda: [{'name': 'ih_work_runner', 'declares_secrets': 'usage_trace_api_token'}]
        self.assertEqual(self.get('/broker/secret/usage_trace_api_token')[0], 403)

    def test_cache_limits_supervisor_reads(self):
        for _ in range(5):
            self.get('/broker/secret/usage_trace_api_token')
        self.assertEqual(sum(1 for c in self.calls if c[1].endswith('_ih_usage_trace/info')), 1)

    # ---- settings and lookup
    def test_setting(self):
        self.assertEqual(self.get('/broker/setting/ha_note')[1]['value'], 'plain')
        self.assertEqual(self.get('/broker/setting/missing')[0], 404)

    def test_lookup(self):
        c, b = self.get('/broker/addon/ih_usage_trace')
        self.assertEqual(c, 200)
        self.assertEqual((b['slug'], b['up'], b['port'], b['health'], b['name']), ('ih_usage_trace', True, 8848, 'OK', 'Usage Trace'))
        self.assertEqual(b['url'], 'http://%s-ih-usage-trace:8848' % PREFIX)
        self.assertNotIn('options', b)
        self.assertNotIn(SECRET, json.dumps(b))
        self.assertEqual(self.get('/broker/addon/usage_trace')[1]['slug'], 'ih_usage_trace')   # short form
        c, b = self.get('/broker/addon/ih_off')
        self.assertEqual((b['up'], b['port']), (False, 7000))                                  # ingress port fallback
        self.assertEqual(self.get('/broker/addon/ih_foreign')[0], 404)                         # other repository: invisible

    # ---- auth and limits
    def test_auth(self):
        self.assertEqual(self.get('/broker/setting/ha_note', key='wrong')[0], 401)
        self.assertEqual(self.get('/broker/setting/ha_note', module='nobody', key='x')[0], 401)
        self.assertEqual(self.s.handle('127.0.0.1', 'ih_work_runner', None, '/broker/setting/ha_note')[0], 401)
        self.assertEqual(self.s.handle('127.0.0.1', 'ih_work_runner', KEY, '/broker/setting/ha_note')[0], 401)   # the raw key is not the token
        self.assertEqual(self.get('/broker/setting/ha_note', ip='.'.join(['8'] * 4))[0], 403)

    def test_off_by_default(self):
        self.s = self.make({'module_keys': OPTS['module_keys'], 'broker_settings': OPTS['broker_settings']})
        self.assertEqual(self.get('/broker/setting/ha_note')[0], 404)

    def test_rate_limit_and_window(self):
        for _ in range(brokerapi.RATE_MAX):
            self.assertEqual(self.get('/broker/setting/ha_note')[0], 200)
        self.assertEqual(self.get('/broker/setting/ha_note')[0], 429)
        self.t[0] += brokerapi.RATE_WINDOW + 1
        self.assertEqual(self.get('/broker/setting/ha_note')[0], 200)

    def test_failed_auth_lockout_per_address(self):
        for _ in range(brokerapi.FAIL_MAX):
            self.assertEqual(self.get('/broker/setting/ha_note', key='bad')[0], 401)
        self.assertEqual(self.get('/broker/setting/ha_note')[0], 429)          # even a right key waits
        self.assertEqual(self.get('/broker/setting/ha_note', ip='::1')[0], 200)   # another address is fine
        self.t[0] += brokerapi.FAIL_WINDOW + 1
        self.assertEqual(self.get('/broker/setting/ha_note')[0], 200)

    def test_bad_paths(self):
        self.assertEqual(self.get('/broker/secret/bad name!')[0], 400)
        self.assertEqual(self.get('/broker/secret/a/b')[0], 404)
        self.assertEqual(self.get('/broker/nothing/x')[0], 404)

    # ---- no values in logs, audit or status
    def test_values_never_in_audit_log_or_status(self):
        self.get('/broker/secret/usage_trace_api_token')
        self.get('/broker/secret/nope')
        self.get('/broker/setting/ha_note')
        self.get('/broker/setting/ha_note', key='bad')
        blob = '\n'.join(self.s.audit_tail()) + '\n'.join(self.logs) + json.dumps(self.s.status())
        for v in (SECRET, KEY, 'plain', brokerapi.token_for('ih_work_runner', KEY)):
            self.assertNotIn(v, blob)
        self.assertIn('usage_trace_api_token', blob)
        self.assertIn('unknown_secret', blob)

    def test_parsers_skip_bad_entries(self):
        self.assertEqual(brokerapi.parse_secrets([{'name': 'a b', 'from': 'ih_x.y'}, {'name': 'ok', 'from': 'notih.y'}, {'name': 'ok', 'from': 'ih_x'}, 5]), {})
        self.assertEqual(brokerapi.parse_secrets([{'name': 'ok', 'from': 'ih_x.y'}])['ok']['allow'], set())   # no allow = nobody


class ClientAndServer(unittest.TestCase):
    """The real HTTP routes of main.py with the real client, on loopback."""
    @classmethod
    def setUpClass(cls):
        import main
        cls.main = main
        cls.tmp = tempfile.mkdtemp()
        main.DATA = cls.tmp
        main.TOKEN = 'ingest-test-token'
        main.init_brokerapi(OPTS)
        main.BROKERAPI.sup = fake_sup([])
        main.BROKERAPI.manifests = lambda: MANIFESTS
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), main.H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()
        cls.main.BROKERAPI = None

    def test_round_trip(self):
        b = client.Broker(self.url, 'ih_work_runner', KEY)
        self.assertEqual(b.get_secret('usage_trace_api_token'), SECRET)
        self.assertEqual(b.get_setting('ha_note'), 'plain')
        self.assertEqual(b.find_addon('ih_usage_trace')['port'], 8848)

    def test_refusals_return_none_never_raise(self):
        self.assertIsNone(client.Broker(self.url, 'ih_work_runner', 'wrong').get_secret('usage_trace_api_token'))
        b = client.Broker(self.url, 'other_mod', 'k2')
        self.assertIsNone(b.get_secret('usage_trace_api_token'))
        self.assertEqual(b.last_error, 'http_403')
        self.assertIsNone(client.Broker('http://127.0.0.1:9', 'a', 'b', timeout=0.5).find_addon('ih_x'))
        self.assertIsNone(client.Broker('', '', '').get_setting('x'))
        self.assertIsNone(client.Broker(self.url, 'ih_work_runner', KEY).get_secret('bad name'))

    def test_audit_endpoint_needs_ingest_token(self):
        import urllib.request
        for hdr, want in (({}, 401), ({'Authorization': 'Bearer ingest-test-token'}, 200)):
            try:
                code = urllib.request.urlopen(urllib.request.Request(self.url + '/broker/audit', headers=hdr)).status
            except urllib.error.HTTPError as e:
                code = e.code
            self.assertEqual(code, want)


class ClientBehaviour(unittest.TestCase):
    def test_cache_stale_fallback_and_retry_gap(self):
        t, n, up = [0.0], [0], [True]

        class R(io.BytesIO):
            status = 200
            def __enter__(s): return s
            def __exit__(s, *a): pass

        def opener(req, timeout=0):
            n[0] += 1
            if not up[0]:
                raise urllib.error.URLError('down')
            return R(json.dumps({'name': 'x', 'value': 'v1'}).encode())
        b = client.Broker('http://h:1', 'm', 'k', ttl=60, retry_after=30, opener=opener, clock=lambda: t[0])
        self.assertEqual(b.get_secret('x'), 'v1'); self.assertEqual(b.get_secret('x'), 'v1'); self.assertEqual(n[0], 1)
        up[0] = False; t[0] = 100
        self.assertEqual(b.get_secret('x'), 'v1')                    # broker down: last good value
        self.assertEqual(n[0], 2); self.assertEqual(b.last_error, 'URLError')
        t[0] = 110; self.assertEqual(b.get_secret('x'), 'v1'); self.assertEqual(n[0], 2)   # inside retry gap: no new request
        t[0] = 200; b.get_secret('x'); self.assertEqual(n[0], 3)

    def test_no_stale_when_disabled(self):
        t = [0.0]
        ok = [True]

        class R(io.BytesIO):
            def __enter__(s): return s
            def __exit__(s, *a): pass
        def opener(req, timeout=0):
            if not ok[0]:
                raise OSError('x')
            return R(b'{"value":"v"}')
        b = client.Broker('http://h:1', 'm', 'k', stale_ok=False, opener=opener, clock=lambda: t[0])
        self.assertEqual(b.get_secret('x'), 'v'); ok[0] = False; t[0] = 100
        self.assertIsNone(b.get_secret('x'))

    def test_token_matches_server(self):
        self.assertEqual(client.token_for('m', 'k'), brokerapi.token_for('m', 'k'))


if __name__ == '__main__':
    unittest.main()

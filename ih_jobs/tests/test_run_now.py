import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import main as M
import ui_server

TOKEN = 't' * 24


def make_module(tmp, **extra):
    p = os.path.join(tmp, 'options.json')
    json.dump(dict({'files_token': TOKEN}, **extra), open(p, 'w'))
    mod = M.Module(M.load_options(p), data=tmp)
    mod.calls = []
    mod.dispatch = lambda name, trigger='manual': (mod.calls.append((name, trigger)), True)[1]
    return mod


class RunNowRule(unittest.TestCase):
    def test_known_job_runs_and_reports_mode(self):
        with tempfile.TemporaryDirectory() as d:
            mod = make_module(d)
            code, out = mod.run_now('metoffice', now=1000.0)
            self.assertEqual((code, out['ok'], out['job'], out['mode']), (200, True, 'metoffice', 'dry'))   # dry stays dry
            self.assertEqual(mod.calls, [('metoffice', 'manual')])

    def test_unknown_job_is_400_and_not_run(self):
        with tempfile.TemporaryDirectory() as d:
            mod = make_module(d)
            for bad in ('nope', '', '../x', None):
                self.assertEqual(mod.run_now(bad)[0], 400)
            self.assertEqual(mod.calls, [])

    def test_registered_child_is_allowed(self):
        with tempfile.TemporaryDirectory() as d:
            mod = make_module(d)
            mod.children['kid'] = {'mode': 'live'}
            code, out = mod.run_now('kid', now=5.0)
            self.assertEqual((code, out['mode']), (200, 'live'))

    def test_rate_limit_one_per_30s_per_job(self):
        with tempfile.TemporaryDirectory() as d:
            mod = make_module(d)
            self.assertEqual(mod.run_now('metoffice', now=100.0)[0], 200)
            self.assertEqual(mod.run_now('metoffice', now=110.0)[0], 429)
            self.assertEqual(mod.run_now('backupstore', now=110.0)[0], 200)   # another job is not limited
            self.assertEqual(mod.run_now('metoffice', now=130.5)[0], 200)
            self.assertEqual(len(mod.calls), 3)


class RunNowHttp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.mod = make_module(self.tmp.name)
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), M.make_handler(self.mod))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.tmp.cleanup()

    def post(self, path, token=TOKEN):
        h = {'Authorization': 'Bearer ' + token} if token is not None else {}
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (self.port, path), data=b'{}', method='POST', headers=h)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_token_check(self):
        self.assertEqual(self.post('/run/metoffice', token=None)[0], 401)
        self.assertEqual(self.post('/run/metoffice', token='wrong')[0], 401)
        self.assertEqual(self.mod.calls, [])

    def test_ok_unknown_and_limit(self):
        code, out = self.post('/run/metoffice')
        self.assertEqual((code, out['ok'], out['mode']), (200, True, 'dry'))
        self.assertEqual(self.post('/run/metoffice')[0], 429)
        self.assertEqual(self.post('/run/unknown')[0], 400)

    def test_no_token_configured_refuses(self):
        self.mod.opts['files_token'] = ''
        self.assertEqual(self.post('/run/metoffice', token='')[0], 403)


class UiProxy(unittest.TestCase):
    def test_bad_names_and_missing_token(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'o.json'); json.dump({}, open(p, 'w'))
            self.assertEqual(ui_server.run_job({'job': '../x'}, options=p)[0], 400)
            self.assertEqual(ui_server.run_job({}, options=p)[0], 400)
            self.assertEqual(ui_server.run_job({'job': 'metoffice'}, options=p)[0], 503)

    def test_forwards_with_token_and_hides_it(self):
        seen = {}

        class R:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return b'{"ok": true, "job": "metoffice", "mode": "dry"}'

        def opener(req, timeout=0):
            seen['url'] = req.full_url; seen['auth'] = req.get_header('Authorization'); return R()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'o.json'); json.dump({'files_token': TOKEN}, open(p, 'w'))
            code, out = ui_server.run_job({'job': 'metoffice'}, opener=opener, options=p)
        self.assertEqual((code, out['ok'], out['mode']), (200, True, 'dry'))
        self.assertTrue(seen['url'].endswith('/run/metoffice'))
        self.assertEqual(seen['auth'], 'Bearer ' + TOKEN)
        self.assertNotIn(TOKEN, json.dumps(out))


if __name__ == '__main__':
    unittest.main()

"""Kindle listener: token check, GET-only, whitelist of paths, trimmed payload; plus the kiosk helpers of house-iso.js under node."""
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ui_server as U  # noqa: E402

JS = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'app', 'ui', 'house-iso.js'))


class Token(unittest.TestCase):
    def test_compare(self):
        self.assertTrue(U.kindle_token_ok('abc', 'abc'))
        self.assertFalse(U.kindle_token_ok('abd', 'abc'))
        self.assertFalse(U.kindle_token_ok('', ''))        # no token configured: listener refuses everything
        self.assertFalse(U.kindle_token_ok(None, None))
        self.assertFalse(U.kindle_token_ok('', 'abc'))

    def test_payload_trimmed(self):
        p = U.kindle_payload({'ha_ok': True, 'tabs': [1], 'data': {'floor': {'a': 1}, 'security': {'b': 2}, 'networks': {'ip': 'x'}, 'batteries': {}}})
        self.assertEqual(sorted(p['data']), ['floor', 'security'])
        self.assertEqual(p['tabs'], [])
        self.assertEqual(U.kindle_payload(None)['data'], {})


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        with open(os.path.join(cls.tmp, 'options.json'), 'w') as f:
            json.dump({'kindle_token': 'sekrit'}, f)
        cls.old = (U.DATA, dict(U._cache))
        U.DATA = cls.tmp
        U._cache.update({'t': 1e18, 'v': {'ha_ok': True, 'tabs': [{'slug': 'networks'}], 'data': {'floor': {'rooms': {}}, 'networks': {'x': 1}}}})
        cls.srv = U.make_kindle_server(0, '127.0.0.1')
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        U.DATA = cls.old[0]
        U._cache.update(cls.old[1])
        shutil.rmtree(cls.tmp)

    def req(self, method, path, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        return r.status, r.read()

    def test_needs_token(self):
        self.assertEqual(self.req('GET', '/kindle')[0], 403)
        self.assertEqual(self.req('GET', '/kindle?t=wrong')[0], 403)
        self.assertEqual(self.req('GET', '/api/house')[0], 403)

    def test_page_and_assets(self):
        st, body = self.req('GET', '/kindle?mode=doors&floor=ground&t=sekrit')
        self.assertEqual(st, 200)
        self.assertIn(b'/house-kindle.js?t=sekrit', body)
        for a in ('/house-iso.js', '/house-kindle.js', '/kindle.css'):
            self.assertEqual(self.req('GET', a + '?t=sekrit')[0], 200, a)

    def test_bearer_and_data(self):
        st, body = self.req('GET', '/api/house', {'Authorization': 'Bearer sekrit'})
        self.assertEqual(st, 200)
        j = json.loads(body)
        self.assertEqual(sorted(j['data']), ['floor'])

    def test_only_whitelist_and_get(self):
        for p in ('/', '/index.html', '/house.js', '/ui.css', '/api/avatar/x', '/api/battery/stock', '/healthz'):
            self.assertEqual(self.req('GET', p + '?t=sekrit')[0], 404, p)
        for m in ('POST', 'PUT', 'DELETE', 'PATCH'):
            self.assertEqual(self.req(m, '/api/battery/stock?t=sekrit')[0], 405, m)


@unittest.skipUnless(shutil.which('node'), 'node not installed')
class Kiosk(unittest.TestCase):
    def node(self, expr):
        r = subprocess.run(['node', '-e', "const I=require(%s);console.log(JSON.stringify(%s))" % (json.dumps(JS), expr)], capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_alert_by_mode(self):
        info = "{openings:[{kind:'door',open:true,unlocked:false}],motion:false}"
        self.assertEqual(self.node("[I.kioskAlert(%s,'heat'),I.kioskAlert(%s,'doors'),I.kioskAlert(%s,'alarm')]" % (info, info, info)), [False, True, True])
        self.assertEqual(self.node("[I.kioskAlert({motion:true},'doors'),I.kioskAlert({motion:true},'alarm')]"), [False, True])

    def test_label_text(self):
        self.assertEqual(self.node("I.kioskText({},'doors')"), 'No data')
        self.assertEqual(self.node("I.kioskText({openings:[{kind:'lock',unlocked:true}]},'doors')"), 'UNLOCKED')
        self.assertEqual(self.node("I.kioskText({openings:[{kind:'door'}]},'doors')"), 'shut')
        self.assertIsNone(self.node("I.kioskText({temp:21},'heat')"))
        self.assertEqual(self.node("I.kioskText({},'heat')"), 'No data')


if __name__ == '__main__':
    unittest.main()

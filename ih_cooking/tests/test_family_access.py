"""Family (non-admin) access to the Cooking page: the server refuses everything that is not on the family list."""
import http.client
import json
import pathlib
import sys
import threading
import time
import types
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

APP = pathlib.Path(__file__).resolve().parents[1] / 'app'
sys.path.insert(0, str(APP))
import access
import main

USERS = [{'id': 'boss', 'is_owner': True}, {'id': 'adm', 'group_ids': ['system-admin']},
         {'id': 'fam', 'group_ids': ['system-users']}, {'id': 'gone', 'is_owner': True, 'is_active': False}]
ADMIN_ONLY = [('GET', '/api/cook'), ('POST', '/api/cook'), ('POST', '/api/cook/stop'), ('POST', '/api/recipes'),
              ('PUT', '/api/recipes/sample'), ('PUT', '/api/usual-week'), ('GET', '/api/publication'), ('GET', '/api/not-a-route'),
              ('POST', '/api//cook'), ('POST', '/api/cook/')]
FAMILY = [('GET', '/api/recipes'), ('GET', '/api/recipes/sample'), ('GET', '/api/plan'), ('PUT', '/api/plan'),
          ('GET', '/api/usual-week'), ('GET', '/api/staples'), ('PUT', '/api/staples/state'),
          ('POST', '/api/shopping/preview'), ('POST', '/api/shopping/apply')]


class FakeHA:
    def __init__(self, fail=False):
        self.fail = fail

    def ws(self, message):
        if self.fail:
            raise OSError('down')
        return USERS


class FamilyAccessTests(unittest.TestCase):
    def setUp(self):
        access._admins.update(t=0.0, ids=frozenset())
        self.ha = FakeHA()
        patcher = mock.patch.object(access, 'get_ha', lambda: self.ha)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.called = []
        api = mock.patch.object(main, 'ingress_api', lambda st, method, p, body: (self.called.append((method, p)), (200, {}))[1])
        api.start()
        self.addCleanup(api.stop)
        st = types.SimpleNamespace(opts={}, clock=time.time, invocation_line=lambda *a: None, secrets=[], log=lambda *a: None)
        server = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(st, ingress=True, ingress_ips=('127.0.0.1',)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def call(self, method, path, user=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=3)
        try:
            conn.request(method, path, body=None if method == 'GET' else '{}', headers={access.USER_HEADER: user} if user else {})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def test_family_and_unknown_are_refused_admin_routes(self):
        for user in ('fam', 'gone', 'stranger', None):
            for method, path in ADMIN_ONLY:
                with self.subTest(user=user, method=method, path=path):
                    self.assertEqual(self.call(method, path, user)[0], 403)
        self.assertEqual(self.called, [])

    def test_family_routes_are_open(self):
        for method, path in FAMILY:
            with self.subTest(method=method, path=path):
                self.assertEqual(self.call(method, path, 'fam')[0], 200)
        self.assertEqual(len(self.called), len(FAMILY))

    def test_admins_reach_everything(self):
        for user in ('boss', 'adm'):
            for method, path in ADMIN_ONLY:
                self.assertEqual(self.call(method, path, user)[0], 200)

    def test_me(self):
        self.assertEqual(self.call('GET', '/api/me', 'boss'), (200, {'admin': True}))
        self.assertEqual(self.call('GET', '/api/me', 'fam'), (200, {'admin': False}))
        self.assertEqual(self.call('GET', '/api/me'), (200, {'admin': False}))

    def test_failed_first_lookup_is_family(self):
        self.ha.fail = True
        self.assertEqual(self.call('POST', '/api/cook', 'boss')[0], 403)

    def test_page_opens_to_family_and_hides_admin_buttons(self):
        config = (APP.parent / 'config.yaml').read_text()
        self.assertIn('panel_admin: false', config)
        html = (APP / 'ui' / 'index.html').read_text()
        self.assertRegex(html, r'<button id="new"[^>]* hidden>')
        self.assertIn('${ADMIN?', (APP / 'ui' / 'ui.js').read_text())
        self.assertIn('editable&&ADMIN', (APP / 'ui' / 'meal-plan.js').read_text())


if __name__ == '__main__':
    unittest.main()

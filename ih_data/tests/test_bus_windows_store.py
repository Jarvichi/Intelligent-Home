"""ih_data: stored bus windows (PUT/GET/DELETE /data/bus/windows): validation, admin list, fallback to the option, policy rebuilt. No network."""
import http.client, json, os, sys, tempfile, threading, unittest
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
import main as MAIN
from ihlib import db as ihdb

TZ = ZoneInfo('Europe/London')
TOK_ADMIN, TOK_READ = 'admin-token-0123456789ab', 'reader-token-0123456789a'


class FakeHA:
    def get(self, path, timeout=30):
        raise OSError('no')


class Clock:
    t = datetime(2026, 12, 5, 6, 0, tzinfo=TZ).timestamp()      # Saturday

    def __call__(self):
        return self.t


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.db.close)

    def hub(self, **extra):
        opts = {'clients': ['admin:' + TOK_ADMIN, 'reader:' + TOK_READ], 'bus_admin_clients': ['admin'], 'bods_api_key': 'k', 'bus_windows': ['mon@07:45']}
        opts.update(extra)
        return H.Hub(self.db, FakeHA(), opts, clock=Clock())

    def serve(self, hub):
        srv = MAIN.Server(('127.0.0.1', 0), MAIN.make_handler(hub))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def call(self, port, method, body=None, tok=TOK_ADMIN, path='/data/bus/windows'):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        data = json.dumps(body).encode() if body is not None else None
        h = {'Authorization': 'Bearer ' + tok} if tok else {}
        if data:
            h['Content-Length'] = str(len(data))
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        return r.status, json.loads(r.read())

    def is_open(self, h, hh, mm, day=5):
        return h.bus.policy.check(datetime(2026, 12, day, hh, mm, tzinfo=TZ).timestamp())['open']

    def test_option_until_first_save_then_stored_then_delete(self):
        h = self.hub()
        p = self.serve(h)
        self.assertEqual(self.call(p, 'GET', tok=TOK_READ), (200, {'ok': True, 'windows': ['mon@07:45'], 'source': 'option'}))
        self.assertFalse(self.is_open(h, 7, 30))                       # Saturday: the option only opens Monday
        code, b = self.call(p, 'PUT', {'windows': ['sat@07:00-09:00', 'STOP1:mon,tue@07:45-25+25']})
        self.assertEqual((code, b['source'], b['windows']), (200, 'stored', ['sat@07:00-09:00', 'STOP1:mon,tue@07:45-25+25']))
        self.assertEqual(self.call(p, 'GET', tok=TOK_READ)[1]['source'], 'stored')
        self.assertTrue(self.is_open(h, 7, 30))                        # policy rebuilt without a restart
        self.assertFalse(self.is_open(h, 9, 30))
        self.assertFalse(self.is_open(h, 7, 5, day=7))                # Monday 07:05: only the stored lines apply
        code, b = self.call(p, 'DELETE')
        self.assertEqual((code, b['source'], b['windows']), (200, 'option', ['mon@07:45']))
        self.assertFalse(self.is_open(h, 7, 30))
        self.assertTrue(self.is_open(h, 7, 30, day=7))

    def test_stored_survives_new_hub(self):
        self.call(self.serve(self.hub()), 'PUT', {'windows': ['sat@07:00-09:00']})
        h2 = self.hub()
        self.assertTrue(self.is_open(h2, 8, 0))
        self.assertEqual(h2.bus_windows('admin')[1]['source'], 'stored')

    def test_bad_line_rejected_nothing_stored(self):
        h = self.hub()
        p = self.serve(h)
        code, b = self.call(p, 'PUT', {'windows': ['sat@07:00-09:00', 'funday@07:00', 'mon@25:00', 'mon@09:00-08:00', '', 'mon@07:45-300']})
        self.assertEqual(code, 400)
        self.assertFalse(b['ok'])
        self.assertEqual(b['bad'], ['funday@07:00', 'mon@25:00', 'mon@09:00-08:00', '', 'mon@07:45-300'])
        self.assertEqual(self.call(p, 'GET')[1]['source'], 'option')
        self.assertEqual(self.call(p, 'PUT', {'windows': 'mon@07:45'})[0], 400)
        self.assertEqual(self.call(p, 'PUT', {'windows': [5]})[0], 400)
        self.assertEqual(self.call(p, 'PUT', {'nope': []})[0], 400)

    def test_weekend_and_weekday_lines_accepted(self):
        for line in ('sat@07:00-09:00', 'sat,sun@08:00', 'mon,tue,wed,thu,fri@07:45-25+25', 'STOP1:wed@07:45+25'):
            self.assertEqual(self.hub().put_bus_windows('admin', {'windows': [line]})[0], 200, line)

    def test_non_admin_403_and_empty_admin_list(self):
        p = self.serve(self.hub())
        self.assertEqual(self.call(p, 'PUT', {'windows': ['sat@07:00-09:00']}, tok=TOK_READ)[0], 403)
        self.assertEqual(self.call(p, 'DELETE', tok=TOK_READ)[0], 403)
        self.assertEqual(self.call(p, 'GET')[1]['source'], 'option')
        p2 = self.serve(self.hub(bus_admin_clients=[]))
        self.assertEqual(self.call(p2, 'PUT', {'windows': ['sat@07:00-09:00']})[0], 403)
        self.assertEqual(self.call(p2, 'PUT', {'windows': []}, tok='wrong-token')[0], 401)

    def test_empty_stored_list_means_no_windows(self):
        h = self.hub()
        self.assertEqual(h.put_bus_windows('admin', {'windows': []})[0], 200)
        self.assertEqual(h.bus_windows('admin')[1], {'ok': True, 'windows': [], 'source': 'stored'})
        self.assertTrue(self.is_open(h, 3, 0))

    def test_client_topics_restriction(self):
        h = self.hub(client_topics=['admin:weather'])
        self.assertEqual(h.put_bus_windows('admin', {'windows': []})[0], 403)
        self.assertEqual(h.bus_windows('admin')[0], 403)


if __name__ == '__main__':
    unittest.main()

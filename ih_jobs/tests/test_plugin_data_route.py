"""GET /plugin/<name> data view (0.56.0): birthdays_feed and contracts, authenticated, read-only. Fake people notes and fake contracts only."""
import datetime
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import main as M
import pluginhost
from plugins import birthdays_feed as B
from plugins import contracts as C

TOK = 't' * 24
NOW = datetime.datetime(2026, 12, 3, 9, 0)
ROWS = [{'id': 'car', 'name': 'Test car lease', 'kind': 'car lease', 'start': '2024-01-15', 'end': '2027-03-10', 'who': ['zed']},
        {'id': 'ins', 'name': 'Test insurance', 'kind': 'insurance', 'start': '2026-01-01', 'end': '2026-12-20', 'who': ['kit']}]


def note(root, rel, title, body):
    p = os.path.join(root, 'people', rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w').write('---\ntitle: "%s"\n---\n%s\n' % (title, body))


class DataRoute(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        d = self.t.name
        self.brain = os.path.join(d, 'brain'); os.makedirs(self.brain)
        note(self.brain, 'friends/bob.md', 'Bob Example', 'Birthday 3 December')
        note(self.brain, 'family/amy.md', 'Amy Tester', 'Birthday 5 December')
        os.makedirs(os.path.join(d, 'contracts'))
        json.dump(ROWS, open(os.path.join(d, 'contracts', 'contracts.json'), 'w'))
        opts = {'files_token': TOK, 'plugins': [{'name': 'birthdays_feed', 'settings': json.dumps({'folder': self.brain})}, {'name': 'contracts'}]}
        self.mod = M.Module(M.load_options(self._opts(opts)), data=d)
        self.mod.plugins = pluginhost.Host(self.mod.opts, data=d, clock=lambda: NOW)
        old = M.DATA; M.DATA = d; self.addCleanup(setattr, M, 'DATA', old)
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), M.make_handler(self.mod))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.srv.shutdown(), self.srv.server_close()))

    def _opts(self, o):
        p = os.path.join(self.t.name, 'options.json'); json.dump(o, open(p, 'w')); return p

    def get(self, path, tok=TOK):
        h = {'Authorization': 'Bearer ' + tok} if tok else {}
        try:
            with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d%s' % (self.srv.server_address[1], path), headers=h), timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, None

    def test_auth_required(self):
        self.assertEqual(self.get('/plugin/birthdays_feed', None)[0], 401)
        self.assertEqual(self.get('/plugin/contracts', 'bad')[0], 401)
        self.mod.opts['files_token'] = ''
        self.assertEqual(self.get('/plugin/contracts')[0], 403)

    def test_birthdays(self):
        code, o = self.get('/plugin/birthdays_feed')
        self.assertEqual(code, 200)
        self.assertEqual(o['week7'], ['Bob|0', 'Amy|2'])
        self.assertEqual(o['upcoming'], 'Amy|2')            # friend today has no Kindle line
        self.assertEqual((o['count'], [i['n'] for i in o['items']]), (3, ['Bob', 'Amy', 'Bob']))   # next 8, looks 366 days ahead
        self.assertEqual(self.get('/plugin/birthdays_feed/data')[1], o)
        self.assertEqual(self.get('/plugin/birthdays_feed/')[1], o)

    def test_contracts(self):
        code, o = self.get('/plugin/contracts')
        self.assertEqual((code, o['count']), (200, 2))
        self.assertEqual([r['id'] for r in o['rows']], ['ins', 'car'])      # sorted by end date
        self.assertEqual(o['rows'][0]['days_left'], 17)
        self.assertIn('| Test car lease |', o['md'])

    def test_errors(self):
        self.assertEqual(self.get('/plugin/nope')[0], 404)
        self.assertEqual(self.get('/plugin/car_log')[0], 404)               # plugin without a data view
        self.assertEqual(self.get('/plugin/contracts/other')[0], 404)
        os.remove(os.path.join(self.t.name, 'contracts', 'contracts.json'))
        self.assertEqual(self.get('/plugin/contracts')[0], 404)

    def test_missing_people_folder(self):
        self.mod.plugins.cfg['birthdays_feed']['settings'] = json.dumps({'folder': '/nonexistent-x'})
        self.assertEqual(self.get('/plugin/birthdays_feed')[0], 503)

    def test_read_only(self):
        before = sorted(os.listdir(os.path.join(self.t.name, 'contracts')))
        self.get('/plugin/contracts')
        self.assertEqual(sorted(os.listdir(os.path.join(self.t.name, 'contracts'))), before)


if __name__ == '__main__':
    unittest.main()

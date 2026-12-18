"""Persona inbox write (task #619): dry mode, forwarding to ih_brain, limit, refusals. Synthetic data only."""
import io, json, os, sys, tempfile, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from store import PersonaStore
from main import Assistant
import inboxadd


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class T(unittest.TestCase):
    def make(self, live=False, token='inbox-tok'):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        a.clock = lambda: 1793955600.0; a.tz = None
        a.stores = {'aa': PersonaStore(self.tmp.name, 'aa', a.clock)}
        a.opts = {'mode': 'live' if live else 'dry', 'brain_url': 'http://brain.test:8820', 'inbox_add_token': token}
        a.cfg = {'aa': {'live': live}}
        self.logs = []; a.log = self.logs.append
        self.sent = []
        def opener(req, timeout=None):
            self.sent.append((req.full_url, req.get_header('Authorization'), json.loads(req.data)))
            return Resp(json.dumps({'ok': True, 'name': '20261218100000-pa1234', 'chars': 5}).encode())
        a.inbox_opener = opener
        return a

    def test_dry_sends_nothing_and_logs_length_only(self):
        a = self.make()
        code, out = a.inbox_add('aa', {'text': 'Remember the bins'})
        self.assertEqual((code, out['dry'], out['filed']), (200, True, False))
        self.assertEqual(self.sent, [])
        self.assertTrue(any('17 chars' in l for l in self.logs))
        self.assertFalse(any('bins' in l for l in self.logs))

    def test_live_forwards_with_persona_as_author(self):
        a = self.make(live=True)
        code, out = a.inbox_add('aa', {'text': 'Remember the bins', 'author': 'someone-else'})
        self.assertEqual((code, out['filed']), (200, True))
        url, auth, body = self.sent[0]
        self.assertEqual(url, 'http://brain.test:8820/inbox_add')
        self.assertEqual(auth, 'Bearer inbox-tok')
        self.assertEqual(body, {'author': 'aa', 'text': 'Remember the bins'})
        self.assertNotIn('inbox-tok', json.dumps(out))
        self.assertFalse(any('bins' in l or 'inbox-tok' in l for l in self.logs))

    def test_limit_10_a_day_then_429(self):
        a = self.make()
        for i in range(inboxadd.DAILY_MAX):
            self.assertEqual(a.inbox_add('aa', {'text': 'n%d' % i})[0], 200)
        self.assertEqual(a.inbox_add('aa', {'text': 'one more'})[0], 429)

    def test_refusals(self):
        a = self.make(live=True)
        self.assertEqual(a.inbox_add('aa', {})[0], 400)
        self.assertEqual(a.inbox_add('aa', {'text': 'x' * 4001})[0], 413)
        self.assertEqual(a.inbox_add('aa', {'text': 'my password: abcd1234efgh'})[0], 400)
        self.assertEqual(a.inbox_add('zz', {'text': 'x'})[0], 404)
        self.assertEqual(self.sent, [])

    def test_no_token_is_503(self):
        a = self.make(live=True, token='')
        self.assertEqual(a.inbox_add('aa', {'text': 'x'})[0], 503)

    def test_brain_errors(self):
        a = self.make(live=True)
        def boom(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 429, 'x', {}, io.BytesIO(b'{"ok": false, "why": "daily limit reached"}'))
        a.inbox_opener = boom
        code, out = a.inbox_add('aa', {'text': 'x'})
        self.assertEqual((code, out['why']), (429, 'daily limit reached'))
        def down(req, timeout=None):
            raise OSError('no route')
        a.inbox_opener = down
        self.assertEqual(a.inbox_add('aa', {'text': 'y'})[0], 502)


if __name__ == '__main__':
    unittest.main()

"""Assistant diary (task #566): private entries stay in this add-on, shared ones are forwarded to ih_brain. Synthetic data only."""
import io, json, os, sqlite3, sys, tempfile, unittest, urllib.error
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import assistantdb, diary

NOW = datetime(2026, 12, 10, 9, 30)
OPTS = {'brain_url': 'http://brain.test:8820', 'brain_token': 'tok-brain-xyz', 'diary_past_days': 7, 'diary_ahead_days': 14}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = self.tmp.name
        self.adb = assistantdb.get(self.d, clock=lambda: 1_800_000_000.0); self.adb.open()
        self.sent = []

    def tearDown(self):
        assistantdb.forget(self.d); self.tmp.cleanup()

    def opener(self, req, timeout=None):
        self.sent.append((req.full_url, req.get_header('Authorization'), json.loads(req.data)))
        return Resp(json.dumps({'ok': True, 'id': 'a1b2'}).encode())

    def call(self, body, persona='clara', opts=OPTS):
        return diary.handle(self.adb, opts, persona, body, NOW, self.opener)

    def test_shared_is_forwarded_with_persona_as_author(self):
        code, out = self.call({'text': 'Lesson', 'topic': 'robin-learning-to-drive', 'author': 'someone-else'})
        self.assertEqual(code, 200)
        url, auth, sent = self.sent[0]
        self.assertEqual(url, 'http://brain.test:8820/diary/add')
        self.assertEqual(auth, 'Bearer tok-brain-xyz')
        self.assertEqual(sent['author'], 'clara')
        self.assertNotIn('op', sent)
        self.assertEqual(self.adb.diary_rows('clara'), [])

    def test_private_never_forwarded_and_stored_per_person(self):
        code, out = self.call({'text': 'Clinic visit on Friday', 'private': True, 'kind': 'event', 'date': '2026-12-11'})
        self.assertEqual(code, 200); self.assertTrue(out['private'])
        self.assertEqual(self.sent, [])
        self.assertEqual(len(self.adb.diary_rows('clara')), 1)
        self.assertEqual(self.adb.diary_rows('robin'), [])
        self.assertIn('Clinic visit', self.call({'op': 'read', 'private': True})[1]['text'])
        self.assertEqual(self.call({'op': 'read', 'private': True}, persona='robin')[1]['count'], 0)
        for op in ('add', 'mark', 'read'):
            self.call({'op': op, 'private': 'true', 'text': 'x', 'id': 'zzzz', 'status': 'done'})
        self.assertEqual(self.sent, [])
        self.assertEqual(oct(os.stat(os.path.join(self.d, 'ih.db')).st_mode & 0o777), '0o600')

    def test_private_replace_cancel_done_window(self):
        a = self.call({'text': 'Plan X', 'private': True, 'date': '2026-12-12'})[1]
        b = self.call({'text': 'Plan Y', 'private': True, 'date': '2026-12-12', 'replaces': a['id']})[1]
        txt = self.call({'op': 'read', 'private': True})[1]['text']
        self.assertNotIn('Plan X', txt); self.assertIn('Plan Y', txt)
        hist = self.call({'op': 'read', 'private': True, 'history': True})[1]['text']
        self.assertIn('Plan X ^%s [superseded by ^%s]' % (a['id'], b['id']), hist)
        self.assertEqual(self.call({'op': 'mark', 'private': True, 'id': b['id'], 'status': 'cancelled'})[0], 400)   # reason needed
        self.assertEqual(self.call({'op': 'mark', 'private': True, 'id': b['id'], 'status': 'cancelled', 'reason': 'dropped'})[0], 200)
        self.assertEqual(self.call({'op': 'mark', 'private': True, 'id': b['id'], 'status': 'done'})[0], 400)   # already marked
        self.assertIn('[cancelled: dropped]', self.call({'op': 'read', 'private': True, 'history': True})[1]['text'])
        n = self.call({'text': 'a note', 'private': True, 'kind': 'note', 'date': '2026-12-05'})[1]
        self.assertIn('a note', self.call({'op': 'read', 'private': True})[1]['text'])

    def test_private_window_edges(self):
        for d in ('2026-12-02', '2026-12-03', '2026-12-24', '2026-12-25'):
            self.call({'text': 'on ' + d, 'private': True, 'date': d})
        txt = self.call({'op': 'read', 'private': True})[1]['text']
        self.assertIn('on 2026-12-03', txt); self.assertIn('on 2026-12-24', txt)
        self.assertNotIn('on 2026-12-02', txt); self.assertNotIn('on 2026-12-25', txt)
        self.assertIn('1 later entries, 1 earlier entries', txt)
        self.assertIn('on 2026-12-25', self.call({'op': 'read', 'private': True, 'date': '2026-12-25'})[1]['text'])

    def test_private_refuses_secrets_and_bad_input(self):
        for body in ({'text': 'password: abcdefghijklmnop12'}, {'text': ''}, {'text': 'x', 'kind': 'zz'}, {'text': 'x', 'date': '2026-99-99'}, {'text': 'x', 'replaces': 'ffff'}):
            self.assertEqual(self.call(dict(body, private=True))[0], 400)
        self.assertEqual(self.call({'op': 'wipe'})[0], 400)
        self.assertEqual(self.adb.diary_rows('clara'), [])

    def test_shared_errors_pass_through_and_not_set_up(self):
        def refuse(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 400, 'x', {}, io.BytesIO(b'{"ok": false, "why": "keep this one out of the diary"}'))
        c, o = diary.handle(self.adb, OPTS, 'clara', {'text': 'my mortgage'}, NOW, refuse)
        self.assertEqual(c, 400); self.assertIn('out of the diary', o['why'])
        c, o = diary.handle(self.adb, dict(OPTS, brain_token=''), 'clara', {'text': 'x'}, NOW, refuse)
        self.assertEqual(c, 503)
        self.assertNotIn('tok-brain', json.dumps(o))
        def dead(req, timeout=None): raise OSError('down')
        self.assertEqual(diary.handle(self.adb, OPTS, 'clara', {'text': 'x'}, NOW, dead)[0], 502)


if __name__ == '__main__':
    unittest.main()

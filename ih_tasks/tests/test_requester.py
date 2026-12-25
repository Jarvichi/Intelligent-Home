"""The limited clara_token (task #762): what it may do, and above all what it may not. Local test server, temp folders only."""
import datetime, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shutil, tempfile
from test_api import APP, Server, call, WORKER, OWNER

CLARA = 'clara-token-for-tests'
SOON = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()


class Requester(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        tokens = {'api_token': WORKER, 'owner_token': OWNER, 'clara_token': CLARA}
        self.srv = Server(self.dir, lambda s: APP.make_api_handler(s, lambda: {}, lambda: tokens))
        self.p = self.srv.port

    def tearDown(self):
        self.srv.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def c(self, method, path, body=None, token=CLARA):
        return call(self.p, method, path, body, token)

    def raise_one(self, title):
        return self.c('POST', '/mine', {'title': title, 'description': 'd', 'due': '2099-01-01'})

    def test_raise_read_comment(self):
        code, r = self.raise_one('Fix the gate latch')
        self.assertEqual(code, 200)
        n = r['id']
        self.assertEqual(self.c('GET', '/tasks/%d' % n, token=WORKER)[1]['raised_by'], 'clara')
        self.assertEqual([t['id'] for t in self.c('GET', '/mine')[1]['tasks']], [n])
        before = self.c('GET', '/mine/%d' % n)[1]['moved_at']
        code, t = self.c('POST', '/mine/%d/comment' % n, {'text': 'still loose'})
        self.assertEqual((code, t['comments'][-1]['text'], t['moved_at']), (200, 'Clara: still loose', before))

    def test_never_approves_or_touches_anything_else(self):
        n = self.raise_one('Order new filters')[1]['id']
        self.c('POST', '/tasks/%d/move' % n, {'to': 'planning', 'plan': 'p'}, WORKER)
        for path, body in (('/tasks/%d/approve' % n, {'instruction': {'via': 'discord', 'message_id': '1'}}), ('/tasks/%d/move' % n, {'to': 'approved'}),
                           ('/tasks/%d/answer' % n, {'answers': {}}), ('/tasks/%d/close' % n, {'reason': 'dropped'}), ('/tasks/%d/edit' % n, {'title': 'x'}),
                           ('/tasks', {'title': 'x'}), ('/import', {'item': {}}), ('/mine/%d/approve' % n, {}), ('/mine/%d/move' % n, {'to': 'approved'})):
            self.assertEqual(self.c('POST', path, body)[0], 403, path)
        for path in ('/tasks', '/tasks/%d' % n, '/board', '/status'):
            self.assertEqual(self.c('GET', path)[0], 403, path)
        self.assertEqual(self.c('GET', '/tasks/%d' % n, token=WORKER)[1]['stage'], 'planning')
        self.assertEqual(self.c('POST', '/mine/%d/remind' % n, {'date': SOON})[0], 409)    # planned work cannot be parked

    def test_other_peoples_tasks_are_invisible(self):
        n = self.c('POST', '/tasks', {'title': 'Secret job'}, WORKER)[1]['task']['id']
        self.assertEqual(self.c('GET', '/mine/%d' % n)[0], 404)
        self.assertEqual(self.c('POST', '/mine/%d/comment' % n, {'text': 'x'})[0], 404)
        self.assertEqual(self.c('POST', '/mine/%d/remind' % n, {'date': SOON})[0], 404)
        self.assertEqual(self.c('GET', '/mine')[1]['tasks'], [])

    def test_cannot_set_fields_and_daily_limit(self):
        self.assertEqual(self.c('POST', '/mine', {'title': 'a', 'raised_by': 'someone'})[0], 403)
        for title in ('Water the fern', 'Descale the kettle', 'Renew the parking permit'):
            self.assertEqual(self.raise_one(title)[0], 200)
        self.assertEqual(self.raise_one('Sweep the garage')[0], 409)

    def test_remind_in_todo(self):
        n = self.raise_one('Book the sweep')[1]['id']
        code, t = self.c('POST', '/mine/%d/remind' % n, {'date': SOON, 'note': 'spring'})
        self.assertEqual((code, t['stage'], t['closed_reason']), (200, 'closed', 'reminder'))

    def test_shared_token_is_ignored(self):
        path = os.path.join(self.dir, 'o.json')
        with open(path, 'w') as f:
            f.write('{"api_token": "same", "clara_token": "same"}')
        self.assertEqual(APP.load_options(path)['clara_token'], '')


if __name__ == '__main__':
    unittest.main()

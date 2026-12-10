"""0.16.0: the 'needs an interactive session' flag. Made-up tasks, temp folders only."""
import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as APP
import model as M
import store as ST
from ihlib import db as ihdb
from test_api import OWNER, WORKER, Server, call
from test_store import Case


class Interactive(Case):
    def mk(self):
        return self.s.create('Restart a thing', 'worker')['task']['id']

    def test_set_clear_filter_and_history(self):
        n = self.mk()
        self.assertEqual(self.s.get(n)['waiting_on'], 'worker')
        t = self.s.set_interactive(n, 'worker', True, 'needs a restart')
        self.assertEqual((t['interactive'], t['waiting_on']), (True, 'interactive'))
        self.assertEqual([x['id'] for x in self.s.list(waiting='interactive')], [n])
        self.assertEqual(self.s.list(waiting='worker'), [])
        self.assertIn('needs a restart', [h['text'] for h in t['history'] if h['kind'] == 'interactive'][0])
        self.s.set_interactive(n, 'worker', True, 'again')                       # twice adds no second line
        self.assertEqual(sum(1 for h in self.s.get(n)['history'] if h['kind'] == 'interactive'), 1)
        t = self.s.set_interactive(n, 'owner', False)
        self.assertEqual((t['interactive'], t['waiting_on']), (False, 'worker'))

    def test_rules(self):
        n = self.mk()
        with self.assertRaises(M.RuleError):
            self.s.set_interactive(n, 'worker', True, '  ')                      # reason required
        with self.assertRaises(M.RuleError):
            self.s.set_interactive(n, 'check', True, 'x')
        with self.assertRaises(M.RuleError):
            self.s.set_interactive(n, 'worker', 'yes', 'x')
        self.s.close_task(n, 'owner', 'wont_do', 'no')
        with self.assertRaises(M.RuleError):
            self.s.set_interactive(n, 'worker', True, 'x')                       # closed

    def test_move_and_close_clear_it(self):
        n = self.mk()
        self.s.set_interactive(n, 'worker', True, 'hardware')
        self.s.transition(n, 'planning', 'worker', plan='p')
        self.assertFalse(self.s.get(n)['interactive'])
        self.s.set_interactive(n, 'owner', True, 'live change')
        self.s.close_task(n, 'owner', 'wont_do', 'no')
        self.assertFalse(self.s.get(n)['interactive'])

    def test_question_wins(self):
        n = self.mk()
        self.s.set_interactive(n, 'worker', True, 'x')
        self.s.ask(n, 'worker', [{'id': 'q1', 'text': 'Ok?', 'type': 'yesno'}], 'asking')
        self.assertEqual(self.s.get(n)['waiting_on'], 'owner')

    def test_migration_adds_the_column(self):
        path = os.path.join(tempfile.mkdtemp(), 'old.db')
        old = ihdb.open(path, ST.MIGRATIONS[:23])
        with old.tx() as con:
            con.execute("INSERT INTO tasks(title, description, plan, stage, due, verify_by, source, created_by, created_at, updated_at) VALUES('Old','','','todo','','check','','worker','2026-01-01','2026-01-01')")
        old.close()
        s = ST.TaskStore(os.path.dirname(path), path=path)
        self.assertEqual((s.get(1)['interactive'], s.get(1)['waiting_on']), (False, 'worker'))
        s.close()


class InteractiveHttp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.tokens = {'api_token': WORKER, 'owner_token': OWNER}
        self.srv = Server(self.dir, lambda s: APP.make_api_handler(s, lambda: {}, lambda: self.tokens))
        self.p = self.srv.port

    def tearDown(self):
        self.srv.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_route(self):
        n = call(self.p, 'POST', '/tasks', {'title': 'Needs a restart'}, WORKER)[1]['task']['id']
        url = '/tasks/%d/interactive' % n
        self.assertEqual(call(self.p, 'POST', url, {'on': True}, WORKER)[0], 400)             # no reason
        code, t = call(self.p, 'POST', url, {'on': True, 'reason': 'restart needed'}, WORKER)
        self.assertEqual((code, t['interactive'], t['waiting_on']), (200, True, 'interactive'))
        self.assertEqual([x['id'] for x in call(self.p, 'GET', '/tasks?waiting=interactive', token=WORKER)[1]['tasks']], [n])
        self.assertEqual(call(self.p, 'GET', '/tasks?waiting=bogus', token=WORKER)[0], 400)
        self.assertEqual(call(self.p, 'POST', url, {'on': False, 'actor': 'check'}, WORKER)[0], 403)
        self.assertEqual(call(self.p, 'POST', url, {'on': False}, OWNER)[1]['interactive'], False)
        self.assertEqual(call(self.p, 'POST', url, {'junk': 1}, OWNER)[0], 400)


if __name__ == '__main__':
    unittest.main()

"""The pull request field and the Verifying gate: no task goes to Verifying without a PR, unless it is a parent whose children all have one."""
import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import model as M
import main as APP
import store as ST
from test_store import Case, PR
from test_api import OWNER, WORKER, Server, call

PR2 = 'https://github.com/example/repo/pull/2'


class Gate(Case):
    def implementing(self, title='Fit a shelf in the garage'):
        tid = self.new(title); self.to_planning(tid)
        self.s.transition(tid, 'approved', 'owner'); self.s.transition(tid, 'implementing', 'worker')
        return tid

    def test_no_pr_is_refused_and_names_the_rule(self):
        tid = self.implementing()
        with self.assertRaises(M.RuleError) as c:
            self.s.transition(tid, 'verifying', 'worker')
        self.assertEqual(c.exception.code, 'conflict')
        self.assertIn('without a pull request', str(c.exception))
        t = self.s.get(tid)
        self.assertEqual((t['stage'], t['pr']), ('implementing', ''))
        self.assertEqual(len(t['history']), 4)                       # nothing was written by the refused move

    def test_pr_sent_with_the_move_is_stored(self):
        tid = self.implementing()
        t = self.s.transition(tid, 'verifying', 'worker', pr=' %s ' % PR)
        self.assertEqual((t['stage'], t['pr']), ('verifying', PR))
        self.assertEqual(t['history'][-1]['data']['pr'], PR)

    def test_pr_set_earlier_with_edit_is_enough(self):
        tid = self.implementing()
        self.assertEqual(self.s.edit(tid, 'owner', pr=PR)['pr'], PR)
        self.assertEqual(self.s.transition(tid, 'verifying', 'worker')['stage'], 'verifying')

    def test_clearing_the_pr_brings_the_gate_back(self):
        tid = self.implementing()
        self.s.edit(tid, 'worker', pr=PR)
        self.assertEqual(self.s.edit(tid, 'worker', pr='')['pr'], '')
        self.refused('conflict', self.s.transition, tid, 'verifying', 'worker')

    def test_invalid_urls_are_refused(self):
        tid = self.implementing()
        for bad in ('not a url', 'http://github.com/o/r/pull/1', 'https://example.com/o/r/pull/1', 'https://github.com/o/r/issues/1',
                    'https://github.com/o/r/pull/0', 'https://github.com/o/r/pull/x', 'https://github.com/o/r/pull/1/files', 'https://github.com/o/pull/1', 5):
            self.refused('bad', self.s.transition, tid, 'verifying', 'worker', pr=bad)
            self.refused('bad', self.s.edit, tid, 'owner', pr=bad)
        self.assertEqual(self.s.get(tid)['stage'], 'implementing')

    def test_pr_only_travels_with_a_move_to_verifying(self):
        tid = self.new(); self.refused('bad', self.s.transition, tid, 'planning', 'worker', plan='p', pr=PR)

    def test_other_moves_are_unchanged(self):
        tid = self.implementing()
        self.assertEqual(self.s.transition(tid, 'planning', 'owner', reason='replan')['stage'], 'planning')
        tid = self.new('Another job'); self.assertEqual(self.s.close_task(tid, 'owner', 'dropped', 'no')['stage'], 'closed')
        done = self.implementing('Third unrelated task')
        self.s.transition(done, 'verifying', 'worker', pr=PR)
        self.assertEqual(self.s.transition(done, 'done', 'owner')['stage'], 'done')      # verifying -> done needs no PR check
        self.assertEqual(self.s.edit(done, 'owner', pr=PR2)['pr'], PR2)                    # a PR can be added to a finished task (backfill)

    def test_old_rows_get_an_empty_pr(self):
        tid = self.new()
        self.assertEqual(self.s.get(tid)['pr'], '')
        self.assertIn('pr', [r[1] for r in self.s.db.con.execute('PRAGMA table_info(tasks)')])


class ParentGate(Case):
    """Parent with children: every child (not Closed) needs a PR and must be in Verifying or Done. Children have no children of their own
    (model.check_child), so the rule needs no recursion."""
    def parent(self, title='Move five add-ons to databases'):
        tid = self.new(title); self.to_planning(tid)
        self.s.transition(tid, 'approved', 'owner'); self.s.transition(tid, 'implementing', 'worker')
        return tid

    def kid(self, p, title, stage=None, pr=None):
        c = self.s.create_child(p, title, 'worker')['id']
        if stage in ('implementing', 'verifying', 'done'):
            self.s.transition(c, 'implementing', 'worker')
        if stage in ('verifying', 'done'):
            self.s.transition(c, 'verifying', 'worker', pr=pr or PR, verify_by='owner')
        if stage == 'done':
            self.s.transition(c, 'done', 'owner')
        return c

    def test_parent_allowed_when_every_child_has_a_pr_and_is_verifying_or_done(self):
        p = self.parent()
        self.kid(p, 'one', 'verifying'); self.kid(p, 'two', 'done', PR2)
        self.assertEqual(self.s.transition(p, 'verifying', 'worker')['stage'], 'verifying')

    def test_parent_refused_when_a_child_is_still_implementing(self):
        p = self.parent()
        self.kid(p, 'one', 'verifying'); self.kid(p, 'two', 'implementing')
        with self.assertRaises(M.RuleError) as c:
            self.s.transition(p, 'verifying', 'worker')
        self.assertIn('without a pull request', str(c.exception))
        self.assertEqual(self.s.get(p)['stage'], 'implementing')

    def test_parent_refused_when_a_child_has_no_pr(self):
        p = self.parent()
        a = self.kid(p, 'one', 'verifying')
        b = self.kid(p, 'two', 'verifying')
        self.s.db.con.execute("UPDATE tasks SET pr = '' WHERE id = ?", (b,)); self.s.db.con.commit()     # an old child that went to Verifying before the gate
        with self.assertRaises(M.RuleError) as c:
            self.s.transition(p, 'verifying', 'worker')
        self.assertIn('#%d has no PR' % b, str(c.exception))
        self.s.edit(b, 'owner', pr=PR2)                                                                   # backfill through the API route, then it passes
        self.assertEqual(self.s.transition(p, 'verifying', 'worker')['stage'], 'verifying')

    def test_closed_children_are_ignored_but_not_all_closed(self):
        p = self.parent()
        a = self.kid(p, 'one', 'verifying'); b = self.s.create_child(p, 'two', 'worker')['id']
        self.s.close_task(b, 'worker', 'wont_do', 'not needed')
        self.assertEqual(self.s.transition(p, 'verifying', 'worker')['stage'], 'verifying')
        q = self.parent(title='Quite a different second parent')
        c = self.s.create_child(q, 'only', 'worker')['id']; self.s.close_task(c, 'worker', 'wont_do', 'not needed')
        self.refused('conflict', self.s.transition, q, 'verifying', 'worker')                              # no PR of its own and no live child
        self.assertEqual(self.s.transition(q, 'verifying', 'worker', pr=PR)['stage'], 'verifying')

    def test_parent_with_own_pr_still_waits_for_its_children(self):
        p = self.parent(); self.kid(p, 'one', 'implementing')
        self.refused('conflict', self.s.transition, p, 'verifying', 'worker', pr=PR)

    def test_children_cannot_have_children_so_no_recursion(self):
        p = self.parent(); c = self.kid(p, 'one', 'implementing')
        self.refused('conflict', self.s.create_child, c, 'grandchild', 'worker')
        self.refused('conflict', self.s.transition, c, 'verifying', 'worker')                              # a child itself needs its own PR


class Http(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.srv = Server(self.dir, lambda s: APP.make_api_handler(s, lambda: {'version': APP.VERSION, 'counts': s.counts()}, lambda: {'api_token': WORKER, 'owner_token': OWNER}))
        self.p = self.srv.port

    def tearDown(self):
        self.srv.stop(); shutil.rmtree(self.dir, ignore_errors=True)

    def test_pr_over_http(self):
        code, t = call(self.p, 'POST', '/tasks', {'title': 'Shelf'}, WORKER); n = t['task']['id']
        self.assertEqual(t['task']['pr'], '')
        for to, body, who in (('planning', {'plan': 'p'}, WORKER), ('approved', {}, OWNER), ('implementing', {}, WORKER)):
            self.assertEqual(call(self.p, 'POST', '/tasks/%d/move' % n, dict(body, to=to), who)[0], 200)
        code, e = call(self.p, 'POST', '/tasks/%d/move' % n, {'to': 'verifying'}, WORKER)
        self.assertEqual(code, 409); self.assertIn('without a pull request', e['error'])
        self.assertEqual(call(self.p, 'POST', '/tasks/%d/move' % n, {'to': 'verifying', 'pr': 'nope'}, WORKER)[0], 400)
        self.assertEqual(call(self.p, 'POST', '/tasks/%d/edit' % n, {'pr': PR}, OWNER)[1]['pr'], PR)
        code, t = call(self.p, 'POST', '/tasks/%d/move' % n, {'to': 'verifying'}, WORKER)
        self.assertEqual((code, t['stage'], t['pr']), (200, 'verifying', PR))
        self.assertEqual(call(self.p, 'GET', '/tasks/%d' % n, None, WORKER)[1]['pr'], PR)
        self.assertEqual([x['pr'] for x in call(self.p, 'GET', '/tasks', None, WORKER)[1]['tasks']], [PR])
        self.assertEqual(call(self.p, 'POST', '/tasks/%d/edit' % n, {'pr': ''}, OWNER)[1]['pr'], '')      # clearing is allowed


class Migration(unittest.TestCase):
    def test_existing_rows_survive_the_new_column(self):
        d = tempfile.mkdtemp()
        try:
            s = ST.TaskStore(d); s.create('Old task', 'owner'); s.close()
            s = ST.TaskStore(d)
            self.assertEqual(s.get(1)['pr'], ''); s.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()

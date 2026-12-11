"""Interactive plan review: plan versions, section comments, revise (owner only), diff, HTTP routes."""
import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_store import Case
from test_api import Api, call, WORKER, OWNER
import model as M

PLAN1 = '# Shelf\n\n## Goal\nFit a shelf.\n\n## The change\nUse the south wall.'
PLAN2 = '# Shelf\n\n## Goal\nFit a shelf.\n\n## The change\nUse the north wall.'


class Versions(Case):
    def test_every_plan_is_a_version_and_same_plan_is_not_doubled(self):
        tid = self.new(); self.to_planning(tid, PLAN1)
        self.s.reject(tid, 'owner', 'other wall')
        self.s.set_plan(tid, 'worker', PLAN2)
        vs = self.s.plan_versions(tid)
        self.assertEqual([v['v'] for v in vs], [1, 2])
        self.assertEqual(vs[0]['plan'], PLAN1)
        self.s.reject(tid, 'owner', 'again'); self.s.set_plan(tid, 'worker', PLAN2)
        self.assertEqual(len(self.s.plan_versions(tid)), 2)

    def test_revise_stores_comments_and_one_rejected_event(self):
        tid = self.new(); self.to_planning(tid, PLAN1)
        t = self.s.revise(tid, 'owner', [{'section': 'The change', 'text': 'Pipes are in the south wall'}, {'section': 'Goal', 'text': 'Say how many'}], 'be brief')
        self.assertEqual((t['stage'], t['revise'], t['waiting_on']), ('planning', True, 'worker'))
        ev = t['history'][-1]
        self.assertEqual(ev['kind'], 'rejected')
        self.assertIn('The change: Pipes are in the south wall', ev['text'])
        self.assertIn('Note: be brief', ev['text'])
        self.assertEqual(self.s.plan_versions(tid)[0]['comments'][0]['section'], 'The change')
        self.s.set_plan(tid, 'worker', PLAN2)
        vs = self.s.plan_versions(tid)
        self.assertEqual(len(vs), 2)
        self.assertEqual(vs[1]['comments'], [])

    def test_revise_rules(self):
        tid = self.new(); self.to_planning(tid, PLAN1)
        c = [{'section': 'Goal', 'text': 'x'}]
        self.refused('forbidden', self.s.revise, tid, 'worker', c)
        self.refused('bad', self.s.revise, tid, 'owner', [])
        self.refused('bad', self.s.revise, tid, 'owner', [{'section': 'Goal', 'text': ' '}])
        self.refused('bad', self.s.revise, tid, 'owner', [{'section': 'Goal', 'text': 'x', 'extra': 1}])
        self.refused('bad', self.s.revise, tid, 'owner', 'text')
        self.s.transition(tid, 'approved', 'owner')
        self.refused('conflict', self.s.revise, tid, 'owner', c)

    def test_diff(self):
        tid = self.new(); self.to_planning(tid, PLAN1)
        self.s.reject(tid, 'owner', 'x'); self.s.set_plan(tid, 'worker', PLAN2)
        d = self.s.plan_diff(tid, 1, 2)
        self.assertIn({'op': 'del', 'text': 'Use the south wall.'}, d)
        self.assertIn({'op': 'add', 'text': 'Use the north wall.'}, d)
        self.assertIn({'op': 'same', 'text': '## Goal'}, d)
        self.refused('missing', self.s.plan_diff, tid, 1, 9)

    def test_old_plan_without_saved_version_shows_as_version_1(self):
        tid = self.new(); self.to_planning(tid, PLAN1)
        with self.s.db.tx() as con:
            con.execute('DELETE FROM plan_versions')
        self.assertEqual([v['v'] for v in self.s.plan_versions(tid)], [1])


class Http(Api):
    def test_routes_and_owner_only(self):
        call(self.p, 'POST', '/tasks', {'title': 'Fit a shelf'}, WORKER)
        call(self.p, 'POST', '/tasks/1/move', {'to': 'planning', 'plan': PLAN1}, WORKER)
        body = {'comments': [{'section': 'Goal', 'text': 'more'}]}
        self.assertEqual(call(self.p, 'POST', '/tasks/1/revise', body, WORKER)[0], 403)
        self.assertEqual(call(self.p, 'POST', '/tasks/1/revise', body, OWNER)[0], 200)
        call(self.p, 'POST', '/tasks/1/plan', {'plan': PLAN2}, WORKER)
        code, r = call(self.p, 'GET', '/tasks/1/plan_versions', token=WORKER)
        self.assertEqual((code, len(r['versions'])), (200, 2))
        code, r = call(self.p, 'GET', '/tasks/1/plan_versions?a=1&b=2', token=WORKER)
        self.assertEqual(code, 200)
        self.assertTrue(any(x['op'] == 'add' for x in r['diff']))
        self.assertEqual(call(self.p, 'GET', '/tasks/1/plan_versions?a=x&b=2', token=WORKER)[0], 400)


if __name__ == '__main__':
    unittest.main()

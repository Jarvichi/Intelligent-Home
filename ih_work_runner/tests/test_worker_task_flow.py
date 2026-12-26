"""Task flow of the worker (15 Nov 2026 cutover to ih_tasks). Part 1: rules with a fake add-on. Part 2: the SAME flow against a real ih_tasks server
started locally on a free port with a temp database (the add-on's own code from ih_tasks/app; skipped if that folder is missing). Nothing live is touched."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _worker_env   # first: isolates the tests
import json, os, shutil, sys, tempfile, threading, unittest
from datetime import datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__))
import task_flow as TF
import tasks_api as TA


class FakeT:
    """A tiny stand-in for tasks_api with the add-on's main rules (enough for the worker paths)."""
    TasksError = TA.TasksError

    def __init__(self, tasks=()):
        self.t = {}; self.calls = []; self.legacy = {}
        for x in tasks: self._add(**x)

    def _add(self, **k):
        n = k.get('id') or len(self.t) + 1
        self.t[n] = dict(dict(id=n, title='T', description='', plan='', stage='todo', due='', verify_by='check', revise=False, updated_at='u0', question=None,
                              past_questions=[], links=[], history=[], closed_reason='', result=''), **k)
        return self.t[n]

    def _view(self, t):
        t = dict(t); t['needs_input'] = bool(t['question']); t['stage_label'] = TA.LABEL[t['stage']]
        s = t['stage']
        t['waiting_on'] = '' if s in ('done', 'closed') else 'owner' if t['needs_input'] else ('worker' if t['revise'] else 'owner') if s == 'planning' else (
            'owner' if t['verify_by'] == 'owner' else 'check') if s == 'verifying' else 'worker'
        return t

    def tasks(self, stage=None, **k): return [self._view(t) for t in self.t.values() if not stage or t['stage'] in stage.split(',')]
    def get(self, n, role='worker'):
        if n not in self.t: raise TA.TasksError('no such task', 404)
        return self._view(self.t[n])
    def by_legacy(self, kind, value): return self._view(self.t[self.legacy[(kind, str(value))]]) if (kind, str(value)) in self.legacy else None
    def child(self, n, title, description=''):
        if self.t[n]['stage'] not in ('approved', 'implementing'): raise TA.TasksError('parent must be Approved or Implementing', 409)
        c = self._add(title=title, stage='approved', parent_id=n); self.t[n]['kids'] = self.t[n].get('kids', 0) + 1
        return self._view(c)
    def comments(self, n): return [h['text'] for h in self.t[n]['history'] if h['kind'] == 'comment']

    def create(self, title, description='', due='', source='', legacy=None, allow_duplicate=False):
        dup = next((t['id'] for t in self.t.values() if t['title'].lower() == title.lower() and t['stage'] not in ('done', 'closed')), None)
        t = self._add(title=title, description=description, due=due)
        for l in legacy or []: self.legacy[(l['kind'], l['value'])] = t['id']
        if dup: t['stage'] = 'closed'; t['closed_reason'] = 'duplicate'
        return {'task': self._view(t), 'duplicate_of': dup, 'similar': [], 'existing': False}

    def post(self, n, action, role='worker', **b):
        b = {k: v for k, v in b.items() if v is not None}; self.calls.append((n, action, b)); t = self.t[n]; actor = b.pop('actor', 'owner' if role == 'owner' else 'worker')
        ev = lambda kind, text='', **d: (t['history'].append(dict(at='2026-11-15T10:00:00Z', actor=actor, kind=kind, text=text, **d)), t.__setitem__('updated_at', 'u%d' % (len(self.calls))))
        if action == 'move':
            to = b['to']; ok = {('todo', 'planning'): 'worker', ('planning', 'approved'): 'owner', ('approved', 'implementing'): 'worker', ('implementing', 'verifying'): 'worker',
                                ('verifying', 'done'): 'check owner', ('approved', 'planning'): 'worker owner', ('implementing', 'planning'): 'worker owner', ('verifying', 'planning'): 'worker owner'}.get((t['stage'], to))
            if not ok: raise TA.TasksError('a task cannot go from %s to %s' % (t['stage'], to), 409)
            if actor not in ok.split(): raise TA.TasksError('forbidden', 403)
            if to == 'verifying' and getattr(self, 'gate', False) and not t.get('pr') and not b.get('pr'): raise TA.TasksError('task has no pull request. Rule: a task cannot go to Verifying without a pull request', 409)
            if to == 'planning' and t['stage'] != 'todo' and not b.get('reason'): raise TA.TasksError('reason is needed', 400)
            if to == 'planning' and not (b.get('plan') or t['plan']): raise TA.TasksError('a plan is needed', 400)
            if to == 'done' and actor == 'check' and (t['verify_by'] == 'owner' or not b.get('result')): raise TA.TasksError('check cannot finish this', 403)
            if b.get('plan'): t['plan'] = b['plan']
            if to == 'planning': t['revise'] = not (t['stage'] == 'todo' or b.get('plan'))
            if b.get('verify_by'): t['verify_by'] = b['verify_by']
            if b.get('result'): t['result'] = b['result']
            ev('moved', b.get('reason', ''), to=to); t['stage'] = to
        elif action == 'plan':
            if t['stage'] != 'planning': raise TA.TasksError('not in planning', 409)
            t['plan'] = b['plan']; t['revise'] = False; t['verify_by'] = b.get('verify_by', t['verify_by']); ev('plan')
        elif action == 'ask':
            if t['question']: raise TA.TasksError('a question set is already open', 409)
            for q in b['questions']:
                assert set(q) <= {'id', 'text', 'type', 'options'} and (q['type'] in ('choice', 'multi')) == bool(q.get('options')), q
            t['question'] = dict(questions=b['questions'], after=b['after']); ev('asked')
        elif action == 'withdraw': t['question'] = None; ev('withdrawn')
        elif action == 'comment': ev('comment', b['text'])
        elif action == 'close':
            if b['reason'] == 'duplicate' and not isinstance(b.get('duplicate_of'), int): raise TA.TasksError('duplicate needs duplicate_of', 400)
            t['stage'] = 'closed'; t['closed_reason'] = b['reason']; t['closed_detail'] = b.get('detail', ''); ev('closed')
        elif action == 'link': t['links'].append(dict(kind=b['kind'], url=b.get('url', ''), text=b.get('text', ''))); ev('link')
        else: raise AssertionError(action)
        return self._view(t)


NOW = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)


class Picking(unittest.TestCase):
    def test_mode_by_stage_and_flags(self):
        m = lambda **k: TF.mode_of(dict(dict(stage='todo', needs_input=False, revise=False), **k))
        self.assertEqual(m(), 'plan'); self.assertIsNone(m(needs_input=True))
        self.assertIsNone(m(stage='planning')); self.assertEqual(m(stage='planning', revise=True), 'replan'); self.assertIsNone(m(stage='planning', revise=True, needs_input=True))
        self.assertEqual(m(stage='approved'), 'build'); self.assertEqual(m(stage='implementing'), 'build'); self.assertIsNone(m(stage='implementing', needs_input=True))
        for s in ('verifying', 'done', 'closed'): self.assertIsNone(m(stage=s))

    def test_priority_outranks_stage(self):
        T = FakeT([dict(id=1, stage='approved', due='2026-11-01'), dict(id=2, priority='high'), dict(id=3, stage='approved', priority='low'), dict(id=4, priority='high', stage='approved')])
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual((t['id'], m), (4, 'build'))      # high + approved beats high + new
        T = FakeT([dict(id=1, stage='approved', due='2026-11-01'), dict(id=2, priority='high'), dict(id=3, priority='low')])
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual((t['id'], m), (2, 'plan'))       # a high new task beats an approved normal one
        T = FakeT([dict(id=3, priority='low'), dict(id=5)])
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual(t['id'], 5)                      # no priority field = normal

    def test_work_this_now_goes_first(self):
        T = FakeT([dict(id=1, stage='approved', priority='high'), dict(id=2, priority='low', run_now=True)])
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual((t['id'], m), (2, 'plan'))       # run_now (29 Nov 2026, task #379) beats even a high approved task

    def test_pick_order_approved_then_replan_then_plan_by_due(self):
        T = FakeT([dict(id=1, due='2026-11-01'), dict(id=2, stage='planning', revise=True), dict(id=3, stage='approved', due='2026-12-01'), dict(id=4, stage='approved', due='2026-11-20'),
                   dict(id=5, stage='planning'), dict(id=6, stage='todo', question={'questions': []} or 1)])
        T.t[6]['question'] = {'questions': [1]}
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual((t['id'], m), (4, 'build'))
        T.t[4]['stage'] = T.t[3]['stage'] = 'verifying'
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual((t['id'], m), (2, 'replan'))
        T.t[2]['revise'] = False
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual((t['id'], m), (1, 'plan'))
        T.t[1]['stage'] = 'closed'
        self.assertEqual(TF.pick(T.tasks(), {}, NOW), (None, None))   # 5 waits for Approve, 6 for an answer

    def test_blocked_task_is_skipped_until_the_blocker_is_done(self):   # task #224
        T = FakeT([dict(id=1, stage='approved', blocked=True, blocked_by=[2], priority='high'), dict(id=2, stage='todo'), dict(id=3, stage='approved')])
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual((t['id'], m), (3, 'build'))   # 1 is first by priority but blocked
        m, why = TF.eligible(T.t[1], {}, NOW); self.assertEqual((m, why), (None, 'waiting on #2'))
        T.t[1]['blocked'] = False                                                          # the API clears the flag when #2 is Done/Closed
        t, m = TF.pick(T.tasks(), {}, NOW); self.assertEqual(t['id'], 1)

    def test_backoff_until_someone_changes_the_task(self):
        T = FakeT([dict(id=1)]); st = {}
        TF.remember(st, T.get(1), now=NOW)
        self.assertEqual(TF.pick(T.tasks(), st, NOW + timedelta(hours=5)), (None, None))          # just run, untouched
        self.assertEqual(TF.pick(T.tasks(), st, NOW + timedelta(days=8))[1], 'plan')              # a week later: again
        T.t[1]['updated_at'] = 'changed-by-owner'
        self.assertEqual(TF.pick(T.tasks(), st, NOW + timedelta(hours=1))[1], 'plan')             # he commented: at once
        for _ in range(3): TF.remember(st, T.get(1), failed=True, now=NOW)
        self.assertEqual(TF.pick(T.tasks(), st, NOW + timedelta(days=30)), (None, None))          # failed 3 times: only a change wakes it


class Applying(unittest.TestCase):
    def run_(self, task, mode, res, gate=False):
        T = FakeT([task]); T.gate = gate; k, text = TF.apply_result(T.get(task['id']), mode, res, T); return T, T.t[task['id']], k

    def test_children_are_created_and_the_parent_waits(self):
        T, t, k = self.run_(dict(id=1, stage='implementing'), 'build', {'outcome': 'progress', 'summary': 'five PRs needed', 'children': [
            {'title': 'metoffice database', 'description': 'push 4948849'}, {'title': 'inbox database'}, {'title': ''}, 'junk']})
        self.assertEqual(k, 'progress'); kids = [x for x in T.t.values() if x.get('parent_id') == 1]
        self.assertEqual([(x['title'], x['stage']) for x in kids], [('metoffice database', 'approved'), ('inbox database', 'approved')])
        self.assertEqual(t['stage'], 'implementing')
        self.assertIn('#2, #3', ' '.join(T.comments(1)))

    def test_needs_you_that_waits_for_another_task_links_it_and_does_not_ask(self):   # 6 Dec 2026, task #564
        T = FakeT([dict(id=5, stage='implementing')]); calls = []
        orig = T.post
        T.post = lambda n, a, role='worker', **b: calls.append((n, a, b)) if a == 'relate' else orig(n, a, role, **b)
        k, text = TF.apply_result(T.get(5), 'build', {'outcome': 'needs_you', 'summary': 'x', 'note': '', 'what': 'This waits for #4 to be Done.'}, T)
        self.assertEqual(k, 'waiting'); self.assertEqual(calls, [(5, 'relate', {'kind': 'blocked_by', 'task': 4})])
        self.assertFalse(T.t[5].get('question'))
        T2, t2, k2 = self.run_(dict(id=6, stage='implementing'), 'build', {'outcome': 'needs_you', 'summary': 'x', 'note': '', 'what': 'Plug in the cable.'})
        self.assertTrue(t2.get('question'))   # a real step for the owner still asks

    def test_a_parent_waiting_for_children_is_not_run(self):
        self.assertEqual(TF.mode_of(dict(id=1, stage='implementing', waiting_on='children')), None)
        self.assertEqual(TF.mode_of(dict(id=1, stage='implementing', waiting_on='worker')), 'build')

    def test_hold_until_parks_a_task(self):
        t = dict(id=1, stage='implementing', needs_input=False, updated_at='u1'); now = datetime(2026, 11, 20, tzinfo=timezone.utc)
        st = {'1': {'hold_until': '2026-12-01T04:00:00+00:00', 'after': 'u0'}}
        self.assertEqual(TF.eligible(t, st, now)[0], None)
        self.assertEqual(TF.eligible(t, st, now + timedelta(days=12))[0], 'build')

    def test_pull_request_moves_implementing_to_verifying(self):
        T, t, k = self.run_(dict(id=1, stage='implementing'), 'build', {'outcome': 'progress', 'summary': 'built', 'pr_url': 'https://github.com/Jarvichi/Intelligent-Home/pull/999'})
        self.assertEqual((t['stage'], t['verify_by'], k), ('verifying', 'owner', 'waiting'))
        T, t, k = self.run_(dict(id=1, stage='implementing'), 'build', {'outcome': 'progress', 'summary': 'PR 1 of 3', 'pr_url': 'https://github.com/Jarvichi/Intelligent-Home/pull/998', 'remaining': 'two more branches to push'})
        self.assertEqual((t['stage'], k), ('implementing', 'progress'))
        T, t, k = self.run_(dict(id=1, stage='implementing'), 'build', {'outcome': 'progress', 'summary': 'still working'})
        self.assertEqual((t['stage'], k), ('implementing', 'progress'))

    def test_plan_with_questions_asks_and_stays_in_todo(self):
        T, t, k = self.run_(dict(id=1), 'plan', {'outcome': 'needs_ok', 'summary': 's', 'note': 'n', 'questions': [
            {'id': 'q1', 'text': 'Which?', 'type': 'choice', 'options': ['A', 'B', 'A']}, {'id': 'q1', 'text': 'Sure?', 'type': 'yesno', 'options': ['x']}, {'text': 'One opt', 'type': 'choice', 'options': ['x']}]})
        self.assertEqual((t['stage'], k), ('todo', 'waiting')); q = t['question']['questions']
        self.assertEqual(q[0]['options'], ['A', 'B']); self.assertNotIn('options', q[1]); self.assertEqual(q[2]['type'], 'text'); self.assertEqual(len({x['id'] for x in q}), 3)

    def test_plan_ready_moves_to_planning_and_waits_for_approve(self):
        T, t, k = self.run_(dict(id=1), 'plan', {'outcome': 'needs_ok', 'summary': 's', 'note': 'n', 'plan': 'Do X in file Y. Backup Z.', 'question': 'Change file Y?', 'verify_by': 'owner'})
        self.assertEqual((t['stage'], t['verify_by'], k), ('planning', 'owner', 'waiting')); self.assertIn('Change to approve: Change file Y?', t['plan'])
        self.assertEqual(T.get(1)['waiting_on'], 'owner')
        with self.assertRaises(TA.TasksError): T.post(1, 'move', to='approved')      # the worker can never approve

    def test_read_only_finish_is_marked_ready_and_accepted_without_a_run(self):
        T, t, k = self.run_(dict(id=1), 'plan', {'outcome': 'done', 'summary': 'Report written', 'note': 'brain x/y', 'pr_url': 'https://github.com/a/b/pull/7'})
        self.assertTrue(t['plan'].startswith(TF.READY)); self.assertEqual(t['links'][0]['url'], 'https://github.com/a/b/pull/7')
        T.post(1, 'move', role='owner', to='approved')
        self.assertTrue(TF.is_ready_result(T.get(1))); TF.accept_ready(T.get(1), T); self.assertEqual(T.t[1]['stage'], 'done')

    def test_accepting_a_no_change_result_closes_it_when_the_gate_wants_a_pr(self):   # 18 Dec 2026, #700 part 3: #297, #635, #665 failed over and over
        T, t, k = self.run_(dict(id=1), 'plan', {'outcome': 'done', 'summary': 'No change needed', 'note': 'n'})
        T.post(1, 'move', role='owner', to='approved'); T.gate = True
        kind, text = TF.accept_ready(T.get(1), T)
        self.assertEqual(kind, 'done'); self.assertEqual(T.t[1]['stage'], 'closed'); self.assertEqual(T.t[1]['closed_reason'], 'already_done')

    def test_settled_by_facts_skips_a_merge_question_when_the_pr_is_merged(self):   # #700 part 1
        T = FakeT([dict(id=1, stage='implementing', pr='https://github.com/a/b/pull/7'), dict(id=2, stage='closed'), dict(id=3, stage='done'), dict(id=4, stage='planning')])
        t = T.get(1)
        why = TF.settled_by_facts(t, {'what': 'Open and merge the pull request. Is it done?'}, T, pr_merged=lambda u: True)
        self.assertIn('already merged', why)
        self.assertEqual(TF.settled_by_facts(t, {'what': 'Open and merge the pull request.'}, T, pr_merged=lambda u: False), '')   # not merged: ask
        self.assertEqual(TF.settled_by_facts(T.get(4), {'what': 'Pick a colour.'}, T, pr_merged=lambda u: True), '')               # no PR question: ask
        self.assertIn('already finished', TF.settled_by_facts(T.get(4), {'what': 'Waits for #2 and #3 to be Done.'}, T, pr_merged=lambda u: False))
        self.assertEqual(TF.settled_by_facts(T.get(4), {'what': 'Waits for #1.'}, T, pr_merged=lambda u: False), '')               # blocker still open: ask

    def test_replan_rewrites_the_plan_in_place(self):
        T, t, k = self.run_(dict(id=1, stage='planning', revise=True, plan='old'), 'replan', {'outcome': 'needs_ok', 'summary': 's', 'note': '', 'plan': 'new plan', 'question': 'ok?'})
        self.assertEqual(t['stage'], 'planning'); self.assertFalse(t['revise']); self.assertTrue(t['plan'].startswith('new plan'))

    def test_needs_you_is_one_yes_no_question_on_the_same_task(self):
        T, t, k = self.run_(dict(id=1), 'plan', {'outcome': 'needs_you', 'summary': 's', 'note': 'n', 'what': 'Phone the plumber'})
        self.assertEqual(t['question']['questions'][0]['type'], 'yesno'); self.assertIn('Phone the plumber', t['question']['questions'][0]['text']); self.assertEqual(t['stage'], 'todo')

    def test_needs_you_with_questions_uses_the_workers_own_types(self):
        T, t, k = self.run_(dict(id=1), 'plan', {'outcome': 'needs_you', 'summary': 's', 'note': '', 'what': 'Need the tracking number',
                                                  'questions': [{'id': 'q1', 'text': 'Evri tracking number?', 'type': 'text'}, {'id': 'q2', 'text': 'Which parcel?', 'type': 'choice', 'options': ['A', 'B']}]})
        self.assertEqual([q['type'] for q in t['question']['questions']], ['text', 'choice']); self.assertEqual(t['stage'], 'todo')

    def test_already_done_needs_evidence_and_duplicate_needs_a_number(self):
        T, t, k = self.run_(dict(id=1), 'plan', {'outcome': 'already_done', 'summary': 's', 'note': '', 'evidence': 'brain a/b'})
        self.assertEqual((t['stage'], t['closed_reason'], k), ('closed', 'already_done', 'done'))
        T, t, k = self.run_(dict(id=1), 'plan', {'outcome': 'already_done', 'summary': 's', 'note': ''})
        self.assertEqual((t['stage'], k), ('todo', 'progress')); self.assertIn('no evidence', T.comments(1)[0])
        T, t, k = self.run_(dict(id=2), 'plan', {'outcome': 'duplicate', 'summary': 's', 'note': '', 'duplicate_of': 1})
        self.assertEqual((t['closed_reason'], T.calls[-1][2]['duplicate_of']), ('duplicate', 1))
        T, t, k = self.run_(dict(id=2), 'plan', {'outcome': 'duplicate', 'summary': 's', 'note': ''})
        self.assertEqual(t['stage'], 'todo')

    def test_build_done_with_check_result_reaches_done_else_waits_for_the_owner(self):
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p'), 'build', {'outcome': 'done', 'summary': 'built', 'note': 'n', 'check_result': 'state is on'})
        self.assertEqual((t['stage'], k), ('done', 'done')); self.assertIn('state is on', t['result'])
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p'), 'build', {'outcome': 'done', 'summary': 'built', 'note': 'n'})
        self.assertEqual((t['stage'], t['verify_by'], k), ('verifying', 'owner', 'waiting'))
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p', verify_by='owner'), 'build', {'outcome': 'done', 'summary': 'built', 'note': 'n', 'check_result': 'looked'})
        self.assertEqual((t['stage'], T.get(1)['waiting_on']), ('verifying', 'owner'))

    def test_build_done_with_no_pull_request_does_not_fail_on_the_verifying_gate(self):
        # 7 Dec 2026, tasks #494 and #539: work with no code change was marked FAILED by the Verifying gate
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p'), 'build', {'outcome': 'done', 'summary': 'option set', 'note': '', 'check_result': 'option is on'}, gate=True)
        self.assertEqual((t['stage'], t['closed_reason'], k), ('closed', 'already_done', 'done'))
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p'), 'build', {'outcome': 'done', 'summary': 'add-on restarted', 'note': ''}, gate=True)
        self.assertEqual((t['stage'], k), ('implementing', 'waiting')); self.assertIn('no code change', T.comments(1)[-1])

    def test_build_change_goes_back_to_planning_for_a_new_approval(self):
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p'), 'build', {'outcome': 'needs_ok', 'summary': 'riskier', 'note': '', 'plan': 'p2', 'question': 'ok?'})
        self.assertEqual((t['stage'], T.get(1)['waiting_on']), ('planning', 'owner')); self.assertTrue(t['plan'].startswith('p2'))
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p'), 'build', {'outcome': 'cannot', 'summary': 'tool broken', 'note': ''})
        self.assertEqual(t['stage'], 'planning'); self.assertIn('BLOCKED', t['plan'])
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p'), 'build', {'outcome': 'progress', 'summary': 'half', 'note': 'left: x'})
        self.assertEqual((t['stage'], k), ('implementing', 'progress'))
        T, t, k = self.run_(dict(id=1, stage='implementing', plan='p'), 'build', {'outcome': 'needs_you', 'summary': 's', 'note': '', 'what': 'Press the button'})
        self.assertEqual(t['stage'], 'implementing'); self.assertTrue(t['question'])

    def test_no_tags_are_ever_written(self):
        for mode, task, res in (('plan', dict(id=1), {'outcome': 'needs_ok', 'summary': 's', 'note': 'n', 'question': 'q?'}), ('build', dict(id=1, stage='implementing', plan='p'), {'outcome': 'needs_you', 'summary': 's', 'note': 'n', 'what': 'w'})):
            T, t, k = self.run_(task, mode, res)
            self.assertNotRegex(json.dumps(T.calls), r'\[(needs-ok|approved|needs-you|queue|questions|done-approved)')

    def test_prompt_block_carries_answers_and_rejection(self):
        t = dict(id=3, title='X', stage='planning', stage_label='Planning', description='d', plan='the plan', due='2026-12-01',
                 past_questions=[dict(status='answered', questions=[dict(id='q1', text='Which?', type='choice')], answers={'q1': 'B'}, note='also this')],
                 history=[dict(at='2026-11-15T08:40:13Z', actor='owner', kind='rejected', text='Not sure what the plan proposes')], links=[])
        b = TF.task_block(t, 'replan')
        for s in ('TASK #3', 'CURRENT PLAN', 'A: B', 'also this', 'REJECTED THE PLAN: Not sure'): self.assertIn(s, b)


class Resolving(unittest.TestCase):
    def test_resolve_by_task_ref_queue_id_ok_number_and_todo_uid(self):
        T = FakeT([dict(id=1), dict(id=2), dict(id=3), dict(id=4)]); T.legacy = {('queue_id', 'abc'): 2, ('ok_number', '126'): 3, ('todo_uid', 'deadbeef-1111'): 4}
        self.assertEqual(TF.resolve({'id': 'x', 'ref': 'task-1', 'kind': 'todo'}, T)['id'], 1)
        self.assertEqual(TF.resolve({'id': 'abc', 'ref': 'zz', 'kind': 'other'}, T)['id'], 2)
        self.assertEqual(TF.resolve({'id': 'x', 'ref': '126', 'kind': 'approved_request'}, T)['id'], 3)
        self.assertEqual(TF.resolve({'id': 'x', 'ref': 'deadbeef', 'kind': 'todo'}, T, [{'uid': 'deadbeef-1111', 'description': ''}])['id'], 4)
        self.assertEqual(TF.resolve({'id': 'x', 'ref': 'cafe0000', 'kind': 'todo'}, T, [{'uid': 'cafe0000-9', 'description': 'Task #1 · To do'}])['id'], 1)   # a mirrored item
        self.assertIsNone(TF.resolve({'id': 'x', 'ref': 'handoff-assistant-1', 'kind': 'other'}, T))

    def test_intake_creates_tasks_only_for_unknown_open_items(self):
        T = FakeT([dict(id=1, title='Known')]); T.legacy = {('todo_uid', 'u1'): 1}; known = set()
        items = [dict(uid='u1', summary='Known'), dict(uid='u2', summary='Mirrored', description='Task #1 · To do'), dict(uid='u3', summary='Brand new', description='notes', due='2026-12-01'), dict(uid='u4', summary='')]
        self.assertEqual(TF.intake(items, T, known), 1); self.assertEqual(T.t[2]['title'], 'Brand new'); self.assertEqual(T.legacy[('todo_uid', 'u3')], 2)
        self.assertEqual(TF.intake(items, T, known), 0)   # second pass: nothing new


# ---------- Part 2: the worker against a REAL ih_tasks server (local, temp database) ----------
ADDON = os.path.join(HERE, '..', '..', 'ih_tasks', 'app')   # the Tasks add-on in this repo


class Api:
    def __init__(self, claim=None): self.calls = []; self.claim = claim
    def __call__(self, method, path, body=None, **k):
        self.calls.append((method, path, body))
        if path == '/claim': return self.claim or {'claimed': False, 'reason': 'queue empty'}
        if path.startswith('/list'): return {'items': []}
        return {'ok': True}


@unittest.skipUnless(os.path.isdir(ADDON), 'ih_tasks source not here')
class RealAddon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, ADDON)
        from http.server import HTTPServer
        import main as APP
        from store import TaskStore
        cls.dir = tempfile.mkdtemp(); ready = threading.Event()
        def run():
            s = TaskStore(cls.dir); cls.httpd = HTTPServer(('127.0.0.1', 0), APP.make_api_handler(s, lambda: {'version': 't', 'counts': s.counts()}, lambda: {'api_token': 'w-tok', 'owner_token': 'o-tok'}))
            ready.set(); cls.httpd.serve_forever()
        threading.Thread(target=run, daemon=True).start(); ready.wait(5)
        tok = os.path.join(cls.dir, 'tok'); os.makedirs(tok); open(tok + '/api_token', 'w').write('w-tok'); open(tok + '/owner_token', 'w').write('o-tok')
        TA.TOKEN_DIR = tok; TA.URLS[:] = ['http://127.0.0.1:%d' % cls.httpd.server_address[1]]; TA._base.clear(); TA._tok.clear()
        import queue_worker as Q
        cls.Q = Q

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); shutil.rmtree(cls.dir, ignore_errors=True)
        TA.URLS[:] = ['http://127.0.0.1:9']; TA._base.clear(); TA._tok.clear()

    def item(self, n, **k): return dict(dict(id='q%d' % n, title='Task', kind='todo', ref='task-%d' % n, instruction='x', approved=False), **k)

    def test_whole_life_of_a_task(self):
        Q = self.Q; n = TA.create('Fit a shelf sensor', 'details')['task']['id']; seen = []
        def claude(it, t, mode):
            seen.append((mode, t['stage']))
            return {('plan', 1): {'outcome': 'needs_ok', 'summary': 's', 'note': 'n', 'questions': [{'id': 'q1', 'text': 'Which shelf?', 'type': 'choice', 'options': ['Top', 'Bottom']}]},
                    ('plan', 2): {'outcome': 'needs_ok', 'summary': 's', 'note': 'n', 'plan': 'Add sensor.shelf to the top shelf. Backup first.', 'question': 'Add the sensor?', 'verify_by': 'check'},
                    ('replan', 3): {'outcome': 'needs_ok', 'summary': 's', 'note': '', 'plan': 'Add sensor.shelf to the top shelf, named Shelf.', 'question': 'Add it, named Shelf?'},
                    ('build', 4): {'outcome': 'done', 'summary': 'Added', 'note': 'PR https://github.com/x/y/pull/9', 'check_result': 'sensor.shelf reports 21 C'}}[(mode, len(seen))]
        run = lambda: Q.one_pass(True, runner=claude, api=Api({'claimed': True, 'item': self.item(n)}), todo_items=lambda: [])
        self.assertEqual(run(), 'ran'); t = TA.get(n); self.assertEqual((t['stage'], t['needs_input'], t['waiting_on']), ('todo', True, 'owner'))
        with self.assertRaises(TA.TasksError): TA.post(n, 'answer', answers={'q1': 'Top'})                 # the worker token cannot answer
        TA.post(n, 'answer', role='owner', answers={'q1': 'Top'})
        self.assertEqual(run(), 'ran'); t = TA.get(n); self.assertEqual((t['stage'], t['waiting_on']), ('planning', 'owner'))
        with self.assertRaises(TA.TasksError) as e: TA.post(n, 'move', to='approved')                       # the worker token cannot approve
        self.assertEqual(e.exception.code, 403)
        self.assertEqual(run(), 'ran'); self.assertEqual(len(seen), 2)                                       # waits for the owner: no claude run
        TA.post(n, 'reject', role='owner', comment='Name it Shelf')
        self.assertEqual(run(), 'ran'); t = TA.get(n); self.assertIn('named Shelf', t['plan']); self.assertEqual(t['waiting_on'], 'owner')
        TA.post(n, 'move', role='owner', to='approved')
        self.assertEqual(run(), 'ran'); t = TA.get(n)
        self.assertEqual((t['stage'], t['waiting_on'], seen[-1]), ('verifying', 'owner', ('build', 'implementing')))   # a pull request waits for the owner
        self.assertEqual([l['url'] for l in t['links'] if l['kind'] == 'pr'], ['https://github.com/x/y/pull/9'])
        self.assertEqual(run(), 'ran'); self.assertEqual(len(seen), 4)                                       # done: nothing more runs
        self.assertNotRegex(json.dumps(t), r'\[(needs-ok|approved|needs-you|queue) ')

    def test_feed_queues_next_task_and_handoff_duplicate_joins_the_open_task(self):
        Q = self.Q; a = TA.create('Bins: say which bin goes out tonight', 'd')['task']['id']
        api = Api(); self.assertEqual(Q.one_pass(True, api=api, todo_items=lambda: []), 'waiting')
        enq = [c[2] for c in api.calls if c[1] == '/enqueue']; self.assertTrue(enq and enq[0]['ref'].startswith('task-') and enq[0]['approved'] is False)
        it = dict(id='h1', title='Handoff from assistant: Bins: say which bin goes out tonight', kind='other', ref='zzz', instruction='Assistant asks again', approved=False)
        got = Q.task_for(it, TA, lambda: []); self.assertEqual(got['id'], a); self.assertIn('Asked again', json.dumps(got['history']))
        new = Q.task_for(dict(id='h2', title='Check: completely different thing about the loft', kind='ai_flag', ref='job1', instruction='flagged'), TA, lambda: [])
        self.assertNotEqual(new['id'], a); self.assertEqual(TA.by_legacy('queue_id', 'h2')['id'], new['id'])

    def test_failed_runs_go_back_to_planning_after_three(self):
        Q = self.Q; n = TA.create('Rewire the thing nobody else has', 'd', allow_duplicate=True)['task']['id']
        TA.post(n, 'move', to='planning', plan='p'); TA.post(n, 'move', role='owner', to='approved')
        def boom(it, t, mode): raise RuntimeError('claude crashed')
        for _ in range(3): self.assertEqual(Q.one_pass(True, runner=boom, api=Api({'claimed': True, 'item': self.item(n)}), todo_items=lambda: []), 'failed')
        t = TA.get(n); self.assertEqual((t['stage'], t['waiting_on']), ('planning', 'owner')); self.assertIn('FAILED 3 runs', t['plan'])

    def test_replan_comment_for_a_wrong_outside_plan(self):
        Q = self.Q; n = TA.create('Garage door reminder', 'PLAN (unreviewed): brain projects/x/plan, AI job 20261113-105843.', allow_duplicate=True)['task']['id']
        self.assertTrue(Q.mark_replan_task('20261113-105843', 'invented an entity', TA)); self.assertFalse(Q.mark_replan_task('20261113-105843', 'again', TA))
        self.assertIn('[replan job 20261113-105843]', json.dumps(TA.get(n)['history']))



class PlanTemplate(unittest.TestCase):
    def test_prompts_have_template(self):
        for m in ('plan', 'replan'):
            r = TF.MODE_RULES[m]
            self.assertNotIn('{PLAN_TEMPLATE}', r)
            for h in ('## Goal', '## Where the change goes', '## The change', '## Backup, test and rollback', '## Final steps'):
                self.assertIn(h, r, (m, h))

if __name__ == '__main__':
    unittest.main()

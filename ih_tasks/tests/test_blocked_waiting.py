"""A task blocked by another open task is 'waiting for other tasks', never 'needs input' (task #564). Made-up tasks, temp folders only."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mirror
from test_store import Case


class BlockedWaiting(Case):
    def mk(self, title):
        return self.s.create(title, 'worker', allow_duplicate=True)['task']['id']

    def test_blocked_task_with_open_question_waits_for_tasks(self):
        a, b = self.mk('Second step'), self.mk('First step')
        self.s.ask(a, 'worker', [{'text': 'Is it done?', 'type': 'yesno'}], 'after')
        self.assertEqual(self.s.get(a)['waiting_on'], 'owner')
        self.s.relate(a, 'worker', 'blocked_by', b)
        t = self.s.get(a)
        self.assertEqual((t['waiting_on'], t['needs_input'], t['blocked']), ('tasks', True, True))
        self.assertEqual(mirror.status_line(t).split(' · ')[-1], 'waiting for other tasks')
        self.assertEqual([x['id'] for x in self.s.list(waiting='tasks')], [a])
        self.assertEqual([x['id'] for x in self.s.list(waiting='owner')], [])
        self.assertEqual(self.s.board()['needs_input'], 0)

    def test_back_to_owner_when_blocker_closes(self):
        a, b = self.mk('Second step'), self.mk('First step')
        self.s.ask(a, 'worker', [{'text': 'Is it done?', 'type': 'yesno'}], 'after')
        self.s.relate(a, 'worker', 'blocked_by', b)
        self.s.close_task(b, 'owner', 'wont_do', 'not needed')
        self.assertEqual(self.s.get(a)['waiting_on'], 'owner')


if __name__ == '__main__':
    unittest.main()

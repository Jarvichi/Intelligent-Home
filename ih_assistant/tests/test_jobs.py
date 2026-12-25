"""Jobs (task #762): only Clara has the tools; a stuck job is nudged once, and again only after it moves and stalls again."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import jobs
import mcp_prompt
from mcp_toolbox import tools_for

NAMES = {'job_raise', 'job_list', 'job_status', 'job_comment', 'job_remind'}
DAY = 86400
NOW = 1798329600          # 2026-12-27T00:00:00Z


def task(n, moved, stage='planning'):
    return {'id': n, 'title': 't', 'stage': stage, 'stage_label': stage, 'moved_at': moved}


class Jobs(unittest.TestCase):
    def test_only_clara(self):
        self.assertTrue(NAMES <= {t['name'] for t in tools_for('clara')})
        for key in ('rob', 'claire', 'hearth_andrew'):
            self.assertFalse(NAMES & {t['name'] for t in tools_for(key)}, key)
        self.assertIn('job_raise', mcp_prompt.setup('clara'))
        self.assertNotIn('job_raise', mcp_prompt.setup('rob'))

    def test_one_nudge_until_it_changes(self):
        tasks = [task(1, '2026-12-20T00:00:00Z'), task(2, '2026-12-26T00:00:00Z'), task(3, '2026-12-01T00:00:00Z', 'done')]
        due, memory = jobs.stuck(tasks, {}, NOW)
        self.assertEqual([t['id'] for t in due], [1])
        self.assertEqual(jobs.stuck(tasks, memory, NOW + DAY)[0], [])
        tasks[0] = task(1, '2026-12-23T00:00:00Z', 'implementing')
        self.assertEqual([t['id'] for t in jobs.stuck(tasks[:1], memory, NOW)[0]], [1])

    def test_off_without_token(self):
        self.assertEqual(jobs.call({'tasks_url': 'http://x', 'tasks_token': ''}, 'GET', '/mine')[0], 0)


if __name__ == '__main__':
    unittest.main()

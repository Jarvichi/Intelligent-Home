"""Agents dashboard rows and detail (port of claude_dash_data.py todo and todo_detail.py)."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import dash
import model as M

TODAY = dt.date(2026, 12, 4)
NOW = dt.datetime(2026, 12, 4, 9, 5)


def T(i, due='', stage='todo', waiting='worker', needs_input=False, title='A task'):
    return dict(id=i, title=title, due=due, stage=stage, waiting_on=waiting, needs_input=needs_input)


class Rows(unittest.TestCase):
    def test_order_and_buckets(self):
        ts = [T(1, ''), T(2, '2026-12-01'), T(3, '2026-12-04'), T(4, '2026-12-06'), T(5, '2026-12-20')]
        r = dash.rows(ts, TODAY, M.STAGE_LABELS)
        self.assertEqual([x['n'] for x in r], [2, 3, 4, 5, 1])
        self.assertEqual([(x['w'], x['c'], x['b']) for x in r], [('3 d late', 'e', 'overdue'), ('today', 'w', 'this week'), ('in 2 d', 'w', 'this week'), ('in 16 d', 'm', 'later'), ('', 'm', 'no date')])
        self.assertEqual(r[0]['u'], 'task-2')

    def test_waiting_and_tags(self):
        r = dash.rows([T(1, waiting='owner', needs_input=True), T(2, stage='planning', waiting='owner'), T(3, waiting='check')], TODAY, M.STAGE_LABELS)
        self.assertEqual([x['wf'] for x in r], ['You', 'You', 'A check'])
        self.assertEqual(r[0]['tg'], 'needs your answer')
        self.assertEqual(r[1]['tg'], 'waits for Approve')
        self.assertNotIn('tg', r[2])
        self.assertEqual(r[1]['st'], 'Planning')

    def test_build_counts_only_open_and_fits(self):
        ts = [T(i, '2026-12-10', title='x' * 200) for i in range(1, 400)] + [T(9999, stage='done')]
        d = dash.build(ts, TODAY, NOW, M.STAGE_LABELS, M.OPEN_STAGES)
        self.assertEqual(d['count'], 399)
        self.assertEqual(d['built'], '09:05')
        self.assertLess(len(repr(d).encode()), dash.LIMIT_BYTES)
        self.assertTrue(0 < len(d['rows']) < 399)


class Detail(unittest.TestCase):
    def test_detail(self):
        t = dict(T(7, stage='planning', waiting='owner', needs_input=True, title='Do it'), plan='P' * 7000, description='')
        h = [dict(at='2026-12-03T10:00:00', actor='owner', kind='moved', to='approved', text='ok')] + [dict(at='2026-12-03T11:00:00', actor='worker', kind='comment', text='n') for _ in range(20)]
        d = dash.detail(t, h, M.STAGE_LABELS)
        self.assertEqual(d['summary'], 'Task #7: Do it')
        self.assertIn('Waits for you', d['stage'])
        self.assertIn('Needs you tab', d['stage'])
        self.assertTrue(d['plan'].endswith('[... cut]'))
        self.assertEqual(d['description'], '(none)')
        self.assertEqual(len(d['history'].splitlines()), 15)
        self.assertNotIn('Owner', d['history'])   # the 16th-last line is the cut-off one

    def test_owner_label(self):
        d = dash.detail(T(1), [dict(at='2026-12-03T10:00:00', actor='owner', kind='moved', to='approved')], M.STAGE_LABELS)
        self.assertIn('Owner moved to Approved', d['history'])
        d = dash.detail(T(1), [dict(at='2026-12-03T10:00:00', actor='owner', kind='moved', to='approved')], M.STAGE_LABELS, 'Alex')
        self.assertIn('Alex moved to Approved', d['history'])


class Run(unittest.TestCase):
    class Store:
        def list(self):
            return [T(1, '2026-12-05'), T(2, stage='done')]

    class HA:
        def __init__(self):
            self.posts = []

        def post(self, path, body):
            self.posts.append((path, body))

    def test_dry_publishes_nothing(self):
        ha = self.HA()
        dash.Dash(ha, self.Store(), M, lambda: NOW).run('sensor.x', 'dry', lambda *a: None)
        self.assertEqual(ha.posts, [])

    def test_live_publishes(self):
        ha = self.HA()
        dash.Dash(ha, self.Store(), M, lambda: NOW).run('sensor.x', 'live', lambda *a: None)
        path, body = ha.posts[0]
        self.assertEqual(path, 'states/sensor.x')
        self.assertEqual(body['state'], '1')
        self.assertEqual(body['attributes']['todo_rows'][0]['n'], 1)


if __name__ == '__main__':
    unittest.main()

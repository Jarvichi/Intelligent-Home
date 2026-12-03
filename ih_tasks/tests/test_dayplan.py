"""Day plan sensor: pure functions and a fake Home Assistant. Invented data only."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import dayplan as DP

PEOPLE = {'111222333': 'Claire', '444555666': 'Rob'}
TODAY = dt.date(2026, 12, 3)   # a Thursday
NOW = dt.datetime(2026, 12, 3, 9, 5)

CFGS = [
    {'id': 'a1', 'entity_id': 'automation.morning', 'alias': 'Morning message to Rob', 'triggers': [{'trigger': 'time', 'at': '07:30:00'}],
     'actions': [{'action': 'notify.send_message', 'data': {'message': 'hi'}}]},
    {'id': 'a2', 'entity_id': 'automation.weekend', 'alias': 'Weekend routine', 'trigger': [{'platform': 'time', 'at': ['08:00', '09:00']}],
     'condition': [{'condition': 'time', 'weekday': ['sat', 'sun']}], 'action': [{'action': 'light.turn_on'}]},
    {'id': 'a3', 'entity_id': 'automation.thu', 'alias': 'Thursday bins', 'triggers': [{'trigger': 'time', 'at': 'input_datetime.bins'}],
     'conditions': [{'condition': 'time', 'weekday': ['thu']}], 'actions': [{'action': 'script.kindle_message'}]},
    {'id': 'a4', 'entity_id': 'automation.once', 'alias': 'One-off 2026-12-04 reminder', 'triggers': [{'trigger': 'time', 'at': '10:00'}], 'actions': []},
    {'id': 'a5', 'entity_id': 'automation.once2', 'alias': 'Party 3 Dec', 'triggers': [{'trigger': 'time', 'at': '18:00'}],
     'actions': [{'action': 'x', 'data': {'to': '111222333'}}]},
    {'id': 'a6', 'entity_id': 'automation.state', 'alias': 'Not timed', 'triggers': [{'trigger': 'state', 'entity_id': 'sun.sun'}], 'actions': []},
    {'id': 'claire_x', 'entity_id': 'automation.cx', 'alias': 'Plain', 'triggers': [{'trigger': 'time', 'at': {'entity_id': 'sensor.when'}}], 'actions': []},
]


class Pure(unittest.TestCase):
    def test_automation_rows(self):
        rows = DP.automation_rows(CFGS, TODAY, PEOPLE)
        got = [(r['time'] or r['time_entity'], r['what'], r['who'], r['kind'], r['auto']) for r in rows]
        self.assertEqual(got, [
            ('07:30', 'Morning message to Rob', 'Rob', 'message', 'automation.morning'),
            ('input_datetime.bins', 'Thursday bins', 'House', 'message', 'automation.thu'),
            ('18:00', 'Party 3 Dec', 'Claire', 'routine', 'automation.once2'),
            ('sensor.when', 'Plain', 'Claire', 'routine', 'automation.cx'),
        ])
        self.assertTrue(all(r['done'] is None for r in rows))

    def test_no_people_means_house(self):
        self.assertEqual({r['who'] for r in DP.automation_rows(CFGS, TODAY)}, {'House'})

    def test_weekend_shows_on_saturday(self):
        rows = DP.automation_rows(CFGS, dt.date(2026, 12, 5), PEOPLE)
        self.assertEqual(sorted(r['time'] for r in rows if r['what'] == 'Weekend routine'), ['08:00', '09:00'])

    def test_task_rows(self):
        tasks = [{'title': 'Due today', 'stage': 'todo', 'due': '2026-12-03'}, {'title': 'Done today', 'stage': 'done', 'due': '2026-12-03'},
                 {'title': 'Late open', 'stage': 'planning', 'due': '2026-12-01'}, {'title': 'Late done', 'stage': 'done', 'due': '2026-12-01'},
                 {'title': 'Future', 'stage': 'todo', 'due': '2026-12-09'}, {'title': 'No date', 'stage': 'todo', 'due': ''}]
        rows = DP.task_rows(tasks, TODAY)
        self.assertEqual([(r['what'], r['done']) for r in rows], [('Due today', False), ('Done today', True), ('Late open (overdue since 01 Dec)', False)])
        self.assertTrue(all(r['kind'] == 'check' and r['who'] == 'Claude' for r in rows))

    def test_backup_rows(self):
        self.assertEqual(DP.backup_rows(None, TODAY), [])
        r = DP.backup_rows({'last_attempted_automatic_backup': '2026-12-03T04:55:12+00:00', 'last_completed_automatic_backup': '2026-12-03T05:01:00+00:00'}, TODAY)[0]
        self.assertEqual((r['time'], r['done'], r['what']), ('04:55', True, 'Daily backup (Pi + house Google Drive): done'))
        r = DP.backup_rows({'last_attempted_automatic_backup': '2026-12-03T04:55:12+00:00', 'last_completed_automatic_backup': '2026-12-02T05:01:00+00:00'}, TODAY)[0]
        self.assertEqual((r['done'], r['what'][:25]), (False, 'Daily backup: attempted, '))
        r = DP.backup_rows({'last_attempted_automatic_backup': '2026-12-02T04:55:00+00:00'}, TODAY)[0]
        self.assertEqual((r['time'], r['done']), ('04:55', False))

    def test_assemble_sorts_untimed_last(self):
        out = DP.assemble([{'time': '', 'time_entity': '', 'what': 'c'}, {'time': '', 'time_entity': 'sensor.x', 'what': 'e'},
                           {'time': '08:00', 'time_entity': '', 'what': 'b'}, {'time': '04:55', 'time_entity': '', 'what': 'a'}], NOW)
        self.assertEqual([r['what'] for r in out['rows']], ['a', 'b', 'e', 'c'])
        self.assertEqual((out['count'], out['built']), (4, '09:05'))


class FakeHA:
    def __init__(self):
        self.gets, self.posts = [], []

    def get(self, path, timeout=30):
        self.gets.append(path)
        if path == 'states':
            return [{'entity_id': 'automation.morning', 'attributes': {'id': 'a1'}}, {'entity_id': 'sensor.x', 'attributes': {}},
                    {'entity_id': 'automation.bad', 'attributes': {'id': 'bad'}}, {'entity_id': 'automation.noid', 'attributes': {}}]
        if path.endswith('/a1'):
            return {k: v for k, v in CFGS[0].items() if k not in ('id', 'entity_id')}
        raise RuntimeError('404')

    def ws(self, m):
        assert m == {'type': 'backup/info'}
        return {'last_attempted_automatic_backup': '2026-12-03T04:55:00+00:00', 'last_completed_automatic_backup': '2026-12-03T05:00:00+00:00'}

    def post(self, path, data=None, timeout=30):
        self.posts.append((path, data))


class Store:
    def list(self): return [{'title': 'Task A', 'stage': 'todo', 'due': '2026-12-03'}]


class Build(unittest.TestCase):
    def make(self, clock=lambda: 0.0):
        ha = FakeHA()
        return ha, DP.DayPlan(ha, Store(), clock=clock, now=lambda: NOW)

    def test_build_and_config_cache(self):
        t = [0.0]
        ha, p = self.make(lambda: t[0])
        out = p.build()
        self.assertEqual([r['what'] for r in out['rows']], ['Daily backup (Pi + house Google Drive): done', 'Morning message to Rob', 'Task A'][:1] + ['Morning message to Rob', 'Task A'])
        self.assertEqual(out['count'], 3)
        n = len(ha.gets)
        p.build()
        self.assertEqual(len(ha.gets), n + 0)           # cached: no new REST calls
        t[0] = 4000
        p.build()
        self.assertGreater(len(ha.gets), n)             # cache expired

    def test_dry_publishes_nothing(self):
        ha, p = self.make()
        logs = []
        p.run('sensor.claude_day_plan_ih', 'dry', lambda *a: logs.append(a))
        self.assertEqual(ha.posts, [])

    def test_live_publishes_twin(self):
        ha, p = self.make()
        p.run('sensor.claude_day_plan_ih', 'live', lambda *a: None)
        path, body = ha.posts[0]
        self.assertEqual((path, body['state']), ('states/sensor.claude_day_plan_ih', '3'))
        self.assertEqual((body['attributes']['built'], body['attributes']['unit_of_measurement']), ('09:05', 'items'))

    def test_live_without_entity_publishes_nothing(self):
        ha, p = self.make()
        p.run('', 'live', lambda *a: None)
        self.assertEqual(ha.posts, [])


if __name__ == '__main__':
    unittest.main()

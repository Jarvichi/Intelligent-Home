"""Stored state in ih.db: import of the old files, restart, and no channel changes when storage is bad. No network."""
import json, os, tempfile, unittest

from test_push_events import MOD, Base, main, opts, task   # also puts app/ on the path
import bus_client, taskstore

TASKS = {'fix-gate': task(MOD + '.fix-gate'), 'old': task(MOD + '.old', 'done')}
ROW = {'at': 5, 'task': 'gone', 'key': MOD + '.gone', 'created': 1, 'done': 2, 'summary': 's'}


class Store(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.d = tmp.name

    def path(self, *parts):
        return os.path.join(self.d, *parts)

    def write(self, name, text):
        with open(self.path(name), 'w') as f:
            f.write(text)

    def module(self):
        return main.Module(opts(), bus=bus_client.FakeBus(), data=self.d, threaded=False)

    def test_import_once_and_restart(self):
        self.write('state.json', json.dumps({'tasks': TASKS, 'last_cleanup': 123.5}))
        self.write('cleanup_log.jsonl', json.dumps(ROW) + '\nhalf a li')
        m = self.module()
        self.assertEqual((m.tasks, m.last_cleanup), (TASKS, 123.5))
        self.assertEqual(m.store.db.query('SELECT at, task, key, created, done, summary FROM cleanup_log'), [tuple(ROW.values())])
        self.assertFalse(os.path.exists(self.path('state.json')))
        self.assertEqual(sorted(os.listdir(self.path('trash'))), ['cleanup_log.jsonl', 'state.json'])
        m.tasks.pop('old')
        m.save_state()
        again = self.module()
        self.assertEqual(sorted(again.tasks), ['fix-gate'])
        self.assertIn('already a task channel', again.command('new fix gate'))
        self.assertEqual(again.status()['db']['import_errors'], [])

    def test_cleanup_log_row_is_stored(self):
        m = self.module()
        m.log_deleted('old', TASKS['old'])
        self.assertEqual(m.store.db.table_counts()['cleanup_log'], 1)

    def check_down(self):
        m = self.module()
        self.assertTrue(m.status()['db']['degraded'])
        for text in ('new fix gate | goal', 'done fix-gate', 'reopen old', 'list'):
            self.assertEqual(m.command(text), main.STORE_DOWN)
        self.assertEqual(m.out_ops, 0)
        return m

    def test_unreadable_state_file_blocks_changes_and_stays(self):
        self.write('state.json', '{broken')
        self.check_down()
        self.assertTrue(os.path.exists(self.path('state.json')))

    def test_damaged_database_stays_blocked_after_restart(self):
        self.write('ih.db', 'this is not a database' * 100)
        self.check_down()
        self.check_down()

    def test_snapshot(self):
        s = taskstore.TaskStore(self.d)
        s.save(TASKS, 1.0)
        s.snapshot()
        self.assertEqual(s.status()['restore_check'], 'ok')


if __name__ == '__main__':
    unittest.main()

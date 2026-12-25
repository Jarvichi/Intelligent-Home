"""State in ih.db: import of the old JSON files, restart, changed-rows-only writes, degraded mode. Temp folders and made-up data only."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app')
sys.path.insert(0, APP)
import facts
import main
import manager
import orchstore
import scheduler

SPAN = {"trace_id": "a" * 32, "span_id": "b" * 16, "ended_at": 5.0}
OLD = {
    'snapshot.json': {"manifests": [{"name": "host_thing"}], "status": [{"name": "host_thing"}], "received_at": 100.0,
                      "extra": {"ih_demo": {"manifests": [{"name": "ih_demo"}], "status": [], "received_at": 101.0}}, "registered": {}},
    'facts.json': {"demo/one": {"value": 1, "set_at": 1.0, "expires_at": None, "writer": "demo"}},
    'consumer-progress.json': {"version": 1, "consumers": {"demo": {"epoch": "e1", "produced_seq": 1, "acked_seq": 1, "observed_at": 1,
                                                                    "first_seen": 1, "last_progress": 1}}},
    'schedule_state.json': {"jobs": {"demo/job": {"last_slot": 7, "paused": True}}},
    'traces.json': [SPAN],
    'usage.json': {"v": 1, "days": {"2026-01-01": {"ih_demo": {"ok": 2}}}},
}


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def open(self):
        s = orchstore.Store(self.data, log=lambda m: None)
        if s.db:
            self.addCleanup(s.db.close)
        return s

    def write(self, name, text):
        with open(os.path.join(self.data, name), 'w') as fh:
            fh.write(text)

    def test_old_files_are_imported_once_and_trashed(self):
        for name, obj in OLD.items():
            self.write(name, json.dumps(obj))
        s = self.open()
        self.assertEqual(s.status()['import_errors'], [])
        self.assertEqual(sorted(os.listdir(s.trash)), sorted(OLD))
        self.assertEqual(sorted(s.table('pushes').load()), ['', 'ih_demo'])
        self.assertEqual(s.table('facts').load(), OLD['facts.json'])
        self.assertEqual(s.table('progress').load(), OLD['consumer-progress.json']['consumers'])
        self.assertEqual(s.table('schedule').load(), OLD['schedule_state.json']['jobs'])
        self.assertEqual(s.table('spans').load(), {orchstore.span_key(SPAN): SPAN})
        self.assertEqual(s.table('usage').load(), {'2026-01-01/ih_demo': {'ok': 2}})
        s.table('facts').save({})
        self.write('facts.json', json.dumps(OLD['facts.json']))   # written again by an older version: not imported twice
        self.assertEqual(self.open().table('facts').load(), {})

    def test_secrets_files_are_not_touched(self):
        for name in ('hub.json', 'admin_pin.json', 'approved_secrets.json', 'options.json'):
            self.write(name, '{}')
        self.open()
        for name in ('hub.json', 'admin_pin.json', 'approved_secrets.json', 'options.json'):
            self.assertTrue(os.path.exists(os.path.join(self.data, name)), name)

    def test_only_changed_rows_are_written(self):
        s = self.open()
        t = s.table('facts')
        t.save({'a': {'v': 1}, 'b': {'v': 2}})
        before = s.db.con.total_changes
        t.save({'a': {'v': 1}, 'b': {'v': 2}})
        self.assertEqual(s.db.con.total_changes, before)
        t.save({'a': {'v': 1}, 'b': {'v': 3}})
        self.assertEqual(s.db.con.total_changes, before + 1)

    def test_broken_old_file_is_left_and_new_state_still_persists(self):
        self.write('facts.json', '{broken')
        s = self.open()
        self.assertEqual(s.status()['import_errors'], ['facts.json'])
        self.assertTrue(os.path.exists(os.path.join(self.data, 'facts.json')))
        s.table('facts').save({'a': {'v': 1}})
        self.assertEqual(self.open().table('facts').load(), {'a': {'v': 1}})

    def test_damaged_database_falls_back_and_keeps_working(self):
        self.write('ih.db', 'this is not a database' * 100)
        s = self.open()
        self.assertTrue(s.status()['degraded'])
        s.table('facts').save({'a': 1})
        self.assertEqual(s.table('facts').load(), {'a': 1})
        s.snapshot()
        self.assertIsNone(s.status()['snapshot'])

    def test_missing_folder_is_not_created(self):
        missing = os.path.join(self.data, 'no')
        s = orchstore.Store(missing, log=lambda m: None)
        with self.assertRaises(OSError):
            s.table('facts').save({})
        self.assertFalse(os.path.exists(missing))

    def test_snapshot_passes_restore_check(self):
        s = self.open()
        s.table('facts').save({'a': 1})
        s.snapshot()
        self.assertEqual(s.status()['restore_check'], 'ok')


class Restart(unittest.TestCase):
    """The callers read back what they saved."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_snapshot_facts_schedule_and_usage(self):
        for name, obj in OLD.items():
            with open(os.path.join(self.data, name), 'w') as fh:
                json.dump(obj, fh)
        empty = {"manifests": [], "status": [], "received_at": None, "extra": {}, "registered": {}}
        with mock.patch.object(main, 'STATE', dict(empty)):
            self.assertTrue(main.load_state(self.data))
            self.assertEqual((main.STATE['received_at'], list(main.STATE['extra'])), (100.0, ['ih_demo']))
            main.STATE['received_at'] = 200.0
            self.assertTrue(main.save_state(self.data))
        with mock.patch.object(main, 'STATE', dict(empty)):
            self.assertTrue(main.load_state(self.data))
            self.assertEqual(main.STATE['received_at'], 200.0)
        self.assertEqual(facts.Facts(self.data, log=lambda m: None).items['demo/one']['value'], 1)
        s = scheduler.Scheduler(None, os.path.join(self.data, 'schedule_state.json'), log=lambda m: None)
        self.assertTrue(s.state['demo/job']['paused'])
        m = manager.Manager([], usage_path=os.path.join(self.data, 'usage.json'))
        self.assertEqual(m.usage['days'], OLD['usage.json']['days'])
        m.usage['days']['2026-01-02'] = {'ih_demo': {'ok': 1}}
        m._usage_save()
        self.assertEqual(manager.Manager([], usage_path=os.path.join(self.data, 'usage.json')).usage['days'], m.usage['days'])


if __name__ == '__main__':
    unittest.main()

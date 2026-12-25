"""State in ih.db: import of the old state.json, restart, changed-rows-only writes, degraded mode. Temp folders and made-up data only."""
import json
import os
import sys
import tempfile
import unittest

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app')
sys.path.insert(0, APP)
import shopstore as SS

PEND = {'id': 'q1', 'user': 'U1', 't': 1000.0}
LISTS = {'m1': {'lines': ['head', '1 Widget'], 't': 1.0, 'renewed': 1.0, 'suf': {}, 'names': {}},
         'm2': {'lines': ['head', '1 Gadget'], 't': 2.0, 'renewed': 2.0, 'suf': {}, 'names': {}}}


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def open(self):
        s = SS.ShopStore(self.data)
        if s.db:
            self.addCleanup(s.db.close)
        return s

    def write(self, name, text):
        with open(os.path.join(self.data, name), 'w') as fh:
            fh.write(text)

    def test_old_file_is_imported_once_and_trashed(self):
        self.write('state.json', json.dumps({'pend': PEND, 'lists': LISTS}))
        s = self.open()
        self.assertEqual(s.load(), (PEND, LISTS))
        self.assertFalse(os.path.exists(os.path.join(self.data, 'state.json')))
        self.assertTrue(os.path.exists(os.path.join(self.data, 'trash', 'state.json')))
        s.save(None, {})
        self.write('state.json', json.dumps({'pend': PEND, 'lists': LISTS}))   # written again by an older version: not imported twice
        self.assertEqual(self.open().load(), (None, {}))

    def test_state_survives_a_restart(self):
        s = self.open()
        s.save(PEND, LISTS)
        self.assertEqual(self.open().load(), (PEND, LISTS))
        s.save(None, {'m2': LISTS['m2']})
        self.assertEqual(self.open().load(), (None, {'m2': LISTS['m2']}))

    def test_only_changed_rows_are_written(self):
        s = self.open()
        s.save(PEND, LISTS)
        before = s.db.con.total_changes
        s.save(PEND, LISTS)
        self.assertEqual(s.db.con.total_changes, before)
        changed = dict(LISTS, m1=dict(LISTS['m1'], renewed=9.0))
        s.save(PEND, changed)
        self.assertEqual(s.db.con.total_changes, before + 1)

    def test_broken_old_file_is_left_in_place(self):
        self.write('state.json', '{broken')
        s = self.open()
        self.assertEqual(s.load(), (None, {}))
        self.assertEqual(s.status()['import_errors'], ['state.json'])
        self.assertTrue(os.path.exists(os.path.join(self.data, 'state.json')))

    def test_damaged_database_falls_back_and_keeps_working(self):
        self.write('ih.db', 'this is not a database' * 100)
        s = self.open()
        self.assertTrue(s.status()['degraded'])
        s.save(PEND, LISTS)
        self.assertEqual(s.load(), (PEND, LISTS))
        s.snapshot()
        self.assertIsNone(s.status()['snapshot'])

    def test_snapshot_passes_restore_check(self):
        s = self.open()
        s.save(PEND, LISTS)
        s.snapshot()
        self.assertEqual(s.status()['restore_check'], 'ok')


if __name__ == '__main__':
    unittest.main()

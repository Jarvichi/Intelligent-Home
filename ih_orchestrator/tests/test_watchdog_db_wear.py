"""Watchdog DB writes less to the SSD (26 Dec 2026): WAL + synchronous NORMAL, and an unchanged value is not written again."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import watchdog


class WatchdogDbWear(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), 'watchdog.db')
        self.db = watchdog.DB(self.path)

    def test_wal_and_normal_sync(self):
        self.assertEqual(self.db.query('PRAGMA journal_mode')[0][0], 'wal')
        self.assertEqual(self.db.query('PRAGMA synchronous')[0][0], 1)   # 1 = NORMAL

    def test_unchanged_value_is_not_written_again(self):
        self.db.save('addon.x', {'fails': 0})
        before = self.db.c.total_changes
        self.db.save('addon.x', {'fails': 0})
        self.assertEqual(self.db.c.total_changes, before)
        self.db.save('addon.x', {'fails': 1})
        self.assertEqual(self.db.c.total_changes, before + 1)
        self.assertEqual(self.db.load('addon.x', {}), {'fails': 1})

    def test_values_survive_reopen(self):
        self.db.save('settings', {'mode': 'live'})
        self.db.c.close()
        self.assertEqual(watchdog.DB(self.path).load('settings', {}), {'mode': 'live'})


if __name__ == '__main__':
    unittest.main()

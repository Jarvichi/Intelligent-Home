"""0.18.0 run and gate log: change-only gate lines, sprint with the run switch off, run rows, item events, retention, migration 2, the read API."""
import json, os, sys, sqlite3, tempfile, unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import workdb
from test_service import Base, DAY, NIGHT


class RunLog(Base):
    def events(self, kind=None):
        ev = self.svc.store.log_view()['events']
        return [e for e in ev if kind is None or e['event'] == kind]

    def test_gate_logs_only_changes(self):
        self.make()
        for _ in range(5):
            self.svc.tick()
            self.c.move(seconds=30)
        self.assertEqual(len(self.events('gate')), 1)
        self.r.v['pace'] = -6.5     # numbers change, the reason class does not
        self.svc.tick()
        self.assertEqual(len(self.events('gate')), 1)
        self.r.v['session'] = 90.0  # session limit: a different decision
        self.c.move(minutes=1)
        self.svc.tick()
        g = self.events('gate')
        self.assertEqual(len(g), 2)
        self.assertIn('session', g[0]['reason'])

    def test_sprint_with_switch_off_is_logged_once(self):
        self.keep_run_settings = True
        self.make(when=DAY)
        with open(os.path.join(self.dir, 'run_settings.json'), 'w') as f:
            json.dump(dict(night=dict(enabled=True, start='03:00', stop_by='03:01'), day=dict(enabled=False, start='03:00', stop_by='03:01')), f)
        self.r.v.update(pace=-3.0, week=96.0)     # about 4 h to reset: inside the 8 h sprint
        self.svc.tick(); self.c.move(seconds=30); self.svc.tick()
        s = self.events('sprint')
        self.assertEqual(len(s), 1)
        self.assertIn('day-run switch off', s[0]['reason'])
        self.assertIn('sprint active but no run', s[0]['reason'])

    def test_run_row_and_items(self):
        self.make(when=NIGHT)
        self.svc.run_start_now(-1.0, 5)
        run_id = self.svc.load_state()['run']['id']
        it = self.svc.store.enqueue('todo', '598', 'secret title', 'secret text', True)
        res = self.svc.claim('w1')
        self.assertTrue(res['claimed'])
        self.svc.finished(res['item'], True, 'secret result')
        self.svc.run_stop()
        v = self.svc.store.log_view()
        run = v['runs'][0]
        self.assertEqual((run['run_id'], run['kind'], run['dry']), (run_id, 'now', 0))
        self.assertIsNotNone(run['ended_at'])
        self.assertEqual(run['end_reason'], 'stopped by the user')
        self.assertEqual(run['items_finished'], 1)
        self.assertEqual(run['start_week'], 40.0)
        picks = [e for e in v['events'] if e['event'] == 'pick']
        self.assertEqual((picks[0]['ref'], picks[0]['run_id']), ('598', run_id))
        fin = [e for e in v['events'] if e['event'] == 'finish'][0]
        self.assertEqual((fin['ref'], fin['reason'], fin['run_id']), ('598', 'done', run_id))
        self.assertNotIn('secret', json.dumps(v))     # no titles, instructions or results
        self.assertEqual(len(self.svc.store.log_view(run_id=run_id)['events']), len(v['events']))
        self.assertEqual(self.svc.store.log_view(run_id='nope')['events'], [])

    def test_retention_90_days(self):
        self.make()
        self.svc.store.log_event('gate', 'old')
        self.c.move(days=91)
        self.svc.store.log_event('gate', 'new')
        self.assertEqual(self.svc.store.purge_log(), 1)
        self.assertEqual([e['reason'] for e in self.svc.store.log_view()['events']], ['new'])

    def test_maintain_purges_log(self):
        self.make()
        self.svc.store.log_event('gate', 'old')
        self.c.move(days=100)
        self.svc.store.maintain()
        self.assertEqual(self.svc.store.log_view()['events'], [])


class Migration(unittest.TestCase):
    def test_migration_2_on_schema_1_copy(self):
        d = tempfile.mkdtemp()
        from ihlib import db as ihdb
        h = ihdb.open_db(os.path.join(d, 'ih.db'), workdb.MIGRATIONS[:1])
        h.con.execute("INSERT INTO work_claims(kind, at) VALUES('claims','2026-12-01T00:00:00Z')")
        h.con.commit(); h.close()
        h = ihdb.open_db(os.path.join(d, 'ih.db'), workdb.MIGRATIONS)
        self.assertEqual(h.schema_version(), 2)
        self.assertEqual(h.con.execute('SELECT COUNT(*) FROM work_claims').fetchone()[0], 1)
        self.assertEqual(h.con.execute('SELECT COUNT(*) FROM work_gate_log').fetchone()[0], 0)
        self.assertEqual(h.con.execute('SELECT COUNT(*) FROM work_runs').fetchone()[0], 0)
        h.close()


if __name__ == '__main__':
    unittest.main()

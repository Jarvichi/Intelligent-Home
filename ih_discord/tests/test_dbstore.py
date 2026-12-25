"""State in ih.db: legacy import, restart behaviour, degraded mode. Synthetic data."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import admin, approvals, busside, dbstore
import journal as J

NOW = 1000000.0


class Router:
    def __init__(self): self.channels, self.ids = {}, {}
    def resolve(self, ck): return '555'
    def allowed(self): return set()


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.data = t.name
        self.addCleanup(dbstore._STORES.clear)

    def path(self, *p): return os.path.join(self.data, *p)

    def put(self, name, obj):
        with open(self.path(name), 'w') as f:
            if name.endswith('.jsonl'):
                f.write(''.join(json.dumps(r) + '\n' for r in obj))
            elif isinstance(obj, str):
                f.write(obj)
            else:
                json.dump(obj, f)

    def transport(self):
        grants = {'mod': busside.Grant('mod', '', [], [], 30, [])}
        return busside.BusTransport(None, Router(), None, grants, {}, self.data, clock=lambda: NOW, log=lambda *a: None)


class Import(Base):
    def test_old_files_are_imported_once_and_moved_to_trash(self):
        self.put('journal.jsonl', [{'id': '5', 'channel_key': 'c', 't': NOW, 'msg_ts': NOW}, {'id': '6', 'channel_key': 'c', 't': NOW, 'msg_ts': NOW},
                                   {'done': '5', 't': NOW}])
        self.put('cursor.json', {'c': {'id': '555', 'last': '6'}})
        self.put('created_channels.json', {'mod.a': {'id': '77', 'owner': 'mod', 'created': 1}})
        self.put('admin_state.json', {'creates': {'mod': [NOW]}, 'hits': {}})
        self.put('ownership.json', {'8': {'module': 'mod', 'tag': '', 'ck': 'c', 't': NOW}})
        self.put('watches.json', {'c|8': {'module': 'mod', 'ck': 'c', 'msg': '8', 'emojis': ['ok'], 'until': NOW + 100, 'seen': {'ok': ['1']}}})
        self.put('bus_state.json', {'last_acked': {'mod': '6'}})
        self.put('bus_ops.json', {'op1': {'t': NOW, 'res': {'ok': True}}})
        self.put('bus_replay.log', '%d\tout:op1\n' % NOW)
        self.put('approvals_open.json', {'3': {'msg': '9', 'title': 'x', 'answer': None, 'kind': 'step'}})
        self.put('inbox_events.json', {'react_claude': ['1:ok']})
        self.put('audit.jsonl', [{'t': 4000000000, 'module': 'mod', 'op': 'post', 'channel_key': 'c', 'discord_id': '1', 'code': 'ok'}])
        names = sorted(os.listdir(self.data))
        s = dbstore.get(self.data)
        self.assertEqual((s.import_errors, s.degraded), ([], False))
        self.assertEqual(sorted(os.listdir(s.trash)), names)
        x = self.transport()
        self.assertEqual(x.admin.created['mod.a']['id'], '77')
        self.assertEqual(x.admin.creates, {'mod': [NOW]})
        self.assertEqual(x.channels['mod.a'], '77')
        self.assertEqual(x.own['8']['module'], 'mod')
        self.assertEqual(x.watches['c|8']['seen'], {'ok': ['1']})
        self.assertEqual(x.last_acked, {'mod': '6'})
        self.assertIn('op1', x.results)
        self.assertFalse(x.guard.add('out:op1'))
        self.assertEqual(s.db.query('SELECT COUNT(*) FROM audit')[0][0], 1)
        self.assertEqual(s.table('approvals').load()['3']['title'], 'x')
        self.assertEqual(dbstore.InboxEvents(s, 'http://x', '', False, self.data)._get('react_claude'), ['1:ok'])
        self.assertEqual(J.Cursors(s.db).get('c', '555'), '6')
        journal = J.Journal(s.db, clock=lambda: NOW)
        self.assertEqual([r['id'] for r in journal.pending(600)], ['6'])
        dbstore._STORES.clear()
        again = dbstore.get(self.data)
        self.assertEqual(J.Journal(again.db, clock=lambda: NOW).count(), 2)

    def test_broken_created_channels_file_stays_and_switches_admin_off(self):
        self.put('created_channels.json', '{not json')
        s = dbstore.get(self.data)
        self.assertEqual(s.import_errors, ['created_channels.json'])
        self.assertTrue(os.path.exists(self.path('created_channels.json')))
        self.assertEqual(self.transport().admin.stop_reason('mod'), 'DB_UNAVAILABLE')
        self.assertFalse(s.approvals_blocked())


class Degraded(Base):
    def test_damaged_database_keeps_messages_but_blocks_admin_and_approvals(self):
        self.put('ih.db', 'this is not a database' * 100)
        s = dbstore.get(self.data)
        self.assertTrue(s.degraded)
        journal, cursors = J.Journal(s.db), J.Cursors(s.db)
        journal.append({'id': '1', 'channel_key': 'c'}); cursors.set('c', '555', '1')
        self.assertEqual(cursors.get('c', '555'), '1')
        self.assertEqual(self.transport().admin.stop_reason('mod'), 'DB_UNAVAILABLE')
        a = approvals.Approvals('t', '1', s.table('approvals'), lambda: True, blocked=s.approvals_blocked)
        self.assertEqual(a.run('ask', {'title': 'x'})[0], 503)
        s.snapshot()
        self.assertIsNone(s.last_snapshot)


class Runtime(Base):
    def test_journal_images_stay_out_and_rotation_works(self):
        s = dbstore.get(self.data)
        clock = [NOW]
        journal = J.Journal(s.db, clock=lambda: clock[0], max_lines=2)
        for i in ('1', '2', '3'):
            journal.append({'id': i, 'channel_key': 'c', 'images': [{'url': 'secret-link'}]})
        self.assertNotIn('secret-link', ''.join(r[0] for r in s.db.query('SELECT json FROM journal')))
        journal.rotate()
        self.assertEqual([r['id'] for r in journal.read()], ['2', '3'])
        self.assertEqual(journal.drop_channel('c'), 2)
        clock[0] += J.KEEP_S + 1
        journal.append({'id': '4', 'channel_key': 'c', 't': NOW}); journal.rotate()
        self.assertEqual(journal.count(), 0)

    def test_approvals_survive_a_restart_and_snapshot_checks_ok(self):
        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b'{"id": "42"}'
        s = dbstore.get(self.data)
        def make(store):
            return approvals.Approvals('t', '1', store.table('approvals'), lambda: True, opener=lambda *a, **k: Resp(), sleep=lambda n: None)
        self.assertEqual(make(s).run('ask', {'title': 'x'})[1]['n'], '1')
        dbstore._STORES.clear()
        s = dbstore.get(self.data)
        self.assertEqual(make(s).run('ask', {'title': 'y'})[1]['n'], '2')
        s.snapshot()
        self.assertEqual(s.status()['restore_check'], 'ok')


if __name__ == '__main__':
    unittest.main()

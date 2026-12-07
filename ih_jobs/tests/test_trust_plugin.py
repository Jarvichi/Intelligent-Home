"""trust plugin: the plugin shell around the ported job, and the copy of the old child's data (flat files -> trust.db)."""
import json, os, sys, tempfile, unittest, io
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import pluginhost
from plugins import trust, _trustdb as trustdb, _trustjob as trustjob


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def tearDownModule():
    for d in list(trustdb._stores):
        trustdb.forget(d)


class Case(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.logs, self.posts = [], []

    def host(self, live=False, settings=None, opener=None):
        opts = {'ai_layer_url': 'http://layer', 'ai_layer_token': 'tok', 'timezone': 'Europe/London',
                'plugins': [{'name': 'trust', 'live': live, 'settings': json.dumps(settings or {})}]}
        h = pluginhost.Host(opts, data=self.d, log=self.logs.append, token='t', opener=opener, plugins={'trust': trust},
                            clock=lambda: datetime(2026, 12, 1, 3, 30, tzinfo=timezone.utc))
        h.ha.post = lambda path, body=None, timeout=30: self.posts.append((path, body))
        return h


class PluginShell(Case):
    def test_discovered_with_the_other_plugins(self):
        self.assertIn('trust', pluginhost.discover())

    def test_not_due_does_nothing_and_makes_its_own_folder(self):
        h = self.host()
        h.clock = lambda: datetime(2026, 12, 9, 3, 30, tzinfo=timezone.utc)
        self.assertTrue(h.run('trust'))
        self.assertTrue(os.path.isdir(os.path.join(self.d, 'trust')))
        self.assertEqual(self.posts, [])

    def test_dry_run_records_and_adds_no_todo(self):
        calls = []

        def opener(req, timeout=0):
            calls.append(req.full_url)
            if req.full_url.endswith('/status'):
                return Resp(json.dumps({'kill_switch': False, 'providers': [{'provider': 'groq', 'model': 'm1', 'capabilities': ['general_qa'], 'configured': True}]}).encode())
            return Resp(json.dumps({'ok': True, 'answer': 'W, atomic number 74', 'agent': 'ih_ai_layer_groq', 'took_ms': 5}).encode())
        h = self.host(settings={'pause_s': 0}, opener=opener)
        self.assertTrue(h.run('trust'))
        self.assertEqual(self.posts, [])                          # dry: no to-do
        self.assertTrue(os.path.isfile(os.path.join(self.d, 'trust', 'trust.db')))
        self.assertFalse(os.path.exists(os.path.join(self.d, 'ih.db')))   # never touches ih_jobs' own database
        self.assertEqual(sum(u.endswith('/request') for u in calls), 8)
        self.assertTrue(any('[DRY] would add to-do' in l for l in self.logs))
        self.assertEqual(trust.status_line(os.path.join(self.d, 'trust'))['month'], '2026-12')

    def _opener(self, calls=None):
        def opener(req, timeout=0):
            if calls is not None:
                calls.append(req.full_url)
            if req.full_url.endswith('/status'):
                return Resp(json.dumps({'providers': [{'provider': 'groq', 'model': 'm1', 'capabilities': ['general_qa'], 'configured': True}]}).encode())
            return Resp(json.dumps({'ok': True, 'answer': 'W, atomic number 74', 'agent': 'ih_ai_layer_groq', 'took_ms': 5}).encode())
        return opener

    def test_forced_run_on_day_5_gives_a_result_file_and_stays_dry(self):
        h = self.host(live=True, settings={'pause_s': 0, 'todo_entity': 'todo.test'}, opener=self._opener())
        h.clock = lambda: datetime(2026, 12, 5, 14, 0, tzinfo=timezone.utc)
        self.assertTrue(h.run('trust', trigger='api'))
        self.assertEqual(self.posts, [])                         # forced = always dry, even when the plugin is live
        f = os.path.join(self.d, 'trust', 'forced_run.json')
        self.assertTrue(os.path.isfile(f))
        obj = json.load(open(f))
        self.assertTrue(obj['forced']); self.assertEqual(obj['calls'], 8)
        self.assertIn('test', obj['summary'])
        self.assertNotIn('answer', json.dumps(obj['results']))   # no answer text in the file
        self.assertIsNone(trust.status_line(os.path.join(self.d, 'trust'))['month'])   # the month row and state are untouched

    def test_normal_run_on_day_5_still_does_nothing(self):
        calls = []
        h = self.host(settings={'pause_s': 0}, opener=self._opener(calls))
        h.clock = lambda: datetime(2026, 12, 5, 14, 0, tzinfo=timezone.utc)
        self.assertTrue(h.run('trust'))
        self.assertTrue(h.run('trust', trigger='timer'))
        self.assertEqual(calls, [])
        self.assertFalse(os.path.exists(os.path.join(self.d, 'trust', 'forced_run.json')))

    def test_forced_run_does_not_overwrite_a_real_month(self):
        h = self.host(settings={'pause_s': 0}, opener=self._opener())
        self.assertTrue(h.run('trust'))                          # 1 Dec 03:30: the normal dry run
        before = trust.status_line(os.path.join(self.d, 'trust'))
        self.assertEqual(before['month'], '2026-12')
        self.assertTrue(h.run('trust', trigger='api'))
        self.assertEqual(trust.status_line(os.path.join(self.d, 'trust')), before)

    def test_live_adds_the_todo(self):
        def opener(req, timeout=0):
            if req.full_url.endswith('/status'):
                return Resp(json.dumps({'providers': [{'provider': 'groq', 'model': 'm1', 'capabilities': ['general_qa'], 'configured': True}]}).encode())
            return Resp(json.dumps({'ok': True, 'answer': 'x', 'agent': 'ih_ai_layer_groq'}).encode())
        h = self.host(live=True, settings={'pause_s': 0, 'todo_entity': 'todo.test'}, opener=opener)
        self.assertTrue(h.run('trust'))
        self.assertEqual([p for p, _ in self.posts], ['services/todo/add_item'])
        self.assertEqual(self.posts[0][1]['entity_id'], 'todo.test')

    def test_kill_switch_keeps_it_dry(self):
        open(os.path.join(self.d, 'STOP_trust'), 'w').close()
        self.assertEqual(self.host(live=True).mode('trust')[0], 'dry')


class CopyOfOldData(Case):
    RUN = {'month': '2026-11', 'format': 2, 'dry': False, 'finished': '2026-11-01T03:10:00+00:00',
           'results': {'ih_ai_layer_groq': {'a': {'ok': True, 'agent': 'ih_ai_layer_groq', 'chars': 5, 'took_ms': 1, 'score': 10, 'note': 'ok'}}},
           'summary': {'test': 100, 'agents': {}}}

    def test_flat_files_from_the_import_endpoint_are_copied_in_and_the_source_is_trashed(self):
        folder = os.path.join(self.d, 'trust'); os.makedirs(folder)
        src = os.path.join(folder, 'trust_run_2026-11.json')
        json.dump(self.RUN, open(src, 'w'))
        json.dump({'month': '2026-11', 'done': True, 'todo_added': True}, open(os.path.join(folder, 'trust_state.json'), 'w'))
        st = trustdb.get(folder)
        self.assertEqual(st.get_run('2026-11')['summary']['test'], 100)
        self.assertEqual(st.state()['month'], '2026-11')
        self.assertFalse(os.path.exists(src))                                  # moved to /data/trust/trash only after the verified copy
        self.assertTrue(os.path.isdir(os.path.join(folder, 'trash')))

    def test_a_bad_file_stays_and_is_reported(self):
        folder = os.path.join(self.d, 'trust'); os.makedirs(folder)
        bad = os.path.join(folder, 'trust_run_2026-10.json')
        json.dump({'nothing': 1}, open(bad, 'w'))
        st = trustdb.get(folder)
        self.assertTrue(os.path.exists(bad))
        self.assertTrue(st.import_errors)

    def test_an_existing_month_is_not_overwritten(self):
        folder = os.path.join(self.d, 'trust'); os.makedirs(folder)
        st = trustdb.get(folder)
        mine = dict(self.RUN, summary={'test': 7, 'agents': {}})
        st.save_run('2026-11', mine)
        json.dump(self.RUN, open(os.path.join(folder, 'trust_run_2026-11.json'), 'w'))
        st._import_legacy()
        self.assertEqual(st.get_run('2026-11')['summary']['test'], 7)


class UiCard(Case):
    def test_payload_reads_the_plugin_database_and_nothing_else(self):
        import ui_server
        self.assertFalse(ui_server.trust_payload(self.d)['available'])
        folder = os.path.join(self.d, 'trust'); os.makedirs(folder)
        st = trustdb.get(folder)
        st.save_run('2026-11', {'month': '2026-11', 'dry': True, 'finished': 'x', 'results': {'ih_ai_layer_groq': {'a': {'ok': True, 'answer': 'SECRET TEXT'}}},
                                'summary': {'agents': {'ih_ai_layer_groq': {'test': 90, 'scored': 8, 'unscored': 0, 'invented': False}}}})
        out = ui_server.trust_payload(self.d)
        self.assertEqual(out['rows'], [{'name': 'groq', 'test': 90, 'scored': 8, 'unscored': 0, 'invented': False}])
        self.assertNotIn('SECRET', json.dumps(out))


if __name__ == '__main__':
    unittest.main()

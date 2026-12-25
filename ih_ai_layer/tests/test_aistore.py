"""The AI layer's database (temp folders only, no network). run: python3 -m unittest discover -s ih_ai_layer/tests"""
import json, os, shutil, sys, tempfile, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import ailayer, aistore, job_history, trust_store
from providers import base


def put(root, name, obj):
    p = os.path.join(root, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        if name.endswith('.jsonl'):
            f.write(''.join((r if isinstance(r, str) else json.dumps(r)) + '\n' for r in obj))
        else:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.addCleanup(aistore._STORES.clear)

    def reopen(self):
        aistore._STORES.clear()
        return aistore.get(self.d)


class Import(Base):
    def seed(self):
        put(self.d, 'usage.jsonl', [{'ts': 1.0, 'ai': 'a'}, 'broken line', {'ts': 2.0, 'ai': 'b'}])
        put(self.d, 'jobs.jsonl', [{'id': 'j1', 'title': 'old'}, {'id': 'j1', 'title': 'new'}, {'id': 'j2', 'title': 'two'}])
        put(self.d, 'notes.json', {'j1': {'note': 'keep', 'flagged': True}})
        put(self.d, 'scores.json', {'general_qa': {'x': {'n': 3}}})
        put(self.d, 'trust_pushed.json', [{'month': '2026-01', 'date': '2026-01-02', 'dry': False, 'rows': []}])
        for name in ('one', 'two'):
            put(self.d, 'providers/%s/usage.json' % name, {'2026-01-01': 4})
            put(self.d, 'providers/%s/cache.json' % name, {'k': {'t': 1, 'answer': 'z'}})
        put(self.d, 'providers/one/token.json', {'token': 'SECRET-VALUE'})

    def test_old_files_are_imported_once_and_go_to_trash(self):
        self.seed()
        s = aistore.get(self.d)
        self.assertEqual([e['ai'] for e in s.usage()], ['a', 'b'])
        jobs = job_history.Store(self.d)
        self.assertEqual(jobs.detail('j1')['title'], 'new')
        self.assertEqual((jobs.detail('j1')['note'], jobs.detail('j1')['flagged']), ('keep', True))
        self.assertEqual(len(jobs.list()), 2)
        self.assertEqual(s.scores.load('scores')['general_qa']['x']['n'], 3)
        self.assertEqual(trust_store.history(self.d)[0]['month'], '2026-01')
        for name in ('one', 'two'):
            self.assertEqual(s.kv(aistore.provider_namespace(name)).load('usage.json'), {'2026-01-01': 4})
            for f in ('usage.json', 'cache.json'):
                self.assertFalse(os.path.exists(os.path.join(self.d, 'providers', name, f)))
                self.assertTrue(os.path.isfile(os.path.join(self.d, 'trash', name, f)))
        for f in ('usage.jsonl', 'jobs.jsonl', 'notes.json', 'scores.json', 'trust_pushed.json'):
            self.assertFalse(os.path.exists(os.path.join(self.d, f)))
            self.assertTrue(os.path.isfile(os.path.join(self.d, 'trash', f)))
        self.assertEqual(s.status()['import_errors'], [])
        self.assertEqual(len(self.reopen().usage()), 2)

    def test_token_file_never_enters_the_database(self):
        self.seed()
        s = aistore.get(self.d)
        s.snapshot()
        self.assertTrue(os.path.isfile(os.path.join(self.d, 'providers', 'one', 'token.json')))
        self.assertNotIn('SECRET-VALUE', '\n'.join(s.db.con.iterdump()))

    def test_broken_file_stays_and_is_reported(self):
        put(self.d, 'scores.json', '{not json')
        s = aistore.get(self.d)
        self.assertTrue(os.path.isfile(os.path.join(self.d, 'scores.json')))
        self.assertEqual(s.status()['import_errors'], ['scores.json'])
        self.assertFalse(s.degraded)

    def test_old_trash_is_purged_on_open(self):
        for name in ('trash/usage.jsonl', 'trash/one/usage.json'):
            put(self.d, name, [])
            old = time.time() - 31 * 86400
            os.utime(os.path.join(self.d, name), (old, old))
        aistore.get(self.d)
        self.assertFalse(os.path.exists(os.path.join(self.d, 'trash', 'usage.jsonl')))
        self.assertFalse(os.path.exists(os.path.join(self.d, 'trash', 'one', 'usage.json')))


class Running(Base):
    def test_usage_keeps_only_the_newest_rows(self):
        s = aistore.get(self.d)
        for n in range(6):
            s.add_usage({'ts': float(n)}, keep=3)
        self.assertEqual([e['ts'] for e in s.usage()], [3.0, 4.0, 5.0])
        self.assertEqual([e['ts'] for e in s.usage(since=4.0)], [5.0])
        self.assertEqual([e['ts'] for e in s.usage(limit=2)], [4.0, 5.0])

    def test_layer_usage_and_scores_survive_a_restart(self):
        layer = ailayer.Layer(ailayer.load_options('/nonexistent'), data=self.d)
        layer._usage('tester', 'ih_ai_layer_groq', 'general_qa', 'm', True, 5)
        layer.scores = {'general_qa': {'groq': {'n': 1, 'ok': 1, 'ms': 5, 'up': 0, 'down': 0}}}
        layer._save()
        aistore._STORES.clear()
        again = ailayer.Layer(ailayer.load_options('/nonexistent'), data=self.d)
        self.assertEqual(again.usage_lines()[0]['ai'], 'groq')
        self.assertEqual(again.scores['general_qa']['groq']['n'], 1)
        self.assertEqual(again.status()['db']['schema_version'], 1)

    def test_provider_counters_use_the_root_database(self):
        p = base.Provider({}, os.path.join(self.d, 'providers', 'one'))
        p._count()
        p._count()
        self.assertEqual(p.used_today(), 2)
        self.assertTrue(os.path.isfile(os.path.join(self.d, 'ih.db')))
        self.assertFalse(os.path.exists(os.path.join(self.d, 'providers', 'one', 'usage.json')))

    def test_snapshot_is_checked(self):
        s = aistore.get(self.d)
        self.assertFalse(s.has_snapshot())
        s.snapshot()
        self.assertTrue(s.has_snapshot())
        self.assertEqual(s.status()['restore_check'], 'ok')

    def test_next_snapshot_time_is_within_a_day(self):
        self.assertTrue(0 < aistore.seconds_until(4, time.time()) <= 25 * 3600)


class Damaged(Base):
    def test_damaged_database_degrades_and_refuses_paid_calls(self):
        put(self.d, 'ih.db', 'this is not a database' * 100)
        put(self.d, 'usage.jsonl', [{'ts': 1.0}])
        s = aistore.get(self.d)
        self.assertTrue(s.status()['degraded'])
        self.assertTrue(os.path.isfile(os.path.join(self.d, 'usage.jsonl')))      # not imported into the stand-in
        p = base.Provider({'spend_cap': 5, 'free_tier': False, 'model': 'x'}, os.path.join(self.d, 'providers', 'one'))
        self.assertFalse(p.spend_ok())
        p.opts['free_tier'] = True
        self.assertTrue(p.spend_ok())
        s.snapshot()
        self.assertFalse(s.has_snapshot())

    def test_paid_call_is_counted_when_healthy(self):
        p = base.Provider({'spend_cap': 1, 'free_tier': False, 'model': 'x'}, os.path.join(self.d, 'providers', 'one'))
        self.assertTrue(p.spend_ok())
        self.assertFalse(p.spend_ok())


if __name__ == '__main__':
    unittest.main()

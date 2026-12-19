import json, os, sys, tempfile, unittest
from datetime import datetime, timezone
from types import SimpleNamespace
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import plan_context as pc
from plugins import plan_writer as pw
from plugins import plan_check

TREE = [{'path': p, 'type': t} for p, t in [
    ('ih_jobs', 'tree'), ('ih_tasks', 'tree'), ('ih_flightboard', 'tree'), ('docs', 'tree'),
    ('ih_jobs/app/plugins/battery_watch.py', 'blob'), ('ih_jobs/app/plugins/bus_watch.py', 'blob'),
    ('ih_jobs/app/plugins/__init__.py', 'blob'), ('ih_jobs/tests/test_battery_watch.py', 'blob'), ('ih_jobs/app/ihlib/http.py', 'blob'),
    ('ih_tasks/app/store.py', 'blob'), ('ih_flightboard/app/flight_times.py', 'blob'), ('docs/x.py', 'blob')]]
ADDONS = pc.addons_from_tree(TREE)
ROLES = pc.compile_roles([[r'\bzed\b', 'the owner'], [r'\b(ann|bo)\b', 'a relative'], ['(', 'bad regex is skipped']])
KEEP = ('github.com/o/r',)


class Ctx:
    def __init__(self, folder, dry=False, settings=None, opts=None):
        self.dry, self.settings, self.logs = dry, settings or {}, []
        self.now = datetime(2026, 12, 20, 1, 0, tzinfo=timezone.utc)
        self.opts = opts if opts is not None else {'ai_layer_token': 'a', 'tasks_token': 't'}
        self.state = SimpleNamespace(folder=folder, load=lambda n, d=None: self._st, save=lambda n, o: setattr(self, '_st', o))
        self._st = {}
        self.http = SimpleNamespace(opener=None, get_json=lambda *a, **k: {'tree': TREE}, get_bytes=lambda url, **k: b'name: "X"\ndescription: "Does a thing"\n"""Doc line one."""\n')

    def option(self, n):
        return self.opts.get(n, '')

    def log(self, m):
        self.logs.append(m)


class Fake:
    def __init__(self, tasks, answers):
        self.tasks, self.answers, self.posts = tasks, list(answers), []

    def call(self, method, url, token='', body=None, timeout=20):
        if method == 'GET' and url.endswith('stage=todo'):
            return {'tasks': [{'id': t['id'], 'title': t['title'], 'has_plan': t.get('has_plan', False), 'needs_input': False} for t in self.tasks]}
        if method == 'GET':
            n = int(url.rsplit('/', 1)[1])
            return next(dict(t, history=[]) for t in self.tasks if t['id'] == n)
        if url.endswith('/request'):
            self.posts.append(('ai', body['text']))
            a = self.answers.pop(0) if self.answers else None
            return {'ok': bool(a), 'answer': a, 'agent': 'ih_ai_layer_gemini'}
        self.posts.append((url.rsplit('/', 1)[1], body))
        return {}


class T(unittest.TestCase):
    def test_existing_stems_and_whole_words(self):
        docs = {'ih_jobs/app/plugins/battery_watch.py': 'Watches batteries.'}
        ex = pc.existing(ADDONS, docs, 'Battery watch for the sensors', '')
        self.assertTrue(any('battery_watch.py: Watches batteries.' in x for x in ex))
        self.assertFalse(any('flight' in x for x in pc.existing(ADDONS, {}, 'turn the light on', 'light switch')))   # 'light' must not match 'flight'
        self.assertTrue(any('flight_times' in x for x in pc.existing(ADDONS, {}, 'flights board', 'flight times')))
        self.assertEqual(pc.existing(ADDONS, {}, 'unrelated gardening', ''), [])
        self.assertNotIn('ihlib', ' '.join(f for v in ADDONS.values() for f in v['files']))
        self.assertNotIn('__init__', ' '.join(f for v in ADDONS.values() for f in v['files']))

    def test_build_has_facts_and_no_private(self):
        out = pc.build(ADDONS, {}, 'battery watch', '', 'o/r', 'GUIDE TEXT')
        self.assertTrue(out.startswith('GUIDE TEXT'))
        self.assertIn('POSSIBLY ALREADY BUILT', out)
        self.assertIn('github.com/o/r', out)

    def test_guard_masks_roles_and_refuses(self):
        clean, found = pc.guard('Zed asked ann about 10.1.2.3 and zed@x.org', ROLES, KEEP)
        self.assertEqual(clean, 'the owner asked a relative about [IP] and [EMAIL]')
        self.assertEqual(found, ['IP address', 'email address'])
        self.assertIn('github.com/o/r', pc.guard('see github.com/o/r', ROLES, KEEP)[0])
        with self.assertRaises(pc.Refused):
            pc.guard('anything', [], KEEP)   # fail closed: no role list
        c, f = pc.scrub('call 07700 900123 or 12345678', ())
        self.assertEqual(f, ['long digit run', 'phone number'])

    def test_skip_rule_and_has_plan(self):
        fake = Fake([{'id': 1, 'title': 'Add mortgage tracker', 'description': ''}, {'id': 2, 'title': 'Battery graph', 'description': 'x'},
                     {'id': 3, 'title': 'Old', 'description': 'PLAN (unreviewed ...)'}, {'id': 4, 'title': 'Done', 'description': '', 'has_plan': True}], [])
        import re
        todo, total = pw.choose_tasks(fake, 'http://t', 'tok', re.compile('mortgage|health', re.I), {})
        self.assertEqual((total, [t['id'] for t in todo]), (4, [2]))
        todo, _ = pw.choose_tasks(fake, 'http://t', 'tok', None, {'jobx': 2})
        self.assertEqual([t['id'] for t in todo], [1])

    def test_prompts_two_step(self):
        s = pw._settings({'context': 'HOUSE'})
        p1 = pw.prompts(s, 'Title', 'Notes', 'PACK')
        self.assertIn('SHORT SPEC', p1)
        self.assertNotIn('PACK', p1)
        p2 = pw.prompts(s, 'Title', 'Notes', 'PACK', spec='THE SPEC')
        self.assertIn('THE SPEC', p2)
        self.assertIn('PACK', p2)

    def test_run_dry_sends_nothing(self):
        fake = Fake([{'id': 2, 'title': 'Battery graph', 'description': 'for zed'}], ['x'])
        with tempfile.TemporaryDirectory() as d:
            ctx = Ctx(d, dry=True, settings={'roles': [[r'\bzed\b', 'the owner']]})
            orig = pw.Client
            pw.Client = lambda opener=None: fake
            try:
                self.assertTrue(pw.run(ctx))
            finally:
                pw.Client = orig
            self.assertEqual(fake.posts, [])
            self.assertTrue(any('[DRY] would ask 2 questions for task 2' in m for m in ctx.logs))

    def test_run_live_and_plan_check_reads_note(self):
        fake = Fake([{'id': 2, 'title': 'Battery graph', 'description': 'for zed'}], ['SPEC', '# Plan\nUse light.real_one and light.fake_one.'])
        with tempfile.TemporaryDirectory() as d:
            brain = os.path.join(d, 'brain')
            ctx = Ctx(d, settings={'roles': [[r'\bzed\b', 'the owner']], 'brain_folder': brain, 'pause': 0, 'repo': 'o/r'})
            orig = pw.Client
            pw.Client = lambda opener=None: fake
            try:
                self.assertTrue(pw.run(ctx))
            finally:
                pw.Client = orig
            ai = [p for k, p in fake.posts if k == 'ai']
            self.assertEqual(len(ai), 2)
            self.assertNotIn('zed', ai[0].lower())
            self.assertIn('SPEC', ai[1])
            kinds = [k for k, _ in fake.posts if k != 'ai']
            self.assertEqual(kinds, ['comment', 'link'])
            rows = plan_check.scan(brain, {'light.real_one'})
            self.assertEqual((rows[0][1], rows[0][3], rows[0][4]), ('gemini', 2, 1))   # agent mapped, 2 entities named, 1 missing
            self.assertIn(rows[0][0], ctx._st['plan_tasks'])

    def test_three_misses_stop(self):
        tasks = [{'id': i, 'title': 'Battery item %d' % i, 'description': ''} for i in range(1, 6)]
        fake = Fake(tasks, [])
        with tempfile.TemporaryDirectory() as d:
            ctx = Ctx(d, settings={'roles': [[r'\bzed\b', 'the owner']], 'limit': 5, 'pause': 0, 'repo': 'o/r'})
            orig = pw.Client
            pw.Client = lambda opener=None: fake
            try:
                pw.run(ctx)
            finally:
                pw.Client = orig
            self.assertEqual(len([1 for k, _ in fake.posts if k == 'ai']), 3)   # step 1 fails each time: 3 calls, then stop
            self.assertTrue(any('misses in a row' in m for m in ctx.logs))

    def test_refused_stays_local(self):
        fake = Fake([{'id': 2, 'title': 'Call 07700 900123', 'description': ''}], ['x'])
        with tempfile.TemporaryDirectory() as d:
            ctx = Ctx(d, settings={'roles': [[r'\bzed\b', 'the owner']], 'pause': 0, 'repo': 'o/r'})
            orig = pw.Client
            pw.Client = lambda opener=None: fake
            try:
                pw.run(ctx)
            finally:
                pw.Client = orig
            self.assertIn('ai', [k for k, _ in fake.posts])   # masked phone is fine: it is masked, not refused


if __name__ == '__main__':
    unittest.main()

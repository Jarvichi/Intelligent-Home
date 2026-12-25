"""A persona's own journal (task #761). Synthetic data only."""
import datetime, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import assistantdb, journal, mcp_prompt, mcp_toolbox as M, selfprompts as sp
from main import Assistant, load_options
from store import PersonaStore

NOW = datetime.datetime(2026, 11, 7, 14, 5)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adb = assistantdb.get(self.tmp.name, clock=lambda: 1_800_000_000.0); self.adb.open()
        self.logs = []
        a = self.app = Assistant.__new__(Assistant)
        a.adb, a.now, a.log = self.adb, lambda: NOW, self.logs.append
        a.stores = {'clara': None, 'rob': None, 'hearth_x': None}
        a.cfg = {'clara': {}, 'rob': {}, 'hearth_x': {'household': True}}

    def tearDown(self):
        assistantdb.forget(self.tmp.name); self.tmp.cleanup()

    def add(self, key, text, kind='noticing'):
        return self.app.journal(key, {'text': text, 'kind': kind}, True)

    def texts(self, key, **q):
        return [e['text'] for e in self.app.journal(key, q, False)[1]['entries']]


class Store(Base):
    def test_add_read_own_only_and_survives_reopen(self):
        self.assertEqual(self.add('clara', 'first\r\nsecond line', 'poem')[0], 200)
        self.add('clara', 'later'); self.add('rob', 'other persona')
        self.assertEqual(self.texts('clara'), ['later', 'first\nsecond line'])
        self.assertEqual(self.texts('rob'), ['other persona'])
        self.assertEqual(self.texts('clara', kind='poem'), ['first\nsecond line'])
        assistantdb.forget(self.tmp.name)
        self.app.adb = self.adb = assistantdb.get(self.tmp.name); self.adb.open()
        self.assertEqual(self.texts('clara'), ['later', 'first\nsecond line'])

    def test_refusals_and_nothing_logged(self):
        for body in ({'text': ''}, {'text': 'x' * 2001}, {'text': 'password: abcdefghij1234'}, {'text': 'fine', 'kind': 'nope'}):
            self.assertEqual(self.app.journal('clara', body, True)[0], 400)
        self.assertEqual(self.add('hearth_x', 'no')[0], 404)
        self.assertEqual(self.add('nobody', 'no')[0], 404)
        self.add('clara', 'quiet words')
        self.assertNotIn('quiet words', ' '.join(self.logs)); self.assertNotIn('abcdefghij1234', ' '.join(self.logs))

    def test_daily_limit_and_paging_past_twenty(self):
        for i in range(journal.DAILY_MAX):
            self.assertEqual(self.add('clara', 'n%d' % i)[0], 200)
        self.assertEqual(self.add('clara', 'too many')[0], 429)
        for d in range(8, 10):
            self.app.now = lambda d=d: NOW.replace(day=d)
            for i in range(journal.DAILY_MAX):
                self.add('clara', 'd%d-%d' % (d, i))
        code, first = self.app.journal('clara', {}, False)
        self.assertEqual((len(first['entries']), first['total']), (20, 30))
        code, rest = self.app.journal('clara', {'before': str(first['next_before'])}, False)
        self.assertEqual((len(rest['entries']), rest['next_before']), (10, None))


class Tools(Base):
    def box(self):
        app = self.app
        app.opts = {'api_token': 'tok'}
        box = M.Toolbox(app, 8830)
        def api(method, path, body=None, timeout=60):
            path, _, q = path.partition('?')
            key = path.split('/')[2]
            return app.journal(key, body if method == 'POST' else dict(p.split('=') for p in q.split('&') if p), method == 'POST')
        box.api = api
        return box

    def call(self, box, key, name, args):
        r = box.handle(key, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})[1]['result']
        return r['content'][0]['text'], r['isError']

    def test_tools_and_prompt(self):
        box = self.box()
        self.assertFalse(self.call(box, 'clara', 'journal_add', {'text': 'a thought', 'kind': 'changed my mind'})[1])
        self.assertIn('a thought', self.call(box, 'clara', 'journal_read', {})[0])
        self.assertIn('no entries', self.call(box, 'rob', 'journal_read', {})[0])
        self.assertTrue(self.call(box, 'hearth_x', 'journal_read', {})[1])
        self.assertNotIn('a thought', ' '.join(self.logs))
        self.assertIn('journal_add', mcp_prompt.setup('clara'))
        self.assertNotIn('journal_add', mcp_prompt.setup('hearth_x'))

    def test_long_journal_is_cut_at_whole_entries(self):
        box = self.box()
        for i in range(6):
            self.add('clara', str(i) * 1900)
        text = self.call(box, 'clara', 'journal_read', {})[0]
        self.assertLessEqual(len(text), M.RESULT_MAX)
        before = int(text.rsplit('before=', 1)[1].rstrip('.'))
        older = self.call(box, 'clara', 'journal_read', {'before': before})[0]
        self.assertEqual(sum(t.count('(noticing)') for t in (text, older)), 6)


class Weekly(unittest.TestCase):
    def test_option_default(self):
        import json
        f = os.path.join(tempfile.mkdtemp(), 'o.json')
        json.dump({'personas': [{'key': 'clara'}, {'key': 'rob'}, {'key': 'claire', 'journal_weekly': True}]}, open(f, 'w'))
        self.assertEqual([p['journal_weekly'] for p in load_options(f)[0]['personas']], [True, False, True])
        json.dump({'personas': [{'key': 'clara', 'journal_weekly': False}]}, open(f, 'w'))
        self.assertFalse(load_options(f)[0]['personas'][0]['journal_weekly'])

    def make(self, weekly=True, hour=14):
        a = Assistant.__new__(Assistant)
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.now, self.t = NOW.replace(hour=hour), 1_800_000_000.0
        a.now = lambda: self.now; a.clock = lambda: self.t; a.log = lambda *x: None; a.rng = lambda: 0.0; a.is_live = lambda k: True
        a.cfg = {'clara': {'autonomy_level': 8, 'quiet_start': '22:00', 'quiet_end': '08:00', 'journal_weekly': weekly}}
        a.stores = {'clara': PersonaStore(tmp.name, 'clara', lambda: self.t)}
        return a

    def run_days(self, a, days):
        out = []
        for _ in range(days):
            out.append(a.tick_self('clara'))
            self.now += datetime.timedelta(days=1); self.t += 86400
        return out

    def test_weekly_when_on_never_when_off(self):
        got = self.run_days(self.make(), 22)
        self.assertEqual([i for i, p in enumerate(got) if p == 'journal_week'], [0, 7, 14, 21])
        self.assertNotIn('journal_week', self.run_days(self.make(weekly=False), 22))

    def test_quiet_hours(self):
        self.assertIsNone(self.make(hour=23).tick_self('clara'))

    def test_not_twice_in_a_row_when_others_wait(self):
        j, o = {'id': 'journal_week', 'group': 'journal'}, {'id': 'x', 'group': 'identity'}
        self.assertEqual(sp.pick([o, j], [])['id'], 'journal_week')
        self.assertEqual(sp.pick([o, j], [{'prompt_id': 'journal_week'}])['id'], 'x')


if __name__ == '__main__':
    unittest.main()

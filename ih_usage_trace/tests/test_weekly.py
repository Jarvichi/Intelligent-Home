"""ih_usage_trace weekly report: scan of a small fake transcript folder, storage, endpoints, Sunday job."""
import json, os, sys, tempfile, time, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'ih_usage_trace' / 'app'))
import main as M
import store as S
import weekly as W

# Sunday 2026-12-06 07:00 local
NOW = time.mktime((2026, 12, 6, 7, 0, 0, 0, 0, -1))


K = 1000   # token counts below are in thousands, so the 1-decimal rounding of the report keeps them


def day(offset):
    return time.strftime('%Y-%m-%d', time.gmtime(NOW - offset * 86400))


def line(kind, ts, text=None, model=None, mid=None, i=0, o=0, cw=0, cr=0):
    if kind == 'user':
        return json.dumps({'type': 'user', 'timestamp': ts, 'message': {'content': text}})
    return json.dumps({'type': 'assistant', 'timestamp': ts, 'message': {'id': mid, 'model': model, 'usage': {
        'input_tokens': i * K, 'output_tokens': o * K, 'cache_creation_input_tokens': cw * K, 'cache_read_input_tokens': cr * K}}})


def fake_root():
    root = tempfile.mkdtemp()
    p = Path(root, 'proj')
    (p / 'sess' / 'subagents').mkdir(parents=True)
    t1, t2 = day(1) + 'T10:00:00Z', day(2) + 'T10:00:00Z'
    (p / 'a.jsonl').write_text('\n'.join([
        line('user', t1, 'Fresh start (automatic restart) hello'),
        line('assistant', t1, model='claude-sonnet-5', mid='m1', i=1000, o=1000, cw=1000, cr=10000),
        line('assistant', t1, model='claude-sonnet-5', mid='m1', i=1000, o=1000),       # duplicate id: counted once
        line('assistant', t2, model='claude-opus-5', mid='m2', o=1000),
        'not json']))
    (p / 'b.jsonl').write_text('\n'.join([line('user', t1, 'THE HOUSE MAILBOX: x'), line('assistant', t1, model='claude-haiku-5', mid='m3', o=1000)]))
    (p / 'sess' / 'subagents' / 'c.jsonl').write_text('\n'.join([line('user', t1, [{'text': 'do it'}]), line('assistant', t1, model='claude-sonnet-5', mid='m4', o=1000)]))
    old = p / 'old.jsonl'
    old.write_text(line('assistant', day(30) + 'T10:00:00Z', model='claude-sonnet-5', mid='m5', o=999999))
    os.utime(old, (NOW - 30 * 86400, NOW - 30 * 86400))
    return root


class Build(unittest.TestCase):
    def test_report_fields_and_split(self):
        r = W.build_report(fake_root(), NOW)
        self.assertEqual(list(r), list(W.FIELDS))
        self.assertEqual(r['date'], '2026-12-06')
        self.assertEqual(r['files'], 3)                      # the 30-day-old file is skipped
        # a.jsonl sonnet: (1000 + 1250 + 1000 + 5000) * 3 / 1e6 ; opus: 5000 * 5 / 1e6 ; haiku: 5000 / 1e6 ; sub sonnet: 5000 * 3 / 1e6
        self.assertAlmostEqual(sum(r['by_model'].values()), (8250 * 3 + 25000 + 5000 + 15000) * K / 1e6, delta=0.15)
        self.assertEqual(set(r['by_model']), {'sonnet', 'opus', 'haiku'})
        self.assertEqual(set(r['by_kind_pct']), {'discord session', 'inbox/mailbox', 'subagents'})
        self.assertEqual(set(r['by_component']), {'cache_read', 'cache_write', 'output', 'input'})
        self.assertEqual(set(r['by_day']), {day(1), day(2)})
        self.assertEqual(r['units'], W.UNITS)

    def test_kind(self):
        self.assertEqual(W.kind('Reminder: send your reply FIRST x', False), 'persona chats')
        self.assertEqual(W.kind('hi', False), 'terminal / queue / other')
        self.assertEqual(W.kind('Fresh start (automatic restart', True), 'subagents')

    def test_empty_and_unreadable_root(self):
        self.assertFalse(W.readable(tempfile.mkdtemp()))
        self.assertFalse(W.readable('/nonexistent-folder'))
        r = W.build_report(tempfile.mkdtemp(), NOW)
        self.assertEqual((r['total'], r['files'], r['by_kind_pct']), (0, 0, {}))

    def test_clean_report(self):
        ok = {'date': '2026-12-06', 'total': 196.8, 'by_kind_pct': {'a': 56}, 'by_model': {'sonnet': 196.8}, 'by_day': {}, 'by_component': {}, 'files': 47, 'units': 'x'}
        self.assertEqual(W.clean_report(ok)['units'], W.UNITS)
        for bad in ({**ok, 'date': 'sunday'}, {**ok, 'total': 'a'}, {**ok, 'extra': 1}, {**ok, 'by_model': {'a': 'b'}}, {**ok, 'files': -1}, [1]):
            with self.assertRaises(W.BadReport):
                W.clean_report(bad)

    def test_due(self):
        self.assertTrue(W.due(NOW, None))
        self.assertTrue(W.due(NOW, '2026-11-29'))
        self.assertFalse(W.due(NOW, '2026-12-06'))
        self.assertFalse(W.due(NOW - 3600 * 2, None))        # 05:00 Sunday
        self.assertFalse(W.due(NOW + 86400, None))           # Monday


class Stored(unittest.TestCase):
    def setUp(self):
        self.st = S.UsageStore(tempfile.mkdtemp(), clock=lambda: NOW)
        self.rep = W.build_report(fake_root(), NOW)

    def test_save_replace_latest(self):
        self.assertIsNone(self.st.weekly())
        self.st.save_weekly(self.rep, 'scan')
        self.st.save_weekly(dict(self.rep, date='2026-11-29', total=1.0), 'push')
        self.st.save_weekly(dict(self.rep, total=2.0), 'push')   # same date replaces
        new = self.st.weekly()
        self.assertEqual((new['date'], new['total'], new['source']), ('2026-12-06', 2.0, 'push'))
        self.assertEqual(self.st.weekly_dates(), ['2026-12-06', '2026-11-29'])
        self.assertEqual(self.st.weekly('2026-11-29')['total'], 1.0)

    def test_endpoints(self):
        opts = {'mode': 'shadow', 'jump_threshold': 2.0, 'retention_days': 60, 'api_token': 't'}
        out = M.dispatch(self.st, opts, 'GET', '/weekly', '', None)
        self.assertIsNone(out['report'])
        M.dispatch(self.st, opts, 'POST', '/weekly', '', dict(self.rep))
        out = M.dispatch(self.st, opts, 'GET', '/weekly', '', None)
        self.assertEqual(out['report']['files'], 3)
        self.assertEqual(out['dates'], ['2026-12-06'])
        with self.assertRaises(M.HttpError) as c:
            M.dispatch(self.st, opts, 'POST', '/weekly', '', {'date': 'x'})
        self.assertEqual(c.exception.code, 400)

    def test_run_and_job(self):
        opts = {'mode': 'shadow', 'jump_threshold': 2.0, 'retention_days': 60, 'api_token': 't'}
        old = M.TRANSCRIPTS
        try:
            M.TRANSCRIPTS = '/nonexistent-folder'
            with self.assertRaises(M.HttpError) as c:
                M.dispatch(self.st, opts, 'POST', '/weekly/run', '', {})
            self.assertEqual(c.exception.code, 409)
            self.assertFalse(M.weekly_tick(self.st, NOW))         # cannot read: logs only
            M.TRANSCRIPTS = fake_root()
            self.assertTrue(M.weekly_tick(self.st, NOW))
            self.assertEqual(self.st.weekly()['source'], 'scan')
            self.assertFalse(M.weekly_tick(self.st, NOW))         # already stored today
        finally:
            M.TRANSCRIPTS = old


if __name__ == '__main__':
    unittest.main()

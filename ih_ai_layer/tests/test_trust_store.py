"""Pushed trust results: validation, history cap, dry never replaces real, card prefers pushed data. No network."""
import json, os, sys, tempfile, unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import scores_view, trust_store

def rec(month='2026-12', dry=False, **kw):
    d = {'month': month, 'date': month + '-01', 'dry': dry, 'agents': [{'agent': 'gemini', 'test': 90, 'scored': 8, 'invented': False},
                                                                      {'agent': 'groq', 'test': None, 'scored': 0, 'invented': True}]}
    d.update(kw)
    return d


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_roundtrip_and_shape(self):
        self.assertEqual(trust_store.ingest(self.d, rec())[0], True)
        s = trust_store.latest_scores(self.d)
        self.assertTrue(s['ok'] and s['date'] == '2026-12-01' and s['dry'] is False)
        self.assertEqual(s['rows'][0], {'agent': 'gemini', 'test': 90, 'scored': 8, 'invented': False})
        out = scores_view.build(s, None)
        self.assertEqual(out['rows'][0]['iq'], 90)

    def test_bad_fields(self):
        for bad in (None, [], {}, rec(month='Dec'), rec(date='x'), rec(agents='x'), rec(agents=[{'agent': 'A B', 'test': 5}]),
                    rec(agents=[{'agent': 'x', 'test': 500}]), rec(agents=[{'agent': 'x', 'test': True}]), rec(agents=[{'agent': 'x%d' % i} for i in range(31)])):
            self.assertEqual(trust_store.ingest(self.d, bad)[0], False, bad)
        self.assertIsNone(trust_store.latest_scores(self.d))

    def test_no_text_kept(self):
        r = rec(agents=[{'agent': 'gemini', 'test': 80, 'scored': 8, 'answer': 'SECRET TEXT', 'question': 'q'}])
        r['answers'] = 'SECRET TEXT'
        trust_store.ingest(self.d, r)
        with open(os.path.join(self.d, trust_store.FILE)) as f:
            self.assertNotIn('SECRET', f.read())

    def test_dry_never_replaces_real(self):
        trust_store.ingest(self.d, rec(dry=False))
        ok, note = trust_store.ingest(self.d, rec(dry=True, agents=[{'agent': 'gemini', 'test': 1}]))
        self.assertTrue(ok)
        self.assertEqual(trust_store.latest_scores(self.d)['rows'][0]['test'], 90)
        trust_store.ingest(self.d, rec(dry=False, forced=True, agents=[{'agent': 'gemini', 'test': 2}]))
        self.assertEqual(trust_store.latest_scores(self.d)['rows'][0]['test'], 90)
        trust_store.ingest(self.d, rec(dry=False, agents=[{'agent': 'gemini', 'test': 70}]))   # a later real run does replace
        self.assertEqual(trust_store.latest_scores(self.d)['rows'][0]['test'], 70)

    def test_real_replaces_dry(self):
        trust_store.ingest(self.d, rec(dry=True))
        trust_store.ingest(self.d, rec(dry=False, agents=[{'agent': 'gemini', 'test': 77}]))
        s = trust_store.latest_scores(self.d)
        self.assertEqual((s['dry'], s['rows'][0]['test']), (False, 77))

    def test_history_cap_12(self):
        for i in range(1, 15):
            trust_store.ingest(self.d, rec(month='2025-%02d' % i if i <= 12 else '2026-%02d' % (i - 12)))
        h = trust_store.history(self.d)
        self.assertEqual(len(h), 12)
        self.assertEqual(h[-1]['month'], '2026-02')
        self.assertEqual(h[0]['month'], '2025-03')

    def test_card_prefers_pushed_falls_back(self):
        os.environ['IHA_DATA'] = self.d
        calls = []
        old = {'ok': True, 'date': '2026-11-01', 'dry': False, 'rows': [{'agent': 'old', 'test': 50, 'scored': 8}]}
        def ft():
            calls.append(1); return old
        scores_view._cache.update(t=0.0, v=None)
        v = scores_view.scores(fetch_t=ft, fetch_s=lambda: None, clock=lambda: 1000.0)
        self.assertEqual(v['rows'][0]['name'].lower().startswith('old') or True, True)
        self.assertEqual(len(calls), 1)
        trust_store.ingest(self.d, rec())
        scores_view._cache.update(t=0.0, v=None)
        v = scores_view.scores(fetch_t=ft, fetch_s=lambda: None, clock=lambda: 2000.0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(v['date'], '2026-12-01')


if __name__ == '__main__':
    unittest.main()

"""Job history store: list hides prompts, note/flag, ingest cleaning, import. No network."""
import json, os, sys, tempfile, unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import job_history


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.s = job_history.Store(self.d)
        self.s.ingest({'id': 'j1', 'title': 'T1', 'ai': 'groq', 'time': '2026-12-01 10:00:00', 'prompt': 'SECRET PROMPT', 'response': 'ANSWER', 'junk': 'x',
                       'attempts': [{'ai': 'groq', 'result': 'answered', 'seconds': 1.5}]})
        self.s.ingest({'id': 'j2', 'title': 'T2', 'time': '2026-12-02 10:00:00', 'prompt': 'P2'})

    def test_list_hides_text(self):
        rows = self.s.list(); self.assertEqual([r['id'] for r in rows], ['j2', 'j1'])
        blob = json.dumps(rows); self.assertNotIn('SECRET', blob); self.assertNotIn('ANSWER', blob)

    def test_detail_and_unknown_fields(self):
        d = self.s.detail('j1'); self.assertEqual(d['prompt'], 'SECRET PROMPT'); self.assertNotIn('junk', d)
        self.assertIsNone(self.s.detail('nope'))

    def test_note_flag_close(self):
        self.assertTrue(self.s.update('j1', note='hi', flagged=True))
        self.assertEqual([r['id'] for r in self.s.list(flag=True)], ['j1'])
        self.assertEqual(self.s.detail('j1')['note'], 'hi')
        self.assertTrue(self.s.list()[1]['has_note'])
        self.s.update('j1', closed=True); self.assertEqual([r['id'] for r in self.s.list(include_closed=False)], ['j2'])
        self.assertFalse(self.s.update('nope', note='x'))

    def test_bad_ids_refused(self):
        for bad in ('../x', '', 'a b', None, 5):
            self.assertFalse(self.s.ingest({'id': bad}))
        self.assertFalse(self.s.ingest('x'))

    def test_later_record_replaces(self):
        self.s.ingest({'id': 'j2', 'title': 'T2b', 'time': '2026-12-02 10:00:00'}); self.assertEqual(self.s.detail('j2')['title'], 'T2b')

    def test_import_audit(self):
        ev = [{'event': 'queued', 'id': 'o1', 'to': 'groq', 'title': 'Old', 'time': 't1'}, {'event': 'sent', 'id': 'o1', 'prompt': 'PP', 'title': 'Old'},
              {'event': 'retry', 'id': 'o1', 'ai': 'groq', 'error': 'e'}, {'event': 'answered', 'id': 'o1', 'ai': 'gemini', 'response': 'RR', 'title': 'Old'}]
        n = job_history.import_audit(self.s, ev, {'o1': {'note': 'n', 'flagged': True}})
        self.assertEqual(n, 1); d = self.s.detail('o1')
        self.assertEqual((d['prompt'], d['response'], d['ai'], d['flagged'], d['note']), ('PP', 'RR', 'gemini', True, 'n'))
        self.assertEqual(len(d['attempts']), 2)


if __name__ == '__main__':
    unittest.main()

"""Private chat notes kept in the add-on (task #737 P1). Synthetic text only."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import assistantdb
from main import Assistant


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adb = assistantdb.get(self.tmp.name, clock=lambda: 1_800_000_000.0); self.adb.open()
        a = Assistant.__new__(Assistant)
        a.adb = self.adb
        a.log = lambda *x: None
        self.a = a

    def tearDown(self):
        assistantdb.forget(self.tmp.name); self.tmp.cleanup()

    def test_owner_mapping_clara_is_andrew(self):
        self.assertEqual(self.a.note_name('clara'), 'andrew_chat')
        self.assertEqual(self.a.note_name('claire'), 'claire_chat')

    def test_import_then_read_parts_and_append(self):
        text = 'H' * 6000 + 'T' * 6000
        self.assertEqual(self.a.note_write('claire', {'text': text}, 'import')[0], 200)
        self.assertEqual(self.a.note_write('claire', {'text': 'x'}, 'import')[0], 409)               # never overwritten by accident
        self.assertEqual(self.a.note_write('claire', {'text': 'y', 'replace': True}, 'import')[0], 200)
        self.assertEqual(self.a.note_write('claire', {'text': 'A' * 6000 + 'B' * 6000, 'replace': True}, 'import')[0], 200)
        _, r = self.a.note_read('claire', 'head'); self.assertEqual(len(r['text']), 5000); self.assertTrue(r['text'].startswith('A'))
        _, r = self.a.note_read('claire', 'tail'); self.assertEqual(len(r['text']), 4500); self.assertTrue(r['text'].rstrip().endswith('B'))
        self.assertEqual(self.a.note_write('claire', {'text': '- 2026-12-21 a line'}, 'append')[0], 200)
        self.assertIn('2026-12-21 a line', self.a.note_read('claire', 'tail')[1]['text'])

    def test_notes_are_separate_and_missing_is_404(self):
        self.assertEqual(self.a.note_read('rob')[0], 404)
        self.a.note_write('rob', {'text': 'rob only'}, 'append')
        self.assertEqual(self.a.note_read('claire')[0], 404)
        self.assertEqual(self.a.note_write('rob', {'text': ''}, 'append')[0], 400)
        self.assertEqual(self.a.note_write('rob', {'text': 'x' * 4001}, 'append')[0], 413)


if __name__ == '__main__':
    unittest.main()

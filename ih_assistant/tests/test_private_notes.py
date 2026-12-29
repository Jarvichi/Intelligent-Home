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

    def archive(self):
        return self.adb._call(lambda: self.adb._kv(self.adb.NOTES_ARCHIVE_NS).items())

    def test_full_note_archives_the_middle_and_loses_nothing(self):
        head = 'H' * 4999 + '\n'
        old = head + ''.join('line %06d %s\n' % (i, 'x' * 87) for i in range(3949))
        self.assertEqual(self.a.note_write('claire', {'text': old}, 'import')[0], 200)
        self.assertLessEqual(len(old), self.a.NOTE_MAX)
        code, r = self.a.note_write('claire', {'text': 'N' * 4000}, 'append')
        self.assertEqual(code, 200)
        text = self.a.note_read('claire')[1]['text']
        self.assertEqual(r['chars'], len(text))
        self.assertLessEqual(len(text), self.a.NOTE_HEAD + self.a.NOTE_KEEP)
        self.assertEqual(self.a.note_read('claire', 'head')[1]['text'], head)
        self.assertEqual(self.a.note_read('claire', 'tail')[1]['text'], (old + 'N' * 4000 + '\n')[-4500:])
        (key, doc), = self.archive()
        self.assertTrue(key.startswith('claire_chat.2027'), key)
        self.assertEqual(head + doc['text'] + text[len(head):], old + 'N' * 4000 + '\n')
        self.assertTrue(text[len(head):].startswith('line '))

    def test_appends_never_stop_and_each_archive_is_a_new_entry(self):
        self.a.NOTE_MAX, self.a.NOTE_KEEP = 20000, 10000          # small limits, the clock stands still
        sent = []
        for i in range(40):
            line = '%03d %s' % (i, 'y' * 1500)
            self.assertEqual(self.a.note_write('rob', {'text': line}, 'append')[0], 200)
            sent.append(line)
            self.assertLessEqual(len(self.a.note_read('rob')[1]['text']), 20000)
        entries = self.archive()
        self.assertGreater(len(entries), 1)
        everything = self.a.note_read('rob')[1]['text'] + ''.join(d['text'] for _, d in entries)
        for line in sent[4:]:                                     # the first lines are the preserved head
            self.assertEqual(everything.count(line[:4] + 'y'), 1, line[:3])

    def test_one_huge_line_is_still_split_and_kept(self):
        self.a.note_write('rob', {'text': 'z' * 400000, 'replace': True}, 'import')
        self.assertEqual(self.a.note_write('rob', {'text': 'short'}, 'append')[0], 200)
        text = self.a.note_read('rob')[1]['text']
        self.assertTrue(text.endswith('\nshort\n'))
        (_, doc), = self.archive()
        self.assertEqual(text.count('z') + doc['text'].count('z'), 400000)


if __name__ == '__main__':
    unittest.main()

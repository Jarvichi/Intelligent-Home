"""History location, concurrent additions, share: false on pocket sync, bulk delete result, persona exclude. Synthetic notes only."""
import json, sys, tempfile, threading, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import brainlib, diary, extras, persona_brain


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.notes = Path(self.t.name, 'notes')
        self.b = brainlib.Brain(str(self.notes), self.t.name + '/data', read_only=False)

    def put(self, rel, text):
        f = self.notes / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(text.encode()); return f


class History(Base):
    def test_leading_slash_keeps_history_inside_the_brain(self):
        for n in (1, 2):
            self.b.t_brain_write({'path': '/area/note.md', 'content': 'v%d' % n})
        self.assertEqual(len(list((self.notes / '.history/area/note').glob('*.md'))), 1)

    def test_absolute_looking_path_never_touches_other_folders(self):
        root = Path(self.t.name, 'outside', 'garden')
        root.mkdir(parents=True)
        for i in range(25):
            (root / ('n%02d.md' % i)).write_text('keep')
        for n in (1, 2):
            self.b.t_brain_write({'path': str(root) + '.md', 'content': 'v%d' % n})
        self.assertEqual(len(list(root.glob('*.md'))), 25)


class Concurrent(Base):
    def slow_reads(self):
        real = Path.read_text
        def read_text(p, *a, **k):
            out = real(p, *a, **k); time.sleep(0.02); return out
        Path.read_text = read_text
        self.addCleanup(setattr, Path, 'read_text', real)

    def run_both(self, fn):
        ts = [threading.Thread(target=fn, args=(i,)) for i in range(4)]
        for t in ts: t.start()
        for t in ts: t.join()

    def test_appends_are_all_kept(self):
        self.b.t_brain_write({'path': 'a.md', 'content': 'start'})
        self.slow_reads()
        self.run_both(lambda i: self.b.t_brain_append({'path': 'a.md', 'content': 'line%d' % i}))
        text = (self.notes / 'a.md').read_text()
        for i in range(4):
            self.assertIn('line%d' % i, text)

    def test_diary_additions_are_all_kept(self):
        diary.add(self.b, {'text': 'first', 'author': 'clara', 'date': '2026-12-10'})
        self.slow_reads()
        self.run_both(lambda i: diary.add(self.b, {'text': 'event%d' % i, 'author': 'clara', 'date': '2026-12-10'}))
        text = (self.notes / 'diary/2026-12-10.md').read_text()
        for i in range(4):
            self.assertIn('event%d' % i, text)


class Pocket(Base):
    def test_share_false_in_any_writing_is_not_selected(self):
        for n, v in enumerate(('false', 'False', '"false"', "'FALSE'")):
            self.put('p%d.md' % n, '---\nshare: %s\n---\nx\n' % v)
        self.put('crlf.md', '---\r\nshare: false\r\n---\r\nx\r\n')
        self.put('open.md', '---\ntitle: a\n---\nx\n')
        notes, _ = extras.select_notes(str(self.notes))
        self.assertEqual(sorted(notes), ['note:open.md'])

    def test_failed_delete_is_reported_and_retried(self):
        note = self.put('n.md', 'x\n')
        ok = {'delete': False}
        calls = []
        def http(m, u, h, b=None):
            calls.append(m)
            if u.endswith('/accounts'): return {'result': [{'id': 'a'}]}
            if u.endswith('/namespaces'): return {'result': [{'id': 'n', 'title': 'pocket-brain'}]}
            if m == 'DELETE': return {'success': ok['delete']}
            if '/keys' in u: return {'result': []}
            return {'success': True}
        p = extras.Pocket(str(self.notes), self.t.name + '/data', 't', 'k', 'https://x.test', live=True, http=http, log=lambda *_: None)
        self.assertTrue(p.push()['sent'])
        note.unlink()
        for keep in (True, False):                       # with and without another changed note
            if keep: self.put('m.md', 'y\n')
            res = p.push()
            self.assertEqual(res.get('error'), 'bulk delete failed'); self.assertFalse(res['sent'])
        ok['delete'] = True
        del calls[:]
        self.assertEqual(p.push()['removed'], 1)
        self.assertIn('DELETE', calls)


class Exclude(Base):
    def test_other_spellings_of_an_excluded_path(self):
        self.put('family/private.md', 'hidden words\n')
        pb = persona_brain.PersonaBrain(self.b, ['family/private'])
        for path in ('family/private.md', 'family//private.md', ' family/private.md', '/family/private.md', ' /family///private.md '):
            self.assertNotIn('hidden words', pb.t_brain_read({'path': path}), path)


if __name__ == '__main__':
    unittest.main()

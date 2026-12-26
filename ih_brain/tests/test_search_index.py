"""Search index updates only changed notes (26 Dec 2026, SSD wear) and still finds new, edited and removed notes."""
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import brainlib


class SearchIndex(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.brain = brainlib.Brain(root / 'notes', root / 'data')
        for i in range(5):
            (self.brain.base / ('n%d.md' % i)).write_text('# Note %d\nexample apple %d\n' % (i, i))

    def search(self, q):
        return self.brain.t_brain_search({'query': q})

    def bump(self, path, text):
        path.write_text(text)
        st = path.stat(); os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))

    def test_finds_added_edited_and_removed_notes(self):
        self.assertIn('n3.md', self.search('apple'))
        self.bump(self.brain.base / 'n3.md', '# Note 3\nnow about pears\n')
        self.assertIn('n3.md', self.search('pears'))
        self.assertNotIn('n3.md', self.search('apple'))
        self.bump(self.brain.base / 'new.md', '# Fresh\nbanana bread\n')
        self.assertIn('new.md', self.search('banana'))
        (self.brain.base / 'n1.md').unlink()
        self.assertNotIn('n1.md', self.search('apple'))
        self.assertIn('n2.md', self.search('apple'))

    def test_one_change_reads_only_that_note(self):
        self.search('apple')
        self.bump(self.brain.base / 'n4.md', '# Note 4\ncherry\n')
        calls = []
        real = brainlib.Brain._title
        with patch.object(brainlib.Brain, '_title', lambda s, rel, t: calls.append(rel) or real(s, rel, t)):
            self.assertIn('n4.md', self.search('cherry'))
        self.assertEqual(calls[:1], ['n4.md'])
        self.assertNotIn('n0.md', calls)

    def test_index_from_an_older_version_is_rebuilt(self):
        self.search('apple')
        con = sqlite3.connect(self.brain.db)
        con.execute("update meta set v='old-version:5:1' where k='sig'"); con.execute("update notes set title='stale'"); con.commit(); con.close()
        self.assertIn('— Note 2', self.search('apple'))
        self.assertNotIn('stale', self.search('apple'))


if __name__ == '__main__':
    unittest.main()

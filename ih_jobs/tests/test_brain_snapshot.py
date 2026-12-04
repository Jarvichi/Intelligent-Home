import datetime
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from plugins import brain_snapshot as bs


class Ctx:
    def __init__(self, folder, dry):
        self.settings = {'folder': folder}
        self.dry = dry
        self.now = datetime.datetime(2026, 12, 3, 4, 0)
        self.logs = []

    def log(self, m):
        self.logs.append(m)


def g(d, *a):
    return subprocess.run(['git', '-C', d] + list(a), capture_output=True, text=True, check=True).stdout


class T(unittest.TestCase):
    def repo(self):
        d = tempfile.mkdtemp()
        g(d, 'init', '-q')
        g(d, 'config', 'user.email', 'a@b')
        g(d, 'config', 'user.name', 'a')
        return d

    def test_remote_refused(self):
        d = self.repo()
        g(d, 'remote', 'add', 'origin', 'http://example.invalid/x.git')
        open(os.path.join(d, 'a.md'), 'w').write('x')
        c = Ctx(d, False)
        self.assertFalse(bs.run(c))
        self.assertIn('refusing', c.logs[0])

    def test_no_changes(self):
        d = self.repo()
        c = Ctx(d, False)
        self.assertTrue(bs.run(c))
        self.assertIn('no changes', c.logs[0])

    def test_dry_commits_nothing(self):
        d = self.repo()
        open(os.path.join(d, 'a.md'), 'w').write('x')
        c = Ctx(d, True)
        self.assertTrue(bs.run(c))
        self.assertIn('would commit 1 files', c.logs[0])
        self.assertIn('a.md', g(d, 'status', '--porcelain'))

    def test_changes_committed(self):
        d = self.repo()
        open(os.path.join(d, 'a.md'), 'w').write('x')
        c = Ctx(d, False)
        self.assertTrue(bs.run(c))
        self.assertIn('Daily snapshot 2026-12-03', g(d, 'log', '--format=%s'))


if __name__ == '__main__':
    unittest.main()

import os
import subprocess
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAY = 86400


class CleanupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, 'guest')
        os.mkdir(self.dir)

    def put(self, name, mtime_days_old=0, size=10):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as handle:
            handle.write(b'x' * size)
        stamp = time.time() - mtime_days_old * DAY
        os.utime(path, (stamp, stamp))
        return path

    def run_cleanup(self, days=30, days_later=0, cap_bytes=None):
        env = dict(os.environ)
        if days_later:
            env['NOW_OVERRIDE'] = str(int(time.time()) + days_later * DAY)
        if cap_bytes is not None:
            env['CAP_BYTES_OVERRIDE'] = str(cap_bytes)
        subprocess.run(['sh', os.path.join(ROOT, 'cleanup.sh'), self.dir, str(days), '5'],
                       env=env, check=True, capture_output=True)

    def test_newly_copied_file_with_old_mtime_is_kept(self):
        photo = self.put('photo.jpg', mtime_days_old=900)
        self.run_cleanup(days=30)
        self.assertTrue(os.path.exists(photo))

    def test_file_is_deleted_once_it_has_been_there_too_long(self):
        old = self.put('sub dir/a file.txt')
        self.run_cleanup(days=30, days_later=30)
        self.assertTrue(os.path.exists(old))
        self.run_cleanup(days=30, days_later=32)
        self.assertFalse(os.path.exists(old))
        self.assertFalse(os.path.exists(os.path.dirname(old)))

    def test_size_cap_removes_the_earliest_arrival_not_the_oldest_mtime(self):
        first = self.put('first.bin')
        time.sleep(1.1)
        newest = self.put('newest upload.bin', mtime_days_old=900)
        self.run_cleanup(cap_bytes=15)
        self.assertFalse(os.path.exists(first))
        self.assertTrue(os.path.exists(newest))


if __name__ == '__main__':
    unittest.main()

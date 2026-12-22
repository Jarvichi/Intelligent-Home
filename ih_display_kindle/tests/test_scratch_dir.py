"""Chromium's throw-away profile goes to RAM when there is room (task 744: NVMe wear), else to the normal temp folder."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import kindle_html


class ScratchDir(unittest.TestCase):
    def test_uses_ram_when_there_is_room(self):
        with tempfile.TemporaryDirectory() as ram:
            self.assertEqual(kindle_html.scratch_dir(ram=ram, need=1), ram)

    def test_falls_back_when_there_is_not_enough_room(self):
        with tempfile.TemporaryDirectory() as ram:
            self.assertIsNone(kindle_html.scratch_dir(ram=ram, need=1 << 60))

    def test_falls_back_when_the_folder_is_missing(self):
        self.assertIsNone(kindle_html.scratch_dir(ram='/nonexistent-ram-folder'))

    def test_falls_back_when_not_writable(self):
        with tempfile.TemporaryDirectory() as ram, mock.patch('os.access', return_value=False):
            self.assertIsNone(kindle_html.scratch_dir(ram=ram, need=1))

    def test_falls_back_on_an_os_error(self):
        with tempfile.TemporaryDirectory() as ram, mock.patch('os.statvfs', side_effect=OSError('x')):
            self.assertIsNone(kindle_html.scratch_dir(ram=ram, need=1))


class ChromiumUsesIt(unittest.TestCase):
    def test_profile_and_screenshot_live_in_the_scratch_folder_and_are_removed(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen['home'] = kw['env']['HOME']
            seen['shot'] = [a for a in cmd if a.startswith('--screenshot=')][0].split('=', 1)[1]
            return subprocess.CompletedProcess(cmd, 0, b'', b'')

        def fake_grey(shot):
            path = shot + '.grey'
            pathlib.Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + b'0' * 5000)
            return path

        with tempfile.TemporaryDirectory() as ram, mock.patch.object(kindle_html, 'scratch_dir', return_value=ram):
            png = kindle_html.Renderer(chromium='chromium', run=fake_run, grey=fake_grey).shoot('<html></html>')
            self.assertTrue(png and png.startswith(b'\x89PNG'))
            self.assertTrue(seen['home'].startswith(ram + os.sep))
            self.assertTrue(seen['shot'].startswith(ram + os.sep))
            self.assertEqual(os.listdir(ram), [])


if __name__ == '__main__':
    unittest.main()

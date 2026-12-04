import json
import pathlib
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'app'))
import wallpaper_feed

GOOD = b"\xff\xd8" + b"x" * 150_000 + b"\xff\xd9"
STATE = {}


class FakeBing(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith('/HPImageArchive'):
            body = json.dumps({'images': [{'hsh': 'h%d' % i, 'url': '/img/%d.jpg' % i,
                                           'title': 'T%d' % i, 'copyright': 'C%d' % i} for i in range(8)]}).encode()
        elif STATE.get('broken'):
            body = b'not a jpeg'
        else:
            body = GOOD
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(('127.0.0.1', 0), FakeBing)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = 'http://127.0.0.1:%d' % cls.srv.server_port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        STATE.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name) / 'www'
        self.now = datetime(2026, 11, 9, 12, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self.tmp.cleanup()

    def run_update(self, **kw):
        return wallpaper_feed.update(self.dir, self.base + '/HPImageArchive.aspx', self.base, now=self.now, **kw)

    def test_writes_image_and_same_json_fields(self):
        self.assertTrue(self.run_update().startswith('updated'))
        self.assertEqual((self.dir / 'house-wall-feed.jpg').read_bytes(), GOOD)
        meta = json.loads((self.dir / 'house-wall-feed.json').read_text())
        self.assertEqual(sorted(meta), ['copyright', 'key', 'source', 'title', 'updated_at'])
        self.assertTrue(meta['source'].startswith(self.base + '/img/'))

    def test_unchanged_second_run(self):
        self.run_update()
        self.assertEqual(self.run_update(), 'unchanged')

    def test_bad_download_keeps_last_good(self):
        self.run_update()
        before = (self.dir / 'house-wall-feed.json').read_text()
        STATE['broken'] = True
        self.now = datetime(2026, 11, 9, 13, 0, tzinfo=timezone.utc)
        with self.assertRaises(ValueError):
            self.run_update()
        self.assertEqual((self.dir / 'house-wall-feed.jpg').read_bytes(), GOOD)
        self.assertEqual((self.dir / 'house-wall-feed.json').read_text(), before)
        self.assertEqual([p.name for p in self.dir.glob('*.tmp')], [])

    def test_unreachable_archive_raises_and_keeps_files(self):
        self.run_update()
        with self.assertRaises(Exception):
            wallpaper_feed.update(self.dir, 'http://127.0.0.1:9/x', self.base, now=self.now, force=True)
        self.assertTrue((self.dir / 'house-wall-feed.jpg').exists())

    def test_choose_rotates_hourly(self):
        imgs = list(range(8))
        a = wallpaper_feed.choose(imgs, datetime(2026, 11, 9, 12, 0, tzinfo=timezone.utc))
        b = wallpaper_feed.choose(imgs, datetime(2026, 11, 9, 13, 0, tzinfo=timezone.utc))
        self.assertEqual((a + 1) % 8, b)
        with self.assertRaises(ValueError):
            wallpaper_feed.choose([])


if __name__ == '__main__':
    unittest.main()

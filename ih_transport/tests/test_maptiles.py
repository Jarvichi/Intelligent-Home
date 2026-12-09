"""Map tile cache tests: a fake opener (no network), a temp folder."""
import os, sys, tempfile, unittest, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import maptiles as M

PNG = M.PNG + b'0' * 50


class Resp:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self, n=-1): return self.data[:n] if n >= 0 else self.data


class Tiles(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.urls = []; self.reply = PNG
        def opener(req, timeout=0):
            self.urls.append((req.full_url, req.get_header('User-agent')))
            if isinstance(self.reply, Exception): raise self.reply
            return Resp(self.reply)
        self.t = M.Tiles(self.d, opener=opener, pause=0)

    def test_fetch_then_cache_hit(self):
        self.assertEqual(self.t.get(15, 16000, 10600), PNG); self.assertEqual(self.t.get(15, 16000, 10600), PNG)
        self.assertEqual(len(self.urls), 1, 'second call served from disk')
        self.assertEqual(self.urls[0][0], 'https://tile.openstreetmap.org/15/16000/10600.png')
        self.assertTrue('IH-Transport' in self.urls[0][1]); self.assertNotIn('@', self.urls[0][1])

    def test_bad_tiles_rejected_before_any_request(self):
        for z, x, y in ((5, 1, 1), (18, 1, 1), (15, -1, 0), (15, 2 ** 15, 0)):
            with self.assertRaises(ValueError): self.t.get(z, x, y)
        self.assertEqual(self.urls, [])

    def test_non_png_or_huge_not_cached(self):
        self.reply = b'<html>blocked</html>'; self.assertIsNone(self.t.get(15, 1, 1))
        self.reply = M.PNG + b'0' * (M.MAX_BYTES + 10); self.assertIsNone(self.t.get(15, 1, 2))
        self.assertFalse(os.path.exists(self.t.path(15, 1, 1)))

    def test_stale_tile_served_when_fetch_fails(self):
        self.t.get(15, 3, 3); p = self.t.path(15, 3, 3); old = time.time() - M.TTL - 100; os.utime(p, (old, old))
        self.reply = OSError('down'); self.assertEqual(self.t.get(15, 3, 3), PNG)
        self.reply = PNG; self.t.get(15, 3, 3); self.assertGreater(os.path.getmtime(p), old + 1000)

    def test_unsafe_template_falls_back(self):
        self.assertEqual(M.Tiles(self.d, 'http://x/{z}/{x}/{y}.png').url, M.DEFAULT_URL)
        self.assertEqual(M.Tiles(self.d, 'https://x/no-placeholders').url, M.DEFAULT_URL)

    def test_trim_keeps_newest(self):
        M.MAX_TILES, keep = 3, M.MAX_TILES
        try:
            for i in range(6): self.t.get(15, i, 0); time.sleep(0.01)
            n = sum(len(f) for _, _, f in os.walk(self.t.dir)); self.assertEqual(n, 3)
        finally: M.MAX_TILES = keep


if __name__ == '__main__':
    unittest.main()

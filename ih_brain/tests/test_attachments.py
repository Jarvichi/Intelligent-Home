"""/api/image and /api/file: allowed types, size caps, path escapes, hidden folders, SVG and download rules. Synthetic files only."""
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import brainlib
import ui_server

PNG = b'\x89PNG\r\n\x1a\nfake'
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


class Attachments(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.brain = brainlib.Brain(root / 'notes', root / 'data')
        base = self.brain.base
        for rel, data in {'attachments/20261001/pic.png': PNG, 'attachments/20261001/art.svg': SVG,
                          'attachments/20261001/doc.pdf': b'%PDF-1.4', 'attachments/20261001/pack.zip': b'PK',
                          'attachments/20261001/run.exe': b'MZ', '.hidden/secret.png': PNG,
                          'note.md': b'# n\n'}.items():
            f = base / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data)
        (root / 'outside.png').write_bytes(PNG)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), ui_server.make_handler(self.brain))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), self.thread.join()))
        p = patch.object(ui_server, 'GATEWAY_PEER', '127.0.0.1'); p.start(); self.addCleanup(p.stop)

    def get(self, path):
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d/%s' % (self.server.server_port, path)) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_image_served_by_path_and_by_name(self):
        for q in ('attachments/20261001/pic.png', 'pic.png'):
            code, h, body = self.get('api/image?path=' + q)
            self.assertEqual((code, h['Content-Type'], body), (200, 'image/png', PNG))
            self.assertIsNone(h['Content-Disposition'])
            self.assertEqual(h['X-Content-Type-Options'], 'nosniff')

    def test_svg_is_sandboxed_and_never_inline_from_file_route(self):
        code, h, _ = self.get('api/image?path=art.svg')
        self.assertEqual(code, 200)
        self.assertIn('sandbox', h['Content-Security-Policy'])
        self.assertIn("default-src 'none'", h['Content-Security-Policy'])
        code, h, _ = self.get('api/file?path=art.svg&open=1')
        self.assertIn('attachment', h['Content-Disposition'])

    def test_file_downloads_except_open_pdf(self):
        code, h, _ = self.get('api/file?path=pack.zip&open=1')
        self.assertEqual(code, 200)
        self.assertIn('attachment', h['Content-Disposition'])
        code, h, _ = self.get('api/file?path=doc.pdf')
        self.assertIn('attachment', h['Content-Disposition'])
        code, h, _ = self.get('api/file?path=doc.pdf&open=1')
        self.assertEqual((code, h['Content-Type']), (200, 'application/pdf'))
        self.assertIsNone(h['Content-Disposition'])

    def test_blocked_paths_and_types(self):
        for q in ('../outside.png', 'attachments/../../outside.png', '%2e%2e/outside.png', '.hidden/secret.png',
                  'secret.png', 'run.exe', 'note.md', '', '/etc/passwd', 'a%5C..%5Cb.png', 'pic.png%00.md'):
            code, _, _ = self.get('api/image?path=' + q)
            self.assertIn(code, (400, 404), q)
        self.assertEqual(self.get('api/file?path=run.exe')[0], 400)
        self.assertEqual(self.get('api/image?path=doc.pdf')[0], 400)  # image route: images only
        self.assertEqual(self.get('api/image?path=missing.png')[0], 404)

    def test_symlink_out_of_brain_is_refused(self):
        link = self.brain.base / 'attachments' / 'link.png'
        link.symlink_to(Path(self.temp.name) / 'outside.png')
        self.assertEqual(self.get('api/image?path=attachments/link.png')[0], 404)

    def test_size_caps(self):
        big = self.brain.base / 'attachments' / 'big.png'
        with open(big, 'wb') as f:
            f.truncate(6 * 1024 * 1024 + 1)
        self.assertEqual(self.get('api/image?path=big.png')[0], 413)
        bigpdf = self.brain.base / 'attachments' / 'big.pdf'
        with open(bigpdf, 'wb') as f:
            f.truncate(20 * 1024 * 1024 + 1)
        self.assertEqual(self.get('api/file?path=big.pdf')[0], 413)

    def test_ingress_only(self):
        with patch.object(ui_server, 'GATEWAY_PEER', '10.9.9.9'):
            self.assertEqual(self.get('api/image?path=pic.png')[0], 403)


if __name__ == '__main__':
    unittest.main()

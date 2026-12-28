"""App runner: the sealed page, its CSP and sandbox limits, the app list and path refusals. Synthetic files only."""
import json
import os
import re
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
import app_runner
import brainlib
import ui_server

SOURCE = 'export default function A() { return <b>{"</script><script>alert(1)</script><!--"}</b>; }\n'
UI = Path(__file__).resolve().parents[1] / 'app' / 'ui'


class AppRunner(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.brain = brainlib.Brain(root / 'notes', root / 'data')
        base = Path(self.brain.base)
        (base / 'files').mkdir(parents=True, exist_ok=True)
        (base / 'files' / '123-my-planner.tsx').write_text(SOURCE)
        (base / '.history').mkdir(exist_ok=True)
        (base / '.history' / 'old.tsx').write_text(SOURCE)
        (root / 'outside.tsx').write_text('secret')
        os.symlink(root / 'outside.tsx', base / 'files' / 'link.tsx')
        (base / 'note.md').write_text('# note\nsecret note text\n')
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), ui_server.make_handler(self.brain))
        thread = threading.Thread(target=self.server.serve_forever, daemon=True); thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join()))
        patcher = patch.object(ui_server, 'GATEWAY_PEER', '127.0.0.1'); patcher.start(); self.addCleanup(patcher.stop)

    def get(self, path, headers=None):
        request = urllib.request.Request('http://127.0.0.1:%d%s' % (self.server.server_address[1], path), headers=headers or {})
        try:
            with urllib.request.urlopen(request) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode()

    def test_list_skips_hidden_and_outside(self):
        code, _, body = self.get('/api/apps')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)['apps'], [{'path': 'files/123-my-planner.tsx', 'title': 'My planner'}])

    def test_frame_is_sealed(self):
        code, headers, body = self.get('/app-frame?path=files/123-my-planner.tsx', {'Sec-Fetch-Dest': 'iframe'})
        self.assertEqual(code, 200)
        csp = {p.split()[0]: p.split()[1:] for p in headers['Content-Security-Policy'].split(';') if p.strip()}
        self.assertEqual(csp['sandbox'], ['allow-scripts'])
        for name in ('default-src', 'connect-src', 'frame-src', 'worker-src', 'form-action', 'base-uri', 'object-src'):
            self.assertEqual(csp[name], ["'none'"], name)
        self.assertEqual(csp['script-src'], ["'unsafe-inline'", "'unsafe-eval'"])
        self.assertEqual(csp['img-src'], ['data:', 'blob:'])
        self.assertNotIn('secret note text', body)
        self.assertNotIn('src="http', body)

    def test_source_cannot_leave_its_string(self):
        body = self.get('/app-frame?path=123-my-planner.tsx')[2]
        self.assertNotIn('<script>alert(1)', body)
        self.assertEqual(body.count('</script>'), len(app_runner.LIBS) + 2)

    def test_libraries_are_bundled_and_safe_to_inline(self):
        for name in app_runner.LIBS:
            text = (app_runner.LIB_DIR / name).read_text(encoding='utf-8').lower()
            self.assertGreater(len(text), 5000, name)
            self.assertNotIn('</script', text, name)
            # '<script' only matters to the HTML parser after a '<!--' inside the same script element.
            if '<!--' in text:
                self.assertNotIn('<script', text[text.index('<!--'):], name)

    def test_refusals(self):
        for path in ('note.md', '../outside.tsx', '.history/old.tsx', '', 'files/none.tsx', 'files/link.tsx'):
            code, _, body = self.get('/app-frame?path=' + path)
            self.assertIn(code, (400, 404), path)
            self.assertNotIn('secret', body, path)
        self.assertEqual(self.get('/app-frame?path=files/123-my-planner.tsx', {'Sec-Fetch-Dest': 'document'})[0], 403)

    def test_ingress_only(self):
        with patch.object(ui_server, 'GATEWAY_PEER', '192.0.2.1'):
            self.assertEqual(self.get('/app-frame?path=files/123-my-planner.tsx')[0], 403)

    def test_page_frame_limits(self):
        ui = (UI / 'ui.js').read_text()
        self.assertEqual(re.findall(r"setAttribute\('sandbox', '([^']*)'\)", ui), ['allow-scripts'])
        self.assertNotIn("addEventListener('message'", ui)
        self.assertIn("frame-src 'self'", self.get('/')[1]['Content-Security-Policy'])


if __name__ == '__main__':
    unittest.main()

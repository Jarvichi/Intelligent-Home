"""Read-only ingress page for Where. Answers only the Supervisor ingress gateway.
The data endpoint returns the engine's last result and nothing else (no token, no options)."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).with_name('ui')
PEER = '172.30.32.2'
ASSETS = {'/': 'index.html', '/index.html': 'index.html', '/ui.css': 'ui.css', '/ui.js': 'ui.js',
          '/ih-ui.css': 'ih-ui.css', '/ih-ui.js': 'ih-ui.js', '/ih-patterns.css': 'ih-patterns.css'}
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8'}
# Only these keys are ever sent. Options and the token are never included.
PERSON_KEYS = ('person', 'home', 'room', 'confidence', 'age_s', 'text', 'evidence')


def public_data(eng, version):
    """The page's data, built from the engine object. Whitelisted fields only."""
    last = eng.last or {}
    people = last.get('people') or {}
    return {
        'version': version,
        'ran': bool(last),
        'stale': eng.stale() if last else False,
        'at': last.get('at'),
        'window_min': last.get('window_min'),
        'wifi_available': bool(last.get('wifi_available')),
        'notes': [n for n in (last.get('notes') or []) if isinstance(n, str)],
        'people': [{k: p.get(k) for k in PERSON_KEYS} for p in people.values()],
        'unavailable_rooms': last.get('unavailable_rooms', []),
        'activity': last.get('activity', []),
        'context': last.get('context', []),
        'timeline': last.get('timeline', []),
        'preview': last.get('preview', []),
        'preview_configured': bool(last.get('preview_configured')),
        'recent': eng.recent(30) if hasattr(eng, 'recent') else [],
    }


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass  # idle gateway connections reset/close often; nothing to log


def make_handler(eng, version):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                self._get()
            except (ConnectionResetError, BrokenPipeError):
                pass

        def _get(self):
            if self.client_address[0] != PEER:
                return self.send_error(403)
            path = self.path.split('?', 1)[0]
            if path == '/api/where':
                body = json.dumps(public_data(eng, version)).encode()
                return self.reply(200, body, 'application/json; charset=utf-8')
            if path == '/ui.json':
                try:
                    return self.reply(200, (ROOT / 'ui.json').read_bytes(), 'application/json; charset=utf-8')
                except OSError:
                    return self.send_error(404)
            name = ASSETS.get(path)
            if not name:
                return self.send_error(404)
            try:
                body = (ROOT / name).read_bytes()
            except OSError:
                return self.send_error(404)
            self.reply(200, body, TYPES[os.path.splitext(name)[1]])

        def reply(self, code, body, typ):
            self.send_response(code)
            self.send_header('Content-Type', typ)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    return Handler


def make_server(eng, version, port, host='0.0.0.0'):
    return QuietServer((host, port), make_handler(eng, version))

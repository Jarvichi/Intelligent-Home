"""Read-only ingress page for Where. Answers only the Supervisor ingress gateway.
The data endpoint returns the engine's last result and nothing else (no token, no options)."""
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).with_name('ui')
PEER = os.environ.get('IHWH_UI_PEER', '172.30.32.2')   # the Supervisor ingress gateway
PLAN_DIR = Path(os.environ.get('IHWH_PLAN_DIR', '/share/ih_where'))   # private floor plan: floorplan.json + avatars/<name>.png|jpg|webp (read-only, never in the repository)
AVATAR_RE = re.compile(r'^[a-z0-9_-]{1,40}\.(png|jpg|jpeg|webp)$')
ASSETS = {'/': 'index.html', '/index.html': 'index.html', '/ui.css': 'ui.css', '/ui.js': 'ui.js',
          '/train.css': 'train.css', '/train.js': 'train.js',
          '/ih-ui.css': 'ih-ui.css', '/ih-ui.js': 'ih-ui.js', '/ih-patterns.css': 'ih-patterns.css'}
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8'}
# Only these keys are ever sent. Options and the token are never included.
PERSON_KEYS = ('person', 'home', 'room', 'confidence', 'age_s', 'text', 'evidence', 'rooms', 'moving', 'basis', 'calibrated', 'has_device', 'trail', 'held', 'held_24h', 'why')


def room_list(eng):
    """[{id, name}] of the canonical rooms (the 'Not here' correction offers these)."""
    try:
        names = (eng.training.housemap() or {}).get('rooms', {})
        return [{'id': r, 'name': names.get(r, r)} for r in eng.training.rooms()]
    except Exception:
        return []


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
        'presence': last.get('presence', []),
        'config_health': last.get('config_health') or {},
        'rooms': room_list(eng),
        'context': last.get('context', []),
        'timeline': last.get('timeline', []),
        'recent': eng.recent(30) if hasattr(eng, 'recent') else [],
    }


AVATAR_TYPES = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'webp': 'image/webp'}


def load_plan():
    """The private floor plan from /share/ih_where/floorplan.json, or {'floors': []} when none is installed.
    Whitelisted shape only: floors[{id,label,viewBox[4],rooms[{id,label,points[[x,y]..]}]}], aliases{room key: plan room id}, avatars{person: file name}."""
    try:
        raw = json.loads((PLAN_DIR / 'floorplan.json').read_text())
    except (OSError, ValueError):
        return {'floors': [], 'aliases': {}, 'avatars': {}}
    num = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0
    floors = []
    for f in (raw.get('floors') or []) if isinstance(raw, dict) else []:
        rooms = []
        for r in (f.get('rooms') or []):
            pts = [[num(p[0]), num(p[1])] for p in (r.get('points') or []) if isinstance(p, (list, tuple)) and len(p) == 2]
            if len(pts) >= 3 and isinstance(r.get('id'), str):
                rooms.append({'id': r['id'], 'label': str(r.get('label') or r['id']), 'points': pts})
        vb = f.get('viewBox') if isinstance(f.get('viewBox'), list) and len(f['viewBox']) == 4 else [0, 0, 100, 100]
        floors.append({'id': str(f.get('id', '')), 'label': str(f.get('label', '')), 'viewBox': [num(v) for v in vb], 'rooms': rooms})
    aliases = {str(k): str(v) for k, v in (raw.get('aliases') or {}).items()} if isinstance(raw.get('aliases'), dict) else {}
    avatars = {str(k): str(v) for k, v in (raw.get('avatars') or {}).items() if AVATAR_RE.match(str(v))} if isinstance(raw.get('avatars'), dict) else {}
    return {'floors': floors, 'aliases': aliases, 'avatars': avatars}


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
            if path.startswith('/api/training/'):
                code, obj = eng.training.get(path[len('/api/training/'):].strip('/'), parse_qs(urlsplit(self.path).query), eng.extra_for)
                return self.reply(code, json.dumps(obj).encode(), 'application/json; charset=utf-8')
            if path == '/api/where':
                body = json.dumps(public_data(eng, version)).encode()
                return self.reply(200, body, 'application/json; charset=utf-8')
            if path == '/api/floorplan':
                return self.reply(200, json.dumps(load_plan()).encode(), 'application/json; charset=utf-8')
            if path.startswith('/avatar/'):
                name = path[len('/avatar/'):]
                if not AVATAR_RE.match(name):
                    return self.send_error(404)
                try:
                    body = (PLAN_DIR / 'avatars' / name).read_bytes()
                except OSError:
                    return self.send_error(404)
                return self.reply(200, body, AVATAR_TYPES[name.rsplit('.', 1)[1]])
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

        def do_POST(self):
            try:
                if self.client_address[0] != PEER:
                    return self.send_error(403)
                path = self.path.split('?', 1)[0]
                if not (path.startswith('/api/training/') or path == '/api/correct') or not (self.headers.get('Content-Type') or '').startswith('application/json'):
                    return self.send_error(404)
                try:
                    n = int(self.headers.get('Content-Length') or 0)
                    body = json.loads(self.rfile.read(n) if 0 < n <= 4096 else b'{}')
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self.reply(400, b'{"error": "bad json"}', 'application/json; charset=utf-8')
                if path == '/api/correct':
                    try:
                        code, obj = 200, eng.correct(str(body.get('person', '')), str(body.get('room', '')))
                    except ValueError as e:
                        code, obj = 400, {'error': str(e)}
                else:
                    code, obj = eng.training.post(path[len('/api/training/'):].strip('/'), body)
                self.reply(code, json.dumps(obj).encode(), 'application/json; charset=utf-8')
            except (ConnectionResetError, BrokenPipeError):
                pass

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

"""Ingress server (threaded). Answers only the Supervisor ingress peer. Reads HA states; the only write is battery stock.
A second, read-only listener (KindleHandler, option kindle_token) serves the Kindle page to a trusted network."""
import hmac
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import house

ROOT = Path(__file__).with_name('ui')
PEER = '172.30.32.2'
DATA = os.environ.get('IHH_DATA', '/data')
ASSETS = {'/': 'index.html', '/index.html': 'index.html', '/ui.css': 'ui.css', '/house.js': 'house.js', '/house-iso.js': 'house-iso.js', '/house-sprites.js': 'house-sprites.js',  '/ih-ui.css': 'ih-ui.css', '/ih-ui.js': 'ih-ui.js',
          '/ih-patterns.css': 'ih-patterns.css', '/ih-section-tabs.css': 'ih-section-tabs.css'}
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8'}
JSON = 'application/json; charset=utf-8'


def options():
    try:
        o = json.loads(Path(DATA, 'options.json').read_text())
        return o if isinstance(o, dict) else {}
    except (OSError, ValueError):
        return {}


def get_ha():
    from ihlib.ha import HA
    return HA()


def fetch_where(opts):
    url, token = str(opts.get('where_url') or '').rstrip('/'), str(opts.get('where_token') or '')
    if not url or not token:
        return None
    try:
        req = urllib.request.Request(url + '/where', headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=4) as r:
            return json.loads(r.read(1024 * 1024))
    except Exception:
        return None


def fetch_registry(ha, by_id):
    """Matter devices (online = any of their entities is not unavailable) and Thread datasets, over the websocket. Any failure gives {}."""
    if not by_id:
        return {}
    out = {}
    try:
        h = ha or get_ha()
        entries, devs, ents = h.ws_many([{'type': 'config_entries/get', 'domain': 'matter'}, {'type': 'config/device_registry/list'}, {'type': 'config/entity_registry/list'}])
        ids = {e.get('entry_id') for e in entries or []}
        rows = []
        for d in devs or []:
            if ids & set(d.get('config_entries') or []) and not d.get('disabled_by'):
                es = [e['entity_id'] for e in ents or [] if e.get('device_id') == d.get('id')]
                online = any((by_id.get(e) or {}).get('state') not in (None, 'unavailable') for e in es)
                rows.append({'name': d.get('name_by_user') or d.get('name'), 'online': online})
        out['matter'] = rows
    except Exception:
        pass
    try:
        areas, devs2, ents2 = h.ws_many([{'type': 'config/area_registry/list'}, {'type': 'config/device_registry/list'}, {'type': 'config/entity_registry/list'}])
        names = {a.get('area_id'): a.get('name') for a in areas or []}
        dev_area = {d.get('id'): d.get('area_id') for d in devs2 or []}
        out['areas'] = {e['entity_id']: names.get(e.get('area_id') or dev_area.get(e.get('device_id'))) for e in ents2 or [] if str(e.get('entity_id')).startswith(('climate.', 'binary_sensor.', 'lock.'))}
    except Exception:
        pass
    try:
        out['thread'] = (ha or get_ha()).ws({'type': 'thread/list_datasets'}).get('datasets') or []
    except Exception:
        pass
    return out


_cache = {'t': 0.0, 'v': None}
_avatars = {}


PLAN_OVERRIDE = os.environ.get('IHH_PLAN', '/share/ih_house/floorplan.json')
PLAN_DEFAULT = Path(__file__).with_name('floorplan.default.json')


def plan():
    """The floor plan config: /share/ih_house/floorplan.json when it is valid, else the one shipped with the add-on."""
    return house.load_plan(lambda: Path(PLAN_OVERRIDE).read_text(), lambda: PLAN_DEFAULT.read_text())


def load_all(ha=None, opts=None, now=None, where=None):
    """All four payloads from one states read. A failed read gives 'not available' payloads."""
    opts = opts if opts is not None else options()
    try:
        by_id = house.index_states((ha or get_ha()).get('states'))
    except Exception:
        by_id = {}
    try:
        zha = (ha or get_ha()).ws({'type': 'zha/devices'}) if by_id else None
    except Exception:
        zha = None
    reg = fetch_registry(ha, by_id)
    out = house.build_all(by_id, where if where is not None else fetch_where(opts), now or date.today(), opts.get('exclude') or [], zha=zha, reg=reg, plan=plan())
    out['ha_ok'] = bool(by_id)
    return out


def cached_all():
    if _cache['v'] is None or time.time() - _cache['t'] > 5:
        _cache['v'], _cache['t'] = load_all(), time.time()
    return _cache['v']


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
        if path.startswith('/api/avatar/'):
            return self.avatar(path[len('/api/avatar/'):])
        if path == '/api/house':
            return self.reply(200, json.dumps(cached_all()).encode(), JSON)
        name = ASSETS.get(path)
        if not name:
            return self.send_error(404)
        try:
            body = (ROOT / name).read_bytes()
        except OSError:
            return self.send_error(404)
        self.reply(200, body, TYPES[os.path.splitext(name)[1]])

    def avatar(self, oid):
        if not oid.replace('_', '').isalnum() or len(oid) > 60:
            return self.send_error(404)
        hit = _avatars.get(oid)
        if not hit or time.time() - hit[0] > 600:
            try:
                ha = get_ha()
                hit = None
                states = house.index_states(ha.get('states'))
                for fp in house.avatar_files(states, oid):
                    try:
                        with open(fp, 'rb') as fh:
                            hit = (time.time(), ('image/png', fh.read(2 * 1024 * 1024)))
                        break
                    except OSError:
                        continue
                for src in ([] if hit else house.avatar_path(states, oid)):
                    try:
                        req = urllib.request.Request('http://supervisor/core' + src, headers={'Authorization': 'Bearer ' + ha.token})
                        with urllib.request.urlopen(req, timeout=10) as r:
                            if r.headers.get('Content-Type', '').startswith('image/'):
                                hit = (time.time(), (r.headers.get('Content-Type', ''), r.read(2 * 1024 * 1024)))
                                break
                    except Exception:
                        continue
                if not hit:
                    return self.send_error(404)
                _avatars[oid] = hit
            except Exception:
                return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', hit[1][0] if hit[1][0].startswith('image/') else 'image/jpeg')
        self.send_header('Content-Length', str(len(hit[1][1])))
        self.send_header('Cache-Control', 'private, max-age=600')
        self.end_headers()
        self.wfile.write(hit[1][1])

    def do_POST(self):
        if self.client_address[0] != PEER:
            return self.send_error(403)
        if self.path.split('?', 1)[0] != '/api/battery/stock':
            return self.send_error(404)
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if n <= 0 or n > 1024:
                raise ValueError
            body = json.loads(self.rfile.read(n))
        except Exception:
            return self.reply(400, b'{"ok":false,"error":"Bad request."}', JSON)
        code, out = house.stock_change(body, get_ha())
        _cache['v'] = None
        self.reply(code, json.dumps(out).encode(), JSON)

    def reply(self, code, body, typ):
        self.send_response(code)
        self.send_header('Content-Type', typ)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass


def make_server(port, host='0.0.0.0'):
    return QuietServer((host, port), Handler)


# ---------------------------------------------------------------- Kindle listener (separate port, token required, GET only)
KINDLE_ASSETS = {'/house-iso.js': 'house-iso.js', '/house-kindle.js': 'house-kindle.js', '/kindle.css': 'kindle.css'}
KINDLE_DATA = ('floor', 'security')   # nothing else (no networks, batteries, energy ...) leaves the add-on on this port


def kindle_payload(full):
    """The /api/house body for the Kindle page: the floor plan overlay and the alarm panels only."""
    full = full if isinstance(full, dict) else {}
    data = full.get('data') or {}
    return {'ha_ok': bool(full.get('ha_ok')), 'tabs': [], 'data': {k: data[k] for k in KINDLE_DATA if k in data}}


def kindle_token_ok(given, wanted):
    """Constant-time compare. No token configured means nobody gets in."""
    wanted = str(wanted or '')
    return bool(wanted) and hmac.compare_digest(str(given or '').encode(), wanted.encode())


class KindleHandler(BaseHTTPRequestHandler):
    def _token(self):
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        auth = self.headers.get('Authorization') or ''
        return auth[7:].strip() if auth[:7].lower() == 'bearer ' else (qs.get('t') or [''])[0]

    def do_GET(self):
        try:
            self._get()
        except (ConnectionResetError, BrokenPipeError):
            pass

    def _get(self):
        wanted = options().get('kindle_token')
        got = self._token()
        if not kindle_token_ok(got, wanted):
            return self.send_error(403)
        path = urllib.parse.urlsplit(self.path).path
        if path == '/api/house':
            return self.reply(200, json.dumps(kindle_payload(cached_all())).encode(), JSON)
        if path == '/kindle':
            q = '?t=' + urllib.parse.quote(got, safe='')   # the assets cannot send a header, so the page passes the token on
            try:
                body = (ROOT / 'kindle.html').read_text().replace('__Q__', q).encode()
            except OSError:
                return self.send_error(404)
            return self.reply(200, body, TYPES['.html'])
        name = KINDLE_ASSETS.get(path)
        if not name:
            return self.send_error(404)
        try:
            body = (ROOT / name).read_bytes()
        except OSError:
            return self.send_error(404)
        self.reply(200, body, TYPES[os.path.splitext(name)[1]])

    def _no(self):
        self.send_error(405)

    do_POST = do_PUT = do_DELETE = do_PATCH = _no

    reply = Handler.reply

    def log_message(self, *a):
        pass


def make_kindle_server(port, host='0.0.0.0'):
    return QuietServer((host, port), KindleHandler)

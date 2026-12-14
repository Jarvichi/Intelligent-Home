"""Admin-only ingress page for the Data hub. Answers only the Supervisor ingress gateway. No tokens or secret options are ever sent.
The Property tab reads the kept property answer (never an upstream call) and POSTs the saved search, its reset and the alert pause flag; only the ingress peer
may POST, bodies must be small JSON, and the writes go to ih_data's own /data/property_settings.json (see providers/property_search.py)."""
import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).with_name('ui')
INFO = json.loads((ROOT / 'ui.json').read_text())
PEER = '172.30.32.2'
ASSETS = {'/': 'index.html', '/index.html': 'index.html', '/ui.css': 'ui.css', '/ui.js': 'ui.js', '/sources.js': 'sources.js', '/costs.js': 'costs.js', '/health.js': 'health.js', '/property.js': 'property.js', '/ih-elements.js': 'ih-elements.js', '/ih-elements.css': 'ih-elements.css', '/ih-ui.css': 'ih-ui.css', '/ih-ui.js': 'ih-ui.js', '/ih-patterns.css': 'ih-patterns.css'}
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8'}


def make_server(hub, version, port, api_port=8870):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, body, typ):
            self.send_response(code); self.send_header('Content-Type', typ); self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)

        def do_GET(self):
            if self.client_address[0] != PEER:
                return self.send_error(403)
            path = self.path.split('?', 1)[0]
            js = 'application/json; charset=utf-8'
            if path == '/api/status':
                usage = hub.usage()
                detail = 'Topics: %s. Clients: %d.' % (', '.join(t['topic'] for t in hub.topics()), len(hub.clients))
                if usage:
                    detail += ' Requests today: %d.' % sum(u['n'] for u in usage if u['day'] == usage[0]['day'])
                return self.reply(200, json.dumps({'healthy': True, 'detail': detail, 'version': version, 'usage': usage, 'db': None}).encode(), js)
            if path == '/api/sources':
                return self.reply(200, json.dumps({'sources': hub.sources(), 'port': api_port}).encode(), js)
            if path.startswith('/api/preview/'):
                topic = path[len('/api/preview/'):]
                q = urllib.parse.parse_qs(self.path.partition('?')[2])
                params = {k: v[0][:80] for k, v in q.items() if v}
                src = next((x for x in hub.sources() if x['topic'] == topic.partition('/')[0]), None)
                if src is None:
                    return self.reply(404, b'{}', js)
                if not params and not src['safe']:
                    return self.reply(200, json.dumps({'ok': False, 'error': 'Give params and press Load (this source is a paid or rate-limited call).'}).encode(), js)
                code, body = hub.get(topic, params, 'ingress page', count=False)
                text = json.dumps(dict(body, status=code), default=str)
                if len(text) > 20000:
                    text = json.dumps({'ok': body.get('ok'), 'status': code, 'truncated': True, 'text': text[:20000]})
                return self.reply(200, text.encode(), js)
            if path == '/api/property':
                return self.reply(200, json.dumps(hub.property.view(hub.clock())).encode(), js)
            if path == '/api/health':
                return self.reply(200, json.dumps(hub.health.summary()).encode(), js)
            if path == '/api/costs':
                code, body = hub.get('costs', {'days': '30'}, 'ingress page', count=False)
                return self.reply(200, json.dumps(dict(body, status=code), default=str).encode(), js)
            if path == '/api/today':
                data = hub.card()
                return self.reply(404, b'', js) if data is None else self.reply(200, json.dumps(data).encode(), js)
            if path == '/ui.json':
                return self.reply(200, json.dumps({k: INFO.get(k) for k in ('title', 'purpose', 'description', 'navigation', 'access')}).encode(), js)
            name = ASSETS.get(path)
            if not name:
                return self.send_error(404)
            try:
                body = (ROOT / name).read_bytes()
            except OSError:
                return self.send_error(404)
            self.reply(200, body, TYPES[Path(name).suffix])

        def do_POST(self):
            if self.client_address[0] != PEER:
                return self.send_error(403)
            js = 'application/json; charset=utf-8'
            path = self.path.split('?', 1)[0]
            if not (self.headers.get('Content-Type') or '').lower().startswith('application/json'):
                return self.reply(415, json.dumps({'ok': False, 'error': 'Send JSON.'}).encode(), js)
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= 4096:
                return self.reply(413, json.dumps({'ok': False, 'error': 'Request too large.'}).encode(), js)
            try:
                body = json.loads(self.rfile.read(n) or b'{}')
            except ValueError:
                return self.reply(400, json.dumps({'ok': False, 'error': 'Not valid JSON.'}).encode(), js)
            ps = hub.property
            try:
                if path == '/api/property/search':
                    ps.save_search(body)
                elif path == '/api/property/reset':
                    ps.reset_search()
                elif path == '/api/property/pause':
                    if not isinstance(body, dict) or not isinstance(body.get('paused'), bool):
                        raise ValueError('Send paused as true or false.')
                    ps.set_paused(body['paused'])
                elif path == '/api/property/refresh':
                    if not ps.configured():
                        raise ValueError('The property search is not set up.')
                    try:
                        ps.search(hub.clock())          # the one place the page may spend upstream calls: only when the kept answer is older than the cache time
                    except LookupError as e:
                        hub.property_changed()
                        return self.reply(200, json.dumps({'ok': False, 'error': str(e)}).encode(), js)
                else:
                    return self.send_error(404)
            except ValueError as e:
                return self.reply(400, json.dumps({'ok': False, 'error': str(e)}).encode(), js)
            hub.property_changed()
            self.reply(200, json.dumps({'ok': True}).encode(), js)

        def log_message(self, *a):
            pass
    return ThreadingHTTPServer(('0.0.0.0', port), Handler)

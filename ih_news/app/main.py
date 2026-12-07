"""ih_news: UK headlines with Kindle pictures. Token API on IHN_PORT, ingress page on IHN_UI_PORT."""
import hmac, json, logging, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ihlib import db as ihdb
import engine as E

DATA = os.environ.get('IHN_DATA', '/data')
PORT = int(os.environ.get('IHN_PORT', '8860'))
UI_PORT = int(os.environ.get('IHN_UI_PORT', '8861'))
INGRESS_PEER = '172.30.32.2'
UI_ROOT = Path(HERE) / 'ui'
ASSETS = {'/': 'index.html', '/index.html': 'index.html', '/ui.css': 'ui.css', '/ui.js': 'ui.js', '/ih-ui.css': 'ih-ui.css',
          '/ih-ui.js': 'ih-ui.js', '/ih-patterns.css': 'ih-patterns.css', '/ui.json': 'ui.json'}
MAX_BODY = 16384
IMAGE_PATH_PARTS = 2


def load_options(path=None):
    try:
        with open(path or os.path.join(DATA, 'options.json')) as f:
            o = json.load(f)
    except (OSError, ValueError):
        o = {}
    return o if isinstance(o, dict) else {}


def clamp(o, key, default, lo, hi):
    try:
        return max(lo, min(hi, int(o.get(key, default))))
    except (TypeError, ValueError):
        return default


def clean_options(o):
    s = lambda k, d='': o[k].strip() if isinstance(o.get(k), str) else d
    return {'mode': 'live' if o.get('mode') == 'live' else 'dry', 'api_token': s('api_token'), 'interval_min': clamp(o, 'interval_min', 15, 5, 240),
            'primary_url': s('primary_url', 'https://feeds.bbci.co.uk/news/uk/rss.xml'), 'fallback_url': s('fallback_url', 'https://www.theguardian.com/uk/rss'),
            'image_width': clamp(o, 'image_width', 600, 100, 1200), 'image_height': clamp(o, 'image_height', 400, 80, 1600),
            'keep_days': clamp(o, 'keep_days', 7, 1, 60), 'max_stories': clamp(o, 'max_stories', 60, 10, 300),
            'fetch_articles': o.get('fetch_articles') is not False, 'max_article_chars': clamp(o, 'max_article_chars', 20000, 500, 100000),
            'data_url': s('data_url'), 'data_token': s('data_token')}


class Reader:
    """Runs database calls on a small fixed pool of long-lived threads, so request threads never leave open connections behind."""
    def __init__(self, workers=2):
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='news-db')

    def run(self, fn, *a):
        return self.pool.submit(fn, *a).result(timeout=20)


class Base(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype='application/json'):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(b)

    def _json_body(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > MAX_BODY:
            return {}
        try:
            d = json.loads(self.rfile.read(n))
        except ValueError:
            return {}
        return d if isinstance(d, dict) else {}

    def log_message(self, *a):
        pass


def route(eng, rd, method, path, query, body):
    """Shared by the token API and the page. -> (status, payload, content type). Paths: /stories /story/<id> /unseen_count /image/<id>.png /seen /status."""
    if method == 'GET':
        if path == '/stories':
            q = parse_qs(query)
            try:
                limit = int((q.get('limit') or ['30'])[0])
            except ValueError:
                limit = 30
            unseen = (q.get('unseen') or ['0'])[0] in ('1', 'true')
            return 200, {'stories': rd.run(eng.stories, unseen, limit), 'unseen': rd.run(eng.unseen_count)}, 'application/json'
        if path.startswith('/story/'):
            sid = path[len('/story/'):]
            st = rd.run(eng.story, int(sid)) if sid.isdigit() and len(sid) < 10 else None
            return (200, st, 'application/json') if st else (404, {'error': 'no such story'}, 'application/json')
        if path == '/unseen_count':
            return 200, {'unseen': rd.run(eng.unseen_count)}, 'application/json'
        if path == '/status':
            return 200, {'version': E.VERSION, 'mode': 'live' if eng.live else 'dry', 'last': eng.last, 'unseen': rd.run(eng.unseen_count)}, 'application/json'
        if path.startswith('/image/') and path.endswith('.png'):
            sid = path[len('/image/'):-4]
            png = rd.run(eng.image, int(sid)) if sid.isdigit() and len(sid) < 10 else None
            return (200, png, 'image/png') if png else (404, {'error': 'no image'}, 'application/json')
    if method == 'POST' and path == '/seen':
        ids = body.get('ids')
        if ids is None and body.get('all') is True:
            return 200, {'changed': rd.run(eng.mark_seen, None)}, 'application/json'
        if isinstance(ids, list) and len(ids) <= 500 and all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            return 200, {'changed': rd.run(eng.mark_seen, ids)}, 'application/json'
        return 400, {'error': 'send {"ids":[numbers]} or {"all":true}'}, 'application/json'
    return 404, {'error': 'not found'}, 'application/json'


def make_api_handler(eng, rd, token):
    class H(Base):
        def _auth(self):
            t, sent = token(), (self.headers.get('Authorization') or '')[7:]
            if not t or not hmac.compare_digest(sent.encode(), t.encode()):
                self._send(401, {'error': 'unauthorized'})
                return False
            return True

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == '/healthz':
                return self._send(200, b'ok', 'text/plain')
            if self._auth():
                self._reply(route(eng, rd, 'GET', u.path, u.query, None))

        def do_POST(self):
            u = urlparse(self.path)
            if self._auth():
                self._reply(route(eng, rd, 'POST', u.path, u.query, self._json_body()))

        def _reply(self, r):
            self._send(*r)
    return H


def make_ui_handler(eng, rd, peer=INGRESS_PEER):
    info = json.loads((UI_ROOT / 'ui.json').read_text())

    class H(Base):
        def _allowed(self):
            if self.client_address[0] != peer:
                self.send_error(403)
                return False
            return True

        def do_GET(self):
            if not self._allowed():
                return
            u = urlparse(self.path)
            if u.path.startswith('/api/'):
                return self._send(*route(eng, rd, 'GET', u.path[4:], u.query, None))
            if u.path == '/ui.json':
                return self._send(200, {k: info.get(k) for k in ('title', 'purpose', 'description', 'navigation', 'access')})
            name = ASSETS.get(u.path)
            try:
                body = (UI_ROOT / name).read_bytes() if name else None
            except OSError:
                body = None
            if body is None:
                return self.send_error(404)
            self._send(200, body, 'text/html; charset=utf-8' if name.endswith('.html') else 'text/css; charset=utf-8' if name.endswith('.css') else 'text/javascript; charset=utf-8')

        def do_POST(self):
            if not self._allowed():
                return
            u = urlparse(self.path)
            if not u.path.startswith('/api/'):
                return self.send_error(404)
            self._send(*route(eng, rd, 'POST', u.path[4:], u.query, self._json_body()))
    return H


def main():
    lg = logging.getLogger('ihn')
    lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__)
    sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S'))
    lg.addHandler(sh)
    opts = clean_options(load_options())
    d = ihdb.open(os.path.join(DATA, 'ih.db'), E.MIGRATIONS, snapshot_dir=os.path.join(DATA, 'backup'))
    eng = E.Engine(d, opts, log=lg.info)
    rd = Reader()
    lg.info('ih_news %s starting: %s', E.VERSION, 'LIVE: stores stories' if eng.live else 'DRY: fetches and processes only, stores nothing')

    def poller():
        last_snap = 0
        while True:
            try:
                eng.poll()
                if time.time() - last_snap > 86400 and eng.live:
                    ihdb.snapshot(os.path.join(DATA, 'ih.db'), os.path.join(DATA, 'backup'))
                    last_snap = time.time()
            except Exception as e:
                lg.info('poll crashed: %s', type(e).__name__)
            time.sleep(opts['interval_min'] * 60)
    threading.Thread(target=poller, name='news-poll', daemon=True).start()
    ui = ThreadingHTTPServer(('0.0.0.0', UI_PORT), make_ui_handler(eng, rd))
    ui.daemon_threads = True
    threading.Thread(target=ui.serve_forever, name='news-ui', daemon=True).start()
    api = ThreadingHTTPServer(('0.0.0.0', PORT), make_api_handler(eng, rd, lambda: opts['api_token']))
    api.daemon_threads = True
    api.serve_forever()


if __name__ == '__main__':
    main()

"""ih_where: read-only room finder. GET /where[?person=] on the API port (bearer token), ingress page on the UI port."""
import hmac, json, logging, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from ihlib import db as ihdb
from ihlib.ha import HA
import engine as E
import ui_server

DATA = os.environ.get('IHWH_DATA', '/data')
PORT = int(os.environ.get('IHWH_PORT', '8862'))
UI_PORT = int(os.environ.get('IHWH_UI_PORT', '8863'))


class Server(ThreadingHTTPServer):
    daemon_threads = True


def load_options():
    try:
        with open(os.path.join(DATA, 'options.json')) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def answer(eng, query):
    """-> (status, body). Pure on the engine's last result."""
    last = eng.last
    if not last:
        return 503, {'error': 'no result yet'}
    if eng.stale():
        return 503, {'error': 'location data is stale', 'last_update': last.get('at')}
    person = (parse_qs(query).get('person') or [''])[0].strip().lower()
    if not person:
        return 200, {k: last[k] for k in ('at', 'version', 'window_min', 'wifi_available', 'notes', 'unavailable_rooms', 'activity', 'presence', 'context', 'timeline', 'config_health', 'missed_sensors', 'unassigned', 'people')}
    if person not in last['people']:
        return 404, {'error': 'unknown person', 'people': list(last['people'])}
    return 200, last['people'][person]


def make_handler(eng, token):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype='application/json'):
            b = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            u = urlsplit(self.path)
            if u.path == '/healthz':
                return self._send(200, b'ok', 'text/plain')
            t = token()
            sent = (self.headers.get('Authorization') or '')[7:]
            if not t or not hmac.compare_digest(sent, t):
                return self._send(401, {'error': 'unauthorized'})
            if u.path == '/where':
                return self._send(*answer(eng, u.query))
            if u.path.startswith('/training/'):
                return self._send(*eng.training.get(u.path[len('/training/'):].strip('/'), parse_qs(u.query), eng.extra_for))
            self._send(404, {'error': 'not found'})

        def log_message(self, *a):
            pass
    return H


def main():
    lg = logging.getLogger('ihwh')
    lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__)
    sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S'))
    lg.addHandler(sh)
    opts = load_options()
    d = ihdb.open(os.path.join(DATA, 'ih.db'), E.MIGRATIONS, snapshot_dir=os.path.join(DATA, 'backup'))
    eng = E.Engine(d, HA(), opts, log=lg.info)
    lg.info('ih_where %s starting (read-only; answers only, no service calls)', E.VERSION)

    def ticker():
        last_snap = 0
        while True:
            try:
                out = eng.run_once()
                lg.info('run ok: %s', {p: (a['room'], a['confidence']) for p, a in out['people'].items()})
            except Exception as e:
                lg.info('run failed (%s)', type(e).__name__)
            if time.time() - last_snap > 86400:
                try:
                    ihdb.snapshot(os.path.join(DATA, 'ih.db'), os.path.join(DATA, 'backup'))
                    last_snap = time.time()
                except Exception as e:
                    lg.info('snapshot failed (%s)', type(e).__name__)
            time.sleep(max(10, int(opts.get('interval_s', 30))))
    threading.Thread(target=ticker, daemon=True).start()
    threading.Thread(target=eng.training.run_logger, daemon=True).start()
    threading.Thread(target=ui_server.make_server(eng, E.VERSION, UI_PORT).serve_forever, daemon=True).start()
    Server(('0.0.0.0', PORT), make_handler(eng, lambda: opts.get('api_token', ''))).serve_forever()


if __name__ == '__main__':
    main()

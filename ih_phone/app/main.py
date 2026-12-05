"""ih_phone: read-only phone/health copy. GET /phone/<person>/latest|history with that person's bearer token."""
import json, logging, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ihlib import db as ihdb
from ihlib.ha import HA
import engine as E

DATA = os.environ.get('IHPH_DATA', '/data')
PORT = int(os.environ.get('IHPH_PORT', '8864'))


class Server(ThreadingHTTPServer):
    daemon_threads = True


def load_options():
    try:
        with open(os.path.join(DATA, 'options.json')) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def make_handler(eng):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype='application/json'):
            b = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path == '/healthz':
                return self._send(200, b'ok', 'text/plain')
            tok = (self.headers.get('Authorization') or '')[7:]
            self._send(*eng.serve(tok, self.path))

        def log_message(self, *a):
            pass
    return H


def main():
    lg = logging.getLogger('ihph')
    lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__)
    sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S'))
    lg.addHandler(sh)
    opts = load_options()
    d = ihdb.open(os.path.join(DATA, 'ih.db'), E.MIGRATIONS, snapshot_dir=os.path.join(DATA, 'backup'))
    eng = E.Engine(d, HA(), opts)
    lg.info('ih_phone %s starting (read-only; people with data: %s; enabled: %s)', E.VERSION, sorted(eng.owners), sorted(eng.enabled))

    def ticker():
        last_snap = 0
        while True:
            try:
                lg.info('collected %d samples', eng.collect())
            except Exception as e:
                lg.info('collect failed (%s)', type(e).__name__)
            if time.time() - last_snap > 86400:
                try:
                    ihdb.snapshot(os.path.join(DATA, 'ih.db'), os.path.join(DATA, 'backup'))
                    last_snap = time.time()
                except Exception as e:
                    lg.info('snapshot failed (%s)', type(e).__name__)
            time.sleep(max(60, int(opts.get('interval_s', 900))))
    threading.Thread(target=ticker, daemon=True).start()
    Server(('0.0.0.0', PORT), make_handler(eng)).serve_forever()


if __name__ == '__main__':
    main()

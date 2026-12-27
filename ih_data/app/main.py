"""ih_data: the Data hub. Read-only: GET /data, GET /data/<topic> on the API port (per-client bearer tokens); ingress page on the UI port."""
import json, logging, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from ihlib import db as ihdb
from ihlib import log as ihlog
from ihlib.ha import HA
import hub as H
import ui_server

VERSION = '0.20.0'
DATA = os.environ.get('IHDATA_DATA', '/data')
PORT = int(os.environ.get('IHDATA_PORT', '8870'))
UI_PORT = int(os.environ.get('IHDATA_UI_PORT', '8871'))


class Server(ThreadingHTTPServer):
    daemon_threads = True


def load_options():
    try:
        with open(os.path.join(DATA, 'options.json')) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def make_handler(hub):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype='application/json'):
            b = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(b)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            u = urlsplit(self.path)
            if u.path == '/healthz':
                return self._send(200, b'ok', 'text/plain')
            if u.path == '/status':
                return self._send(200, {'version': VERSION, 'topics': [t['topic'] for t in hub.topics()], 'clients': len(hub.clients)})
            if not hub.clients:
                return self._send(404, b'not found\n', 'text/plain')     # no client tokens configured: the data API is off
            client = hub.who(self.headers.get('Authorization'))
            if client is None:
                return self._send(401, {'ok': False, 'error': 'unauthorised'})
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == '/health':
                return self._send(200, hub.health_for(client))     # every topic: last good time, age, stale flag, last error type (no secrets)
            if u.path in ('/data', '/data/'):
                return self._send(200, {'ok': True, 'topics': hub.topics(client)})
            if u.path.rstrip('/') == '/data/bus/windows':
                code, body = hub.bus_windows(client)
                return self._send(code, body)
            if u.path.startswith('/data/'):
                topic = u.path[6:].strip('/')
                code, body = hub.get(topic, q, client)
                if q.get('format') == 'text' and code == 200:
                    return self._send(200, hub.text(topic, body).encode(), 'text/plain; charset=utf-8')
                return self._send(code, body)
            self._send(404, {'ok': False, 'error': 'not found'})

        def _write(self, method):
            u = urlsplit(self.path)
            if not hub.clients:
                return self._send(404, b'not found\n', 'text/plain')
            client = hub.who(self.headers.get('Authorization'))
            if client is None:
                return self._send(401, {'ok': False, 'error': 'unauthorised'})
            if u.path.rstrip('/') != '/data/bus/windows':
                return self._send(404, {'ok': False, 'error': 'not found'})
            if method == 'DELETE':
                return self._send(*hub.delete_bus_windows(client))
            try:
                n = int(self.headers.get('Content-Length') or 0)
                if not 0 < n <= 16384:
                    raise ValueError
                payload = json.loads(self.rfile.read(n))
            except ValueError:
                return self._send(400, {'ok': False, 'error': 'send a JSON body {"windows": [...]}', 'bad': []})
            return self._send(*hub.put_bus_windows(client, payload))

        def do_PUT(self):
            self._write('PUT')

        def do_DELETE(self):
            self._write('DELETE')

        def log_message(self, *a):
            pass
    return Handler


def main():
    lg = logging.getLogger('ihdata')
    lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__)
    sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S'))
    lg.addHandler(sh)
    opts = load_options()
    d = ihdb.open(os.path.join(DATA, 'ih.db'), H.MIGRATIONS, snapshot_dir=os.path.join(DATA, 'backup'))
    hub = H.Hub(d, HA(), opts, log=lg.info, rail_db=os.path.join(DATA, 'rail.sqlite'), showtimes_cache=os.path.join(DATA, 'showtimes.json'),
                 places_cache=os.path.join(DATA, 'places.json'), lookup_cache=os.path.join(DATA, 'lookup.json'),
                 metoffice_path=os.path.join(DATA, 'metoffice_shadow.json'), streaming_cache=os.path.join(DATA, 'streaming.json'), apple_music_cache=os.path.join(DATA, 'apple_music.json'), property_cache=os.path.join(DATA, 'property_search.json'),
                 bus_times_path=os.path.join(DATA, 'bus_times.sqlite'))
    ihlog.startup(lg.info, 'ih_data', VERSION, data=DATA, db=os.path.join(DATA, 'ih.db'), clients=len(hub.clients), topics=','.join(t['topic'] for t in hub.topics()))

    def nightly():
        while True:
            try:
                ihdb.snapshot(os.path.join(DATA, 'ih.db'), os.path.join(DATA, 'backup'))
            except Exception as e:
                ihlog.report(lg.info, 'snapshot', e)
            time.sleep(86400)
    threading.Thread(target=nightly, daemon=True).start()

    def collect_costs():
        while True:     # reads the cost sensors (read only) and keeps the day's row; the sensors reset every day
            try:
                hub.costs.collect(hub.ha)
                hub.health.ok('costs')
            except Exception as e:
                hub.health.error('costs', e)
                ihlog.report(lg.info, 'costs collect', e)
            time.sleep(900)
    threading.Thread(target=collect_costs, daemon=True).start()

    def fetch_bus_times():
        while True:     # night hours only, about weekly (bus_times.due); a failure waits for the next night
            try:
                if hub.bus_times.due():
                    lg.info('bus timetables rebuilt: %d trips near home', hub.bus_times.refresh())
                    hub.health.ok('bus_times')
            except Exception as e:
                hub.health.error('bus_times', e)
                ihlog.report(lg.info, 'bus timetables', e)
            time.sleep(900)
    threading.Thread(target=fetch_bus_times, daemon=True).start()

    def watch_stale():
        while True:     # quiet stale alerts: does nothing unless stale_alerts is on and the bot token and channel are set
            time.sleep(600)
            try:
                for t in hub.health.check_alerts():
                    lg.info('stale alert sent for %s', t)
            except Exception as e:
                ihlog.report(lg.info, 'stale check', e)
    threading.Thread(target=watch_stale, daemon=True).start()
    threading.Thread(target=ui_server.make_server(hub, VERSION, UI_PORT, PORT).serve_forever, daemon=True).start()
    Server(('0.0.0.0', PORT), make_handler(hub)).serve_forever()


if __name__ == '__main__':
    main()

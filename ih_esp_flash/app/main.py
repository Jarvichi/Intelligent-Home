"""ih_esp_flash: flash ESP boards over USB with esptool. Two ports:
  API port  (8890): /healthz open; /api/* needs the bearer api_token.
  UI port   (8891): the ingress page and the same /api/*, only for the Supervisor ingress peer.
Flashing stays off unless the option `flashing_enabled` is true AND the Supervisor maps a USB device."""
import hmac
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import flasher
from ihlib import log as ihlog
from service import Service

VERSION = '0.1.0'
HERE = Path(__file__).resolve().parent
UI = HERE / 'ui'
PEER = os.environ.get('IH_UI_PEER', '172.30.32.2')
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.json': 'application/json'}
ASSETS = {'/': 'index.html', '/index.html': 'index.html', '/ui.js': 'ui.js', '/ui.css': 'ui.css', '/ih-ui.js': 'ih-ui.js',
          '/ih-ui.css': 'ih-ui.css', '/ih-patterns.css': 'ih-patterns.css'}
MAX_JSON = 20000


def make_handler(svc, token, ui_mode):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, obj, typ='application/json; charset=utf-8'):
            body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Type', typ)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            if ui_mode:
                return not PEER or self.client_address[0] == PEER
            got = self.headers.get('Authorization', '')
            return bool(token) and hmac.compare_digest(got, 'Bearer ' + token)

        def body_json(self):
            n = int(self.headers.get('Content-Length') or 0)
            if n > MAX_JSON:
                raise flasher.Refused('Request too large.')
            return json.loads(self.rfile.read(n) or b'{}')

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == '/healthz':
                return self.reply(200, b'ok', 'text/plain; charset=utf-8')
            if not self.allowed():
                return self.reply(403, {'error': 'not allowed'})
            if u.path == '/api/state':
                return self.reply(200, svc.state())
            if u.path == '/api/job':
                since = int((parse_qs(u.query).get('since') or ['0'])[0])
                j = svc.job
                return self.reply(200, {'id': j['id'], 'running': j['running'], 'status': j['status'], 'message': j['message'],
                                        'lines': svc.job_lines(since), 'next': since + len(svc.job_lines(since))})
            if u.path == '/api/flash_log':
                text = svc.flash_log(int((parse_qs(u.query).get('id') or ['0'])[0]))
                return self.reply(200, {'log': text}) if text is not None else self.reply(404, {'error': 'no such flash'})
            if ui_mode and u.path in ASSETS:
                f = UI / ASSETS[u.path]
                if f.is_file():
                    return self.reply(200, f.read_bytes(), TYPES[f.suffix])
            self.reply(404, {'error': 'not found'})

        def do_POST(self):
            if not self.allowed():
                return self.reply(403, {'error': 'not allowed'})
            u = urlparse(self.path)
            try:
                if u.path == '/api/firmware':
                    q = {k: v[0] for k, v in parse_qs(u.query).items()}
                    n = int(self.headers.get('Content-Length') or 0)
                    if n > flasher.MAX_FIRMWARE_BYTES:
                        raise flasher.Refused('The file is larger than 16 MB.')
                    sha = svc.add_firmware(q.get('name', ''), self.rfile.read(n), q.get('keeps_ble') == '1', q.get('note', ''))
                    return self.reply(200, {'ok': True, 'sha256': sha})
                b = self.body_json()
                if u.path == '/api/boards':
                    svc.save_board(b.get('name', ''), b.get('chip', ''), b.get('notes', ''))
                elif u.path == '/api/boards/delete':
                    svc.delete_board(b.get('id'))
                elif u.path == '/api/firmware/delete':
                    svc.delete_firmware(b.get('id'))
                elif u.path == '/api/firmware/ble':
                    svc.set_ble(b.get('id'), bool(b.get('keeps_ble')))
                elif u.path == '/api/check':
                    return self.reply(200, svc.check_chip(b.get('board'), b.get('port', '')))
                elif u.path == '/api/flash':
                    fid = svc.start_flash(b.get('board'), b.get('firmware'), b.get('port', ''), b.get('offset') or flasher.DEFAULT_OFFSET,
                                          bool(b.get('erase')), b.get('confirm', ''), bool(b.get('ack_no_ble')), bool(b.get('skip_backup')))
                    return self.reply(200, {'ok': True, 'flash_id': fid})
                else:
                    return self.reply(404, {'error': 'not found'})
                self.reply(200, {'ok': True})
            except flasher.Refused as e:
                self.reply(409, {'error': str(e)})
            except (ValueError, KeyError, TypeError) as e:
                self.reply(400, {'error': 'bad request: %s' % type(e).__name__})
            except Exception as e:
                ihlog.report(print, 'request', e)
                self.reply(500, {'error': 'internal error'})

        def log_message(self, *args):
            pass
    return Handler


def serve(svc, token, port, ui_mode):
    srv = ThreadingHTTPServer(('0.0.0.0', port), make_handler(svc, token, ui_mode))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    data = os.environ.get('IHESP_DATA', '/data')
    opts = {}
    try:
        opts = json.loads(Path(data, 'options.json').read_text())
    except (OSError, ValueError):
        pass
    svc = Service(data, bool(opts.get('flashing_enabled', False)), backup_mb=opts.get('backup_size_mb', 4))
    token = opts.get('api_token', '')
    ihlog.startup(lambda s: print(s, flush=True), 'ih_esp_flash', VERSION, data=data, db=os.path.join(data, 'ih.db'), flashing=svc.enabled)
    serve(svc, token, int(os.environ.get('IHESP_PORT', '8890')), False)
    srv = serve(svc, token, int(os.environ.get('IHESP_UI_PORT', '8891')), True)
    threading.Event().wait()


if __name__ == '__main__':
    sys.exit(main())

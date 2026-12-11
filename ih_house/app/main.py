"""ih_house: PROTOTYPE read-mostly house page (Status, Heating, Where, Batteries). Health on IHH_PORT, ingress page on IHH_UI_PORT."""
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import ui_server


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.path.split('?', 1)[0] == '/healthz'
        body = b'ok' if ok else b'not found'
        self.send_response(200 if ok else 404)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    threading.Thread(target=ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('IHH_PORT', '8880'))), Health).serve_forever, daemon=True).start()
    ui_server.make_server(int(os.environ.get('IHH_UI_PORT', '8881'))).serve_forever()

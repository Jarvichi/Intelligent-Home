"""Private Shopping API and Supervisor-only ingress. No list writes by default."""
import hmac
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse
import brokerlookup
import ha_client
import cooking_client
import groceries_client
import layouts
import list_bridge
import meal_merge
import receipts
import ticklog
import service

PEER = '172.30.32.2'
MAX_BODY = 512 * 1024
UI = Path(__file__).parent / 'ui'
ASSETS = {'/':('index.html','text/html; charset=utf-8'),
          '/ih-ui.css':('ih-ui.css','text/css; charset=utf-8'),
          '/ih-ui.js':('ih-ui.js','text/javascript; charset=utf-8'),
          '/ui.css':('ui.css','text/css; charset=utf-8'),
          '/ui.js':('ui.js','text/javascript; charset=utf-8'),
          '/ui.json':('ui.json','application/json'),
          '/sort.js':('../sort.js','text/javascript; charset=utf-8')}


def make_handler(app, token, ingress=False, peer=PEER):
    class Handler(BaseHTTPRequestHandler):
        def send_json(self, status, obj):
            raw = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def run(self, method):
            path = urlparse(self.path).path
            if ingress:
                if self.client_address[0] != peer:
                    return self.send_json(403, {'error':'Forbidden.'})
                if method == 'GET' and path in ASSETS:
                    name, content_type = ASSETS[path]
                    try:
                        raw = (UI / name).read_bytes()
                    except OSError:
                        return self.send_json(404, {'error':'Not found.'})
                    self.send_response(200)
                    self.send_header('Content-Type', content_type)
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('X-Content-Type-Options', 'nosniff')
                    self.send_header('Content-Length', str(len(raw)))
                    self.end_headers()
                    return self.wfile.write(raw)
                if not path.startswith('/api/'):
                    return self.send_json(404, {'error':'Not found.'})
                path = path[4:]
            elif path != '/healthz':
                expected = 'Bearer ' + token
                if not token or not hmac.compare_digest(self.headers.get('Authorization', ''), expected):
                    return self.send_json(401, {'error':'Unauthorised.'})
            body = None
            if method in ('POST','PUT'):
                try:
                    if self.headers.get('Content-Type','').split(';',1)[0].strip().lower() != 'application/json':
                        raise ValueError()
                    length = int(self.headers.get('Content-Length','0'))
                    if not 0 < length <= MAX_BODY:
                        raise ValueError()
                    body = json.loads(self.rfile.read(length))
                except (ValueError, UnicodeDecodeError):
                    return self.send_json(400, {'error':'Invalid request.'})
            return self.send_json(*app.route(method, path, body))

        def do_GET(self): self.run('GET')
        def do_POST(self): self.run('POST')
        def do_PUT(self): self.run('PUT')
        def log_message(self, *args): pass
    return Handler


def peer_clients(opts, link):
    """The Cooking, Groceries and ledger clients. Each asks `link` for the address and token when it is used."""
    cooking = cooking_client.Cooking(opts.get('cooking_url') or '', opts.get('cooking_api_token') or '', resolve=lambda: link.pair('cooking'))
    groceries = groceries_client.Groceries(opts.get('groceries_url') or '', resolve=lambda: link.pair('groceries'))
    ledger = receipts.Ledger(opts.get('groceries_url'), opts.get('groceries_api_token'), resolve=lambda: link.pair('groceries'))
    return cooking, groceries, ledger


def main():
    data = os.environ.get('IHA_DATA', '/data')
    try:
        with open(os.path.join(data,'options.json')) as source:
            opts = json.load(source)
    except (OSError, ValueError):
        opts = {}
    token = opts.get('api_token') or ''
    entity = opts.get('shopping_list_entity') or 'todo.shopping_list'
    shopping = list_bridge.ShoppingList(ha_client.HA(os.environ.get('SUPERVISOR_TOKEN','')), entity)
    cooking, groceries, ledger = peer_clients(opts, brokerlookup.Lookup(opts, lambda line: print(line, flush=True)))
    meals = meal_merge.MealShopping(cooking, shopping)
    receipt = receipts.Receipts(shopping, ledger, opts.get('shop_log_path') or '')
    log = None
    if os.environ.get('SUPERVISOR_TOKEN') and opts.get('tick_log_enabled'):
        log = ticklog.TickLog(shopping, os.path.join(data,'tick_log'), layouts.connect(os.path.join(data,'shopping.db')), opts.get('aisles_path') or '')
        threading.Thread(target=log.run, daemon=True).start()
    def app():
        return service.App(layouts.connect(os.path.join(data,'shopping.db')), shopping, opts.get('list_writes_enabled'), meals, groceries, receipt, log)
    ingress = HTTPServer(('0.0.0.0',8826),make_handler(app(), token, ingress=True))
    threading.Thread(target=ingress.serve_forever,daemon=True).start()
    HTTPServer(('0.0.0.0',8804),make_handler(app(), token)).serve_forever()


if __name__ == '__main__': main()

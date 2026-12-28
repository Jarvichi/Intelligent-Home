"""Intelligent Home - AI Layer (ih_ai_layer): HTTP front for ailayer.Layer. Not connected to Discord or any chat."""
import json, logging, os, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ailayer, job_history, trust_store
import brokerlookup
from providers import art

PORT = 8801
MAX_BODY = 512 * 1024   # room for a prompt of providers.base.MAX_IN characters with every one JSON-escaped (6 bytes each)
MAX_BODY_INGEST = 1500000  # /jobs/ingest: one record, or a one-off import of the old audit log
MAX_BODY_IMAGE = 1600000   # /request only: room for one base64 picture (capability 'vision')


def make_handler(layer):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ct='application/json'):
            body = json.dumps(body).encode() if isinstance(body, (dict, list)) else body if isinstance(body, bytes) else body.encode()
            self.send_response(code); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(body)

        def _authed(self):
            if layer.auth_ok(self.headers.get('Authorization')):
                return True
            self._send(401, {'ok': False, 'error': 'unauthorized'})
            return False

        def do_GET(self):
            p = self.path.split('?')[0]
            if p == '/healthz':
                self._send(200, 'ok', 'text/plain')
            elif p == '/usage':
                if self._authed():
                    q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                    try:
                        since = float(q.get('since', ['0'])[0])
                    except ValueError:
                        since = 0.0
                    self._send(200, {'ok': True, 'lines': layer.usage_lines(since)})
            elif p in ('/status', '/agents'):
                if self._authed():
                    self._send(200, layer.status() if p == '/status' else {'agents': layer.agents_view()})
            else:
                self.send_error(404)

        def do_POST(self):
            p = self.path.split('?')[0]
            n = int(self.headers.get('Content-Length') or 0)
            if p not in ('/request', '/feedback', '/register', '/jobs/ingest', '/trust', '/ask_many', '/image'):
                self.send_error(404); return
            if n > (MAX_BODY_IMAGE if p == '/request' else MAX_BODY_INGEST if p == '/jobs/ingest' else MAX_BODY):
                self.send_error(413); return
            raw = self.rfile.read(n)
            if p == '/register':
                code, r = layer.register(raw, self.headers.get(ailayer.jobs_link.HEADER)); self._send(code, r); return
            scope = layer.auth_scope(self.headers.get('Authorization'))
            if not scope:
                self._send(401, {'ok': False, 'error': 'unauthorized'}); return
            if p == '/jobs/ingest':
                # Job history is private: admin token only, stored in this add-on's own data folder, never in status or usage.
                if scope != 'admin':
                    self._send(403, {'ok': False, 'error': 'forbidden'}); return
                try:
                    obj = json.loads(raw)
                    if not isinstance(obj, dict):
                        raise ValueError
                except ValueError:
                    self._send(400, {'ok': False, 'error': 'bad json'}); return
                store = job_history.Store(layer.data)
                if isinstance(obj.get('audit_events'), list):
                    self._send(200, {'ok': True, 'imported': job_history.import_audit(store, obj['audit_events'], obj.get('notes'))}); return
                ok = store.ingest(obj)
                self._send(200 if ok else 400, {'ok': ok}); return
            if p == '/trust':
                # Monthly trust test summary pushed by Jobs: admin token only, fixed fields only, own file in the data folder.
                if scope != 'admin':
                    self._send(403, {'ok': False, 'error': 'forbidden'}); return
                try:
                    obj = json.loads(raw)
                except ValueError:
                    self._send(400, {'ok': False, 'error': 'bad json'}); return
                ok, why = trust_store.ingest(layer.data, obj)
                self._send(200 if ok else 400, {'ok': ok, 'note': why} if ok else {'ok': False, 'error': why}); return
            if scope in ('games_art', 'assistant_facts') and p != '/request':
                self._send(403, {'ok': False, 'error': 'forbidden'}); return
            if layer.stopped():
                self._send(503, {'ok': False, 'error': 'stopped (kill switch)'}); return
            if not layer.rate_ok():
                self._send(429, {'ok': False, 'error': 'rate limit'}); return
            try:
                obj = json.loads(raw)
                if not isinstance(obj, dict):
                    raise ValueError
            except ValueError:
                self._send(400, {'ok': False, 'error': 'bad json'}); return
            if scope == 'games_art':
                if obj.get('capability') != 'game_art_search' or obj.get('model'):
                    self._send(403, {'ok': False, 'error': 'forbidden'}); return
                obj['caller'] = 'ih_games'
                obj['context'] = dict(art.clean_context(obj.get('context')), caller='ih_games')      # only plain title/platform/domains pass through
            if scope == 'assistant_facts':
                # Assistants may only ask for current facts; the text is cut to 120 characters and the caller is fixed.
                if obj.get('capability') != 'current_facts' or obj.get('model'):
                    self._send(403, {'ok': False, 'error': 'forbidden'}); return
                obj = {'capability': 'current_facts', 'text': str(obj.get('text') or '')[:120], 'caller': 'ih_assistant'}
            if p == '/image':
                code, r = layer.image(obj)
                if r.get('data'):
                    self._send(code, r['data'], r['content_type']); return
                self._send(code, r); return
            code, r = layer.request(obj) if p == '/request' else layer.ask_many(obj) if p == '/ask_many' else layer.feedback(obj)
            self._send(code, r)

        def log_message(self, *a):
            pass
    return H


def apply_hub(layer, opts):
    """Give the IH Data hub client (one object shared by the providers) the address and token now in opts."""
    for p in layer.providers.values():
        if p.hub is not None:
            p.hub.url, p.hub.token = str(opts.get('data_url') or '').rstrip('/'), str(opts.get('data_token') or '')


def follow_broker(layer, opts, link, every=60):
    while True:
        time.sleep(every)
        link.refresh()
        apply_hub(layer, opts)


def main():
    lg = logging.getLogger('ih_ai_layer'); lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__); sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S')); lg.addHandler(sh)
    opts = ailayer.load_options(os.environ.get('IHA_OPTIONS', '/data/options.json'))
    link = brokerlookup.Lookup(opts, lg.info)
    link.refresh()      # updates opts in place: broker first, own options as fallback
    layer = ailayer.Layer(opts, data=os.environ.get('IHA_DATA', '/data'), log=lg.info)
    lg.info('ih_ai_layer %s starting: %s; api %s; agent link %s; payload logging %s', ailayer.VERSION, 'SHADOW (agents not called)' if opts['shadow'] else 'LIVE',
            'on' if opts['api_token'] else 'OFF (no api_token: everything refused)', 'on' if opts['register_key'] else 'OFF (no register_key)', 'ON' if opts['log_payloads'] else 'off')
    for n, p in sorted(layer.providers.items()):
        lg.info('provider %s %s: %s; model %s; cap %d/day', n, p.VERSION, 'configured' if p.configured() else 'NOT configured (no key)', p.opts['model'] if p.HAS_MODELS else '-', p.opts['daily_cap'])
    threading.Thread(target=layer.store.upkeep_forever, daemon=True).start()
    threading.Thread(target=follow_broker, args=(layer, opts, link), daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0', PORT), make_handler(layer)).serve_forever()


if __name__ == '__main__':
    main()

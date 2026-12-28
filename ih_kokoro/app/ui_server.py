"""Ingress page for Kokoro: status, voices and a browser-only "Try it" box.
Standard library only. Only the Supervisor ingress gateway may connect. The Try-it audio goes back to the
browser as a WAV file: it is never sent to a speaker. Text is never logged."""
import io
import json
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

INGRESS_PEER = '172.30.32.2'
UI_ROOT = Path(__file__).parent / 'ui'
MAX_BODY = 4096
TRY_MAX_CHARS = 200
TRY_GAP_S = 5.0
ASSETS = {'/': ('index.html', 'text/html; charset=utf-8'),
          '/ui.json': ('ui.json', 'application/json'),
          '/ih-ui.css': ('ih-ui.css', 'text/css; charset=utf-8'),
          '/ih-ui.js': ('ih-ui.js', 'text/javascript; charset=utf-8'),
          '/ih-elements.js': ('ih-elements.js', 'text/javascript; charset=utf-8'),
          '/ih-elements.css': ('ih-elements.css', 'text/css; charset=utf-8'),
          '/ui.css': ('ui.css', 'text/css; charset=utf-8'),
          '/ui.js': ('ui.js', 'text/javascript; charset=utf-8')}


class Stats:
    """What the page shows. The Wyoming handler records each request; everything is guarded by one lock."""

    def __init__(self):
        self._lock = threading.Lock()
        self.started = time.time()
        self.model_loaded = False
        self.requests = 0
        self.last_request = None
        self.last_voice = None
        self.tries = 0

    def loaded(self):
        with self._lock:
            self.model_loaded = True

    def record(self, voice):
        with self._lock:
            self.requests += 1
            self.last_request = time.time()
            self.last_voice = voice

    def snapshot(self):
        with self._lock:
            return {'started': self.started, 'model_loaded': self.model_loaded, 'requests': self.requests,
                    'last_request': self.last_request, 'last_voice': self.last_voice, 'tries': self.tries}

    def count_try(self):
        with self._lock:
            self.tries += 1


def to_wav(pcm, rate):
    """16-bit mono PCM bytes -> a WAV file."""
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(pcm)
    return buf.getvalue()


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        import sys
        if isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError)):
            return      # the gateway closed an idle or finished connection
        super().handle_error(request, client_address)


def make_server(ctx, port=8099, peer=INGRESS_PEER, host='0.0.0.0', ui_root=UI_ROOT):
    """ctx: dict with version, stats (Stats), voices (dict name -> language, may be filled in later),
    default_voice, speed, wyoming_port, synth(text, voice) -> (pcm_bytes, rate), and optional try_gap."""
    gate = {'lock': threading.Lock(), 'last': None}
    gap = ctx.get('try_gap', TRY_GAP_S)

    def status():
        s = ctx['stats'].snapshot()
        voices = ctx['voices']
        return {'version': ctx['version'], 'model_loaded': s['model_loaded'],
                'voices': [{'name': n, 'language': voices[n]} for n in sorted(voices)],
                'default_voice': ctx['default_voice'], 'speed': ctx['speed'], 'wyoming_port': ctx['wyoming_port'],
                'requests': s['requests'], 'last_request': s['last_request'], 'last_voice': s['last_voice'],
                'tries': s['tries'], 'started': s['started'], 'now': time.time(),
                'try_max_chars': TRY_MAX_CHARS, 'try_gap_s': gap}

    class Handler(BaseHTTPRequestHandler):
        timeout = 60

        def output(self, code, data, content_type='application/json', extra=()):
            if not isinstance(data, bytes):
                data = json.dumps(data).encode()
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            for k, v in extra:
                self.send_header(k, v)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            if self.client_address[0] != peer:
                self.output(403, {'error': 'forbidden'})
                return False
            return True

        def do_GET(self):
            if not self.allowed():
                return
            path = urlparse(self.path).path
            if path == '/api/status':
                return self.output(200, status())
            if path == '/healthz':
                return self.output(200, {'ok': True})
            if path in ASSETS:
                name, ct = ASSETS[path]
                try:
                    return self.output(200, (ui_root / name).read_bytes(), ct)
                except OSError:
                    pass
            return self.output(404, {'error': 'not found'})

        def do_POST(self):
            if not self.allowed():
                return
            if urlparse(self.path).path != '/api/try':
                return self.output(404, {'error': 'not found'})
            try:
                if self.headers.get('Content-Type', '').split(';', 1)[0].strip().lower() != 'application/json':
                    raise ValueError('JSON required')
                n = int(self.headers.get('Content-Length', '0'))
                if not 1 <= n <= MAX_BODY:
                    raise ValueError('invalid body')
                b = json.loads(self.rfile.read(n))
                if not isinstance(b, dict):
                    raise ValueError('JSON object required')
                text, voice = b.get('text'), b.get('voice')
                if not isinstance(text, str) or not text.strip():
                    return self.output(400, {'error': 'Type a short phrase first.'})
                if len(text) > TRY_MAX_CHARS:
                    return self.output(400, {'error': 'Keep it to %d characters or fewer.' % TRY_MAX_CHARS})
                if not isinstance(voice, str) or voice not in ctx['voices']:
                    return self.output(400, {'error': 'Pick a voice from the list.'})
                if not ctx['stats'].snapshot()['model_loaded']:
                    return self.output(503, {'error': 'The model is still loading.'})
                with gate['lock']:
                    now = time.monotonic()
                    if gate['last'] is not None and now - gate['last'] < gap:
                        wait = max(1, int(gap - (now - gate['last']) + 0.999))
                        return self.output(429, {'error': 'One at a time: try again in %d s.' % wait}, extra=[('Retry-After', str(wait))])
                    gate['last'] = now
                pcm, rate = ctx['synth'](text.strip(), voice)
                ctx['stats'].count_try()
                return self.output(200, to_wav(pcm, rate), 'audio/wav')
            except (ValueError, TypeError):
                return self.output(400, {'error': 'Check the request.'})
            except Exception:
                return self.output(500, {'error': 'That did not work.'})

        def log_message(self, *args):
            pass
    return Server((host, port), Handler)

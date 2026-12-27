#!/usr/bin/env python3
"""ih_work 0.11.0: the work queue (stored in /data/ih.db, see workdb.py), the pace gate and the task view. See DOCS.md.
API (bearer api_token; an empty token refuses everything except /healthz):
  POST /enqueue {kind, ref, title, instruction, approved?, by?, priority? (high|normal|low)}   GET /list?status=a,b   GET /item/<id>
  POST /claim {consumer, lease_s?}   POST /heartbeat {id, consumer, lease_s?}   POST /complete {id, consumer, summary?}   POST /fail {id, consumer, error?}   POST /wait {id, consumer, kind, summary?}   POST /requeue {id}
  POST /cancel {id}   POST /retry {id}   GET /status
  POST /jobnotes {id, note?, flagged?, closed?}   GET /jobnotes/<job id>   (Agents dashboard: Andrew's note on an outside-AI job)
  POST /workers/status {worker, stage, title?, ref?, started_at?, detail?, progress?, updated_at?}   GET /workers   GET /log[?run=<run id>] (run and gate log, read only)
  GET /runs   POST /runs/settings {night?, day?}   POST /runs/start {pace_target, max_items|null, block_size?}   POST /runs/stop   GET /healthz (open)
Unknown fields are refused. Nothing secret is logged or returned. stdlib only."""
import hmac, json, logging, os, re, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import agents as AG
import gate as G
from service import Service, VERSION
from store import STATUSES, StoreError
from ihlib import log as ihlog

SECRETS = []   # option values to scrub from log lines (filled in main())

DATA = os.environ.get('IHW_DATA', '/data')
PORT = int(os.environ.get('IHW_PORT', '8802'))
MAX_BODY = 16384
HTTP = {'bad': 400, 'forbidden': 403, 'missing': 404, 'conflict': 409}
FIELDS = {   # POST path -> (allowed fields, required fields)
    '/enqueue': ({'kind', 'ref', 'title', 'instruction', 'approved', 'by', 'priority'}, {'kind', 'ref', 'title', 'instruction'}),
    '/claim': ({'consumer', 'lease_s'}, {'consumer'}),
    '/heartbeat': ({'id', 'consumer', 'lease_s'}, {'id', 'consumer'}),
    '/complete': ({'id', 'consumer', 'summary'}, {'id', 'consumer'}),
    '/fail': ({'id', 'consumer', 'error'}, {'id', 'consumer'}),
    '/wait': ({'id', 'consumer', 'kind', 'summary'}, {'id', 'consumer', 'kind'}),
    '/requeue': ({'id'}, {'id'}),
    '/cancel': ({'id'}, {'id'}),
    '/retry': ({'id'}, {'id'}),
    '/runs/settings': ({'night', 'day'}, set()),
    '/runs/start': ({'pace_target', 'max_items', 'block_size', 'review_batch_size'}, {'pace_target', 'max_items'}),
    '/runs/stop': ({'graceful'}, set()),
    '/jobnotes': ({'id', 'note', 'flagged', 'closed'}, {'id'}),
    '/workers/status': ({'worker', 'title', 'ref', 'started_at', 'stage', 'detail', 'progress', 'updated_at'}, {'worker', 'stage'}),
}
DEFAULT_PREFIXES = ['IH:', 'Check:', 'Review:']


def _num(o, key, default, lo, hi):
    try:
        return max(lo, min(hi, float(o.get(key, default))))
    except (TypeError, ValueError):
        return default


def load_options(path=None, log=print):
    try:
        with open(path or os.path.join(DATA, 'options.json')) as f:
            o = json.load(f)
    except (OSError, ValueError):
        o = {}
    if not isinstance(o, dict):
        o = {}
    text = lambda k, d='': o[k].strip() if isinstance(o.get(k), str) else d
    bands = G.Bands(_num(o, 'day_start', -5.0, -100, 100), _num(o, 'day_stop', -4.0, -100, 100), _num(o, 'night_start', -1.0, -100, 100),
                    _num(o, 'night_stop', 0.0, -100, 100), text('night_from', '23:00'), text('night_to', '06:00'))
    try:
        tz = ZoneInfo(text('timezone', 'Europe/London') or 'Europe/London')
    except Exception:
        log('timezone not found: using UTC')
        from datetime import timezone
        tz = timezone.utc
    prefixes = [p.strip() for p in o.get('feed_prefixes', DEFAULT_PREFIXES) if isinstance(p, str) and p.strip()] if isinstance(o.get('feed_prefixes'), list) else DEFAULT_PREFIXES
    runs_options = {k: o[k] for k in o if re.match(r'^(night|day)_run_(enabled|start|stop_by|pace_target|max_items|block_size|review_batch_size)$', k)}
    return dict(runs_options=runs_options, mode='live' if o.get('mode') == 'live' else 'dry', api_token=text('api_token'), lease_s=int(_num(o, 'lease_minutes', 20, 1, 120) * 60),
                stop=bool(o.get('stop')), bands=bands, tz=tz, feed_backlog=bool(o.get('feed_backlog')), feed_prefixes=prefixes,
                tasks_api_url=text('tasks_api_url'), tasks_api_token=text('tasks_api_token'),
                broker_url=text('broker_url'), broker_key=text('broker_key'), week_entity=text('week_usage_entity'),
                session_entity=text('session_usage_entity'), reset_entity=text('weekly_reset_entity'),
                workers_sensor=text('workers_sensor', 'off') if text('workers_sensor', 'off') in ('off', 'dry', 'live') else 'off', workers_entity=text('workers_entity'))


def make_handler(svc, token_of):
    def authed(h):
        tok = token_of()
        given = h.headers.get('Authorization', '')
        return bool(tok) and given.startswith('Bearer ') and hmac.compare_digest(given[7:].encode(), tok.encode())

    def body_of(h, path):
        try:
            n = int(h.headers.get('Content-Length') or 0)
        except ValueError:
            raise StoreError('bad', 'bad length')
        if n > MAX_BODY:
            raise StoreError('bad', 'request too large')
        try:
            d = json.loads(h.rfile.read(n) or b'{}')
        except ValueError:
            raise StoreError('bad', 'body must be JSON')
        allowed, required = FIELDS[path]
        if not isinstance(d, dict):
            raise StoreError('bad', 'body must be a JSON object')
        extra = sorted(set(d) - allowed)
        if extra:
            raise StoreError('bad', 'unknown field: %s' % ', '.join(str(x)[:30] for x in extra[:3]))
        missing = sorted(required - set(d))
        if missing:
            raise StoreError('bad', 'missing: %s' % ', '.join(missing))
        return d

    def lease_of(d):
        v = d.get('lease_s')
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int) or not 60 <= v <= 3600:
            raise StoreError('bad', 'lease_s must be a whole number from 60 to 3600')
        return v

    def post(path, d):
        s = svc.store
        if path == '/enqueue':
            return s.enqueue(d['kind'], d['ref'], d['title'], d['instruction'], d.get('approved', False), d.get('by', 'claude'), d.get('priority', 'normal'))
        if path == '/claim':
            return svc.claim(d['consumer'], lease_of(d))
        if path == '/heartbeat':
            return s.heartbeat(str(d['id']), d['consumer'], lease_of(d) or svc.opts['lease_s'])
        if path == '/complete':
            it = s.finish(str(d['id']), d['consumer'], True, summary=d.get('summary'))
            svc.finished(it, True, d.get('summary') or '')
            return it
        if path == '/fail':
            it = s.finish(str(d['id']), d['consumer'], False, error=d.get('error'))
            svc.finished(it, False, d.get('error') or '')
            return it
        if path == '/wait':
            it = s.wait(str(d['id']), d['consumer'], d['kind'], summary=d.get('summary'))
            svc.waiting(it, d['kind'], d.get('summary') or '')
            return it
        if path == '/requeue':
            return s.requeue(str(d['id']))
        if path == '/cancel':
            return s.cancel(str(d['id']))
        if path == '/retry':
            return s.retry(str(d['id']))
        if path == '/workers/status':
            return svc.workers.update(d)
        if path == '/jobnotes':
            return svc.jobnotes.set(d['id'], d.get('note'), d.get('flagged'), d.get('closed'))
        if path == '/runs/settings':
            svc.set_run_settings(d)
            return svc.runs_view()
        if path == '/runs/start':
            return svc.run_start_now(d['pace_target'], d['max_items'], d.get('block_size'), d.get('review_batch_size'))
        if path == '/runs/stop':
            return svc.run_stop(bool(d.get('graceful')))

    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ct='application/json'):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', ct)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def _run(self, fn):
            try:
                self._send(200, fn())
            except StoreError as e:
                self._send(HTTP[e.code], {'error': str(e)})
            except Exception as e:
                ihlog.report(logging.getLogger('ihwork').info, 'request', e, secrets=SECRETS)
                self._send(500, {'error': 'internal error'})

        def do_GET(self):
            u = urlparse(self.path)
            p = u.path
            if p == '/healthz':
                return self._send(200, b'ok', 'text/plain')
            if not authed(self):
                return self._send(401, {'error': 'unauthorized'})
            if p == '/status':
                return self._run(svc.status)
            if p == '/runs':
                return self._run(svc.runs_view)
            if p == '/workers':
                return self._run(svc.workers.view)
            if p == '/log':
                return self._run(lambda: svc.store.log_view((parse_qs(u.query).get('run') or [''])[0] or None))
            if p.startswith('/jobnotes/'):
                return self._run(lambda: svc.jobnotes.get(p[10:][:40]))
            if p == '/list':
                def f():
                    raw = (parse_qs(u.query).get('status') or [''])[0]
                    want = [x for x in raw.split(',') if x]
                    if any(x not in STATUSES for x in want):
                        raise StoreError('bad', 'status must be from: ' + ', '.join(STATUSES))
                    return {'items': svc.store.list(want or None), 'corrupt_files': list(svc.store.corrupt)}
                return self._run(f)
            if p.startswith('/item/'):
                def g():
                    it = svc.store.get(p[6:][:40])
                    if not it:
                        raise StoreError('missing', 'no such item')
                    return it
                return self._run(g)
            self._send(404, {'error': 'not found'})

        def do_POST(self):
            p = urlparse(self.path).path
            if p not in FIELDS:
                return self._send(404, {'error': 'not found'})
            if not authed(self):
                return self._send(401, {'error': 'unauthorized'})
            self._run(lambda: post(p, body_of(self, p)))

        def log_message(self, *a):
            pass
    return H


def main():
    lg = logging.getLogger('ihwork')
    lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__)
    sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S'))
    lg.addHandler(sh)
    opts = load_options(log=lg.info)
    SECRETS[:] = ihlog.secret_values(opts)
    from ihlib.ha import HA
    from pace import PaceReader
    ha = HA()
    from brokerlookup import LinkedTasksClient
    tasks = LinkedTasksClient(opts, log=lg.info, secrets=SECRETS)
    tasks.refresh()
    wanted = tasks.configured or tasks.linked   # with a broker set up, the token may arrive later
    svc = Service(DATA, opts, PaceReader(ha, opts['week_entity'], opts['session_entity'], opts['reset_entity']), tasks if wanted else None, log=lg.info)
    if not tasks.configured:
        lg.info('WARNING: tasks_api_url / tasks_api_token are not set: no task is handed out (IH Work takes its tasks only from IH Tasks)')
    ihlog.startup(lg.info, 'ih_work', VERSION, secrets=SECRETS, data=DATA, port=PORT,
                  mode='LIVE' if opts['mode'] == 'live' else 'TEST (nothing is handed out)',
                  api='on' if opts['api_token'] else 'OFF (no api_token)', feed_backlog='on' if opts['feed_backlog'] else 'off',
                  day='%g/%g' % (opts['bands'].day_start, opts['bands'].day_stop),
                  night='%g/%g (%s-%s)' % (opts['bands'].night_start, opts['bands'].night_stop, opts['bands'].night_from, opts['bands'].night_to))

    svc.store.start_maintenance(opts['tz'])

    def ticker():
        while True:
            try:
                svc.tick()
            except Exception as e:
                ihlog.report(lg.info, 'tick', e, secrets=SECRETS)
            if opts['workers_sensor'] != 'off':
                try:
                    AG.publish(ha, opts['workers_entity'], opts['workers_sensor'], svc.workers.view(), lg.info)
                except Exception as e:
                    ihlog.report(lg.info, 'workers sensor', e, secrets=SECRETS)
            time.sleep(30)
    threading.Thread(target=ticker, daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0', PORT), make_handler(svc, lambda: opts['api_token'])).serve_forever()


if __name__ == '__main__':
    main()

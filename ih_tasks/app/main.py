#!/usr/bin/env python3
"""ih_tasks: one list of tasks with stages, a single approval gate, questions as a flag, and a full history. See DOCS.md.

API on IHT_PORT (bearer token; an empty token refuses everything except /healthz):
  api_token    -> the caller is a worker (or, with "actor": "check", an automated check). It can never act as the owner.
  owner_token  -> the caller is the owner (approve, reject, answer, reopen, import).
  clara_token  -> limited (requester.py): only GET/POST /mine, GET /mine/<n>, POST /mine/<n>/comment and /remind, on tasks it raised itself.
  GET  /healthz (open)   GET /status   GET /board[?all=1]   GET /tasks?stage=a,b&needs_input=1&waiting=owner&q=text   GET /tasks/<n>   GET /tasks/<n>/history   GET /tasks/<n>/detail (dashboard drill-down text)
  GET  /dayplan (today's rows + jobs_today count, read only; the same data the day plan sensor publishes)   GET  /labels (labels in use, with counts)   GET  /legacy?kind=todo_uid&value=...
  POST /tasks {title, description?, due?, priority? (high|normal|low), labels? (list of words), raised_by? (default: the caller; 'claude' for a worker or check),
               blocked_by? / depends_on? / relates_to? (lists of task numbers, set with the new task), source?, legacy?, allow_duplicate?}
  A task cannot move to Verifying without a pull request (field pr: a GitHub PR link, set with edit or sent with the move), unless it is a parent whose
  child tasks (not Closed) all have a pr and are in Verifying or Done. '' clears pr.
  The accepted fields come from model.TASK_FIELDS (the same list builds the New task panel and the task page).
  POST /tasks/<n>/move {to, reason?, plan?, result?, verify_by?, pr?}     POST /tasks/<n>/plan {plan, verify_by?}
  POST /tasks/<n>/revise {comments:[{section,text}], note?} (owner)  GET /tasks/<n>/plan_versions[?a=1&b=2]
  POST /tasks/<n>/reject {comment}                                   POST /tasks/<n>/close {reason, detail?, duplicate_of?}
  POST /tasks/<n>/comment {text}                                     POST /tasks/<n>/edit {title?, description?, due?, priority?, labels?, pr?}
  POST /tasks/<n>/ask {questions, after}   POST /tasks/<n>/answer {answers, note?}   POST /tasks/<n>/withdraw {reason}
  POST /tasks/<n>/approve {instruction: {via, message_id}}   a worker approves a Planning task ONLY on the owner's instruction (history records it)
  POST /tasks/<n>/link {kind, url?, text?}   POST /tasks/<n>/legacy {legacy}   POST /import {item} (owner token)
  POST /tasks/<n>/children {title, description?}   a child task under an Approved/Implementing parent (inherits the approval; the parent waits for all children)
  POST /tasks/<n>/remind {date, note?}   set a reminder for a future date and close the task ('Reminder set'); it returns to To do (high) that day and the Claude inbox is told   GET /reminders
  POST /tasks/<n>/relate {kind: blocked_by|depends_on|relates_to, task: m}   POST /tasks/<n>/unrelate {kind, task}   (GET /tasks/<n> shows relations + blocked)
  POST /tasks/<n>/interactive {on?, reason}   a worker or the owner flags a task a night worker cannot finish (reason required to set); owner or worker may clear it; a move or close clears it
  POST /tasks/<n>/run_now {on?: true|false}   'Work this now': the owner asks for it (on, the default) or cancels it; a worker may only clear it (on: false)
  POST /tasks/merge {keep, merge: [n, ...]}   GET /tasks/duplicates   POST /tasks/duplicates/dismiss {ids: [n, ...]}
The ingress page (IHT_UI_PORT, Home Assistant sign-in, admin only) uses the same routes under /api/ and always acts as the owner.
Unknown fields are refused. Task text is never logged. stdlib only."""
import hmac
import json
import logging
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dash as DASH
import mirror as MIRROR
import reminders as RMD
import brokerlookup as BL
import model as M
import requester as REQ
from ihlib import log as ihlog
from store import TaskStore

VERSION = '0.22.0'
SECRETS = []     # secret option values, set in main(); scrubbed from every failure line
DATA = os.environ.get('IHT_DATA', '/data')
PORT = int(os.environ.get('IHT_PORT', '8818'))
UI_PORT = int(os.environ.get('IHT_UI_PORT', '8823'))
INGRESS_PEER = '172.30.32.2'
MAX_BODY = 131072
HTTP = {'bad': 400, 'forbidden': 403, 'missing': 404, 'conflict': 409}
UI_ROOT = Path(HERE) / 'ui'
ASSETS = {'/': 'index.html', '/index.html': 'index.html', '/ui.css': 'ui.css', '/ui.js': 'ui.js', '/markdown.js': 'markdown.js', '/ih-ui.css': 'ih-ui.css', '/ih-ui.js': 'ih-ui.js', '/ih-section-tabs.js': 'ih-section-tabs.js', '/ih-section-tabs.css': 'ih-section-tabs.css',
          '/ih-patterns.css': 'ih-patterns.css', '/ui.json': 'ui.json'}
TASK_POSTS = {   # action -> (allowed fields, required fields)
    'move': ({'to', 'reason', 'plan', 'result', 'verify_by', 'pr'}, {'to'}),
    'plan': ({'plan', 'verify_by'}, {'plan'}),
    'reject': ({'comment'}, {'comment'}),
    'revise': ({'comments', 'note'}, set()),
    'close': ({'reason', 'detail', 'duplicate_of'}, {'reason'}),
    'comment': ({'text'}, {'text'}),
    'edit': (set(M.field_ids('edit')), set()),
    'ask': ({'questions', 'after'}, {'questions', 'after'}),
    'answer': ({'answers', 'note', 'instruction'}, {'answers'}),
    'approve': ({'instruction'}, {'instruction'}),
    'withdraw': ({'reason'}, {'reason'}),
    'link': ({'kind', 'url', 'text'}, {'kind'}),
    'legacy': ({'legacy'}, {'legacy'}),
    'children': ({'title', 'description'}, {'title'}),
    'remind': ({'date', 'note'}, {'date'}),
    'relate': ({'kind', 'task'}, {'kind', 'task'}),
    'unrelate': ({'kind', 'task'}, {'kind', 'task'}),
    'run_now': ({'on'}, set()),
    'interactive': ({'on', 'reason'}, set()),
}
CREATE_FIELDS = (set(M.field_ids('create')) | set(M.API_ONLY_CREATE), {f['id'] for f in M.TASK_FIELDS if f.get('required')})
TASK_PATH = re.compile(r'/tasks/(\d{1,9})(?:/([a-z_]+))?')


def _hour(v):
    try:
        return max(0, min(23, int(v)))
    except (TypeError, ValueError):
        return 8


def _minutes(v, default):
    try:
        return max(1, min(240, int(v)))
    except (TypeError, ValueError):
        return default


def load_options(path=None):
    try:
        with open(path or os.path.join(DATA, 'options.json')) as f:
            o = json.load(f)
    except (OSError, ValueError):
        o = {}
    if not isinstance(o, dict):
        o = {}
    text = lambda k, d='': o[k].strip() if isinstance(o.get(k), str) else d
    try:
        minutes = max(1, min(120, int(o.get('mirror_minutes', 5))))
    except (TypeError, ValueError):
        minutes = 5
    api, owner = text('api_token'), text('owner_token')
    if owner and owner == api:
        owner = ''     # one token for both would let a worker approve its own plan
    clara = text('clara_token')
    if clara and clara in (api, owner):
        clara = ''     # a shared token would give the assistant more than the limited access
    return {'owner_name': text('owner_name')[:40], 'api_token': api, 'owner_token': owner, 'clara_token': clara, 'mirror': text('mirror', 'off') if text('mirror', 'off') in ('off', 'dry', 'live') else 'off',
            'mirror_entity': text('mirror_entity'), 'mirror_minutes': minutes,
            'dayplan': text('dayplan', 'off') if text('dayplan', 'off') in ('off', 'dry', 'live') else 'off', 'dayplan_entity': text('dayplan_entity'),
            'dayplan_minutes': _minutes(o.get('dayplan_minutes'), 15),
            'dash': text('dash', 'off') if text('dash', 'off') in ('off', 'dry', 'live') else 'off', 'dash_entity': text('dash_entity'), 'dash_minutes': _minutes(o.get('dash_minutes'), 5),
            'dayplan_people': {str(x['id']).strip(): str(x['name']).strip() for x in (o.get('dayplan_people') or []) if isinstance(x, dict) and x.get('id') and x.get('name')}, 'inbox_url': text('inbox_url'), 'inbox_token': text('inbox_token'), 'broker_url': text('broker_url'), 'broker_key': text('broker_key'), 'reminder_hour': _hour(o.get('reminder_hour'))}


def check_fields(d, allowed, required):
    if not isinstance(d, dict):
        raise M.RuleError('bad', 'body must be a JSON object')
    extra = sorted(set(d) - allowed)
    if extra:
        raise M.RuleError('bad', 'unknown field: %s' % ', '.join(str(x)[:30] for x in extra[:3]))
    missing = sorted(required - set(d))
    if missing:
        raise M.RuleError('bad', 'missing: %s' % ', '.join(missing))


def actor_of(role, body):
    """role: 'owner' (owner token or the ingress page) or 'agent' (api_token). The body may say actor worker|check for an agent; nothing else."""
    asked = body.pop('actor', None) if isinstance(body, dict) else None
    if role == 'owner':
        if asked not in (None, 'owner'):
            raise M.RuleError('bad', 'the owner token always acts as the owner')
        return 'owner'
    if asked in (None, 'worker'):
        return 'worker'
    if asked == 'check':
        return 'check'
    raise M.RuleError('forbidden', 'this token can act as worker or check only')


def dispatch(store, status, method, path, query, body, role, user='', plan=None):
    """One request -> the reply object. Raises RuleError. `role` comes from the token (or the ingress page), never from the request body.
    `user` is the signed-in Home Assistant user's name on the ingress page ('' on the API): it is who a new task is raised by."""
    if method == 'GET':
        if path == '/status':
            return status()
        if path == '/dayplan':    # read-only day plan: {count, jobs_today, rows, built}; replaces sensor.claude_day_plan for readers
            if plan is None:
                raise M.RuleError('missing', 'day plan is not available')
            return plan(store)
        if path == '/board':
            return store.board(all_old=((parse_qs(query).get('all') or [''])[0]) in ('1', 'true', 'yes'))
        if path == '/tasks':
            q = parse_qs(query)
            one = lambda k: (q.get(k) or [''])[0]
            stages = [x for x in one('stage').split(',') if x]
            ni = one('needs_input')
            if ni not in ('', '0', '1'):
                raise M.RuleError('bad', 'needs_input must be 0 or 1')
            lim = one('limit')
            if lim:
                try:
                    lim = int(lim)
                except ValueError:
                    raise M.RuleError('bad', 'limit must be a whole number above 0')
                if lim < 1:
                    raise M.RuleError('bad', 'limit must be a whole number above 0')
            return {'tasks': store.list(stages or None, None if ni == '' else ni == '1', one('waiting') or None, one('q'), lim or None)}
        if path == '/tasks/duplicates':
            return store.duplicates()
        if path == '/labels':
            return store.labels()
        if path == '/reminders':
            return {'reminders': store.reminders()}
        if path == '/legacy':
            q = parse_qs(query)
            kind, value = (q.get('kind') or [''])[0], (q.get('value') or [''])[0]
            if kind not in M.LEGACY_KINDS or not value:
                raise M.RuleError('bad', 'kind must be one of: %s; value is needed' % ', '.join(M.LEGACY_KINDS))
            t = store.by_legacy(kind, value)
            if not t:
                raise M.RuleError('missing', 'no task has that old identifier')
            return t
        m = TASK_PATH.fullmatch(path)
        if m and m.group(2) is None:
            return store.get(int(m.group(1)))
        if m and m.group(2) == 'history':
            return {'history': store.history(int(m.group(1)))}
        if m and m.group(2) == 'plan_versions':
            n = int(m.group(1))
            q = parse_qs(query)
            if q.get('a') and q.get('b'):
                try:
                    a, b = int(q['a'][0]), int(q['b'][0])
                except ValueError:
                    raise M.RuleError('bad', 'a and b must be version numbers')
                return {'diff': store.plan_diff(n, a, b)}
            return {'versions': store.plan_versions(n)}
        if m and m.group(2) == 'detail':   # the Agents dashboard drill-down (port of todo_detail.py)
            n = int(m.group(1))
            return DASH.detail(store.get(n), store.history(n), M.STAGE_LABELS, M.owner_name('Owner'))
        raise M.RuleError('missing', 'not found')
    if method != 'POST':
        raise M.RuleError('missing', 'not found')
    if path == '/tasks':
        actor = actor_of(role, body)
        check_fields(body, *CREATE_FIELDS)
        if not isinstance(body.get('allow_duplicate', False), bool):
            raise M.RuleError('bad', 'allow_duplicate must be true or false')
        raised = user or body.get('raised_by')     # on the page the signed-in user always wins; on the API the caller may name who it works for
        return store.create(body['title'], actor, body.get('description', ''), body.get('due', ''), body.get('source', ''), body.get('legacy'), body.get('allow_duplicate', False),
                            body.get('priority', ''), body.get('labels'), raised, {k: body.get(k) for k in M.LINK_FIELDS})
    if path == '/tasks/merge':
        actor = actor_of(role, body)
        check_fields(body, {'keep', 'merge'}, {'keep', 'merge'})
        return store.merge(body['keep'], body['merge'], actor)
    if path == '/tasks/duplicates/dismiss':
        actor = actor_of(role, body)
        check_fields(body, {'ids'}, {'ids'})
        return store.not_duplicates(body['ids'], actor)
    if path == '/import':
        if role != 'owner':
            raise M.RuleError('forbidden', 'import needs the owner token: it can place a task past the approval step')
        check_fields(body, {'item'}, {'item'})
        return store.import_task(body['item'])
    m = TASK_PATH.fullmatch(path)
    if not m or m.group(2) not in TASK_POSTS:
        raise M.RuleError('missing', 'not found')
    tid, action = int(m.group(1)), m.group(2)
    actor = actor_of(role, body)
    check_fields(body, *TASK_POSTS[action])
    b = body.get
    if action == 'move':
        return store.transition(tid, b('to'), actor, b('reason', ''), b('plan', ''), b('result', ''), b('verify_by'), b('pr', ''))
    if action == 'plan':
        return store.set_plan(tid, actor, b('plan'), b('verify_by'))
    if action == 'reject':
        return store.reject(tid, actor, b('comment'))
    if action == 'revise':
        return store.revise(tid, actor, b('comments', []), b('note', ''))
    if action == 'close':
        return store.close_task(tid, actor, b('reason'), b('detail', ''), b('duplicate_of'))
    if action == 'comment':
        return store.comment(tid, actor, b('text'))
    if action == 'edit':
        return store.edit(tid, actor, b('title'), b('description'), b('due'), b('priority'), b('labels'), b('pr'))
    if action == 'ask':
        return store.ask(tid, actor, b('questions'), b('after'))
    if action == 'answer':
        return store.answer(tid, actor, b('answers'), b('note', ''), b('instruction'))
    if action == 'approve':
        return store.approve_on_instruction(tid, actor, b('instruction'))
    if action == 'withdraw':
        return store.withdraw_question(tid, actor, b('reason'))
    if action == 'run_now':
        return store.set_run_now(tid, actor, b('on', True))
    if action == 'interactive':
        return store.set_interactive(tid, actor, b('on', True), b('reason', ''))
    if action == 'remind':
        return store.set_reminder(tid, actor, b('date'), b('note', ''))
    if action == 'children':
        return store.create_child(tid, b('title'), actor, b('description', ''))
    if action == 'link':
        return store.add_link(tid, actor, b('kind'), b('url', ''), b('text', ''))
    if action == 'relate':
        return store.relate(tid, actor, b('kind'), b('task'))
    if action == 'unrelate':
        return store.unrelate(tid, actor, b('kind'), b('task'))
    return store.add_legacy(tid, actor, b('legacy'))


class Base(BaseHTTPRequestHandler):
    timeout = 15    # one request at a time per port (one database connection per thread): a stuck client must not hold the port

    def _send(self, code, body, ct='application/json; charset=utf-8'):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', ct)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        if not self.headers.get('Content-Type', '').startswith('application/json'):
            raise M.RuleError('bad', 'send JSON (Content-Type: application/json)')
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise M.RuleError('bad', 'bad length')
        if n > MAX_BODY:
            raise M.RuleError('bad', 'request too large')
        try:
            d = json.loads(self.rfile.read(n) or b'{}')
        except ValueError:
            raise M.RuleError('bad', 'body must be JSON')
        if not isinstance(d, dict):
            raise M.RuleError('bad', 'body must be a JSON object')
        return d

    def _run(self, fn):
        try:
            self._send(200, fn())
        except M.RuleError as e:
            self._send(HTTP[e.code], {'error': str(e)})
        except Exception as e:
            ihlog.report(logging.getLogger('ihtasks').info, 'request', e, secrets=SECRETS)
            self._send(500, {'error': 'internal error'})

    def log_message(self, *a):
        pass


def make_api_handler(store, status, tokens, plan=None):
    def role_of(h):
        given = h.headers.get('Authorization', '')
        if not given.startswith('Bearer '):
            return None
        given = given[7:].encode()
        t = tokens()
        if t['owner_token'] and hmac.compare_digest(given, t['owner_token'].encode()):
            return 'owner'
        if t['api_token'] and hmac.compare_digest(given, t['api_token'].encode()):
            return 'agent'
        if t.get('clara_token') and hmac.compare_digest(given, t['clara_token'].encode()):
            return 'requester'
        return None

    class H(Base):
        def do_GET(self):
            u = urlparse(self.path)
            if u.path == '/healthz':
                return self._send(200, b'ok', 'text/plain')
            role = role_of(self)
            if not role:
                return self._send(401, {'error': 'unauthorized'})
            if role == 'requester':      # never reaches the general routes
                return self._run(lambda: REQ.dispatch(store, 'GET', u.path, None))
            self._run(lambda: dispatch(store, status, 'GET', u.path, u.query, None, role, plan=plan))

        def do_POST(self):
            u = urlparse(self.path)
            role = role_of(self)
            if not role:
                return self._send(401, {'error': 'unauthorized'})
            if role == 'requester':
                return self._run(lambda: REQ.dispatch(store, 'POST', u.path, self._body()))
            self._run(lambda: dispatch(store, status, 'POST', u.path, u.query, self._body(), role))
    return H


def make_ui_handler(store, status, peer=INGRESS_PEER, plan=None):
    info = json.loads((UI_ROOT / 'ui.json').read_text())

    class H(Base):
        def _user(self):
            """The signed-in user's name, as the Supervisor adds it to ingress requests ('' when it is not sent)."""
            for h in ('X-Remote-User-Display-Name', 'X-Remote-User-Name'):
                v = ''.join(c for c in (self.headers.get(h) or '') if c.isprintable()).strip()
                if v:
                    return v[:M.RAISED_BY_MAX]
            return ''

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
                if u.path == '/api/meta':
                    return self._send(200, {'stages': [{'id': s, 'label': M.STAGE_LABELS[s]} for s in M.STAGES],
                                            'close_reasons': [{'id': r, 'label': M.CLOSE_LABELS[r]} for r in M.CLOSE_REASONS], 'version': VERSION,
                                            'fields': list(M.TASK_FIELDS), 'user': self._user()})
                return self._run(lambda: dispatch(store, status, 'GET', u.path[4:], u.query, None, 'owner', plan=plan))
            if u.path == '/ui.json':
                return self._send(200, {k: info.get(k) for k in ('title', 'purpose', 'description', 'navigation', 'access')})
            name = ASSETS.get(u.path)
            if not name:
                return self.send_error(404)
            try:
                body = (UI_ROOT / name).read_bytes()
            except OSError:
                return self.send_error(404)
            self._send(200, body, 'text/html; charset=utf-8' if name.endswith('.html') else 'text/css; charset=utf-8' if name.endswith('.css') else 'text/javascript; charset=utf-8')

        def do_POST(self):
            if not self._allowed():
                return
            u = urlparse(self.path)
            if not u.path.startswith('/api/') or u.path == '/api/import':
                return self.send_error(404)
            self._run(lambda: dispatch(store, status, 'POST', u.path[4:], u.query, self._body(), 'owner', self._user()))
    return H


def serve(make_server, make_store, name, log):
    """Run one single-threaded server on its own long-lived thread with its own store handle (= its own database connection)."""
    def loop():
        try:
            make_server(make_store()).serve_forever()
        except Exception as e:
            ihlog.report(log, '%s server' % name, e, every=0, secrets=SECRETS)
            os._exit(1)     # let the Supervisor watchdog restart the add-on
    t = threading.Thread(target=loop, name=name, daemon=True)
    t.start()
    return t


def background_pass(first, opts, ha, last_mirror, day, today, hour, snapshot, log, backup_status=None, dayplan=None, dash=None):
    if dayplan is not None and opts.get('dayplan', 'off') != 'off':
        try:
            dayplan(opts['dayplan_entity'], opts['dayplan'])
        except Exception as e:
            ihlog.report(log, 'day plan', e, secrets=SECRETS)
    if dash is not None and opts.get('dash', 'off') != 'off':
        try:
            dash(opts['dash_entity'], opts['dash'])
        except Exception as e:
            ihlog.report(log, 'agents dash', e, secrets=SECRETS)
    try:
        if opts['mirror'] != 'off' and opts['mirror_entity']:
            last_mirror['result'] = MIRROR.run(ha, first, opts['mirror_entity'], opts['mirror'], log)
            last_mirror['at'] = first.now()
    except Exception as e:
        ihlog.report(log, 'mirror pass', e, secrets=SECRETS)
    try:
        RMD.run(first, BL.effective(opts, log), hour, log=log)
    except Exception as e:
        ihlog.report(log, 'reminder pass', e, secrets=SECRETS)
    if today != day:
        try:
            snapshot(first.path, os.path.join(DATA, 'backup'))
            day = today
            if backup_status is not None:
                backup_status.update(last_success=first.now(), error='')
        except Exception as e:
            if backup_status is not None:
                backup_status['error'] = type(e).__name__
            ihlog.report(log, 'daily snapshot', e, secrets=SECRETS)
        if backup_status is not None:
            try:
                first.save_backup_status(backup_status)
            except Exception as e:
                ihlog.report(log, 'saving backup status', e, secrets=SECRETS)
    return day


def main():
    lg = logging.getLogger('ihtasks')
    lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__)
    sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S'))
    lg.addHandler(sh)
    opts = load_options()
    SECRETS[:] = ihlog.secret_values(opts)
    M.OWNER_NAME = opts['owner_name']
    first = TaskStore(DATA)          # opens the file and applies migrations once, on the main thread
    last_mirror = {'at': '', 'result': None}
    backup_status = first.backup_status()

    def status_for(store):
        return lambda: {'version': VERSION, 'counts': store.counts(), 'schema': store.db.schema_version(),
                        'mirror': {'mode': opts['mirror'], 'entity_set': bool(opts['mirror_entity']), 'last': last_mirror},
                        'owner_token_set': bool(opts['owner_token']), 'backup': dict(backup_status),
                        'reminder_delivery': {'pending': store.reminder_delivery_status(), 'configured': bool(opts.get('inbox_url') and opts.get('inbox_token')) or bool(opts.get('broker_url') and opts.get('broker_key'))}}

    ihlog.startup(lg.info, 'ih_tasks', VERSION, secrets=SECRETS, data=DATA, api='on' if opts['api_token'] else 'OFF (no api_token)',
                  approve_by='owner link' if opts['owner_token'] else 'page only', mirror=opts['mirror'], tasks=sum(first.counts().values()))
    from ihlib import db as ihdb
    from ihlib.ha import HA
    ha = HA()
    day = None
    import dayplan as DP
    plan = DP.DayPlan(ha, first, people=opts['dayplan_people'])
    serve(lambda s: HTTPServer(('0.0.0.0', PORT), make_api_handler(s, status_for(s), lambda: opts, plan.build)), lambda: TaskStore(DATA), 'api', lg.info)
    serve(lambda s: HTTPServer(('0.0.0.0', UI_PORT), make_ui_handler(s, status_for(s), plan=plan.build)), lambda: TaskStore(DATA), 'ui', lg.info)
    last_plan = [0.0]

    def run_dayplan(entity, mode):   # own cadence (dayplan_minutes), the pass itself runs every mirror_minutes
        if time.time() - last_plan[0] >= opts['dayplan_minutes'] * 60:
            last_plan[0] = time.time()
            plan.run(entity, mode, lg.info)
    agents_dash = DASH.Dash(ha, first, M)
    last_dash = [0.0]

    def run_dash(entity, mode):   # own cadence (dash_minutes)
        if time.time() - last_dash[0] >= opts['dash_minutes'] * 60:
            last_dash[0] = time.time()
            agents_dash.run(entity, mode, lg.info)
    while True:
        day = background_pass(first, opts, ha, last_mirror, day, time.strftime('%Y-%m-%d'), time.localtime().tm_hour, ihdb.snapshot, lg.info, backup_status, run_dayplan, run_dash)
        time.sleep(opts['mirror_minutes'] * 60)


if __name__ == '__main__':
    main()

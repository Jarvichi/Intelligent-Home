"""Intelligent Home - Cooking (ih_cooking): recipes, meal plan, meal-vs-calendar clashes, the recipes page (ingress) and the cook engine.
Two listeners: the bearer API on 8809 and the ingress page on 8810 (only the Supervisor may reach it)."""
import hashlib, hmac, json, logging, os, re, sys, threading, time
import urllib.request
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ihlib import trace
from ihlib import log as ihlog
import access, brokerlookup, cooking, recipeadmin, staples, usual_week, display_menu, shoppingaction

PORT = int(os.environ.get('IHC_PORT', '8809'))
INGRESS_PORT = int(os.environ.get('IHC_INGRESS_PORT', '8810'))
SUPERVISOR_IPS = ('172.30.32.2',)
PUSH_EVERY = 60
READ_ONLY_RE = re.compile(r'/recipes(/[a-z0-9-]+)?')   # all that read_token opens, GET only
EAT_RE = re.compile(r'([01]\d|2[0-3]):[0-5]\d')


def plan_view(st):
    plan, source = st.plan()
    plan = {day: str(plan.get(day) or '') for day in recipeadmin.DAYS}
    revision = hashlib.sha256(json.dumps({'plan': plan, 'source': source}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return {'plan': plan, 'source': source, 'revision': revision, 'editable': st.opts.get('manage_plan') is True}


def ingress_api(st, method, p, body):
    """The recipes page API (same paths and shapes as the old host page service, minus the /api prefix handled by the caller). -> (code, obj)."""
    m = re.fullmatch(r'/recipes/([a-z0-9-]+)', p)
    if method == 'GET' and p == '/publication':
        return 200, st.publication_status()
    if method == 'GET' and p == '/plan':
        return 200, plan_view(st)
    if method == 'PUT' and p == '/plan':
        if st.opts.get('manage_plan') is not True:
            return 403, {'errors': ['Meal plan editing is not enabled.']}
        if not isinstance(body, dict) or not isinstance(body.get('plan'), dict):
            return 422, {'errors': ['Invalid meal plan.']}
        with recipeadmin._WRITE_LOCK:
            if body.get('revision') != plan_view(st)['revision']:
                return 409, {'errors': ['The meal plan changed. Reload before saving.']}
            ok, errors = recipeadmin.write_plan(st.data, body['plan'])
        return (200, plan_view(st)) if ok else (422, {'errors': errors})
    if method == 'GET' and p == '/usual-week':
        try:
            return 200, usual_week.read(st.data)
        except (ValueError, OSError):
            return 500, {'errors': ['The saved usual week could not be read.']}
    if method == 'PUT' and p == '/usual-week':
        if not isinstance(body, dict):
            return 422, {'errors': ['Invalid usual week.']}
        return usual_week.save(st.data, body.get('plan'), body.get('revision'))
    if method == 'POST' and p == '/shopping/preview':
        return shoppingaction.preview(st)
    if method == 'POST' and p == '/shopping/apply':
        return shoppingaction.apply(st, body)
    if method == 'GET' and p == '/staples':
        return 200, staples.state(st.data)
    if method == 'PUT' and p == '/staples/state':
        if not isinstance(body, dict):
            return 422, {'errors': ['Invalid staples switch.']}
        return staples.set_state(st.data, body.get('group'), body.get('on'), body.get('revision'))
    if method == 'GET' and p == '/recipes':
        return 200, recipeadmin.listing(st.data)
    if method == 'GET' and m:
        r = st.recipe(m[1])
        if not r: return 404, {'error': 'not found'}
        r.pop('slug', None)
        return 200, r
    if method == 'POST' and p == '/recipes':
        ok, r = recipeadmin.create_recipe(st.data, body)
        if not ok: return 422, {'errors': r}
        st.publish()
        return 200, {'created': r}
    if method == 'POST' and p == '/cook/stop':
        return 200, engine(st).stop_cook()
    if method == 'PUT' and m:
        if not isinstance(body, dict) or not re.fullmatch(r'[a-f0-9]{64}', str(body.get('_revision', ''))): return 409, {'errors': ['Reload the recipe before saving']}
        ok, e = recipeadmin.save_recipe(st.data, m[1], body)
        if not ok: return (404 if e == ['no such recipe'] else 422), {'errors': e}
        st.publish()
        return 200, {'saved': m[1]}
    if method == 'POST' and p == '/cook':
        return start_cook(st, body.get('name'), str(body.get('eat', '')), body.get('resume') is True)
    if method == 'GET' and p == '/cook':
        return 200, engine(st).status()
    return 404, {'error': 'not found'}


def engine(st):
    return st.engine or st.make_engine()


def start_cook(st, name, eat, resume=False):
    r = st.recipe(name or '')
    if not r or not EAT_RE.fullmatch(eat or ''): return 422, {'errors': ['need a recipe and eat time HH:MM']}
    r.pop('slug', None)
    res = engine(st).start_cook(r, name, eat, resume=resume)
    if not res.get('ok'): return 409, {'errors': [res.get('why')]}
    return 200, {'dry_run': not res['live'], 'would_run': 'cook %s at %s (%s)' % (name, eat, res['why']), 'result': 'started %s for %s' % (name, eat), 'steps': res['steps']}


def make_handler(st, ingress=False, ingress_ips=SUPERVISOR_IPS):
    page = os.path.join(HERE, 'ui', 'index.html')
    tracer = trace.from_options('ih_cooking', st.opts)   # off unless ingest_url + ingest_token are in the options

    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ct='application/json'):
            b = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body).encode()
            self._code, self._out = code, b.decode('utf-8', 'replace')
            self.send_response(code); self.send_header('Content-Type', ct + ('; charset=utf-8' if ct.startswith('text/html') else '')); self.send_header('Content-Length', str(len(b)))
            self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(b)

        def _body(self):
            n = int(self.headers.get('Content-Length') or 0)
            if n > 1000000: raise ValueError('too big')
            return json.loads(self.rfile.read(n) or b'{}')

        def do_GET(self): self._run('GET')
        def do_POST(self): self._run('POST')
        def do_PUT(self): self._run('PUT')

        def _run(self, method):
            t0 = st.clock(); self._code, self._out, self._why = 0, '', '-'
            try:
                (self._ingress if ingress else self._bearer)(method)
            finally:
                if getattr(self, '_logit', False):
                    st.invocation_line(self.headers, self.path, self._code, self._out, t0, self._why)

        # ---- ingress listener: no token, but only from the Supervisor
        def _ingress(self, method):
            self._logit = False
            if self.client_address[0] not in ingress_ips:
                return self._send(403, {'error': 'ingress only'})
            p = re.sub(r'/+', '/', urlparse(self.path).path)
            if method == 'GET' and p in ('/', '/index.html'):
                return self._send(200, open(page, 'rb').read(), 'text/html')
            assets = {'/ih-patterns.css': ('ui/ih-patterns.css', 'text/css'), '/ih-ui.css': ('ui/ih-ui.css', 'text/css'), '/ih-ui.js': ('ui/ih-ui.js', 'text/javascript'), '/meal-plan.js': ('ui/meal-plan.js', 'text/javascript'), '/shopping.js': ('ui/shopping.js', 'text/javascript'), '/ih-elements.css': ('ui/ih-elements.css', 'text/css'), '/ih-elements.js': ('ui/ih-elements.js', 'text/javascript'), '/ui.css': ('ui/ui.css', 'text/css'), '/ui.js': ('ui/ui.js', 'text/javascript')}
            if method == 'GET' and p in assets:
                name, kind = assets[p]
                return self._send(200, open(os.path.join(HERE, name), 'rb').read(), kind)
            if not p.startswith('/api/'):
                return self._send(404, {'error': 'not found'})
            self._logit = p not in ('/api/plan', '/api/usual-week', '/api/shopping/preview', '/api/shopping/apply')  # Meal selections are private even with payload logging.
            try:
                body = self._body() if method in ('PUT', 'POST') else {}
            except Exception as ex:
                self._why = 'bad_body'; return self._send(400, {'errors': [str(ex)]})
            route = p[4:]
            try:
                if method == 'GET' and route == '/me':
                    code, obj = 200, {'admin': access.is_admin(self.headers)}
                elif not access.family_allowed(method, route) and not access.is_admin(self.headers):
                    code, obj = 403, {'errors': ['Only an administrator can do this.']}
                else:
                    code, obj = ingress_api(st, method, route, body)
            except Exception as ex:
                ihlog.report(st.log, 'page request', ex, secrets=st.secrets)
                self._why = type(ex).__name__; return self._send(500, {'error': 'failed'})
            self._why = 'rejected' if code >= 400 else '-'
            self._send(code, obj)

        # ---- bearer listener
        def _bearer(self, method):
            u = urlparse(self.path); p = u.path.rstrip('/') or '/'; q = parse_qs(u.query)
            self._logit = False
            if p == '/healthz' and method == 'GET':
                return self._send(200, 'ok', 'text/plain')
            self._logit = p not in ('/cook/display','/cook/display-action','/cook/display-actions','/cook/menu','/cook/menu-start')  # private display contents and actions stay out of invocation logs
            auth = self.headers.get('Authorization')
            if not st.authed(auth):
                if not cooking.bearer_is(auth, st.opts.get('read_token')):   # read-only key: the recipe GETs, nothing else
                    self._why = 'unauthorized'
                    return self._send(401, {'ok': False, 'why': 'bearer token required'})
                if method != 'GET' or not READ_ONLY_RE.fullmatch(p):
                    self._why = 'read_only_token'
                    return self._send(403, {'ok': False, 'why': 'read-only token: GET /recipes and GET /recipes/<slug> only'})
            if st.stopped():
                self._why = 'stopped'
                return self._send(503, {'ok': False, 'why': 'STOP file present'})
            if not st.rate_ok():
                self._why = 'rate_limit'
                return self._send(429, {'ok': False, 'why': 'rate limit'})
            try:
                with tracer.span('api_' + method.lower()) as sp:
                    self._code = 0
                    try:
                        if method == 'GET':
                            return self._get(p, q)
                        try:
                            body = self._body()
                        except Exception as ex:
                            self._why = 'bad_body'; return self._send(400, {'ok': False, 'why': 'bad body'})
                        return self._write(method, p, body)
                    finally:
                        if self._code:
                            sp.set(http_status=self._code)
            except TimeoutError:
                self._why = 'controller_busy'
                return self._send(503, {'ok': False, 'why': 'controller busy'})
            except ValueError:
                self._why = 'bad_parameter'
                return self._send(400, {'ok': False, 'why': 'bad parameter'})
            except Exception as ex:
                ihlog.report(st.log, 'API request', ex, secrets=st.secrets)
                self._why = type(ex).__name__
                return self._send(500, {'ok': False, 'why': type(ex).__name__})

        def _get(self, p, q):
            if p == '/capabilities':
                return self._send(200, {'meal_ledger_write_verified': True})
            if p == '/status':
                s = st.status(); s['cook'] = engine(st).status()
                return self._send(200, s)
            if p == '/recipe-snapshot':
                return self._send(200, recipeadmin.recipe_snapshot(st.data))
            if p == '/publication':
                return self._send(200, st.publication_status())
            if p == '/recipes':
                return self._send(200, {'recipes': st.recipes()})
            if p.startswith('/recipes/'):
                r = st.recipe(p[len('/recipes/'):])
                self._why = 'no_such_recipe'
                return self._send(200, r) if r else self._send(404, {'ok': False, 'why': 'no such recipe'})
            if p == '/staples':
                return self._send(200, staples.read(st.data))
            if p == '/plan':
                plan, src = st.plan()
                return self._send(200, {'plan': plan, 'source': src})
            if p == '/clashes':
                days = max(1, min(31, int((q.get('days') or ['7'])[0])))
                today = date.fromisoformat((q.get('today') or [date.today().isoformat()])[0])
                return self._send(200, st.clashes(days, today))
            if p == '/cook/menu':
                return self._send(200, display_menu.read(st,page=int((q.get('page') or ['0'])[0])))
            if p == '/cook/display':
                return self._send(200, engine(st).display_snapshot())
            if p == '/cook':
                return self._send(200, engine(st).status())
            self._why = 'not_found'
            self._send(404, {'ok': False})

        def _write(self, method, p, body):
            e = None
            m = re.fullmatch(r'/recipes/([a-z0-9-]+)', p)
            if method in ('PUT', 'POST') and m:
                if not isinstance(body, dict) or not re.fullmatch(r'[a-f0-9]{64}', str(body.get('_revision', ''))): return self._send(409, {'errors': ['Reload the recipe before saving']})
                ok, errs = recipeadmin.save_recipe(st.data, m[1], body)
                self._why = 'invalid' if not ok else '-'
                if ok: st.publish()
                return self._send(200 if ok else 422, {'ok': ok, 'saved': m[1]} if ok else {'ok': False, 'errors': errs})
            if method == 'POST' and p == '/recipes':
                ok, r = recipeadmin.create_recipe(st.data, body)
                self._why = 'invalid' if not ok else '-'
                if ok: st.publish()
                return self._send(200 if ok else 422, {'ok': True, 'slug': r} if ok else {'ok': False, 'errors': r})
            if method == 'PUT' and p == '/plan':
                ok, errs = recipeadmin.write_plan(st.data, body)
                self._why = 'invalid' if not ok else '-'
                return self._send(200 if ok else 422, {'ok': ok} if ok else {'ok': False, 'errors': errs})
            if method == 'POST' and p == '/staples/rename':
                ok, r = staples.rename(st.data, body.get('old'), body.get('new'), body.get('group'))
                self._why = 'invalid' if not ok else '-'
                return self._send(200 if ok else 422, dict(r, ok=True) if ok else {'ok': False, 'errors': r})
            if method == 'POST' and p == '/shop':
                return self._send(200, recipeadmin.shop(st.data, list(body.get('recipes') or []), list(body.get('groups') or [])))
            if method == 'POST' and p == '/shop/merge':
                return self._send(200, recipeadmin.merge(st.data, list(body.get('recipes') or []), list(body.get('groups') or []), [str(h) for h in (body.get('have') or [])], body.get('commit') is True))
            if method == 'POST' and p == '/publish':
                return self._send(200, st.publish())
            if method == 'POST' and p == '/import':
                return self._send(200, recipeadmin.do_import(st.data, body))
            en = engine(st)
            if method == 'POST' and p == '/cook/menu-start':
                name=body.get('slug');revision=body.get('recipe_revision');eat=body.get('eat');request_id=body.get('request_id')
                if not isinstance(name,str) or not re.fullmatch(r'[a-z0-9-]+',name) or not isinstance(revision,str) or not re.fullmatch(r'[a-f0-9]{64}',revision) or not isinstance(eat,str) or not EAT_RE.fullmatch(eat):return self._send(400,{'ok':False,'why':'invalid selection'})
                with recipeadmin._WRITE_LOCK:
                    selected=st.recipe(name)
                    if not isinstance(selected,dict) or not hmac.compare_digest(str(selected.get('_revision','')),revision):return self._send(409,{'ok':False,'why':'recipe changed'})
                    selected.pop('_revision',None);selected.pop('slug',None)
                    steps=selected.get('steps') or []
                    leads=[x.get('before',0) for x in steps if isinstance(x,dict)] if isinstance(steps,list) else []
                    if any(type(v) is not int or not 0<=v<=600 for v in leads):return self._send(409,{'ok':False,'why':'invalid recipe'})
                    earliest=display_menu.ready_minutes(en.now(),max(leads,default=0))
                    if earliest>=1440:return self._send(409,{'ok':False,'why':'recipe would finish tomorrow'})
                    chosen=int(eat[:2])*60+int(eat[3:]);chosen=max(chosen,earliest);eat='%02d:%02d'%(chosen//60,chosen%60)
                result=en.start_from_display(selected,name,eat,request_id)
                return self._send(200 if result.get('ok') else 409,result)
            if method == 'POST' and p == '/cook':
                code, obj = start_cook(st, body.get('recipe') or body.get('name'), str(body.get('eat', '')), body.get('resume') is True)
                self._why = 'rejected' if code >= 400 else '-'
                return self._send(code, obj)
            if method == 'POST' and p == '/cook/stop':
                return self._send(200, en.stop_cook())
            if method == 'POST' and p == '/cook/display-actions':
                result=en.display_actions(body.get('revision'),body.get('actions'))
                return self._send(200 if result.get('ok') else 409,result)
            if method == 'POST' and p == '/cook/display-action':
                result=en.display_action(body.get('revision'),body.get('action'),body.get('item_id'))
                return self._send(200 if result.get('ok') else 409,result)
            row = int(body.get('row', 0))
            if method == 'POST' and p == '/cook/done': return self._send(200, en.done(row, body.get('did') is True))
            if method == 'POST' and p == '/cook/ack': return self._send(200, en.ack(row))
            if method == 'POST' and p == '/cook/tick': return self._send(200, en.tick_prep(row))
            if method == 'POST' and p == '/cook/delay': return self._send(200, en.delay(int(body.get('minutes', 5)), row))
            if method == 'POST' and p in ('/oven/start', '/oven/set', '/oven/stop'):
                act = p.split('/')[-1]
                spec = {'action': act}
                for k in ('temp', 'program', 'minutes'):
                    if k in body: spec[k] = body[k]
                if act != 'stop' and not isinstance(body.get('temp', 0 if act == 'start' else None), int):
                    self._why = 'bad_parameter'; return self._send(422, {'ok': False, 'errors': ['temp must be a whole number']})
                if isinstance(spec.get('temp'), int) and not 30 <= spec['temp'] <= 300:
                    self._why = 'bad_parameter'; return self._send(422, {'ok': False, 'errors': ['temp 30-300']})
                return self._send(200, {'ok': en.oven_action(spec), 'live': en.guard()[0]})
            self._why = 'not_found'
            self._send(404, {'ok': False})

        def log_message(self, *a):
            pass
    return H


def push(opts, manifest, now=None, opener=None, log=print):
    """POST this add-on's manifest and status to the Orchestrator (the broker releases a secret only to a module whose pushed
    manifest declares it). Off unless ingest_url + ingest_token are set. Never raises. The token is never printed."""
    url, token = opts.get('ingest_url'), opts.get('ingest_token')
    if not url or not token:
        return False
    now = time.time() if now is None else now
    name = manifest['name']
    body = json.dumps({'source': name, 'manifests': [manifest],
                       'status': [{'name': name, 'probed_at': now, 'checks': [{'type': 'http', 'ok': True, 'detail': 'running'}]}]}).encode()
    try:
        req = urllib.request.Request(url.rstrip('/') + '/ingest', data=body, method='POST',
                                     headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        with (opener or urllib.request.urlopen)(req, timeout=5) as r:
            return r.status == 200
    except Exception as e:
        ihlog.report(log, 'ih push', e, secrets=ihlog.secret_values(opts))
        return False


def main():
    lg = logging.getLogger('ih_cooking'); lg.setLevel(logging.INFO)
    sh = logging.StreamHandler(sys.__stdout__); sh.setFormatter(logging.Formatter('%(asctime)s %(message)s', '%H:%M:%S')); lg.addHandler(sh)
    opts = cooking.load_options(os.environ.get('IHA_OPTIONS', '/data/options.json'))
    st = cooking.Store(os.environ.get('IHA_DATA', '/data'), os.path.join(HERE, 'seed_recipes'), opts, log=lg.info)
    ihlog.startup(lg.info, 'ih_cooking', cooking.VERSION, secrets=st.secrets, data=st.data, cook_mode=opts['cook']['mode'])
    with open(os.path.join(HERE, 'manifest.json'), encoding='utf-8') as handle:
        manifest = json.load(handle)
    push(opts, manifest, log=lg.info)   # before the first lookup, so the broker knows what this add-on declares
    link = brokerlookup.Lookup(opts, opts['cook']['discord_token'], st.set_discord_token, lg.info)
    link.refresh()                      # before the engine and the status line below
    en = st.make_engine()
    link.start()

    def pusher():
        while True:
            time.sleep(PUSH_EVERY); push(opts, manifest, log=lg.info)
    threading.Thread(target=pusher, daemon=True).start()
    st.make_fresh_publisher().start()   # fact cooking/fresh_dates for the shop checklist; does nothing when the facts options are empty
    import weeklypost
    weeklypost.ClashPoster(st).start(); weeklypost.PlanPublisher(st).start()   # both do nothing unless their options are set
    ok, why = en.guard(force=True)
    lg.info('ih_cooking %s ready: %d recipes; token %s; ha token %s; cook_mode=%s live=%s (%s); discord %s', cooking.VERSION, len(st.recipes()),
            'set' if opts['api_token'] else 'NOT set (all requests refused)', 'set' if opts['ha_token'] else 'not set', opts['cook']['mode'], ok, why,
            'token set' if opts['cook']['discord_token'] else 'token not set')
    ing = ThreadingHTTPServer(('0.0.0.0', INGRESS_PORT), make_handler(st, ingress=True))
    threading.Thread(target=ing.serve_forever, daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0', PORT), make_handler(st)).serve_forever()


if __name__ == '__main__':
    main()

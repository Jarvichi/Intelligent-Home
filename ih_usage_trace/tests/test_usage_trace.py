"""ih_usage_trace: database, endpoint auth, shadow/live, jump flag, retention, page files."""
import json, os, re, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ADDON = ROOT / 'ih_usage_trace'
sys.path.insert(0, str(ADDON / 'app'))
import main as M
import store as S

NOW = 1_800_000_000


class Clock:
    def __init__(self, t=NOW): self.t = t
    def __call__(self): return self.t


def mk(clock=None):
    d = tempfile.mkdtemp()
    return S.UsageStore(d, clock=clock or Clock())


def samples(vals, step=300, start=NOW - 3000):
    return [{'ts': start + i * step, 'session': v, 'week': 10.0, 'pace': 0} for i, v in enumerate(vals)]


class Db(unittest.TestCase):
    def test_schema_and_samples(self):
        st = mk()
        self.assertEqual(st.db.schema_version(), len(S.MIGRATIONS))
        self.assertTrue(st.add_sample('3.0', '20.5', '-1', ts=NOW - 10))
        self.assertFalse(st.add_sample('unavailable', 'unknown', None))
        self.assertEqual(st.series(), [{'ts': NOW - 10, 'session': 3.0, 'week': 20.5, 'pace': -1.0}])

    def test_event_open_then_close_by_ref(self):
        st = mk()
        a = st.add_event('Worker', 'task 5', start=NOW - 100, ref='r1')
        self.assertEqual(a['source'], 'worker'); self.assertIsNone(a['end']); self.assertTrue(a['open'])
        b = st.add_event('worker', 'task 5', start=NOW - 100, end=NOW - 40, ref='r1')
        self.assertEqual(b['id'], a['id']); self.assertEqual(b['end'], NOW - 40)
        self.assertEqual(len(st.events()), 1)

    def test_event_validation_and_text_is_trimmed(self):
        st = mk()
        with self.assertRaises(S.BadInput): st.add_event('', 'x')
        with self.assertRaises(S.BadInput): st.add_event('a', 'x', start=NOW, end=NOW - 5)
        with self.assertRaises(S.BadInput): st.add_event('a', 'x', start='not a time')
        e = st.add_event('a', 'y' * 500, start='2026-11-25T10:00:00Z')
        self.assertEqual(len(e['label']), S.MAX_TEXT)
        self.assertEqual(e['start_iso'], '2026-11-25T10:00:00Z')

    def test_retention(self):
        c = Clock(); st = mk(c)
        old = NOW - 61 * 86400
        st.add_sample(1, 1, 0, ts=old); st.add_sample(2, 2, 0, ts=NOW - 5)
        st.add_event('a', 'old', start=old, end=old + 60); st.add_event('a', 'new', start=NOW - 5, end=NOW)
        self.assertEqual(st.purge(60), (1, 1))
        self.assertEqual(st.counts(), {'series': 1, 'events': 1})


class Jumps(unittest.TestCase):
    def ev(self, s, e): return {'start': s, 'end': e}

    def test_unattributed_flagged_and_event_clears_it(self):
        sm = samples([1, 1.5, 4, 4])            # +2.5 between samples 1 and 2
        j = S.find_jumps(sm, [], 2.0, NOW)
        self.assertEqual([(x['metric'], x['rise']) for x in j], [('session', 2.5)])
        step = (sm[1]['ts'], sm[2]['ts'])
        self.assertEqual(S.find_jumps(sm, [self.ev(step[0] + 10, step[0] + 20)], 2.0, NOW), [])
        self.assertEqual(len(S.find_jumps(sm, [self.ev(step[0] - 600, step[0] - 300)], 2.0, NOW)), 1)   # an event before the step does not explain it

    def test_open_event_covers_and_threshold_and_resets(self):
        sm = samples([1, 3.9, 0, 5])
        self.assertEqual(S.find_jumps(sm, [self.ev(sm[0]['ts'], None)], 2.0, NOW), [])
        self.assertEqual(len(S.find_jumps(sm, [], 3.0, NOW)), 1)   # 3.9-1=2.9 no; 0->5 yes
        self.assertEqual([x['rise'] for x in S.find_jumps(sm, [], 2.0, NOW)], [2.9, 5.0])

    def test_gap_not_flagged_and_week_measured(self):
        sm = [{'ts': NOW - 5000, 'session': 1, 'week': 1, 'pace': 0}, {'ts': NOW, 'session': 9, 'week': 9, 'pace': 0}]
        self.assertEqual(S.find_jumps(sm, [], 2.0, NOW), [])
        sm = [{'ts': NOW - 300, 'session': 1, 'week': 1, 'pace': 0}, {'ts': NOW, 'session': 1, 'week': 4, 'pace': 0}]
        self.assertEqual([x['metric'] for x in S.find_jumps(sm, [], 2.0, NOW)], ['week'])


class Http(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.store = mk(self.clock)
        self.opts = {'api_token': 'secret-token', 'mode': 'shadow', 'retention_days': 60, 'jump_threshold': 2.0}
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), M.make_api_handler(self.store, self.opts))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); M.DBTHREAD.submit(self.store.db.close).result()

    def call(self, method, path, body=None, token='secret-token'):
        h = {'Content-Type': 'application/json'}
        if token: h['Authorization'] = 'Bearer ' + token
        r = urllib.request.Request(self.base + path, method=method, data=None if body is None else json.dumps(body).encode(), headers=h)
        try:
            with urllib.request.urlopen(r, timeout=5) as x: return x.status, json.loads(x.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

    def test_health_open_everything_else_needs_token(self):
        with urllib.request.urlopen(self.base + '/healthz', timeout=5) as x: self.assertEqual(x.read(), b'ok')
        for m, p in (('GET', '/events'), ('GET', '/series'), ('GET', '/status'), ('POST', '/events')):
            self.assertEqual(self.call(m, p, {} if m == 'POST' else None, token=None)[0], 401)
            self.assertEqual(self.call(m, p, {} if m == 'POST' else None, token='wrong')[0], 401)

    def test_empty_token_refuses_all(self):
        self.opts['api_token'] = ''
        self.assertEqual(self.call('GET', '/events', token='')[0], 401)
        self.assertEqual(self.call('GET', '/events', token='x')[0], 401)

    def test_shadow_stores_nothing_live_stores(self):
        code, r = self.call('POST', '/events', {'source': 'worker', 'label': 'task 1'})
        self.assertEqual((code, r), (200, {'stored': False, 'shadow': True}))
        self.assertEqual(self.call('GET', '/events')[1]['events'], [])
        self.opts['mode'] = 'live'
        code, r = self.call('POST', '/events', {'source': 'worker', 'label': 'task 1', 'ref': 'a'})
        self.assertTrue(r['stored'])
        self.assertEqual(len(self.call('GET', '/events')[1]['events']), 1)
        self.assertEqual(len(self.call('GET', '/events?source=assistant')[1]['events']), 0)

    def test_bad_posts(self):
        self.opts['mode'] = 'live'
        self.assertEqual(self.call('POST', '/events', {'source': 'a'})[0], 400)
        self.assertEqual(self.call('POST', '/events', {'source': 'a', 'label': 'b', 'text': 'hello'})[0], 400)   # no message text field exists
        self.assertEqual(self.call('POST', '/events', [1])[0], 400)

    def test_series_has_jumps(self):
        self.store.add_sample(1, 1, 0, ts=NOW - 300); self.store.add_sample(5, 1, 0, ts=NOW)
        r = self.call('GET', '/series')[1]
        self.assertEqual(len(r['series']), 2); self.assertEqual(r['jumps'][0]['rise'], 4.0)


class DashboardIngress(unittest.TestCase):
    def test_dashboard_config_is_ingress_only_and_excludes_secrets(self):
        opts = {'api_token': 'not-returned', 'session_entity': 'sensor.example_session_usage',
                'week_entity': 'sensor.example_week_usage', 'pace_entity': 'sensor.example_week_usage_pace'}
        def request(peer):
            srv = ThreadingHTTPServer(('127.0.0.1', 0), M.make_ui_handler(None, opts, peer=peer))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                url = 'http://127.0.0.1:%d/api/dashboard-config' % srv.server_address[1]
                try:
                    with urllib.request.urlopen(url, timeout=5) as res:
                        return res.status, json.loads(res.read())
                except urllib.error.HTTPError as error:
                    return error.code, None
            finally:
                srv.shutdown(); srv.server_close()
        code, config = request('127.0.0.1')
        self.assertEqual(code, 200)
        self.assertEqual(set(config), {'session_entity', 'week_entity', 'pace_entity'})
        self.assertEqual(request('different-peer')[0], 403)


class Countdown(unittest.TestCase):
    def smp(self, pace, age=60): return {'ts': NOW - age, 'session': 1, 'week': 2, 'pace': pace}

    def test_over_pace_counts_down_like_the_ha_sensor(self):
        c = S.countdown(self.smp(10.0), NOW)
        self.assertEqual(c['state'], 'counting')
        self.assertEqual(c['hours_until_under'], 16.8)                  # 10 / (100/168), the sensor's formula
        self.assertEqual(c['target_ts'], NOW - 60 + 16.8 * 3600)
        self.assertEqual((c['pace'], c['sample_ts'], c['server_ts'], c['age_s']), (10.0, NOW - 60, NOW, 60))

    def test_under_pace_is_zero_hours(self):
        c = S.countdown(self.smp(-3.5), NOW)
        self.assertEqual((c['state'], c['hours_until_under']), ('under', 0.0))

    def test_exactly_at_target(self):
        c = S.countdown(self.smp(0), NOW)
        self.assertEqual((c['state'], c['hours_until_under'], c['target_ts']), ('under', 0.0, NOW - 60))

    def test_target_already_passed_is_under(self):
        # pace 0.1 -> 0.168 h = 605 s after the sample; sample is 700 s old and still fresh
        self.assertEqual(S.countdown(self.smp(0.1, age=700), NOW)['state'], 'under')

    def test_stale_or_missing_is_no_data(self):
        self.assertEqual(S.countdown(self.smp(10.0, age=S.STALE_S), NOW)['state'], 'counting')     # exactly 15 min is still fresh
        c = S.countdown(self.smp(10.0, age=S.STALE_S + 1), NOW)
        self.assertEqual((c['state'], c['hours_until_under'], c['target_ts']), ('no_data', None, None))
        self.assertEqual(S.countdown(self.smp(None), NOW)['state'], 'no_data')
        self.assertEqual(S.countdown(None, NOW)['state'], 'no_data')

    def test_store_latest_and_endpoint(self):
        st = mk()
        self.assertIsNone(st.latest())
        self.assertEqual(M.dispatch(st, {}, 'GET', '/countdown', '', None)['state'], 'no_data')
        import time
        st.add_sample(1, 2, 5.0, ts=int(time.time()) - 30)
        r = M.dispatch(st, {}, 'GET', '/countdown', '', None)
        self.assertEqual((r['state'], r['hours_until_under']), ('counting', 8.4))


class Options(unittest.TestCase):
    def test_defaults_and_bounds(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, 'o.json')
        o = M.load_options(p)
        self.assertEqual((o['mode'], o['retention_days'], o['jump_threshold']), ('shadow', 60, 2.0))
        self.assertEqual(o['session_entity'], 'sensor.claude_usage_session_usage')
        open(p, 'w').write(json.dumps({'mode': 'bogus', 'retention_days': 9999, 'jump_threshold': 'x', 'api_token': ' t '}))
        o = M.load_options(p)
        self.assertEqual((o['mode'], o['retention_days'], o['jump_threshold'], o['api_token']), ('shadow', 365, 2.0, 't'))


class Sampler(unittest.TestCase):
    def test_sample_once_and_failure(self):
        st = mk()
        class HA:
            def state(self, e): return {'a': '4.0', 'b': '9.0', 'c': '-1.0'}[e]
        opts = {'session_entity': 'a', 'week_entity': 'b', 'pace_entity': 'c'}
        self.assertTrue(M.sample_once(st, HA(), opts))
        class Bad:
            def state(self, e): raise RuntimeError('down')
        self.assertFalse(M.sample_once(st, Bad(), opts))


    def test_discovers_only_one_matching_account(self):
        class FakeHA:
            def __init__(self, accounts):
                self.states = {('sensor.claude_usage_' + account + suffix): value
                               for account in accounts for suffix, value in
                               (('_session_usage', '12'), ('_week_usage', '34'), ('_week_usage_pace', '2'))}
            def state(self, entity): return self.states.get(entity)
            def get(self, path): return [{'entity_id': key, 'state': value} for key, value in self.states.items()]
        opts = dict(M.DEFAULTS)
        st = mk()
        self.assertTrue(M.sample_once(st, FakeHA(['one']), opts))
        self.assertEqual(st.latest()['week'], 34)
        self.assertEqual(opts['week_entity'], 'sensor.claude_usage_one_week_usage')
        opts = dict(M.DEFAULTS)
        self.assertFalse(M.sample_once(mk(), FakeHA(['one', 'two']), opts))
        self.assertEqual(opts, M.DEFAULTS)
        opts = dict(M.DEFAULTS, week_entity='sensor.claude_usage_two_week_usage')
        self.assertTrue(M.sample_once(mk(), FakeHA(['one', 'two']), opts))
        self.assertEqual(opts['session_entity'], 'sensor.claude_usage_two_session_usage')
        opts = dict(M.DEFAULTS, week_entity='sensor.unrelated')
        M.sample_once(mk(), FakeHA(['one']), opts)
        self.assertEqual(opts['session_entity'], M.DEFAULTS['session_entity'])


class Files(unittest.TestCase):
    UI = ADDON / 'app' / 'ui'

    def test_shared_copies_nav_filter_and_safe_script(self):
        page = (self.UI / 'index.html').read_text(); css = (self.UI / 'ui.css').read_text(); js = (self.UI / 'ui.js').read_text()
        self.assertIn('<ih-nav data-home-href="/app/32c8114c_ih_orchestrator"', page)
        self.assertEqual((self.UI / 'ih-ui.js').read_text(), (ROOT / 'ih_ui' / 'components.js').read_text())
        self.assertEqual((self.UI / 'ih-ui.css').read_text(), (ROOT / 'ih_ui' / 'tokens.css').read_text())
        self.assertEqual((self.UI / 'ih-patterns.css').read_text(), (ROOT / 'ih_ui' / 'patterns.css').read_text())
        self.assertEqual((self.UI / 'ih-elements.js').read_text(), (ROOT / 'ih_ui' / 'elements.js').read_text())
        self.assertEqual((self.UI / 'ih-elements.css').read_text(), (ROOT / 'ih_ui' / 'elements.css').read_text())
        for part in ('<ih-filter-panel id="events-filter"', '<ih-table id="events"',
                     '<ih-table id="jumps"', '<ih-segmented id="sections"', 'variant="mode"', 'src="ih-elements.js"'): self.assertIn(part, page)
        for hook in ('id="clock"', 'role="timer"'): self.assertIn(hook, page)
        for asset in ('/ih-elements.js', '/ih-elements.css'): self.assertIn(asset, (ADDON / 'app' / 'main.py').read_text())
        for gone in ('<table', 'f-clear', 'u-tabs'): self.assertNotIn(gone, page)
        self.assertIn('/countdown', js)
        for bad in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'eval(', 'confirm(', 'alert('): self.assertNotIn(bad, js)

    def test_day_plan_view_is_gone_and_tabs_match_panels(self):
        page = (self.UI / 'index.html').read_text(); js = (self.UI / 'dashboard.js').read_text()
        for gone in ('panel-today', 'data-value="today"', 'plan-table', 'plan-filter'): self.assertNotIn(gone, page)
        for gone in ('claude_day_plan', 'updatePlan', 'planTable', "'today'"): self.assertNotIn(gone, js)
        tabs = re.findall(r'<button data-value="([a-z]+)">', page)
        self.assertEqual(tabs, ['usage', 'traces', 'weekly'])
        self.assertEqual(tabs, re.findall(r'id="panel-([a-z]+)"', page))
        self.assertIn('[%s].forEach' % ', '.join("'%s'" % t for t in tabs), js)

    def test_zoom_page_wiring_and_node_maths(self):
        page = (self.UI / 'index.html').read_text(); js = (self.UI / 'ui.js').read_text()
        for hook in ('id="z-in"', 'id="z-out"', 'id="z-reset"', 'src="zoomlib.js"'): self.assertIn(hook, page)
        self.assertLess(page.index('zoomlib.js'), page.index('src="ui.js"'))
        self.assertIn('pointermove', js); self.assertIn('wheel', js)
        for preset in ('3600', '21600'): self.assertIn("['%s'" % preset, js)
        import shutil, subprocess
        node = shutil.which('node')
        if not node: self.skipTest('node not installed')
        r = subprocess.run([node, str(ADDON / 'tests' / 'zoomlib.test.js')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_versions_in_step_and_meta(self):
        cfg = (ADDON / 'config.yaml').read_text()
        ver = [l.split('"')[1] for l in cfg.splitlines() if l.startswith('version:')][0]
        self.assertEqual(json.loads((ADDON / 'app' / 'manifest.json').read_text())['version'], ver)
        self.assertEqual(M.VERSION, ver)
        self.assertRegex((ADDON / 'CHANGELOG.md').read_text(), r'## \[?' + re.escape(ver))
        for flag in ('boot: auto', 'watchdog:', 'ingress: true', 'mode: "shadow"'): self.assertIn(flag, cfg)
        self.assertTrue((ROOT / 'ih_meta' / 'ih_usage_trace.json').exists())


class PageScriptIds(unittest.TestCase):
    def test_reset_text_targets_exist(self):
        import re
        ui = os.path.join(os.path.dirname(__file__), '..', 'app', 'ui')
        js, html = open(os.path.join(ui, 'dashboard.js')).read(), open(os.path.join(ui, 'index.html')).read()
        for i in re.findall(r"resetText\('([a-z-]+)'", js):
            self.assertIn('id="%s"' % i, html, i)


if __name__ == '__main__':
    unittest.main()

"""Jobs page: filter/sort/summary logic (run with node) and the read-only API payload."""
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, '..', 'app'))
import ui_server


class PageDefaultsTests(unittest.TestCase):
    def test_list_opens_problem_first(self):
        page = open(os.path.join(HERE, '..', 'app', 'ui', 'index.html'), encoding='utf-8').read()
        self.assertIn('<ih-table id="jobs" noun="jobs" sort="status" dir="asc">', page)


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class LogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = dict(os.environ, TZ='Europe/London')
        cls.r = json.loads(subprocess.run(['node', os.path.join(HERE, 'jobs_ui_logic_check.js')], check=True, capture_output=True, text=True, env=env).stdout)

    def test_next_run_sorts_by_time_not_text(self):
        # Due tomorrow must come after due later today (the mock-up sorted the text "03:20 tomorrow" first).
        self.assertEqual(self.r['next'], ['overdue', 'soon', 'later_today', 'tomorrow', 'never'])

    def test_last_run_newest_first_missing_last(self):
        self.assertEqual(self.r['last'], ['d', 'b', 'a', 'c'])

    def test_name_and_runs(self):
        self.assertEqual(self.r['name'], ['A', 'b', 'c'])
        self.assertEqual(self.r['runs'], ['y', 'x', 'z', 'w'])

    def test_filters(self):
        self.assertEqual(self.r['fLive'], ['car_log', 'birthday'])
        self.assertEqual(self.r['fDry'], ['bus_watch'])
        self.assertEqual(self.r['fOff'], ['brain_stats'])
        self.assertEqual(self.r['fWait'], ['birthday'])
        self.assertEqual(self.r['fSearch'], ['car_log'])
        self.assertEqual(self.r['fNone'], 0)
        self.assertEqual(self.r['counts'], {'all': 4, 'live': 2, 'dry': 1, 'off': 1, 'wait': 1})

    def test_summary(self):
        s = self.r['sum']
        self.assertEqual(s['failing'], ['bad'])
        self.assertEqual(s['errors'], 2)            # the switched-off job's errors are not counted
        self.assertEqual(s['last'], 'builtin')   # 30 s before the check beats 09:25
        self.assertEqual(s['next'], 'bad')
        self.assertEqual(s['waiting'], 2)
        self.assertEqual(s['groups'], {'daily': 1, 'on an event': 1})
        self.assertEqual((s['live'], s['dry'], s['off']), (4, 1, 1))

    def test_mode_chip_only_when_not_normal(self):
        c = self.r['chip']
        self.assertIsNone(c['live']); self.assertEqual(c['dry'], 'Test mode'); self.assertEqual(c['off'], 'Off'); self.assertEqual(c['paused'], 'Paused')

    def test_plain_error_and_pr_guard(self):
        e = self.r['err']
        self.assertEqual(e['guard']['openPr'], False)
        self.assertIn('ih-x', e['guard']['title']); self.assertIn('Ask Forge', e['guard']['help'])
        self.assertEqual(e['link']['openPr'], True); self.assertEqual(e['link']['url'], 'https://github.com/o/r/pull/1')
        self.assertEqual(e['empty']['title'], 'No error was reported')

    def test_attention_names_failing_jobs_and_down_family(self):
        self.assertEqual(self.r['attn'], ['bad', 'Trust'])
        self.assertEqual(self.r['child']['up'], False)

    def test_plain_words(self):
        self.assertEqual(self.r['sched'], ['daily at 18:00', 'every 10 min', 'every 1 hour', 'every 6 hours', 'always on, every 90 s', 'when something happens', 'not scheduled'])
        self.assertEqual(self.r['when'], ['09:25', '03:20 tomorrow', '22:30 yesterday', None])
        self.assertEqual(self.r['why'][0], 'Test mode: it has not been set live')
        self.assertEqual(self.r['why'][2:], ['something odd', 'Not reported'])
        self.assertEqual(self.r['words'], ['Test mode', 'Background task', 'Built-in job'])


class PayloadTests(unittest.TestCase):
    STATUS = {
        'jobs': {'backupstore': {'mode': 'dry', 'why': 'mode option is dry', 'runs': 0, 'errors': 0, 'last_ok': None, 'last_run_s': None, 'last_mode': None, 'last_error': None, 'last_trigger': 'x'}},
        'plugins': {
            'car_log': {'mode': 'live', 'why': 'live', 'runs': 3, 'errors': 1, 'last_ok': False, 'last_run': '2026-11-05T09:00:00+00:00',
                        'next_run': '2026-11-05T09:10:00+00:00', 'last_mode': 'live', 'last_error': 'boom', 'schedule': {'kind': 'every', 'minutes': 10, 'secret': 'x'}},
            'weird': {'mode': 'off', 'schedule': {'kind': 'bogus'}},
            'bad_item': 'nope'},
        'children': {'backupstore': {'name': 'ih_jobs_backup', 'title': 'Intelligent Home - Jobs - Backup', 'version': '0.1.6', 'mode': 'live', 'up': True, 'healthy': True, 'seen_s_ago': 4, 'sampled_at': 1}},
        'secret_option': 'must not pass'}

    def test_rows_keep_every_old_field(self):
        p = ui_server.jobs_payload(self.STATUS, 100.0)
        self.assertTrue(p['available'])
        self.assertEqual(p['checked_at'], 100.0)
        rows = {r['name']: r for r in p['jobs']}
        self.assertEqual(set(rows), {'backupstore', 'car_log', 'weird'})
        for field in ('mode', 'runs', 'errors', 'last_ok', 'last_run', 'last_run_s', 'next_run', 'last_mode', 'last_error', 'why', 'name', 'kind'):
            self.assertIn(field, rows['car_log'])
        self.assertEqual(rows['car_log']['kind'], 'Plugin')
        self.assertEqual(rows['backupstore']['kind'], 'Built-in job')
        self.assertNotIn('last_trigger', rows['backupstore'])

    def test_schedule_is_cleaned(self):
        rows = {r['name']: r for r in ui_server.jobs_payload(self.STATUS, 1)['jobs']}
        self.assertEqual(rows['car_log']['schedule'], {'kind': 'every', 'minutes': 10})
        self.assertIsNone(rows['weird']['schedule'])
        self.assertIsNone(rows['backupstore']['schedule'])

    def test_children_pass_only_known_fields(self):
        p = ui_server.jobs_payload(self.STATUS, 1)
        self.assertEqual(p['children'], [{'key': 'backupstore', 'title': 'Intelligent Home - Jobs - Backup', 'version': '0.1.6', 'mode': 'live', 'up': True, 'healthy': True, 'seen_s_ago': 4}])
        self.assertNotIn('must not pass', json.dumps(p))

    def test_missing_sections_do_not_crash(self):
        p = ui_server.jobs_payload({}, 1)
        self.assertEqual((p['jobs'], p['children']), ([], []))

    def test_page_assets_are_served_and_exist(self):
        for url, name in ui_server.ASSETS.items():
            self.assertTrue(os.path.exists(os.path.join(ui_server.ROOT, name)), name)
        self.assertEqual(ui_server.ASSETS['/jobs-logic.js'], 'jobs-logic.js')

    def test_stale_notes_and_separate_cards_are_gone(self):
        html = open(os.path.join(ui_server.ROOT, 'index.html')).read()
        js = open(os.path.join(ui_server.ROOT, 'ui.js')).read()
        self.assertNotIn('bus-card', html); self.assertNotIn('api/bus-types', js)
        self.assertNotIn('Bus types', html); self.assertNotIn('href="batteries"', html)
        self.assertNotIn('family-card', html); self.assertNotIn('trust-card', html)
        self.assertTrue(os.path.exists(os.path.join(ui_server.ROOT, 'batteries.html')))   # route kept
        self.assertFalse(hasattr(ui_server, 'bus_call')); self.assertTrue(hasattr(ui_server.Handler, 'do_POST'))  # battery stock only


if __name__ == '__main__':
    unittest.main()


class BatteryPayloadTests(unittest.TestCase):
    def test_shape_sort_and_due(self):
        from datetime import date
        fc = {'a': {'n': 'Far', 'p': '80', 'c': '2027-03-01', 'e': '2027-03-08', 'a': 'Hall', 'k': 'Sensor'},
              'b': {'n': 'Soon', 'p': '60', 'c': '2026-12-20', 'e': '2026-12-27'},
              'c': {'n': 'Low', 'p': '20', 'c': '', 'e': ''}, 'd': 'junk'}
        out = ui_server.battery_payload(fc, [{'line': 'one'}, 'two', {'x': 1}], 'live', date(2026, 12, 11))
        self.assertEqual([r['name'] for r in out['forecast']], ['Soon', 'Far', 'Low'])
        self.assertEqual([r['due'] for r in out['forecast']], [True, False, True])
        self.assertEqual(out['swap_log'], ['two', 'one'])
        self.assertEqual(out['mode'], 'live')

    def test_audit_rows(self):
        rows = [{'type': 'AA', 'entity': 'input_number.battery_stock_aa', 'devices': 11, 'cells': 32, 'stock': 35, 'status': 'OK', 'list': 'x'},
                {'type': 'bad', 'entity': 'light.x'}, 'junk']
        a = ui_server.battery_audit_rows(rows)
        self.assertEqual(len(a), 1); self.assertEqual((a[0]['type'], a[0]['cells'], a[0]['stock']), ('AA', 32, 35))
        self.assertEqual(ui_server.battery_audit_rows(None), [])

    def test_stock_change(self):
        class FakeHA:
            def __init__(s, v): s.v, s.calls = v, []
            def get(s, p): return {'state': str(s.v), 'attributes': {'max': 500}}
            def call_service(s, d, sv, data): s.calls.append((d, sv, data))
        ha = FakeHA(1.0)
        self.assertEqual(ui_server.stock_change({'type': 'AA', 'delta': -5}, ha), (200, {'ok': True, 'type': 'aa', 'stock': 0}))
        self.assertEqual(ha.calls[0][2], {'entity_id': 'input_number.battery_stock_aa', 'value': 0})
        self.assertEqual(ui_server.stock_change({'type': 'aa', 'delta': 1}, FakeHA(499.0))[1]['stock'], 500)
        for bad in ({'type': 'light.x', 'delta': 1}, {'type': '../a', 'delta': 1}, {'type': 'aa', 'delta': 0}, {'type': 'aa', 'delta': 'x'}, {'type': 'aa', 'delta': True}, {'type': 'aa', 'delta': 99}, None):
            self.assertEqual(ui_server.stock_change(bad, FakeHA(1))[0], 400)
        self.assertEqual(ui_server.stock_change({'type': 'aa', 'delta': 1}, FakeHA('unavailable'))[0], 404)

    def test_empty_and_bad(self):
        from datetime import date
        out = ui_server.battery_payload(None, 'x', 'weird', date(2026, 12, 11))
        self.assertEqual((out['forecast'], out['swap_log'], out['mode']), ([], [], 'unknown'))


class PropertyRouteTests(unittest.TestCase):
    """property_alert page: saved search, pause switch, kept results, refresh (no DMs)."""
    SEARCH = {'area': 'Testville', 'min_price': 100000, 'max_price': 400000, 'min_beds': 2, 'radius': 3.0, 'added_days': 7}

    def setUp(self):
        import tempfile
        self.d = tempfile.mkdtemp()

    def test_empty_payload(self):
        p = ui_server.property_payload(self.d)
        self.assertEqual((p['available'], p['search'], p['paused'], p['rows']), (True, None, False, []))
        self.assertIn(3.0, p['radii'])

    def test_save_search_validates_and_never_echoes_area_in_errors(self):
        code, out = ui_server.property_search(dict(self.SEARCH), self.d)
        self.assertEqual(code, 200)
        self.assertEqual(ui_server.property_payload(self.d)['search'], self.SEARCH)
        for bad in ({}, dict(self.SEARCH, radius=2.0), dict(self.SEARCH, added_days=5), dict(self.SEARCH, area=''), dict(self.SEARCH, max_price=True), 'x', None):
            code, out = ui_server.property_search(bad, self.d)
            self.assertEqual((code, out['ok']), (400, False))
            self.assertNotIn('Testville', json.dumps(out))
        self.assertEqual(ui_server.property_payload(self.d)['search'], self.SEARCH)

    def test_pause_needs_a_real_boolean(self):
        for bad in ({}, {'paused': 'yes'}, {'paused': 1}, None, []):
            self.assertEqual(ui_server.property_pause(bad, self.d)[0], 400)
        self.assertEqual(ui_server.property_pause({'paused': True}, self.d), (200, {'ok': True, 'paused': True}))
        self.assertIs(ui_server.property_payload(self.d)['paused'], True)
        ui_server.property_pause({'paused': False}, self.d)
        self.assertIs(ui_server.property_payload(self.d)['paused'], False)

    def test_refresh_stores_snapshot_sends_nothing_and_payload_reads_it(self):
        from datetime import datetime, timezone
        U = 'https://www.rightmove.co.uk/properties/'
        row = {'id': '7', 'price': 250000, 'price_text': '£250,000', 'beds': 2, 'type': 'Flat', 'address': 'A Road', 'url': U + '7', 'added': '2026-12-10', 'update': 'price_reduced'}

        class Http:
            calls = []
            def get_json(self, url, headers=None, timeout=0):
                self.calls.append(url)
                return {'ok': True, 'data': {'configured': True, 'cached': True, 'listings': [row, {'id': '8', 'url': 'https://evil.example/8'}], 'search': {'search_id': 'h'}}}
        http = Http()
        ui_server.property_search(dict(self.SEARCH), self.d)
        code, out = ui_server.property_refresh({}, self.d, http=http, options={'data_url': 'http://hub:1', 'data_token': 't'}, now=datetime(2026, 12, 15, tzinfo=timezone.utc))
        self.assertEqual((code, out), (200, {'ok': True, 'count': 1}))
        self.assertIn('area=Testville', http.calls[0])
        p = ui_server.property_payload(self.d)
        self.assertEqual([(r['id'], r['status'], r['price']) for r in p['rows']], [('7', 'price_cut', 250000)])
        self.assertIs(p['cached'], True)
        self.assertEqual(http.calls.__len__(), 2)          # Rightmove and Zoopla
        ui_server.property_payload(self.d)
        self.assertEqual(len(http.calls), 2)                      # opening the page never calls the hub

    def test_refresh_without_a_saved_search_says_so_and_never_calls_the_hub(self):
        class Http:
            calls = []
            def get_json(self, *a, **k): self.calls.append(a)
        h = Http()
        code, out = ui_server.property_refresh({}, self.d, http=h, options={'data_url': 'http://hub:1', 'data_token': 't'})
        self.assertEqual((code, out), (400, {'ok': False, 'error': 'No search saved yet. Enter the area and save to start the alert.'}))
        self.assertEqual(h.calls, [])

    def test_refresh_without_options_or_hub_fails_cleanly(self):
        ui_server.property_search(dict(self.SEARCH), self.d)
        self.assertEqual(ui_server.property_refresh({}, self.d, options={})[0], 502)
        import unittest.mock
        with unittest.mock.patch.dict(os.environ, {'IHJ_OPTIONS': os.path.join(self.d, 'missing.json')}):
            self.assertEqual(ui_server.property_refresh({}, self.d, options=None, http=object())[0], 503)   # no options file

    def test_routes_are_wired(self):
        src = open(os.path.join(HERE, '..', 'app', 'ui_server.py')).read()
        for r in ('/api/property/search', '/api/property/pause', '/api/property/refresh'):
            self.assertIn(r, src)

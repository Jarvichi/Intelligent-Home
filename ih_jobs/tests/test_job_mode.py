"""Make live / Make test: the add-on changes only its own plugin flag through a (fake) Supervisor, keeps the old options, restarts once."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import ui_server

OPTS = {'mode': 'dry', 'files_token': 'SECRET', 'plugins': [{'name': 'car_log', 'live': False, 'settings': '{"k":"v"}'}, {'name': 'birthday', 'live': True}]}


class FakeSup:
    def __init__(self, fail=False):
        self.opts = json.loads(json.dumps(OPTS)); self.calls = []; self.fail = fail
    def __call__(self, method, path, body=None, timeout=20):
        self.calls.append((method, path))
        if self.fail and method == 'POST': raise OSError('no')
        if path == '/addons/self/info': return {'result': 'ok', 'data': {'options': json.loads(json.dumps(self.opts))}}
        if path == '/addons/self/options': self.opts = body['options']; return {'result': 'ok'}
        raise AssertionError('unexpected path ' + path)


class ModeButton(unittest.TestCase):
    def run_it(self, body, sup, d):
        n = []
        out = ui_server.set_mode(body, sup=sup, restart=lambda: n.append(1), data_dir=d)
        return out, len(n)

    def test_make_live_changes_one_flag_keeps_the_rest_and_restarts_once(self):
        with tempfile.TemporaryDirectory() as d:
            sup = FakeSup()
            (code, out), restarts = self.run_it({'name': 'car_log', 'live': True}, sup, d)
            self.assertEqual((code, out['ok'], out['changed'], restarts), (200, True, True, 1))
            self.assertTrue(sup.opts['plugins'][0]['live'])
            self.assertTrue(sup.opts['plugins'][1]['live'])
            self.assertEqual(sup.opts['files_token'], 'SECRET'); self.assertEqual(sup.opts['plugins'][0]['settings'], '{"k":"v"}')
            self.assertNotIn('SECRET', json.dumps(out))
            self.assertTrue(all(p.startswith('/addons/self/') for _, p in sup.calls))   # only this add-on, never another
            keep = os.path.join(d, ui_server.MODE_BACKUP)
            self.assertEqual(json.load(open(keep)), OPTS)
            self.assertEqual(os.stat(keep).st_mode & 0o777, 0o600)

    def test_undo_restores_old_options(self):
        with tempfile.TemporaryDirectory() as d:
            sup = FakeSup()
            self.run_it({'name': 'car_log', 'live': True}, sup, d)
            (code, out), restarts = self.run_it({'undo': True}, sup, d)
            self.assertEqual((code, out['ok'], restarts), (200, True, 1))
            self.assertEqual(sup.opts, OPTS)
            self.assertFalse(os.path.exists(os.path.join(d, ui_server.MODE_BACKUP)))

    def test_undo_without_backup_is_404(self):
        with tempfile.TemporaryDirectory() as d:
            sup = FakeSup(); (code, out), restarts = self.run_it({'undo': True}, sup, d)
            self.assertEqual((code, restarts, sup.calls), (404, 0, []))

    def test_same_value_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            sup = FakeSup(); (code, out), restarts = self.run_it({'name': 'birthday', 'live': True}, sup, d)
            self.assertEqual((code, out['changed'], restarts), (200, False, 0))
            self.assertEqual(sup.calls, [('GET', '/addons/self/info')])

    def test_unknown_name_and_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            sup = FakeSup()
            self.assertEqual(self.run_it({'name': 'nope', 'live': True}, sup, d)[0][0], 404)
            self.assertEqual(self.run_it({'name': 'car_log', 'live': 'yes'}, sup, d)[0][0], 400)
            self.assertEqual(self.run_it({'name': '../x', 'live': True}, sup, d)[0][0], 400)
            self.assertEqual(self.run_it('x', sup, d)[0][0], 400)
            self.assertEqual(sup.opts, OPTS)

    def test_supervisor_failure_restarts_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            (code, out), restarts = self.run_it({'name': 'car_log', 'live': True}, FakeSup(fail=True), d)
            self.assertEqual((code, out['ok'], restarts), (502, False, 0))


class PayloadFields(unittest.TestCase):
    def test_last_success_and_setting_pass_through(self):
        data = {'plugins': {'car_log': {'mode': 'dry', 'last_success': '2026-12-20T10:00:00', 'last_success_mode': 'live', 'secret': 'x'}}, 'jobs': {'metoffice': {'mode': 'dry'}}}
        out = ui_server.jobs_payload(data, 1.0, {'car_log': True})
        rows = {r['name']: r for r in out['jobs']}
        self.assertEqual((rows['car_log']['last_success'], rows['car_log']['last_success_mode'], rows['car_log']['live_set']), ('2026-12-20T10:00:00', 'live', True))
        self.assertNotIn('live_set', rows['metoffice']); self.assertNotIn('secret', rows['car_log'])

    def test_live_settings_read_names_and_flags_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'o.json'); json.dump(OPTS, open(p, 'w'))
            self.assertEqual(ui_server.plugin_live_settings(p), {'car_log': False, 'birthday': True})
            self.assertEqual(ui_server.plugin_live_settings(os.path.join(d, 'none')), {})


if __name__ == '__main__':
    unittest.main()

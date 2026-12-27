"""sensor.ih_status built from the orchestrator's own snapshot: same shape as the old ih_status_fetch.py output. Fake poster, no network."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import statussensor as S

SNAP = {'counts': {'OK': 2, 'FAIL': 1, 'UNKNOWN': 1}, 'stale': False, 'age_s': 12, 'total': 4, 'services': [
    {'name': 'ih_a', 'state': 'OK', 'kind': 'addon', 'description': 'A', 'version': '1.0', 'port': 8800, 'restore': 'stop it',
     'checks': [{'type': 'http', 'detail': '200 ok', 'ok': True}]},
    {'name': 'host_b', 'state': 'FAIL', 'kind': 'host', 'description': 'B', 'version': None, 'port': None, 'restore': 'restart b',
     'checks': [{'type': 'tmux', 'detail': 'gone', 'ok': False}, {'type': 'http', 'detail': 'down', 'ok': False}]}]}


class T(unittest.TestCase):
    def test_summary_text(self):
        self.assertEqual(S.summary({'OK': 3, 'FAIL': 0}), '3 OK, 0 FAIL')
        self.assertEqual(S.summary({'OK': 2, 'FAIL': 1, 'UNKNOWN': 1}), '2 OK, 1 FAIL, 1 unknown')
        self.assertEqual(S.summary({}), '0 OK, 0 FAIL')

    def test_rows_match_the_old_script(self):
        state, a = S.build(SNAP)
        self.assertEqual(state, '2 OK, 1 FAIL, 1 unknown')
        self.assertEqual((a['stale'], a['age_s'], a['total']), (False, 12, 4))
        r = a['rows']
        self.assertEqual(r[0], dict(name='ih_a', state='OK', kind='addon', description='A', checks='http: 200 ok', version='1.0', port=8800, restore=None))
        self.assertEqual(r[1]['checks'], 'tmux: gone (FAIL); http: down (FAIL)')
        self.assertEqual((r[1]['port'], r[1]['restore']), ('', 'restart b'))

    def test_modes(self):
        posts, logs = [], []
        post = lambda e, s, a: posts.append((e, s))
        self.assertFalse(S.once(lambda: SNAP, 'off', 'sensor.x', logs.append, post))
        self.assertFalse(S.once(lambda: SNAP, 'live', '', logs.append, post))
        self.assertFalse(S.once(lambda: SNAP, 'dry', 'sensor.x', logs.append, post))
        self.assertEqual(posts, [])
        self.assertTrue(S.once(lambda: SNAP, 'live', 'sensor.ih_status_ih', logs.append, post))
        self.assertEqual(posts, [('sensor.ih_status_ih', '2 OK, 1 FAIL, 1 unknown')])

    def test_loop_survives_errors_and_logs_once(self):
        S.logfail.ihlog._last.clear()   # report() holds back repeats of the same place
        logs, n = [], [0]
        def boom(e, s, a): raise OSError('x')
        def sleep(s): n[0] += 1
        S.loop(lambda: SNAP, 'live', 'sensor.x', 60, logs.append, boom, sleep, lambda: n[0] >= 3)
        self.assertEqual(logs, ['ih_status publish failed: OSError: x'])

    def test_post_state_needs_token(self):
        with self.assertRaises(RuntimeError):
            S.post_state('sensor.x', '1', {}, token='')

    def test_post_state_request(self):
        seen = {}
        class R:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def op(req, timeout): seen.update(url=req.full_url, auth=req.get_header('Authorization'), body=req.data); return R()
        self.assertEqual(S.post_state('sensor.x', '1', {'a': 1}, token='t', opener=op), 200)
        self.assertEqual((seen['url'], seen['auth']), ('http://supervisor/core/api/states/sensor.x', 'Bearer t'))


if __name__ == '__main__':
    unittest.main()

"""GET /dayplan: read-only day plan through the API and the ingress page route. Invented data only."""
import os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_api as T
import test_dayplan as TD
import main as APP
import dayplan as DP


class Endpoint(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.plan = DP.DayPlan(TD.FakeHA(), None, now=lambda: TD.NOW)
        self.srv = T.Server(self.dir, lambda s: APP.make_api_handler(s, lambda: {}, lambda: {'api_token': T.WORKER, 'owner_token': T.OWNER}, self.plan.build))
        self.bare = T.Server(self.dir, lambda s: APP.make_api_handler(s, lambda: {}, lambda: {'api_token': T.WORKER, 'owner_token': T.OWNER}))

    def tearDown(self):
        self.srv.stop()
        self.bare.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_needs_a_token(self):
        self.assertEqual(T.call(self.srv.port, 'GET', '/dayplan')[0], 401)

    def test_returns_rows_and_count_with_both_tokens(self):
        for tok in (T.WORKER, T.OWNER):
            code, r = T.call(self.srv.port, 'GET', '/dayplan', token=tok)
            self.assertEqual(code, 200)
            self.assertEqual((r['count'], r['jobs_today'], r['built']), (2, 2, '09:05'))
            self.assertEqual([x['kind'] for x in r['rows']], ['backup', 'message'])

    def test_uses_the_callers_own_task_store(self):
        T.call(self.srv.port, 'POST', '/tasks', {'title': 'Due today', 'due': '2026-12-03'}, T.WORKER)
        code, r = T.call(self.srv.port, 'GET', '/dayplan', token=T.WORKER)
        self.assertEqual(r['count'], 3)
        self.assertIn('Due today', [x['what'] for x in r['rows']])

    def test_post_is_not_allowed_and_unwired_is_404(self):
        self.assertEqual(T.call(self.srv.port, 'POST', '/dayplan', {}, T.WORKER)[0], 404)
        self.assertEqual(T.call(self.bare.port, 'GET', '/dayplan', token=T.WORKER)[0], 404)


if __name__ == '__main__':
    unittest.main()

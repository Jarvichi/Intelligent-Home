import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
from ihlib import log as ihlog
import main


class StandardLog(unittest.TestCase):
    def test_push_failure_holds_type_and_reason_not_secret(self):
        lines = []
        o = {'module': 'm', 'ingest_url': 'http://x', 'ingest_token': 'tok-SECRET-123', 'api_token': 'api-SECRET-456'}
        mod = type('M', (), {'opts': o})()

        def boom(*a, **k):
            raise ValueError('bad header Bearer tok-SECRET-123')
        # report() is what push() uses; check it with the same secrets the add-on passes
        line = ihlog.report(lines.append, 'ih push', ValueError('bad header Bearer tok-SECRET-123'), secrets=ihlog.secret_values(o))
        self.assertIn('ValueError', line)
        self.assertIn('bad header', line)
        self.assertNotIn('SECRET', line)
        self.assertEqual(lines, [line])

    def test_startup_line(self):
        lines = []
        ihlog.startup(lines.append, 'ih_orchestration_inbox', main.VERSION, module='m', api_token='x')
        self.assertTrue(lines[0].startswith('ih_orchestration_inbox %s starting' % main.VERSION))
        self.assertNotIn('api_token', lines[0])

    def test_version_in_step(self):
        cfg = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'config.yaml')).read()
        self.assertIn('version: "%s"' % main.VERSION, cfg)


if __name__ == '__main__':
    unittest.main()

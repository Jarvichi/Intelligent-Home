"""Standard failure/startup logging (task 674): the line holds the error type and reason, and a secret never shows."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
from ihlib import log as ihlog
import extras


class StandardLogging(unittest.TestCase):
    def test_pocket_failure_line_has_type_and_reason_not_secret(self):
        lines = []
        p = extras.Pocket.__new__(extras.Pocket)
        p.log, p.now, p.last = lines.append, (lambda: 'now'), None
        p._record = lambda out: None
        def boom():
            raise ValueError('bad reply token=s3cr3tvalue')
        p.pull = boom
        p.push = lambda: {}
        out = p.run_once()
        self.assertEqual(out['pull'], {'error': 'ValueError'})
        joined = '\n'.join(lines)
        self.assertIn('pocket pull failed: ValueError: bad reply', joined)

    def test_secret_value_scrubbed(self):
        line = ihlog.report(lambda m: None, 'x', RuntimeError('url has hunter2 inside'), secrets=['hunter2'])
        self.assertIn('RuntimeError', line)
        self.assertNotIn('hunter2', line)

    def test_startup_line(self):
        line = ihlog.startup(lambda m: None, 'ih_brain', '0.11.2', secrets=['hunter2'], notes=3, api_token='hunter2')
        self.assertTrue(line.startswith('ih_brain 0.11.2 starting'))
        self.assertNotIn('hunter2', line)


if __name__ == '__main__':
    unittest.main()

"""Standard failure logging (ihlib.log report/startup): a failure line holds the error type and reason; a secret never shows."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from test_service import Base, TOKEN
from ihlib import log as ihlog


class StdLogging(Base):
    def setUp(self):
        ihlog._last.clear()   # report() holds back repeats of the same place; each test starts fresh

    def test_failure_line_has_type_and_reason(self):
        self.make()
        def boom():
            raise ValueError('disk said no')
        self.svc._safe(boom)
        self.assertEqual(len(self.logs), 1)
        self.assertIn('run log write failed: ValueError: disk said no', self.logs[0])

    def test_secret_never_shows(self):
        self.make()
        def boom():
            raise RuntimeError('bad header Bearer %s' % TOKEN)
        self.svc._safe(boom)
        self.assertEqual(len(self.logs), 1)
        self.assertNotIn(TOKEN, self.logs[0])
        self.assertIn('RuntimeError', self.logs[0])

    def test_startup_line(self):
        out = []
        line = ihlog.startup(out.append, 'ih_work', '0.19.3', secrets=[TOKEN], data='/data', api_token=TOKEN)
        self.assertEqual(out, [line])
        self.assertTrue(line.startswith('ih_work 0.19.3 starting: data=/data'))
        self.assertNotIn(TOKEN, line)


if __name__ == '__main__':
    unittest.main()

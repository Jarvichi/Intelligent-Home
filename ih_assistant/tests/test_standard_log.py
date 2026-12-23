import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import main as mainmod
from main import Assistant
from ihlib import log as ihlog


class StandardLog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lines = []
        ihlog._last.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, secret='sekret-value-123'):
        options = {'mode': 'live', 'api_token': 'unit-test', 'personas': [
            {'key': 'sample', 'user_id': '123', 'bot_token': 'fake', 'live': True}]}
        return Assistant(options, data_dir=self.tmp.name, log=ihlog.Logger(self.lines.append, [secret]))

    def test_tick_failure_line_has_type_reason_and_no_secret(self):
        app = self.make()

        def boom(key):
            raise ValueError('bad value sekret-value-123 in row 4')

        def stop(key):
            raise KeyboardInterrupt()
        app.tick = boom
        app.wait_tick = stop
        with self.assertRaises(KeyboardInterrupt):
            mainmod.worker(app, 'sample')
        text = '\n'.join(self.lines)
        self.assertIn('persona sample: tick failed: ValueError: bad value', text)
        self.assertIn('row 4', text)
        self.assertNotIn('sekret-value-123', text)

    def test_startup_line_standard_and_no_secret(self):
        out = []
        line = ihlog.startup(out.append, 'ih_assistant', mainmod.VERSION, secrets=['sekret-value-123'], mode='live', api_token='sekret-value-123')
        self.assertTrue(line.startswith('ih_assistant %s starting' % mainmod.VERSION))
        self.assertNotIn('sekret-value-123', line)

    def test_no_log_line_prints_only_the_type(self):
        src = open(mainmod.__file__).read()
        for ln in src.splitlines():
            if 'self.log(' in ln or 'app.log(' in ln:
                self.assertNotIn('type(e).__name__', ln)


if __name__ == '__main__':
    unittest.main()

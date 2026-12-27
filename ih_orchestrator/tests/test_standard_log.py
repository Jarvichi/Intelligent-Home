"""Standard failure logging: a failure line holds the error type and reason; a secret option value never shows."""
import os, re, sys, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'app'))
import logfail, main, statussensor
from ihlib import log as ihlog

OPTS = {'ingest_token': 'aaaa-ingest', 'mqtt_password': 'bbbb-mqtt', 'module_keys': [{'name': 'mod_one', 'key': 'cccc-module'}],
        'shared': [{'name': 'some_setting', 'value': 'dddd-shared'}]}
HIDDEN = ('aaaa-ingest', 'bbbb-mqtt', 'cccc-module', 'dddd-shared', 'eeee-supervisor')


class StdLogging(unittest.TestCase):
    def setUp(self):
        ihlog._last.clear()   # report() holds back repeats of the same place
        logfail.set_secrets(OPTS, env={'SUPERVISOR_TOKEN': 'eeee-supervisor'})

    def tearDown(self):
        logfail.set_secrets({}, env={})

    def test_failure_line_has_type_and_reason(self):
        out = []
        logfail.report(out.append, 'snapshot', ValueError('disk said no'))
        self.assertEqual(out, ['snapshot failed: ValueError: disk said no'])

    def test_nested_secrets_never_show(self):
        out = []
        logfail.report(out.append, 'mqtt start', RuntimeError(' '.join(HIDDEN)))
        for s in HIDDEN:
            self.assertNotIn(s, out[0])
        self.assertIn('RuntimeError', out[0])
        self.assertEqual(len(logfail.secrets()), len(HIDDEN))

    def test_names_are_not_hidden(self):
        self.assertNotIn('mod_one', logfail.secrets())
        self.assertNotIn('some_setting', logfail.secrets())

    def test_version_matches_config(self):
        with open(os.path.join(ROOT, 'config.yaml')) as f:
            self.assertEqual(main.VERSION, re.search(r'^version: "([^"]+)"', f.read(), re.M).group(1))


if __name__ == '__main__':
    unittest.main()

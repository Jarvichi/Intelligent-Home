import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
from ihlib import log as ihlog
from logfail import fail, fail_private

SECRET = 'sekrit-key-value-12345'


class PluginFailureLines(unittest.TestCase):
    def test_line_has_type_reason_and_no_secret(self):
        lines = []
        log = ihlog.Logger(lines.append, secrets=[SECRET], prefix='demo')
        fail(log, 'plugin test one', ValueError('bad thing with ' + SECRET))
        self.assertEqual(lines, ['[demo] plugin test one failed: ValueError: bad thing with ***'])

    def test_secret_across_the_length_cut_does_not_leak(self):
        lines = []
        log = ihlog.Logger(lines.append, secrets=[SECRET])
        fail(log, 'plugin test two', ValueError('x' * 190 + SECRET))
        self.assertNotIn(SECRET[:6], lines[0])

    def test_plain_log_function_works(self):
        lines = []
        fail(lines.append, 'plugin test three', OSError('refused'))
        self.assertEqual(lines, ['plugin test three failed: OSError: refused'])

    def test_private_line_drops_the_message_but_keeps_type_and_place(self):
        lines = []
        try:
            raise OSError('cannot open /share/private-name.jpg')
        except OSError as e:
            fail_private(lines.append, 'plugin test four', e)
        self.assertIn('plugin test four failed: OSError: (reason not logged) at test_ihlog_plugins.py:', lines[0])
        self.assertNotIn('private-name', lines[0])

    def test_private_line_keeps_a_network_reason(self):
        lines = []
        fail_private(lines.append, 'plugin test five', ConnectionRefusedError('refused'))
        self.assertEqual(lines, ['plugin test five failed: ConnectionRefusedError: refused'])


if __name__ == '__main__':
    unittest.main()

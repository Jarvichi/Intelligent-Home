import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bridge'))
import assistant_bridge as B


class BridgeUsageTexts(unittest.TestCase):
    def test_parse_ok(self):
        self.assertEqual(B.parse_usage_texts('{"texts": ["a {time}"], "notime": ["b"]}'), {'texts': ['a {time}'], 'notime': ['b']})

    def test_missing_key_means_empty(self):
        self.assertEqual(B.parse_usage_texts('{"texts": ["a"]}'), {'texts': ['a'], 'notime': []})

    def test_bad_input_exits(self):
        for bad in ('nope', '[]', '{}', '{"other": []}', '{"texts": "a"}'):
            with self.assertRaises(SystemExit, msg=bad):
                B.parse_usage_texts(bad)

    def test_command_posts_stdin_json(self):
        view = {'ok': True, 'texts': ['a'], 'notime': [], 'source': 'store', 'source_texts': 'store', 'source_notime': 'builtin'}
        with mock.patch.object(B, 'call', return_value=(200, view)) as c, \
             mock.patch.object(sys, 'argv', ['x', 'set-usage-texts', 'aa', '-']), \
             mock.patch.object(sys, 'stdin') as si, mock.patch('builtins.print'):
            si.read.return_value = '{"texts": ["a"]}'
            B.main()
        c.assert_called_once_with('POST', '/persona/aa/usage_texts', {'texts': ['a'], 'notime': []})

    def test_show_command_gets(self):
        view = {'ok': True, 'texts': [], 'notime': [], 'source': 'builtin', 'source_texts': 'builtin', 'source_notime': 'builtin'}
        with mock.patch.object(B, 'call', return_value=(200, view)) as c, \
             mock.patch.object(sys, 'argv', ['x', 'usage-texts', 'aa']), mock.patch('builtins.print'):
            B.main()
        c.assert_called_once_with('GET', '/persona/aa/usage_texts')


if __name__ == '__main__':
    unittest.main()

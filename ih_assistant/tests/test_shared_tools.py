"""0.71.1: the channel options are read, and the chat tools reach the routes. No network."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from main import load_options
import mcp_toolbox


class SharedToolsTests(unittest.TestCase):
    def test_channel_options_are_loaded(self):
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
            json.dump({'assistants_channel_id': ' 111 ', 'assistants_forum_id': '222'}, f)
        opts, _ = load_options(f.name)
        os.unlink(f.name)
        self.assertEqual((opts['assistants_channel_id'], opts['assistants_forum_id']), ('111', '222'))

    def test_only_the_three_assistants_get_the_tools(self):
        for key in ('clara', 'rob', 'claire'):
            names = {t['name'] for t in mcp_toolbox.tools_for(key)}
            self.assertTrue(set(mcp_toolbox.SHARED_TOOLS) <= names)
        for key in ('hearth', 'hearth_rob'):
            names = {t['name'] for t in mcp_toolbox.tools_for(key)}
            self.assertFalse(set(mcp_toolbox.SHARED_TOOLS) & names)

    def test_forum_post_calls_the_forum_route(self):
        box = mcp_toolbox.Toolbox.__new__(mcp_toolbox.Toolbox)
        calls = []
        box.api = lambda m, p, b=None, timeout=60: (calls.append((m, p, b)), (200, {'ok': True}))[1]
        self.assertEqual(box.t_forum_post('clara', {'title': 'Bet', 'text': 'Tea', 'channel': 'x'}), ('sent', False))
        self.assertEqual(calls, [('POST', '/persona/clara/forum', {'title': 'Bet', 'text': 'Tea'})])


if __name__ == '__main__':
    unittest.main()

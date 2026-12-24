"""0.72.0: reading and replying in existing shared threads, through options file -> real HTTP server -> MCP tool -> real route. Fake Discord."""
import json, os, sys, tempfile, threading, unittest, urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from main import Assistant, load_options, make_handler
from discord_io import DiscordError
import mcp_toolbox

CHANNEL, FORUM, OTHER = '111', '222', '999'
POSTS = {'501': {'id': '501', 'name': 'Guess the weight', 'parent_id': FORUM, 'type': 11},
         '502': {'id': '502', 'name': 'Lunch ideas', 'parent_id': CHANNEL, 'type': 11},
         '503': {'id': '503', 'name': 'Secret plans', 'parent_id': OTHER, 'type': 11},
         '504': {'id': '504', 'name': 'Old guess', 'parent_id': FORUM, 'type': 11},
         '505': {'id': '505', 'name': 'Quiet corner', 'parent_id': CHANNEL, 'type': 12}}


class FakeDiscord:
    def __init__(self):
        self.calls = []

    def posts(self):
        return [c for c in self.calls if c[0] != 'GET']

    def call(self, method, path, data=None):
        self.calls.append((method, path, data))
        parts = path.split('?')[0].split('/')[1:]
        if method == 'POST':
            return {'id': '900'}
        if parts[0] == 'guilds':
            return {'threads': [POSTS[i] for i in ('501', '502', '503', '505')]}
        if parts[2:] == ['threads', 'archived', 'public']:
            return {'threads': [POSTS['504']] if parts[1] == FORUM else []}
        if parts[2:] == ['messages']:
            start = {'id': parts[1], 'content': 'How heavy is the pumpkin?', 'author': {'username': 'host'}}
            if 'after=0' in path:
                return [start]
            return [{'id': '602', 'content': '6 kg', 'author': {'global_name': 'Second'}}, {'id': '601', 'content': '4 kg', 'author': {'username': 'first'}}, start]
        if parts[1] in (CHANNEL, FORUM):
            return {'id': parts[1], 'guild_id': '42'}
        if parts[1] in POSTS:
            return POSTS[parts[1]]
        raise DiscordError('http 404')


class ThreadReplyTests(unittest.TestCase):
    def make(self, live=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, 'options.json')
        with open(path, 'w') as f:
            json.dump({'mode': 'live' if live else 'dry', 'api_token': 'test-token', 'assistants_channel_id': CHANNEL, 'assistants_forum_id': FORUM,
                       'personas': [{'key': 'clara', 'user_id': '1234567890', 'bot_token': 'fake', 'live': live}]}, f)
        opts, problems = load_options(path)
        self.assertEqual(problems, [])
        app = Assistant(opts, tmp.name, log=lambda *x: None)
        app.discord['clara'] = self.discord = FakeDiscord()
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(app))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]
        app.toolbox = mcp_toolbox.Toolbox(app, self.port)
        return app

    def tool(self, name, **args):
        req = urllib.request.Request('http://127.0.0.1:%d/mcp/clara' % self.port, method='POST',
                                     data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}}).encode(),
                                     headers={'Authorization': 'Bearer ' + mcp_toolbox.persona_token('test-token', 'clara')})
        with urllib.request.urlopen(req, timeout=10) as r:
            res = json.loads(r.read())['result']
        return res['content'][0]['text'], res['isError']

    def test_reply_by_title_in_forum_and_channel(self):
        app = self.make()
        self.assertEqual(self.tool('thread_reply', title='guess the WEIGHT', text='5 kg'), ('sent', False))
        self.assertEqual(self.tool('thread_reply', title='Lunch', text='Soup'), ('sent', False))
        self.assertEqual(self.tool('thread_reply', title='Old guess', text='Late'), ('sent', False))   # archived
        self.assertEqual([(c[1], c[2]['content']) for c in self.discord.posts()],
                         [('/channels/501/messages', '5 kg'), ('/channels/502/messages', 'Soup'), ('/channels/504/messages', 'Late')])
        self.assertIn('mcp__ih__thread_reply', app.toolbox.allowed_tool_names('clara'))
        self.assertIn('mcp__ih__thread_read', app.toolbox.allowed_tool_names('clara'))

    def test_read(self):
        self.make()
        text, err = self.tool('thread_read', title='Guess the weight')
        self.assertFalse(err)
        self.assertIn('Opening - host: How heavy is the pumpkin?', text)
        self.assertIn('oldest first:\nfirst: 4 kg\nSecond: 6 kg', text)
        self.assertEqual(text.count('pumpkin'), 1)
        self.assertEqual(self.tool('thread_read', thread_id='501')[0], text)

    def test_anything_else_refused(self):
        self.make()
        for args in ({'thread_id': '503'}, {'thread_id': '505'}, {'thread_id': '888'}, {'thread_id': CHANNEL}, {'thread_id': '501/../503'},
                     {'title': 'Secret plans'}, {'title': 'Quiet corner'}, {'title': 'guess'}, {'title': 'Lunch ideas', 'thread_id': '503'}, {}):
            self.assertTrue(self.tool('thread_reply', text='x', **args)[1], args)
            self.assertTrue(self.tool('thread_read', **args)[1], args)
        self.assertEqual(self.discord.posts(), [])
        self.assertFalse([c for c in self.discord.calls if c[1].startswith(('/channels/503/messages', '/channels/505/messages'))])
        why = self.tool('thread_read', title='nothing like it')[0]
        self.assertIn('Guess the weight [thread_id 501]', why)
        self.assertNotIn('Secret plans', why)

    def test_text_limits(self):
        self.make()
        for text in ('', ' ', 'y' * 2001):
            self.assertTrue(self.tool('thread_reply', thread_id='501', text=text)[1])
        self.assertEqual(self.discord.calls, [])

    def test_dry_sends_nothing(self):
        app = self.make(live=False)
        self.assertEqual(self.tool('thread_reply', thread_id='501', text='x'), ('dry (not sent)', False))
        self.assertEqual(self.discord.calls, [])


if __name__ == '__main__':
    unittest.main()

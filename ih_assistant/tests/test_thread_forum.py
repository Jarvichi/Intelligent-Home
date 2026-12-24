"""Threads and forum posts (0.71.0, task 741 part 2). Fake Discord, no network."""
import os, sys, tempfile, threading, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from store import PersonaStore
from main import Assistant


class FakeDiscord:
    def __init__(self):
        self.calls = []
    def call(self, m, p, b=None):
        self.calls.append((m, p, b)); return {'id': '777'}


class ThreadForumTests(unittest.TestCase):
    def make(self, live=True, opts=None):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory()
        a.clock = lambda: 1000.0; a.log = lambda *x: None
        a.opts = {'assistants_channel_id': '111', 'assistants_forum_id': '222'} if opts is None else opts
        a.stores = {'pp': PersonaStore(self.tmp.name, 'pp', a.clock)}
        a.discord = {'pp': FakeDiscord()}
        a._count_out = lambda *x: None
        a.is_live = lambda k: live; a._auto_reply = lambda k, b: False
        a._send_lock = lambda k: threading.Lock()
        return a

    def test_thread_only_in_configured_channel(self):
        a = self.make()
        code, r = a.thread('pp', {'title': 'Menu ideas', 'text': 'Soup?'})
        self.assertEqual((code, r['thread_id']), (200, '777'))
        c = a.discord['pp'].calls
        self.assertEqual(c[0][1], '/channels/111/threads'); self.assertEqual(c[0][2]['type'], 11)
        self.assertEqual(c[1][1], '/channels/777/messages')

    def test_forum_only_in_configured_forum(self):
        a = self.make()
        code, r = a.forum_post('pp', {'title': 'Hello', 'text': 'First post'})
        self.assertEqual(code, 200)
        c = a.discord['pp'].calls
        self.assertEqual(len(c), 1); self.assertEqual(c[0][1], '/channels/222/threads')
        self.assertEqual(c[0][2]['message'], {'content': 'First post'})

    def test_other_channel_refused(self):
        a = self.make()
        for k in ('channel', 'channel_id', 'forum', 'forum_id', 'thread_id'):
            self.assertEqual(a.thread('pp', {'title': 't', 'text': 'x', k: '999'})[0], 400)
            self.assertEqual(a.forum_post('pp', {'title': 't', 'text': 'x', k: '999'})[0], 400)
        self.assertEqual(a.discord['pp'].calls, [])

    def test_not_configured(self):
        for o in ({}, {'assistants_channel_id': '', 'assistants_forum_id': 'abc'}):
            a = self.make(opts=o)
            self.assertEqual(a.thread('pp', {'title': 't', 'text': 'x'})[0], 409)
            self.assertEqual(a.forum_post('pp', {'title': 't', 'text': 'x'})[0], 409)
            self.assertEqual(a.discord['pp'].calls, [])

    def test_limits(self):
        a = self.make()
        for body in ({}, {'title': 'x' * 101, 'text': 'a'}, {'title': 'a', 'text': ''}, {'title': 'a', 'text': 'y' * 2001}):
            self.assertEqual(a.thread('pp', body)[0], 400)
        self.assertEqual(a.discord['pp'].calls, [])

    def test_dry_sends_nothing(self):
        a = self.make(live=False)
        code, r = a.forum_post('pp', {'title': 't', 'text': 'x'})
        self.assertEqual((code, r['dry']), (200, True))
        self.assertEqual(a.discord['pp'].calls, [])


if __name__ == '__main__':
    unittest.main()

"""Embeds and polls (0.69.0, task 741). Fake Discord, no network."""
import os, sys, tempfile, threading, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from store import PersonaStore
from main import Assistant


class FakeDiscord:
    def __init__(self):
        self.calls = []
    def call(self, m, p, b=None):
        self.calls.append((m, p, b)); return {'id': '999'}


class EmbedPollTests(unittest.TestCase):
    def make(self, live=True):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory()
        a.clock = lambda: 1000.0; a.log = lambda *x: None
        a.stores = {'pp': PersonaStore(self.tmp.name, 'pp', a.clock)}
        a.discord = {'pp': FakeDiscord()}; a._channel = lambda k: 'dm1'
        a._count_out = lambda *x: None
        a.is_live = lambda k: live; a._auto_reply = lambda k, b: False
        a._send_lock = lambda k: threading.Lock()
        return a

    def test_embed_goes_to_own_chat(self):
        a = self.make()
        code, r = a.embed('pp', {'title': 'Hi', 'text': 'body', 'colour': '#3366ff', 'image': 'https://x.example/a.png'})
        self.assertEqual((code, r['msg_id']), (200, '999'))
        m, p, b = a.discord['pp'].calls[0]
        self.assertEqual(p, '/channels/dm1/messages')
        self.assertEqual(b['embeds'][0]['color'], 0x3366ff)
        self.assertEqual(b['embeds'][0]['image'], {'url': 'https://x.example/a.png'})

    def test_embed_rejects_bad_input(self):
        a = self.make()
        for body in ({}, {'title': 'x' * 257}, {'title': 'a', 'colour': 'zz'}, {'title': 'a', 'image': 'http://x/a.png'},
                     {'title': 'a', 'text': 'y' * 4001}):
            self.assertEqual(a.embed('pp', body)[0], 400)
        self.assertEqual(a.discord['pp'].calls, [])

    def test_poll_payload(self):
        a = self.make()
        code, r = a.poll('pp', {'question': 'Tea?', 'answers': ['Yes', 'No'], 'hours': 6, 'multi': True})
        self.assertEqual(code, 200)
        poll = a.discord['pp'].calls[0][2]['poll']
        self.assertEqual(poll['question'], {'text': 'Tea?'})
        self.assertEqual(poll['duration'], 6); self.assertTrue(poll['allow_multiselect'])
        self.assertEqual(poll['answers'][1], {'poll_media': {'text': 'No'}})

    def test_poll_limits(self):
        a = self.make()
        bad = ({'question': 'q', 'answers': ['one']}, {'question': 'q', 'answers': ['a'] * 11},
               {'question': 'q', 'answers': ['a', 'b' * 56]}, {'question': 'q', 'answers': ['a', 'b'], 'hours': 0},
               {'question': 'q', 'answers': ['a', 'b'], 'hours': 169}, {'question': '', 'answers': ['a', 'b']})
        for body in bad:
            self.assertEqual(a.poll('pp', body)[0], 400)
        self.assertEqual(a.discord['pp'].calls, [])

    def test_dry_sends_nothing(self):
        a = self.make(live=False)
        code, r = a.poll('pp', {'question': 'q', 'answers': ['a', 'b']})
        self.assertEqual((code, r['dry']), (200, True))
        self.assertEqual(a.embed('pp', {'title': 't'})[1]['sent'], False)
        self.assertEqual(a.discord['pp'].calls, [])


if __name__ == '__main__':
    unittest.main()

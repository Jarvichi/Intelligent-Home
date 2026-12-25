"""A reaction already delivered is not delivered again after the transport restarts. Synthetic data."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import busside


class Discord:
    users = []
    def me(self): return {'id': '9'}
    def req(self, method, path, body=None): return 200, [{'id': u} for u in self.users]


class Router:
    channels = {}
    def resolve(self, ck): return '555'
    def allowed(self): return {'1111'}


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.discord = Discord(); self.events = []

    def transport(self):
        x = busside.BusTransport(None, Router(), self.discord, {'m': object()}, {}, self.t.name, clock=lambda: 1000.0, log=lambda *a: None)
        x._send_in = lambda module, ck, ev, pid: self.events.append((ev['user_id'], ev['added']))
        return x

    def test_restart_does_not_repeat_a_delivered_reaction(self):
        x = self.transport()
        x.watches['chan|7'] = {'module': 'm', 'ck': 'chan', 'msg': '7', 'emojis': ['ok'], 'until': 2000.0, 'tag': '', 'seen': {}}
        x._save_state()
        self.discord.users = ['1111']
        x.poll_watches(); x.poll_watches()
        self.transport().poll_watches()
        self.assertEqual(self.events, [('1111', True)])
        self.discord.users = []
        self.transport().poll_watches()
        self.transport().poll_watches()
        self.assertEqual(self.events, [('1111', True), ('1111', False)])


if __name__ == '__main__':
    unittest.main()

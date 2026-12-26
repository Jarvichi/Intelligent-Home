"""read_token (task #548): summary and trophies only. Synthetic data only."""
import os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import main


class T(unittest.TestCase):
    def status(self, opts, method, path, token):
        mod = main.Module(opts, data=tempfile.mkdtemp(), log=lambda m: None)
        srv = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(mod))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request('http://127.0.0.1:%d%s' % (srv.server_port, path), method=method,
                                         data=b'{}' if method == 'POST' else None, headers={'Authorization': 'Bearer ' + token})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code
        finally:
            srv.shutdown()
            srv.server_close()

    def test_read_token_limits(self):
        o = {'admin_token': 'adm', 'read_token': 'rd', 'players': [{'key': 'player_a'}]}
        for path in ('/games/nope/summary?player=player_a', '/games/nope/trophies?player=player_a'):
            self.assertEqual(self.status(o, 'GET', path, 'rd'), 404)     # let in; the game is unknown
            self.assertEqual(self.status(o, 'GET', path, 'wrong'), 401)
        for method, path in (('GET', '/library?player=player_a'), ('GET', '/games/nope/details?player=player_a'),
                             ('POST', '/library/add'), ('POST', '/games/nope/cmd'), ('POST', '/games/nope/trophies')):
            self.assertEqual(self.status(o, method, path, 'rd'), 401, path)

    def test_empty_read_token_is_off(self):
        o = {'admin_token': 'adm', 'read_token': '', 'players': []}
        self.assertEqual(self.status(o, 'GET', '/games/x/summary', ''), 401)


if __name__ == '__main__':
    unittest.main()

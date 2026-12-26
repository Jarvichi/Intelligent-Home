"""game_trophies tool (task #548). Synthetic data only."""
import io, json, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import mcp_toolbox as M


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class App:
    def __init__(self, token='read-tok'):
        self.opts = {'games_url': 'http://games.test', 'games_token': token}
        self.logs = []
    def log(self, m): self.logs.append(m)


def rows(n):
    return [{'name': 'T%02d' % i, 'tier': 'bronze', 'earned': True, 'earned_at': '2026-01-%02dT10:00:00' % (i + 1)} for i in range(n)]


class T(unittest.TestCase):
    def run_tool(self, key, args, answer=None, token='read-tok'):
        self.sent = []
        def opener(req, timeout=None):
            self.sent.append((req.get_method(), req.full_url, req.get_header('Authorization')))
            if isinstance(answer, int):
                raise urllib.error.HTTPError(req.full_url, answer, 'x', {}, io.BytesIO(b'{"ok": false, "why": "game not in library"}'))
            return Resp(json.dumps(answer).encode())
        tb = M.Toolbox(App(token), 8830, opener)
        r = tb.call(key, 'game_trophies', args)
        return r['content'][0]['text'], r['isError']

    def test_earned_only_newest_first_and_capped(self):
        data = {'game': 'Some Game', 'complete': True, 'trophies': rows(25) + [{'name': 'Secret', 'tier': 'gold', 'earned': False}]}
        text, err = self.run_tool('clara', {'game': 'Some Game: VI'}, data)
        self.assertFalse(err)
        self.assertNotIn('Secret', text)
        lines = text.split(chr(10))
        self.assertEqual(len(lines), 21)
        self.assertIn('25 earned', lines[0])
        self.assertEqual(lines[1], '- T24 (bronze) on 2026-01-25')
        self.assertEqual(self.sent[0], ('GET', 'http://games.test/games/some-game-vi/trophies?player=' + M.mcp_extra.PERSON['clara'].lower(), 'Bearer read-tok'))

    def test_recent_is_five_and_player_follows_the_persona(self):
        text, _ = self.run_tool('rob', {'game': 'x', 'which': 'recent', 'player': 'someone-else'}, {'game': 'X', 'trophies': rows(9), 'complete': False})
        self.assertEqual(sum(1 for l in text.split(chr(10)) if l.startswith('- ')), 5)
        self.assertIn('incomplete', text)
        self.assertTrue(self.sent[0][1].endswith('player=rob'))

    def test_unknown_game_no_token_and_other_personas(self):
        text, err = self.run_tool('clara', {'game': 'nope'}, 404)
        self.assertTrue(err)
        self.assertIn('game not in library', text)
        self.assertTrue(self.run_tool('clara', {'game': 'x'}, {}, token='')[1])
        self.assertEqual(self.sent, [])
        self.assertTrue(self.run_tool('clara', {'game': '!!'}, {})[1])
        self.assertTrue(self.run_tool('hearth_rob', {'game': 'x'}, {})[1])
        self.assertEqual(self.sent, [])


if __name__ == '__main__':
    unittest.main()

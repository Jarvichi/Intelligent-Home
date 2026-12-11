"""ih_data games topic with fake upstream replies. No network, no keys."""
import io, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import games as G
from ihlib import db as ihdb

NOW = 1_796_660_000.0
TOK = 'client-token-0123456789'
SID = '7' * 17
PLAYERS = ['pa|%s|3|4611686018400000001|PsnName' % SID, 'pb||||']
OPTS = {'clients': ['ih_games:' + TOK, 'other:other-token-0123456789'], 'games_clients': ['ih_games'], 'games_players': PLAYERS,
        'steam_api_key': 'K-steam', 'igdb_client_id': 'cid', 'igdb_client_secret': 'csecret', 'bungie_api_key': 'K-bungie', 'psn_npsso': 'N-psn'}
SECRETS = ('K-steam', 'csecret', 'K-bungie', 'N-psn')


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Net:
    """Routes a request URL to a canned reply; records every request."""
    def __init__(self): self.reqs, self.down = [], False
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        if self.down: raise OSError('down K-steam')     # an error text that carries a key must never be passed on
        u = req.full_url
        if 'GetOwnedGames' in u:
            return Resp(json.dumps({'response': {'game_count': 3, 'games': [
                {'appid': 10, 'name': 'Alpha', 'playtime_forever': 125, 'rtime_last_played': 1796000000},
                {'appid': 20, 'name': '', 'playtime_forever': 5}, {'appid': 'x', 'name': 'Bad'},
                {'appid': 30, 'name': 'Gamma', 'playtime_forever': 'many'}]}}).encode())
        if 'twitch' in u:
            return Resp(json.dumps({'access_token': 'tw-token', 'expires_in': 5000}).encode())
        if 'igdb' in u:
            return Resp(json.dumps([{'name': 'Alpha', 'summary': 'x' * 900, 'first_release_date': 1500000000, 'total_rating': 81.234,
                                     'genres': [{'name': 'RPG'}], 'platforms': [{'name': 'PC'}], 'url': 'https://www.igdb.com/games/alpha'},
                                    {'summary': 'no name'}]).encode())
        if '/Profile/' in u:
            return Resp(json.dumps({'Response': {'characters': {'data': {
                '1': {'classType': 1, 'light': 1800, 'minutesPlayedTotal': 600, 'dateLastPlayed': '2026-12-01T10:00:00Z'},
                '2': {'classType': 2, 'light': 1790, 'minutesPlayedTotal': 120, 'dateLastPlayed': '2026-12-05T10:00:00Z'}}}}}).encode())
        if 'Stats/Activities' in u:
            v = lambda n: {'basic': {'value': n}}
            return Resp(json.dumps({'Response': {'activities': [{'period': '2026-12-05T09:00:00Z', 'activityDetails': {'mode': 4, 'directorActivityHash': '99'},
                         'values': {'kills': v(10), 'deaths': v(2), 'activityDurationSeconds': v(900)}}]}}).encode())
        if 'DestinyActivityDefinition' in u:
            return Resp(json.dumps({'Response': {'displayProperties': {'name': 'Some Raid'}}}).encode())
        raise AssertionError('unexpected ' + u)


def titles(npsso, online_id):
    titles.calls.append((npsso, online_id))
    if titles.fail: raise RuntimeError('psn down N-psn')
    return [{'title': 'Game', 'platform': 'PS5', 'progress': 10, 'earned': {'bronze': 1, 'silver': 0, 'gold': 0, 'platinum': 0}, 'defined': {}, 'last_updated': None}]


def hub(net=None, opts=None, clock=None):
    o = dict(OPTS); o.update(opts or {})
    titles.calls, titles.fail = [], False
    d = tempfile.mkdtemp()
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=clock or (lambda: NOW), games_opener=net or Net(), games_psn=titles)


class T(unittest.TestCase):
    def test_steam(self):
        n = Net(); st, b = hub(n).get('games/steam', {}, 'ih_games')
        self.assertEqual(st, 200)
        d = b['data']
        self.assertEqual((d['source'], d['game_count']), ('steam', 2))
        self.assertEqual(d['owned_games'][0], {'game': 'Alpha', 'app_id': '10', 'time': '2026-11-30T00:53:20Z', 'playtime_min': 125})
        self.assertEqual(d['owned_games'][1]['playtime_min'], 0)
        self.assertFalse(b['stale'])
        self.assertIn('K-steam', n.reqs[0].full_url)     # the key goes only to Steam

    def test_igdb_needs_q_and_trims(self):
        h = hub()
        self.assertEqual(h.get('games/igdb', {}, 'ih_games')[0], 400)
        st, b = h.get('games/igdb', {'q': 'alpha', 'limit': '3'}, 'ih_games')
        self.assertEqual(st, 200)
        g = b['data']['games']
        self.assertEqual(len(g), 1)
        self.assertEqual((g[0]['rating'], g[0]['released'], len(g[0]['summary'])), (81.2, '2017-07-14', 600))
        self.assertEqual(h.get('games/igdb', {'q': 'a', 'limit': '99'}, 'ih_games')[0], 400)

    def test_igdb_token_reused(self):
        n = Net(); h = hub(n)
        h.get('games/igdb', {'q': 'a'}, 'ih_games'); h.get('games/igdb', {'q': 'b'}, 'ih_games')
        self.assertEqual(sum('twitch' in r.full_url for r in n.reqs), 1)

    def test_bungie(self):
        n = Net(); st, b = hub(n).get('games/bungie', {}, 'ih_games')
        self.assertEqual(st, 200)
        d = b['data']
        self.assertEqual([c['class'] for c in d['characters']], ['Warlock', 'Hunter'])     # most recently played first
        self.assertEqual(d['activities'][0]['name'], 'Some Raid')
        self.assertEqual(sum('DestinyActivityDefinition' in r.full_url for r in n.reqs), 1)     # the name is looked up once

    def test_psn(self):
        h = hub(); st, b = h.get('games/psn', {}, 'ih_games')
        self.assertEqual((st, b['data']['count'], b['data']['source']), (200, 1, 'psn'))
        self.assertEqual(titles.calls, [('N-psn', 'PsnName')])

    def test_players(self):
        h = hub()
        self.assertEqual(h.get('games/steam', {'player': 'nobody'}, 'ih_games')[0], 400)
        self.assertEqual(h.get('games/steam', {'player': 'pb'}, 'ih_games')[0], 400)     # no steam id
        self.assertEqual(G.parse_players(['A|bad|x|y|!'])['a'], {'steam_id': '', 'bungie_type': '', 'bungie_id': '', 'psn_id': ''})

    def test_client_scope(self):
        h = hub()
        self.assertEqual(h.get('games/steam', {}, 'other')[0], 403)
        self.assertEqual(hub(opts={'games_clients': []}).get('games/steam', {}, 'ih_games')[0], 403)
        self.assertEqual(h.get('games/steam', {}, 'ingress page')[0], 200)
        self.assertEqual(h.who('Bearer ' + TOK), 'ih_games')

    def test_unknown_item_and_not_set_up(self):
        h = hub()
        self.assertEqual(h.get('games', {}, 'ih_games')[0], 400)
        self.assertEqual(h.get('games/xbox', {}, 'ih_games')[0], 400)
        self.assertEqual(h.get('weather/x', {}, 'ih_games')[0], 404)
        for k, item in (('steam_api_key', 'steam'), ('bungie_api_key', 'bungie'), ('psn_npsso', 'psn'), ('igdb_client_id', 'igdb')):
            self.assertEqual(hub(opts={k: ''}).get('games/' + item, {'q': 'a'}, 'ih_games')[0], 400)

    def test_stale_when_upstream_down_and_no_secret_leak(self):
        n, t = Net(), [NOW]
        h = hub(n, clock=lambda: t[0])
        self.assertEqual(h.get('games/steam', {}, 'ih_games')[0], 200)
        n.down, t[0] = True, NOW + 3600
        st, b = h.get('games/steam', {}, 'ih_games')
        self.assertEqual((st, b['stale'], b['age_s']), (200, True, 3600))
        self.assertEqual(b['data']['game_count'], 2)
        self.assertNotIn(b'K-steam', json.dumps(b).encode())
        t[0] = NOW + 49 * 3600
        st, b = h.get('games/steam', {}, 'ih_games')
        self.assertEqual(st, 503)
        self.assertNotIn('K-steam', json.dumps(b))

    def test_psn_down_serves_stale_per_player(self):
        t = [NOW]; h = hub(clock=lambda: t[0])
        self.assertEqual(h.get('games/psn', {}, 'ih_games')[0], 200)
        titles.fail, t[0] = True, NOW + 100
        st, b = h.get('games/psn', {}, 'ih_games')
        self.assertEqual((st, b['stale']), (200, True))
        self.assertNotIn('N-psn', json.dumps(b))

    def test_private_profile(self):
        class Priv(Net):
            def __call__(self, req, timeout=0): return Resp(b'{"response": {}}')
        self.assertEqual(hub(Priv()).get('games/steam', {}, 'ih_games')[0], 503)

    def test_text_and_sources(self):
        h = hub(); st, b = h.get('games/steam', {}, 'ih_games')
        self.assertIn('2 Steam games', h.text('games/steam', b))
        row = next(x for x in h.sources() if x['topic'] == 'games')
        self.assertTrue(row['ready'])
        self.assertNotIn('K-steam', json.dumps(h.sources()))


if __name__ == '__main__':
    unittest.main()

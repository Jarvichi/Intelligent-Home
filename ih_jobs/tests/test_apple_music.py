import os, sys, tempfile, unittest
from datetime import datetime, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from plugins import apple_music as am


def ctx(d, dry=False, **s):
    return SimpleNamespace(settings={**am.DEFAULTS, **s}, dry=dry, now=datetime(2026, 12, 13, tzinfo=timezone.utc),
                           state=SimpleNamespace(folder=d), log=lambda *a: None)


class AppleMusic(unittest.TestCase):
    def test_parse_splits_once(self):
        self.assertEqual(am.parse_songs('A || B\n\nT | x || Z || Y\nSolo'), [('A', 'B'), ('T | x', 'Z || Y'), ('Solo', '')])
        self.assertEqual(am.parse_songs(['A || B']), [('A', 'B')])
        self.assertEqual(am.parse_songs('Heavenly|| The Dandy Warhols\nA ||B\nC||D'), [('Heavenly', 'The Dandy Warhols'), ('A', 'B'), ('C', 'D')])

    def test_store_and_replace(self):
        with tempfile.TemporaryDirectory() as d:
            c = ctx(d)
            self.assertTrue(am.event(c, {'playlist': 'P', 'songs': 'A || B\nC || D'}))
            self.assertTrue(am.event(c, {'playlist': 'P', 'songs': 'E || F'}))
            con = am._db(d).con
            self.assertEqual(con.execute('SELECT title, artist FROM songs').fetchall(), [('E', 'F')])
            self.assertEqual(con.execute('SELECT songs FROM playlists').fetchone()[0], 1)

    def test_delete_playlist(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(am.delete_playlist(d, 'P'))
            c = ctx(d)
            am.event(c, {'playlist': 'P', 'songs': 'A || B'})
            am.event(c, {'playlist': 'Q', 'songs': 'C || D'})
            self.assertTrue(am.delete_playlist(d, 'P'))
            self.assertFalse(am.delete_playlist(d, 'P'))
            con = am._db(d).con
            self.assertEqual(con.execute('SELECT name FROM playlists').fetchall(), [('Q',)])
            self.assertEqual(con.execute('SELECT playlist FROM songs').fetchall(), [('Q',)])

    def test_dry_stores_nothing_and_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(am.event(ctx(d, dry=True), {'playlist': 'P', 'songs': 'A || B'}))
            self.assertFalse(os.path.exists(os.path.join(d, am.DB_NAME)))
            self.assertFalse(am.event(ctx(d), {'playlist': '', 'songs': 'A'}))
            self.assertFalse(am.event(ctx(d), {'playlist': 'P', 'songs': '  '}))


if __name__ == '__main__':
    unittest.main()


class PlaylistsPageTest(unittest.TestCase):
    def test_read_playlists_and_payload(self):
        import tempfile, sqlite3, sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
        import ui_server
        from plugins import apple_music
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(ui_server.playlists_payload(d)['available'])
            f = os.path.join(d, 'apple_music'); os.makedirs(f)
            from ihlib import db as ihdb
            ihdb.DB(os.path.join(f, apple_music.DB_NAME), apple_music.MIGRATIONS, accept_fresh=True).con.execute(
                'INSERT INTO playlists(name, updated, songs) VALUES ("A", 10, 3), ("B", 20, 5)').connection.commit()
            out = ui_server.playlists_payload(d)
            self.assertTrue(out['available'])
            self.assertEqual([r['name'] for r in out['rows']], ['B', 'A'])
            self.assertEqual(out['rows'][0]['songs'], 5)
            self.assertNotIn('tracks', out['rows'][0])
            with ihdb.DB(os.path.join(f, apple_music.DB_NAME), apple_music.MIGRATIONS, accept_fresh=True).tx() as c:
                c.executemany('INSERT INTO songs(playlist, pos, title, artist) VALUES (?,?,?,?)', [('B', i, 'T%d' % i, 'A') for i in range(5)])
            pg = ui_server.playlist_payload('B', 2, 2, d)
            self.assertEqual((pg['songs'], pg['offset'], [t[0] for t in pg['tracks']]), (5, 2, ['T2', 'T3']))
            self.assertFalse(ui_server.playlist_payload('nope', 0, 5, d)['available'])


class HttpPlaylistsTest(unittest.TestCase):
    def _seed(self, d):
        am.event(ctx(d), {'playlist': 'Forge', 'songs': 'S1 || A1\nS2 || A2'})
        am.event(ctx(d), {'playlist': 'Big', 'songs': '\n'.join('T%d || X' % i for i in range(5))})

    def test_list_and_tracks(self):
        with tempfile.TemporaryDirectory() as d:
            self._seed(d)
            code, o = am.http_playlists(d, ['playlists'], {})
            self.assertEqual(code, 200)
            self.assertEqual(sorted((p['name'], p['songs']) for p in o['playlists']), [('Big', 5), ('Forge', 2)])
            code, o = am.http_playlists(d, ['playlists', 'Forge'], {})
            self.assertEqual((code, o['total'], o['tracks']), (200, 2, [['S1', 'A1'], ['S2', 'A2']]))

    def test_offset_limit_and_cap(self):
        with tempfile.TemporaryDirectory() as d:
            self._seed(d)
            code, o = am.http_playlists(d, ['playlists', 'Big'], {'offset': '1', 'limit': '2'})
            self.assertEqual((o['total'], [t[0] for t in o['tracks']]), (5, ['T1', 'T2']))
            code, o = am.http_playlists(d, ['playlists', 'Big'], {'limit': '99999'})
            self.assertEqual(len(o['tracks']), 5)
            self.assertEqual(am.http_playlists(d, ['playlists', 'Big'], {'limit': 'x'})[0], 400)

    def test_unknown_encoded_and_no_db(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(am.http_playlists(d, ['playlists', 'nope'], {})[0], 404)
            self.assertEqual(am.http_playlists(d, ['playlists'], {}), (200, {'playlists': []}))
            self.assertFalse(os.path.exists(os.path.join(d, am.DB_NAME)))
            self._seed(d)
            am.event(ctx(d), {'playlist': 'Heavy Rotation', 'songs': 'Z || Y'})
            self.assertEqual(am.http_playlists(d, ['playlists', 'Heavy%20Rotation'], {})[0], 200)
            self.assertEqual(am.http_playlists(d, ['playlists', 'x' * 201], {})[0], 400)


class QueueTest(unittest.TestCase):
    def test_queue_roundtrip_clears_and_replaces(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'apple_music')
            self.assertIsNone(am.queue_take(f))          # no database yet: not created
            self.assertFalse(os.path.exists(f))
            self.assertEqual(am.queue_set(f, 'Road', 'A||B\nC', 1.0), 2)
            self.assertEqual(am.queue_peek(f), ('Road', 2))
            self.assertEqual(am.queue_set(f, 'Road2', ['X || Y'], 2.0), 1)   # replaces
            got = am.queue_take(f)
            self.assertEqual(got, {'name': 'Road2', 'count': 1, 'songs': 'X || Y'})
            self.assertIsNone(am.queue_take(f))          # cleared once fetched

    def test_queue_rejects_empty(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'apple_music')
            self.assertEqual(am.queue_set(f, '', 'A||B', 1.0), 0)
            self.assertEqual(am.queue_set(f, 'N', '  \n', 1.0), 0)

    def test_ui_post(self):
        import ui_server as U
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(U.playlist_queue({'name': 'N', 'songs': 'A||B'}, d), (200, {'ok': True, 'songs': 1}))
            self.assertEqual(U.playlist_queue({'name': 'N'}, d)[0], 400)
            self.assertEqual(U.playlist_queue('x', d)[0], 400)
            self.assertEqual(am.queue_take(os.path.join(d, 'apple_music'))['name'], 'N')


class PlaylistsRouteTest(unittest.TestCase):
    def test_route_auth_and_reply(self):
        import json, threading, urllib.error, urllib.request
        from http.server import ThreadingHTTPServer
        import main as M
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'options.json')
            json.dump({'files_token': 't' * 24}, open(p, 'w'))
            mod = M.Module(M.load_options(p), data=d)
            f = os.path.join(d, 'apple_music'); os.makedirs(f); old = M.DATA; M.DATA = d; self.addCleanup(setattr, M, 'DATA', old)
            am.event(ctx(f), {'playlist': 'Forge', 'songs': 'S1 || A1\nS2 || A2'})
            srv = ThreadingHTTPServer(('127.0.0.1', 0), M.make_handler(mod))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            am.queue_set(f, 'Q', 'S1 || A1', 1.0)
            def get(path, tok):
                h = {'Authorization': 'Bearer ' + tok} if tok else {}
                try:
                    with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d%s' % (srv.server_address[1], path), headers=h), timeout=5) as r:
                        return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e:
                    return e.code, None
            try:
                self.assertEqual(get('/plugin/apple_music/playlists', None)[0], 401)
                self.assertEqual(get('/plugin/apple_music/playlists', 'bad')[0], 401)
                code, o = get('/plugin/apple_music/playlists', 't' * 24)
                self.assertEqual((code, o['playlists'][0]['songs']), (200, 2))
                code, o = get('/plugin/apple_music/playlists/Forge?offset=1&limit=1', 't' * 24)
                self.assertEqual((code, o['total'], o['tracks']), (200, 2, [['S2', 'A2']]))
                self.assertEqual(get('/plugin/apple_music/playlists/nope', 't' * 24)[0], 404)
                self.assertEqual(get('/plugin/apple_music/queue', None)[0], 401)
                self.assertEqual(get('/plugin/apple_music/queue', 't' * 24), (200, {'name': 'Q', 'count': 1, 'songs': 'S1 || A1'}))
                self.assertEqual(get('/plugin/apple_music/queue', 't' * 24), (200, {'name': '', 'count': 0, 'songs': ''}))
                mod.opts['files_token'] = ''
                self.assertEqual(get('/plugin/apple_music/playlists', 't' * 24)[0], 403)
            finally:
                srv.shutdown(); srv.server_close()

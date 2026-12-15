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

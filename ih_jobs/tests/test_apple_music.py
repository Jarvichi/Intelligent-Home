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

    def test_store_and_replace(self):
        with tempfile.TemporaryDirectory() as d:
            c = ctx(d)
            self.assertTrue(am.event(c, {'playlist': 'P', 'songs': 'A || B\nC || D'}))
            self.assertTrue(am.event(c, {'playlist': 'P', 'songs': 'E || F'}))
            con = am._db(d).con
            self.assertEqual(con.execute('SELECT title, artist FROM songs').fetchall(), [('E', 'F')])
            self.assertEqual(con.execute('SELECT songs FROM playlists').fetchone()[0], 1)

    def test_dry_stores_nothing_and_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(am.event(ctx(d, dry=True), {'playlist': 'P', 'songs': 'A || B'}))
            self.assertFalse(os.path.exists(os.path.join(d, am.DB_NAME)))
            self.assertFalse(am.event(ctx(d), {'playlist': '', 'songs': 'A'}))
            self.assertFalse(am.event(ctx(d), {'playlist': 'P', 'songs': '  '}))


if __name__ == '__main__':
    unittest.main()

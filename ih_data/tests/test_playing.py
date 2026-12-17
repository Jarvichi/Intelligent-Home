"""ih_data playing topic: playing, paused, idle, off, unavailable, none readable, text summary. No network."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from ihlib import db as ihdb

NOW = 1_796_731_200.0
TOK = 'client-token-0123456789'


def mp(ent, state, **attrs):
    return 'media_player.' + ent, {'entity_id': 'media_player.' + ent, 'state': state, 'attributes': attrs}


class FakeHA:
    def __init__(self, s): self.s = s
    def get(self, path, timeout=30):
        eid = path.split('/', 1)[1]
        if self.s.get(eid) is None:
            raise OSError('down')
        return self.s[eid]


def hub(rows):
    d = tempfile.mkdtemp()
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), FakeHA(dict(rows)), {'clients': ['clara:' + TOK]}, clock=lambda: NOW)


BASE = [mp('dining_room_dining_room', 'idle'), mp('snug_snug', 'idle'), mp('living_room_3', 'off'), mp('living_room_living_room_2', 'off'), mp('bedroom_2', 'idle')]


class T(unittest.TestCase):
    def test_playing_and_paused(self):
        h = hub(BASE + [mp('kitchen_2', 'playing', media_title='Song', media_artist='Band', entity_picture='/x', volume_level=0.5)])
        s, b = h.get('playing', {}, 'clara')
        self.assertEqual(s, 200)
        d = b['data']
        self.assertEqual((d['count'], d['playing'][0]), (1, {'room': 'Kitchen', 'state': 'playing', 'title': 'Song', 'artist': 'Band'}))
        self.assertNotIn('/x', str(b))
        self.assertEqual(h.text('playing', b), 'Kitchen: Song by Band')
        s, b = hub([r for r in BASE] + [mp('kitchen_2', 'paused', media_title='Song')]).get('playing', {}, 'clara')
        self.assertEqual(b['data']['playing'][0]['state'], 'paused')

    def test_nothing_playing(self):
        h = hub(BASE + [mp('kitchen_2', 'idle')])
        s, b = h.get('playing', {}, 'clara')
        self.assertEqual((s, b['data']['count']), (200, 0))
        self.assertEqual(h.text('playing', b), 'Nothing playing.')

    def test_unavailable_speaker_skipped(self):
        s, b = hub(BASE + [mp('kitchen_2', 'unavailable')]).get('playing', {}, 'clara')
        self.assertEqual((s, b['data']['count']), (200, 0))

    def test_none_readable(self):
        s, b = hub([]).get('playing', {}, 'clara')
        self.assertEqual(s, 503)

    def test_listed(self):
        self.assertIn('playing', [t['topic'] for t in hub(BASE).topics('clara')])


if __name__ == '__main__':
    unittest.main()

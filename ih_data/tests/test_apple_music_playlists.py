"""ih_data apple_music_playlists topic against a fake ih_jobs: summary, Heavy Rotation weighting, name=, errors, token privacy. No network."""
import io, json, os, sys, tempfile, unittest, urllib.error, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import apple_music_playlists as P
from ihlib import db as ihdb

NOW = 1_796_660_000.0
TOK = 'client-token-0123456789'
FILES = 'files-token-SECRET'
BASE = 'http://host.invalid:1/plugin/apple_music'
PL = {'Heavy Rotation': [('S%d' % i, 'Adele' if i < 3 else 'Muse') for i in range(5)],
      'Forge': [('F%d' % i, 'Muse') for i in range(4)] + [('G', 'Queen')],
      'Big': [('B%d' % i, 'Artist%d' % i) for i in range(60)]}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class FakeJobs:
    def __init__(self, fail=None, body=None): self.reqs, self.fail, self.body = [], fail, body
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        if self.fail == 'down': raise OSError('down')
        if self.fail: raise urllib.error.HTTPError(req.full_url, self.fail, 'x', {}, None)
        if self.body is not None: return Resp(self.body)
        u = urllib.parse.urlparse(req.full_url)
        assert req.get_header('Authorization') == 'Bearer ' + FILES
        rest = u.path[len('/plugin/apple_music'):]
        if rest == '/playlists':
            return Resp(json.dumps({'playlists': [{'name': n, 'songs': len(t), 'updated': '2026-12-18T10:00'} for n, t in PL.items()]}).encode())
        name = urllib.parse.unquote(rest[len('/playlists/'):])
        if name not in PL: raise urllib.error.HTTPError(req.full_url, 404, 'nf', {}, None)
        lim = int(urllib.parse.parse_qs(u.query).get('limit', ['50'])[0])
        return Resp(json.dumps({'name': name, 'total': len(PL[name]), 'tracks': [list(x) for x in PL[name][:lim]]}).encode())


def hub(op, opts=None):
    o = {'clients': ['t:' + TOK], 'apple_playlists_url': BASE, 'apple_playlists_token': FILES}
    o.update(opts or {})
    d = tempfile.mkdtemp()
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=lambda: NOW, apple_playlists_opener=op)


class T(unittest.TestCase):
    def test_summary_short_and_weighted(self):
        op = FakeJobs()
        st, b = hub(op).get('apple_music_playlists', {}, 't')
        self.assertEqual(st, 200)
        d = b['data']
        self.assertEqual([p['name'] for p in d['playlists']][0], 'Heavy Rotation')
        self.assertEqual(sorted((p['name'], p['songs']) for p in d['playlists']), [('Big', 60), ('Forge', 4 + 1), ('Heavy Rotation', 5)])
        self.assertEqual(len(d['top_artists']), 10)
        # Heavy Rotation x3: Adele 3*3=9, Muse 2*3+4=10, Queen 1
        self.assertEqual([a['artist'] for a in d['top_artists'][:3]], ['Muse', 'Adele', 'Artist0'])
        self.assertEqual(d['top_artists'][0]['songs'], 6)
        self.assertNotIn('S1', json.dumps(d))                       # no song titles in the summary
        self.assertEqual(op.reqs[0].full_url, BASE + '/playlists')

    def test_name_gives_up_to_50_songs(self):
        op = FakeJobs()
        st, b = hub(op).get('apple_music_playlists', {'name': 'Big'}, 't')
        self.assertEqual(st, 200)
        self.assertEqual((b['data']['total'], len(b['data']['songs'])), (60, 50))
        self.assertEqual(b['data']['songs'][0], {'title': 'B0', 'artist': 'Artist0'})
        self.assertEqual(op.reqs[0].full_url, BASE + '/playlists/Big?limit=50')
        st, b = hub(FakeJobs()).get('apple_music_playlists', {'name': 'Heavy Rotation'}, 't')
        self.assertEqual(op.reqs[0].full_url.count('?'), 1)
        self.assertEqual(b['data']['total'], 5)

    def test_name_is_url_encoded(self):
        op = FakeJobs()
        hub(op).get('apple_music_playlists', {'name': 'Heavy Rotation'}, 't')
        self.assertEqual(op.reqs[0].full_url, BASE + '/playlists/Heavy%20Rotation?limit=50')
        hub(op).get('apple_music_playlists', {'name': 'a/../b?x#'}, 't')
        self.assertEqual(op.reqs[1].full_url, BASE + '/playlists/a%2F..%2Fb%3Fx%23?limit=50')

    def test_unknown_and_bad_name_400(self):
        h = hub(FakeJobs())
        self.assertEqual(h.get('apple_music_playlists', {'name': 'nope'}, 't')[0], 400)
        self.assertEqual(h.get('apple_music_playlists', {'name': 'x' * 201}, 't')[0], 400)
        self.assertEqual(h.get('apple_music_playlists', {'name': 'a\nb'}, 't')[0], 400)

    def test_not_set_up(self):
        op = FakeJobs()
        st, b = hub(op, {'apple_playlists_token': ''}).get('apple_music_playlists', {}, 't')
        self.assertEqual((st, b['data']['configured']), (200, False))
        self.assertEqual(op.reqs, [])
        st, b = hub(op, {'apple_playlists_url': 'file:///etc/passwd'}).get('apple_music_playlists', {}, 't')
        self.assertFalse(b['data']['configured'])
        self.assertEqual(op.reqs, [])

    def test_errors_503_then_stale_and_no_token_leak(self):
        for fail in ('down', 500, 401):
            st, b = hub(FakeJobs(fail=fail)).get('apple_music_playlists', {}, 't')
            self.assertEqual(st, 503)
            self.assertNotIn(FILES, json.dumps(b))
        h = hub(FakeJobs())
        self.assertEqual(h.get('apple_music_playlists', {}, 't')[0], 200)
        h.clock = lambda: NOW + 3600
        h.playlists.opener = FakeJobs(fail='down')
        st, b = h.get('apple_music_playlists', {}, 't')
        self.assertEqual((st, b['stale']), (200, True))

    def test_bad_answer_shape(self):
        for body in (b'[]', b'not json', b'{"playlists": 5}'):
            self.assertEqual(hub(FakeJobs(body=body)).get('apple_music_playlists', {}, 't')[0], 503)

    def test_redirect_refused_and_text(self):
        self.assertIsNone(P.NoRedirect().redirect_request(None, None, 302, '', {}, 'http://evil/'))
        st, b = hub(FakeJobs()).get('apple_music_playlists', {}, 't')
        t = hub(FakeJobs()).text('apple_music_playlists', b)
        self.assertIn('Heavy Rotation (5)', t)
        self.assertNotIn(FILES, t)


if __name__ == '__main__':
    unittest.main()

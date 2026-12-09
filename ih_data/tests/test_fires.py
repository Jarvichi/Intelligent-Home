"""ih_data fires topic: parsing, filters, privacy (no 'home'), not set up, stale, bad params. No network."""
import io, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import fires as F
from ihlib import db as ihdb

NOW = 1_796_660_000.0   # 2026-12-07
ROWS = [{'room': 'snug', 'start': '2026-10-17T15:39+01:00', 'temp_from': 20.4, 'temp_to': 27.0, 'outside_c': 10.5, 'home': ['someone'], 'end_ts': 1792825804.0},
        {'room': 'snug', 'start': '2026-12-06T15:14+00:00', 'end': '2026-12-06T19:00+00:00', 'home': ['x'], 'note': 'secret'},
        {'room': 'snug', 'start': '2026-12-07T10:00+00:00'}]
TOK = 'client-token-0123456789'


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self, rows=None, fail=False): self.rows, self.fail, self.reqs = ROWS if rows is None else rows, fail, []
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        if self.fail: raise OSError('down')
        return Resp(json.dumps(self.rows).encode())


def hub(opener, opts=None):
    o = {'clients': ['t:' + TOK], 'fires_url': 'http://host.invalid:1/plugin/fire_advisor', 'fires_token': 'files-token'}
    o.update(opts or {})
    d = tempfile.mkdtemp()
    return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=lambda: NOW, fires_opener=opener)


class T(unittest.TestCase):
    def test_list_newest_first_and_private(self):
        op = Opener()
        st, b = hub(op).get('fires', {}, 't')
        self.assertEqual(st, 200)
        f = b['data']['fires']
        self.assertEqual([x['start'][:10] for x in f], ['2026-12-07', '2026-12-06', '2026-10-17'])
        self.assertNotIn('home', json.dumps(b)); self.assertNotIn('secret', json.dumps(b))
        self.assertTrue(f[2]['end'])      # from end_ts
        self.assertEqual(op.reqs[0].full_url, 'http://host.invalid:1/plugin/fire_advisor/file/fires.json')
        self.assertEqual(op.reqs[0].get_header('Authorization'), 'Bearer files-token')

    def test_days_limit(self):
        h = hub(Opener())
        self.assertEqual(h.get('fires', {'days': '30'}, 't')[1]['data']['count'], 2)
        self.assertEqual(h.get('fires', {'limit': '1'}, 't')[1]['data']['count'], 1)

    def test_bad_params_and_not_set_up(self):
        self.assertEqual(hub(Opener()).get('fires', {'days': 'x'}, 't')[0], 400)
        self.assertEqual(hub(Opener()).get('fires', {'limit': '9999'}, 't')[0], 400)
        st, b = hub(Opener(), {'fires_url': ''}).get('fires', {}, 't')
        self.assertEqual((st, b['error']), (400, 'fires not set up'))
        self.assertEqual(hub(Opener(), {'fires_url': 'file:///etc/passwd'}).get('fires', {}, 't')[0], 400)

    def test_down_is_503_then_stale(self):
        op = Opener(); h = hub(op)
        self.assertEqual(h.get('fires', {}, 't')[0], 200)
        h._cache.clear(); op.fail = True
        st, b = h.get('fires', {}, 't')
        self.assertEqual(st, 200); self.assertTrue(b['stale'])
        self.assertEqual(hub(Opener(fail=True)).get('fires', {}, 't')[0], 503)

    def test_bad_shape(self):
        self.assertEqual(hub(Opener(rows=[{'room': 'x'}])).get('fires', {}, 't')[0], 503)

    def test_text(self):
        self.assertIn('snug', F.text({'fires': [{'start': 'a', 'room': 'snug'}]}))


if __name__ == '__main__':
    unittest.main()

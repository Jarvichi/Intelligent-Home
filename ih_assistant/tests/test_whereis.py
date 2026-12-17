import io, json, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from main import Assistant


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def make(token='sekrit-token', url='http://x:8862', opener=None):
    a = Assistant.__new__(Assistant)
    a.opts = {'where_token': token, 'where_url': url}
    a.logs = []; a.log = lambda *x: a.logs.append(' '.join(str(i) for i in x))
    a.where_opener = opener
    return a


ONE = {'person': 'robin', 'home': True, 'room': 'kitchen', 'confidence': 'likely', 'evidence': ['kitchen motion 2 min ago'], 'age_s': 120, 'text': 'Probably in the kitchen.'}


class WhereIsTests(unittest.TestCase):
    def test_all_and_token_sent(self):
        seen = {}
        def op(req, timeout=None):
            seen['url'] = req.full_url; seen['auth'] = req.get_header('Authorization'); seen['t'] = timeout
            return Resp(json.dumps({'people': {'robin': ONE}}).encode())
        c, r = make(opener=op).whereis_view('aa')
        self.assertEqual(c, 200); self.assertTrue(r['ok'])
        self.assertEqual(r['where']['people']['robin']['confidence'], 'likely')
        self.assertEqual(seen['url'], 'http://x:8862/where')
        self.assertEqual(seen['auth'], 'Bearer sekrit-token')
        self.assertLessEqual(seen['t'], 10)
        self.assertIn('never guess', r['note'].lower())

    def test_one_person(self):
        seen = {}
        def op(req, timeout=None):
            seen['url'] = req.full_url
            return Resp(json.dumps(ONE).encode())
        c, r = make(opener=op).whereis_view('aa', 'Robin')
        self.assertEqual(seen['url'], 'http://x:8862/where?person=robin')
        self.assertEqual(r['where']['room'], 'kitchen')

    def test_room_unknown_passes_through(self):
        d = dict(ONE, room=None, confidence='none', text='Home, room unknown.')
        c, r = make(opener=lambda req, timeout=None: Resp(json.dumps(d).encode())).whereis_view('aa', 'robin')
        self.assertIsNone(r['where']['room']); self.assertEqual(r['where']['confidence'], 'none')

    def test_bad_person_rejected_without_call(self):
        def op(*a, **k): raise AssertionError('must not call')
        c, r = make(opener=op).whereis_view('aa', 'robin&x=1/../')
        self.assertEqual(c, 400); self.assertFalse(r['ok'])

    def test_off_without_token(self):
        def op(*a, **k): raise AssertionError('must not call')
        c, r = make(token='', opener=op).whereis_view('aa')
        self.assertFalse(r['ok']); self.assertIn('not set up', r['text'])

    def test_failures_are_plain_and_token_not_logged(self):
        def refuse(req, timeout=None): raise urllib.error.HTTPError(req.full_url, 401, 'no', {}, None)
        a = make(opener=refuse); c, r = a.whereis_view('aa')
        self.assertFalse(r['ok']); self.assertIn('refused', r['text'])
        def nf(req, timeout=None): raise urllib.error.HTTPError(req.full_url, 404, 'no', {}, None)
        c, r = make(opener=nf).whereis_view('aa', 'zed'); self.assertIn('does not know', r['text'])
        def down(req, timeout=None): raise OSError('sekrit-token connection refused')
        a = make(opener=down); c, r = a.whereis_view('aa')
        self.assertFalse(r['ok']); self.assertIn('could not reach', r['text'])
        self.assertFalse(any('sekrit-token' in l for l in a.logs))
        self.assertNotIn('sekrit-token', json.dumps(r))

    def test_bad_json(self):
        c, r = make(opener=lambda req, timeout=None: Resp(b'not json')).whereis_view('aa')
        self.assertFalse(r['ok'])


if __name__ == '__main__':
    unittest.main()

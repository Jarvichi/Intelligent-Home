import io, json, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from main import Assistant, parse_data_tokens

TOK = {'clara': 'clara-token-0123456789', 'rob': 'rob-token-0123456789ab'}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def make(opener=None, tokens=TOK):
    a = Assistant.__new__(Assistant)
    a.opts = {'data_tokens': tokens, 'data_url': 'http://x:8870'}
    a.logs = []; a.log = lambda *x: a.logs.append(' '.join(str(i) for i in x))
    a.data_opener = opener
    return a


class DataTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_data_tokens(['Clara:abcdefghijklmnop', 'bad', 'rob:short', 'x y:abcdefghijklmnop']), {'clara': 'abcdefghijklmnop'})
        self.assertEqual(parse_data_tokens(None), {})

    def test_own_token_and_url(self):
        seen = []
        def op(req, timeout=None):
            seen.append((req.full_url, req.get_header('Authorization'), timeout))
            return Resp(json.dumps({'ok': True, 'data': {'x': 1}}).encode())
        a = make(op)
        c, r = a.data_view('clara', 'car/abc', {'days': '2'})
        self.assertTrue(r['ok']); self.assertEqual(r['data'], {'x': 1})
        a.data_view('rob', 'weather')
        self.assertEqual(seen[0][:2], ('http://x:8870/data/car/abc?days=2', 'Bearer ' + TOK['clara']))
        self.assertEqual(seen[1][:2], ('http://x:8870/data/weather', 'Bearer ' + TOK['rob']))
        self.assertLessEqual(seen[0][2], 10)

    def test_no_token_for_persona(self):
        def op(*a, **k): raise AssertionError('must not call')
        c, r = make(op).data_view('claire', 'weather')
        self.assertFalse(r['ok']); self.assertIn('not set up', r['text'])

    def test_bad_topic(self):
        def op(*a, **k): raise AssertionError('must not call')
        a = make(op)
        for t in ('../x', 'a/../b', 'A b', '', 'a/b/c/d'):
            self.assertEqual(a.data_view('clara', t)[0], 400)

    def test_404_is_not_available_and_401_refused_no_token_logged(self):
        def mk(code):
            def op(req, timeout=None): raise urllib.error.HTTPError(req.full_url, code, 'no', {}, None)
            return op
        a = make(mk(404)); c, r = a.data_view('clara', 'rail')
        self.assertFalse(r['ok']); self.assertIn('not available yet', r['text'])
        a = make(mk(401)); c, r = a.data_view('clara', 'rail')
        self.assertIn('refused', r['text'])
        self.assertNotIn(TOK['clara'], ' '.join(a.logs))

    def test_unreachable_and_unreadable(self):
        def boom(req, timeout=None): raise OSError('down')
        a = make(boom); c, r = a.data_view('clara', 'bus')
        self.assertIn('could not reach', r['text']); self.assertNotIn(TOK['clara'], ' '.join(a.logs))
        c, r = make(lambda req, timeout=None: Resp(b'[1]')).data_view('clara', 'bus')
        self.assertFalse(r['ok'])

    def test_stale(self):
        c, r = make(lambda req, timeout=None: Resp(json.dumps({'data': {}, 'stale': True}).encode())).data_view('rob', 'weather')
        self.assertTrue(r['stale'])


if __name__ == '__main__':
    unittest.main()

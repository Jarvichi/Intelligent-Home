import io, json, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from main import Assistant
import hearth


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


STORIES = {'stories': [{'id': 1, 'source': 'BBC', 'title': 'First  headline', 'summary': 's', 'published': 'p', 'seen': False},
                       {'id': 2, 'source': 'Guardian', 'title': 'Second', 'summary': '', 'published': 'p', 'seen': True}], 'unseen': 1}


def make(token='sekrit-token', url='http://x:8860', opener=None):
    a = Assistant.__new__(Assistant)
    a.opts = {'news_token': token, 'news_url': url}
    a.logs = []; a.log = lambda *x: a.logs.append(' '.join(str(i) for i in x))
    a.news_opener = opener
    return a


class NewsTests(unittest.TestCase):
    def test_ok_read_only_get_with_token(self):
        seen = {}
        def op(req, timeout=None):
            seen.update(url=req.full_url, auth=req.get_header('Authorization'), t=timeout, m=req.get_method())
            return Resp(json.dumps(STORIES).encode())
        c, r = make(opener=op).news_view('aa', '2', '1')
        self.assertEqual(c, 200); self.assertTrue(r['ok']); self.assertTrue(r['available'])
        self.assertEqual(seen['m'], 'GET'); self.assertEqual(seen['auth'], 'Bearer sekrit-token')
        self.assertIn('/stories?limit=2&unseen=1', seen['url']); self.assertNotIn('/seen', seen['url'].replace('/stories', ''))
        self.assertEqual(r['text'], 'Top headlines: 1. First headline (BBC); 2. Second (Guardian).')
        self.assertEqual(len(r['stories']), 2)

    def test_unset(self):
        c, r = make(token='').news_view('aa')
        self.assertFalse(r['ok']); self.assertFalse(r['available']); self.assertIn('not set up', r['text'])

    def test_http_error_and_down_and_bad_json_never_leak_token(self):
        def refuse(req, timeout=None): raise urllib.error.HTTPError(req.full_url, 401, 'no', {}, None)
        def down(req, timeout=None): raise OSError('nope sekrit-token')
        for op in (refuse, down, lambda req, timeout=None: Resp(b'not json'), lambda req, timeout=None: Resp(b'[1]')):
            c, r = make(opener=op).news_view('aa')
            self.assertEqual(c, 200); self.assertFalse(r['ok']); self.assertNotIn('sekrit-token', json.dumps(r))

    def test_limit_clamped_and_bad_limit(self):
        urls = []
        def op(req, timeout=None): urls.append(req.full_url); return Resp(json.dumps(STORIES).encode())
        a = make(opener=op); a.news_view('aa', '999'); a.news_view('aa', 'zz')
        self.assertIn('limit=20', urls[0]); self.assertIn('limit=5', urls[1])

    def test_digest(self):
        self.assertEqual(hearth.news_digest([]), 'There is no news to report right now.')
        self.assertEqual(hearth.news_digest([{'title': 'A'}, {'title': ''}, 'x', {'title': 'B', 'source': 'S'}], 1), 'Top headlines: 1. A.')
        h = hearth.Hearth.__new__(hearth.Hearth); h.news = None
        self.assertIn('not set up', h.news_digest())
        h.news = hearth.make_news_client('http://x', 't', lambda r, timeout=None: Resp(json.dumps(STORIES).encode()))
        self.assertIn('Second', h.news_digest(5))


if __name__ == '__main__':
    unittest.main()

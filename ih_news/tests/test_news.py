import json, os, struct, sys, tempfile, unittest, urllib.error, zlib
from urllib.request import Request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'app'))
import feed as F, imaging as I, engine as E, main as M, article as A, datahub
from ihlib import db as ihdb

BBC = [{'source': 'bbc', 'title': 'First & story', 'summary': 'Hello world', 'link': 'https://www.bbc.co.uk/news/a',
        'image_url': 'https://ichef.bbci.co.uk/ace/standard/976/a.jpg', 'published': '2026-11-28T10:00:00Z'},
       {'source': 'bbc', 'title': 'Evil image', 'summary': '', 'link': 'https://www.bbc.co.uk/news/b', 'image_url': '', 'published': '2026-11-28T09:00:00Z'},
       {'title': '', 'link': 'https://www.bbc.co.uk/news/c'}, {'title': 'Plain http link', 'link': 'http://www.bbc.co.uk/news/d'}]
GUARDIAN = [dict(x, source='guardian', link=x['link'].replace('bbc.co.uk', 'theguardian.com')) for x in BBC]


def fake_hub(data=None, calls=None, token='tok'):
    """A Hub whose network is a fake ih_data: data = {'bbc': [...], 'guardian': [...]}; a missing/empty source answers ok with no stories."""
    data = {'bbc': BBC, 'guardian': GUARDIAN} if data is None else data
    def op(req, timeout=0):
        if calls is not None: calls.append(req.full_url)
        if req.get_header('Authorization') != 'Bearer ' + token:
            return FakeResp(json.dumps({'ok': False, 'error': 'unauthorized'}).encode())
        src = req.full_url.split('source=')[1].split('&')[0]
        return FakeResp(json.dumps({'ok': True, 'data': {'stories': data.get(src, [])}}).encode())
    return datahub.Hub('http://hub:8870', token, opener=op)


class FakeResp:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self, n=-1): return self.data if n < 0 else self.data[:n]


def opener_for(mapping):
    def op(req, timeout=0):
        d = mapping.get(req.full_url)
        if d is None:
            raise urllib.error.URLError('down')
        return FakeResp(d)
    return op


def decode_png(png):
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    pos, idat, hdr = 8, b'', None
    while pos < len(png):
        n, tag = struct.unpack('>I4s', png[pos:pos + 8]); data = png[pos + 8:pos + 8 + n]
        assert struct.unpack('>I', png[pos + 8 + n:pos + 12 + n])[0] == zlib.crc32(tag + data) & 0xffffffff
        if tag == b'IHDR': hdr = struct.unpack('>IIBBBBB', data)
        if tag == b'IDAT': idat += data
        pos += 12 + n
    return hdr, zlib.decompress(idat)


class Feed(unittest.TestCase):
    def test_hosts(self):
        self.assertFalse(F.host_ok('http://feeds.bbci.co.uk/x', F.ALLOWED_IMAGE_HOSTS))
        self.assertFalse(F.host_ok('https://evilbbci.co.uk/x', F.ALLOWED_IMAGE_HOSTS))
        self.assertTrue(F.host_ok('https://feeds.bbci.co.uk/x', F.ALLOWED_IMAGE_HOSTS))

    def test_no_rss_code_left(self):
        for name in ('parse', 'fetch', 'ALLOWED_FEED_HOSTS'):
            self.assertFalse(hasattr(F, name), name)
        for k in ('primary_url', 'fallback_url'):
            self.assertNotIn(k, M.clean_options({k: 'https://feeds.bbci.co.uk/news/uk/rss.xml'}))

    def test_image_limit(self):
        op = opener_for({'https://i.guim.co.uk/a.jpg': b'x' * 100})
        with self.assertRaises(ValueError): F.fetch_image('https://i.guim.co.uk/a.jpg', 10, op)
        self.assertEqual(len(F.fetch_image('https://i.guim.co.uk/a.jpg', 1000, op)), 100)


class Imaging(unittest.TestCase):
    def test_dither_only_black_white_and_keeps_tone(self):
        w = h = 32
        out = I.dither([128] * (w * h), w, h)
        self.assertTrue(set(out) <= {0, 255})
        mean = sum(out) / len(out)
        self.assertTrue(100 < mean < 155, mean)
        self.assertEqual(set(I.dither([0] * 16, 4, 4)), {0})
        self.assertEqual(set(I.dither([255] * 16, 4, 4)), {255})

    def test_stretch(self):
        s = I.stretch([100, 150])
        self.assertEqual((s[0], s[1]), (0, 255))
        self.assertEqual(I.stretch([90, 91]), [90, 91])

    def test_png_round_trip(self):
        w, h = 13, 5      # width not a multiple of 8
        px = [255 if (x + y) % 2 else 0 for y in range(h) for x in range(w)]
        hdr, raw = decode_png(I.png_1bit(px, w, h))
        self.assertEqual(hdr[:5], (w, h, 1, 0, 0))
        stride = 2
        self.assertEqual(len(raw), h * (1 + stride))
        for y in range(h):
            row = raw[y * 3 + 1:y * 3 + 3]
            bits = ''.join(format(b, '08b') for b in row)[:w]
            self.assertEqual([int(c) * 255 for c in bits], px[y * w:(y + 1) * w])

    def test_bad_input(self):
        with self.assertRaises(ValueError): I.kindle_png(b'', 10, 10)
        if I.pillow_ok():
            with self.assertRaises(ValueError): I.kindle_png(b'not an image', 10, 10)
        else:
            with self.assertRaises(RuntimeError): I.kindle_png(b'not an image', 10, 10)

    @unittest.skipUnless(I.pillow_ok(), 'Pillow not installed')
    def test_pillow_picture(self):
        import io
        from PIL import Image
        im = Image.new('RGB', (200, 100)); im.putdata([(x, x, x) for y in range(100) for x in range(200)])
        b = io.BytesIO(); im.save(b, 'JPEG')
        png, w, h = I.kindle_png(b.getvalue(), 60, 40)
        hdr, _ = decode_png(png)
        self.assertEqual((hdr[0], hdr[1]), (60, 40))


class Engine(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.db = ihdb.open(os.path.join(self.t.name, 'ih.db'), E.MIGRATIONS)
        self.ops = {}
        self.logs = []

    def tearDown(self):
        self.db.close(); self.t.cleanup()

    def eng(self, mode='live', ops=None, picture=True, hub=None, **o):
        opts = M.clean_options(dict({'mode': mode}, **o))
        e = E.Engine(self.db, opts, log=self.logs.append, clock=lambda: 1795860000, opener=opener_for(self.ops if ops is None else ops),
                     hub=hub or fake_hub())
        e.make_picture = (lambda url: (b'PNGDATA', 600, 400)) if picture else (lambda url: (_ for _ in ()).throw(ValueError('bad')))
        return e

    def test_dry_stores_nothing(self):
        e = self.eng('dry'); r = e.poll()
        self.assertEqual((r['fetched'], r['new'], r['images_ok']), (2, 2, 1))
        self.assertEqual(self.db.table_counts().get('stories', 0), 0)
        self.assertTrue(r['dry'])

    def test_live_store_and_dedupe_and_seen(self):
        e = self.eng(); e.poll(); r2 = e.poll()
        self.assertEqual(r2['new'], 0)
        st = e.stories()
        self.assertEqual(len(st), 2); self.assertEqual(st[0]['title'], 'First & story')
        self.assertEqual(st[0]['image'], '/image/%d.png' % st[0]['id']); self.assertFalse(st[1]['has_image'])
        self.assertEqual(e.image(st[0]['id']), b'PNGDATA'); self.assertIsNone(e.image(9999))
        self.assertEqual(e.unseen_count(), 2)
        self.assertEqual(e.mark_seen([st[0]['id']]), 1); self.assertEqual(e.mark_seen([st[0]['id']]), 0)
        self.assertEqual(e.unseen_count(), 1); self.assertEqual(len(e.stories(unseen=True)), 1)
        self.assertEqual(e.mark_seen(None), 1); self.assertEqual(e.unseen_count(), 0)

    def test_image_failure_keeps_story(self):
        e = self.eng(picture=False); r = e.poll()
        self.assertEqual((r['images_failed'], r['new']), (1, 2))
        self.assertEqual(len(e.stories()), 2)

    def test_fallback_to_guardian(self):
        e = self.eng(hub=fake_hub({'bbc': [], 'guardian': GUARDIAN})); r = e.poll()
        self.assertEqual(r['source'], 'fallback'); self.assertIn('primary', r['error'])
        self.assertEqual(e.stories()[0]['source'], 'guardian')

    def test_hub_request_and_cache(self):
        calls = []; h = fake_hub(calls=calls)
        e = self.eng(hub=h); r = e.poll()
        self.assertEqual((r['source'], r['fetched'], r['new']), ('primary', 2, 2)); self.assertIn('source=bbc', calls[0])
        e.poll(); self.assertEqual(len(calls), 1)     # cached 30 s
        self.assertEqual(e.stories()[0]['title'], 'First & story')

    def test_hub_errors_are_clear(self):
        with self.assertRaises(datahub.HubError) as c: datahub.Hub('', '').stories('bbc')
        self.assertIn('not configured', str(c.exception))
        with self.assertRaises(datahub.HubError) as c: datahub.Hub('http://hub', 'x').stories('https://feeds.bbci.co.uk/news/uk/rss.xml')
        self.assertIn('unknown news source', str(c.exception))
        def down(req, timeout=0): raise OSError('down')
        with self.assertRaises(datahub.HubError) as c: datahub.Hub('http://hub', 'tok', opener=down).stories('bbc')
        self.assertIn('unreachable', str(c.exception))
        bad = fake_hub(token='other'); bad.token = 'tok'
        with self.assertRaises(datahub.HubError) as c: bad.stories('bbc')
        self.assertIn('data_token', str(c.exception))
        with self.assertRaises(datahub.HubError) as c: fake_hub({}).stories('bbc')
        self.assertIn('no bbc stories', str(c.exception))

    def test_hub_down_poll_reports_reason(self):
        def down(req, timeout=0): raise OSError('down')
        e = self.eng(hub=datahub.Hub('http://hub', 'tok', opener=down)); r = e.poll()
        self.assertEqual((r['fetched'], r['source']), (0, None))
        self.assertIn('primary: ih_data hub unreachable', r['error']); self.assertIn('fallback: ih_data hub unreachable', r['error'])
        self.assertEqual(self.db.table_counts().get('stories', 0), 0)

    def test_hub_unset_poll_reports_reason(self):
        e = E.Engine(self.db, M.clean_options({'mode': 'live'}), log=self.logs.append, clock=lambda: 1795860000); r = e.poll()
        self.assertIn('not configured', r['error'])

    def test_both_down(self):
        e = self.eng(hub=fake_hub({})); r = e.poll()
        self.assertEqual(r['fetched'], 0); self.assertIsNone(r['source'])

    def test_prune_by_count(self):
        e = self.eng(max_stories=10); e.poll()
        for i in range(15):
            self.db.execute('INSERT INTO stories(guid,source,title,link,published,fetched_at) VALUES(?,?,?,?,?,?)', ('x%d' % i, 'bbc', 't', 'https://x', '2026-11-%02dT00:00:00Z' % (i + 1), E.now_iso(lambda: 1795860000)))
        e.prune(); self.assertEqual(len(e.stories()), 10)


BBC_PAGE = b'''<html><head><title>Story - BBC News</title><meta property="og:description" content="Meta desc."/><script>var x="<p>no</p>";</script></head><body>
<header><p>Menu junk</p></header><main><article><div data-component="headline-block"><h1>Headline</h1></div>
<div data-component="byline-block"><p>By A Reporter</p></div>
<div data-component="text-block"><p>First para with <a href="/x">a link</a> and <b>bold</b>.</p></div>
<div data-component="ad-slot"><p>Advertisement</p></div>
<div data-component="text-block"><p>Second&nbsp;para &amp; more.</p><p>Third para.</p></div>
<div data-component="links-block"><p>Related: other story</p></div>
<div data-component="tags"><p>UK</p></div></article></main><footer><p>BBC is not responsible</p></footer></body></html>'''
GU_PAGE = b'''<html><head><meta name="description" content="Guardian meta."></head><body><article><div data-gu-name="headline"><p>Head</p></div>
<div data-gu-name="standfirst"><p>Standfirst</p></div><div data-gu-name="body"><p>Guardian one.</p>
<figure><figcaption><p>Photo caption</p></figcaption></figure><aside><p>Sign up now</p></aside><p>Guardian two.<br>More.</p>
<div data-gu-name="rich-link"><p>Rich link</p></div></div></article></body></html>'''
PLAIN_ARTICLE = b'<html><body><article><p>Only article tag one.</p><p>Two.</p></article><p>outside</p></body></html>'
META_ONLY = b'<html><head><meta name="description" content="Just the blurb."></head><body><div>nothing</div></body></html>'


class Article(unittest.TestCase):
    def test_bbc(self):
        p, full = A.extract(BBC_PAGE.decode())
        self.assertTrue(full)
        self.assertEqual(len(p), 3); self.assertTrue(p[0].startswith('First para with a link and bold'))
        self.assertNotIn('Advertisement', ' '.join(p)); self.assertNotIn('Related', ' '.join(p)); self.assertNotIn('By A', ' '.join(p))
        self.assertIn('&', p[1]); self.assertNotIn('no', p[0].split())

    def test_guardian(self):
        p, full = A.extract(GU_PAGE.decode())
        self.assertTrue(full)
        self.assertEqual(len(p), 2); self.assertEqual(p[0], 'Guardian one.')
        self.assertNotIn('caption', ' '.join(p)); self.assertNotIn('Sign up', ' '.join(p)); self.assertNotIn('Rich', ' '.join(p))

    def test_fallbacks(self):
        self.assertEqual(A.extract(PLAIN_ARTICLE.decode()), (['Only article tag one.', 'Two.'], True))
        self.assertEqual(A.extract(META_ONLY.decode()), (['Just the blurb.'], False))
        self.assertEqual(A.extract('<<<garbage'), ([], False)); self.assertEqual(A.extract(''), ([], False))

    def test_char_cap(self):
        page = '<article>' + ''.join('<p>%s</p>' % (str(i) * 100) for i in range(10)) + '</article>'
        p, _ = A.extract(page, 350); self.assertEqual(len(p), 3)

    def test_fetch_guard(self):
        for bad in ('http://www.bbc.co.uk/news/a', 'https://evil.example.com/a', 'https://bbc.co.uk.evil.com/a', 'https://feeds.bbci.co.uk/x'):
            with self.assertRaises(ValueError): F.fetch_article(bad, opener_for({bad: b'x'}))
        self.assertEqual(F.fetch_article('https://www.bbc.co.uk/news/a', opener_for({'https://www.bbc.co.uk/news/a': b'ok'})), 'ok')

    def test_fetch_size_cap(self):
        big = b'a' * (F.MAX_ARTICLE + 500)
        self.assertEqual(len(F.fetch_article('https://www.theguardian.com/a', opener_for({'https://www.theguardian.com/a': big}))), F.MAX_ARTICLE)

    def test_redirect_guard(self):
        h = F._SafeRedirect()
        with self.assertRaises(ValueError):
            h.redirect_request(Request('https://www.bbc.co.uk/a'), None, 302, 'x', {}, 'https://evil.example.com/')
        with self.assertRaises(ValueError):
            h.redirect_request(Request('https://www.bbc.co.uk/a'), None, 302, 'x', {}, 'http://www.bbc.co.uk/b')


class Articles(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.db = ihdb.open(os.path.join(self.t.name, 'ih.db'), E.MIGRATIONS)
        self.pages = {'https://www.bbc.co.uk/news/a': BBC_PAGE}
        self.ops = {}
        self.sleeps = []

    def tearDown(self):
        self.db.close(); self.t.cleanup()

    def eng(self, mode='live', pages=None, **o):
        ops = dict(self.ops, **(self.pages if pages is None else pages))
        e = E.Engine(self.db, M.clean_options(dict({'mode': mode}, **o)), log=lambda m: None, clock=lambda: 1795860000,
                     opener=opener_for(ops), sleep=self.sleeps.append, hub=fake_hub())
        e.make_picture = lambda url: (b'PNGDATA', 600, 400)
        return e

    def test_live_stores_and_serves(self):
        e = self.eng(); r = e.poll()
        self.assertEqual((r['articles_ok'], r['articles_failed']), (1, 1))
        st = {s['title']: s for s in e.stories()}
        self.assertTrue(st['First & story']['has_text']); self.assertFalse(st['Evil image']['has_text'])
        d = e.story(st['First & story']['id'])
        self.assertEqual(len(d['paragraphs']), 3); self.assertEqual(d['chars'], sum(len(x) for x in d['paragraphs'])); self.assertTrue(d['full'])
        self.assertEqual(d['title'], 'First & story'); self.assertIsNone(e.story(999))
        self.assertEqual(e.story(st['Evil image']['id'])['paragraphs'], [])
        self.assertEqual(len(self.sleeps), 1)                  # polite pause between the two pages

    def test_no_refetch_and_retry_limit(self):
        e = self.eng(); e.poll(); n = []
        orig = e.get_article; e.get_article = lambda l: (n.append(l), orig(l))[1]
        e.poll(); e.poll(); e.poll()
        self.assertEqual(n.count('https://www.bbc.co.uk/news/a'), 0)       # done: not fetched again
        self.assertEqual(n.count('https://www.bbc.co.uk/news/b'), 2)       # failed one: 3 tries in total, then left alone

    def test_meta_fallback_stored(self):
        e = self.eng(pages={'https://www.bbc.co.uk/news/a': META_ONLY}); e.poll()
        sid = [s for s in e.stories() if s['has_text']][0]['id']
        d = e.story(sid); self.assertEqual((d['paragraphs'], d['full']), (['Just the blurb.'], False))

    def test_dry_fetches_but_stores_nothing(self):
        e = self.eng('dry'); r = e.poll()
        self.assertEqual(r['articles_ok'], 1); self.assertEqual(self.db.table_counts().get('articles', 0), 0)

    def test_option_off(self):
        e = self.eng(fetch_articles=False); r = e.poll()
        self.assertEqual((r['articles_ok'], r['articles_failed']), (0, 0)); self.assertFalse(any(s['has_text'] for s in e.stories()))

    def test_max_chars_option(self):
        e = self.eng(max_article_chars=500); self.assertEqual(e.opts['max_article_chars'], 500)
        e = self.eng(max_article_chars=40); self.assertEqual(e.opts['max_article_chars'], 500)    # clamped

    def test_purge_removes_text(self):
        e = self.eng(); e.poll()
        self.db.execute("UPDATE stories SET fetched_at='2020-01-01T00:00:00Z'"); e.prune()
        self.assertEqual(self.db.table_counts().get('articles', 0), 0)

    def test_migration_keeps_old_data(self):
        p = os.path.join(self.t.name, 'old.db')
        d = ihdb.open(p, E.MIGRATIONS[:3])
        d.execute('INSERT INTO stories(guid,source,title,link,fetched_at) VALUES(?,?,?,?,?)', ('g', 'bbc', 'Old', 'https://www.bbc.co.uk/news/o', '2026-11-28T00:00:00Z')); d.close()
        d = ihdb.open(p, E.MIGRATIONS)
        self.assertEqual(d.table_counts()['stories'], 1); self.assertEqual(d.table_counts().get('articles', 0), 0); d.close()

    def test_story_route(self):
        e = self.eng(); e.poll(); rd = M.Reader()
        sid = [s for s in e.stories() if s['has_text']][0]['id']
        c, p, _ = M.route(e, rd, 'GET', '/story/%d' % sid, '', None)
        self.assertEqual(c, 200); self.assertEqual(set(['id', 'title', 'summary', 'paragraphs', 'chars']) - set(p), set())
        self.assertEqual(M.route(e, rd, 'GET', '/story/999', '', None)[0], 404)
        self.assertEqual(M.route(e, rd, 'GET', '/story/x', '', None)[0], 404)
        c, p, _ = M.route(e, rd, 'GET', '/stories', '', None); self.assertNotIn('paragraphs', p['stories'][0])


class Http(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.db = ihdb.open(os.path.join(self.t.name, 'ih.db'), E.MIGRATIONS)
        self.e = E.Engine(self.db, M.clean_options({'mode': 'live'}), log=lambda m: None, clock=lambda: 1795860000, hub=fake_hub())
        self.e.make_picture = lambda url: (b'PNGDATA', 600, 400)
        self.e.poll(); self.rd = M.Reader()

    def tearDown(self):
        self.db.close(); self.t.cleanup()

    def test_routes(self):
        c, p, _ = M.route(self.e, self.rd, 'GET', '/stories', 'limit=1&unseen=1', None)
        self.assertEqual((c, len(p['stories']), p['unseen']), (200, 1, 2))
        sid = p['stories'][0]['id']
        c, p, t = M.route(self.e, self.rd, 'GET', '/image/%d.png' % sid, '', None)
        self.assertEqual((c, p, t), (200, b'PNGDATA', 'image/png'))
        self.assertEqual(M.route(self.e, self.rd, 'GET', '/image/99.png', '', None)[0], 404)
        self.assertEqual(M.route(self.e, self.rd, 'GET', '/image/../x.png', '', None)[0], 404)
        self.assertEqual(M.route(self.e, self.rd, 'POST', '/seen', '', {'ids': ['1']})[0], 400)
        self.assertEqual(M.route(self.e, self.rd, 'POST', '/seen', '', {'ids': [sid]})[1], {'changed': 1})
        self.assertEqual(M.route(self.e, self.rd, 'GET', '/unseen_count', '', None)[1], {'unseen': 1})
        self.assertEqual(M.route(self.e, self.rd, 'GET', '/status', '', None)[1]['mode'], 'live')

    def test_auth_over_real_server(self):
        import threading, http.client
        from http.server import ThreadingHTTPServer
        srv = ThreadingHTTPServer(('127.0.0.1', 0), M.make_api_handler(self.e, self.rd, lambda: 'secret'))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        def get(path, tok=None):
            c = http.client.HTTPConnection('127.0.0.1', srv.server_port); c.request('GET', path, headers={'Authorization': 'Bearer ' + tok} if tok else {})
            r = c.getresponse(); return r.status, r.read()
        self.assertEqual(get('/healthz')[0], 200)
        self.assertEqual(get('/unseen_count')[0], 401)
        self.assertEqual(get('/unseen_count', 'wrong')[0], 401)
        self.assertEqual(json.loads(get('/unseen_count', 'secret')[1]), {'unseen': 2})
        srv.shutdown()

    def test_no_token_configured_locks_api(self):
        import threading, http.client
        from http.server import ThreadingHTTPServer
        srv = ThreadingHTTPServer(('127.0.0.1', 0), M.make_api_handler(self.e, self.rd, lambda: ''))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        c = http.client.HTTPConnection('127.0.0.1', srv.server_port); c.request('GET', '/stories', headers={'Authorization': 'Bearer '})
        self.assertEqual(c.getresponse().status, 401); srv.shutdown()

    def test_options_clamped(self):
        o = M.clean_options({'interval_min': 1, 'image_width': 'x', 'mode': 'weird'})
        self.assertEqual((o['interval_min'], o['image_width'], o['mode']), (5, 600, 'dry'))


if __name__ == '__main__':
    unittest.main()

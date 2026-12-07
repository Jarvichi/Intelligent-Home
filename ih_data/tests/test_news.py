"""ih_data news topic: fake RSS server (no network), parse, merge, params, host allow-list, cache, stale flag."""
import http.server, json, os, sys, tempfile, threading, unittest, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import news as N
from ihlib import db as ihdb

NOW = 1_796_660_000.0


def rss(*items):
    body = ''.join('<item><title>%s</title><link>%s</link><description>%s</description><pubDate>%s</pubDate>%s</item>' % i for i in items)
    return ('<?xml version="1.0"?><rss xmlns:media="http://search.yahoo.com/mrss/" version="2.0"><channel>%s</channel></rss>' % body).encode()


BBC = rss(('Storm &amp; flood', 'https://www.bbc.co.uk/news/1', '&lt;p&gt;Heavy   rain&lt;/p&gt;', 'Mon, 07 Dec 2026 10:00:00 GMT',
           '<media:thumbnail url="https://ichef.bbci.co.uk/a.jpg" width="240"/><media:thumbnail url="https://evil.example/b.jpg" width="100"/>'),
          ('No link', 'http://insecure.example/x', 'x', 'Mon, 07 Dec 2026 09:00:00 GMT', ''),
          ('Older', 'https://www.bbc.co.uk/news/2', 'o', 'Mon, 07 Dec 2026 08:00:00 GMT', ''))
GUARD = rss(('Guardian lead', 'https://www.theguardian.com/a', 'g', 'Mon, 07 Dec 2026 11:00:00 GMT', ''),
            ('Storm &amp; flood', 'https://www.bbc.co.uk/news/1', 'dup', 'Mon, 07 Dec 2026 10:00:00 GMT', ''))


class Fake:
    def __init__(self):
        self.seen, self.fail = [], False
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                fake.seen.append(self.path)
                if fake.fail:
                    self.send_response(500)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                body = GUARD if 'guardian' in self.path else BBC
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def opener(self):
        port = self.port

        def op(req, timeout=5):
            u = urllib.parse.urlparse(req.full_url)
            req.full_url = 'http://127.0.0.1:%d/%s%s' % (port, 'guardian' if 'guardian' in u.hostname else 'bbc', u.path)
            return urllib.request.build_opener().open(req, timeout=timeout)
        return op


import urllib.parse


class Clock:
    def __init__(self):
        self.t = NOW

    def __call__(self):
        return self.t


class TNews(unittest.TestCase):
    def make(self, **opts):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake, self.clock = Fake(), Clock()
        self.addCleanup(self.fake.srv.shutdown)
        self.db = ihdb.open(os.path.join(self.tmp.name, 'ih.db'), H.MIGRATIONS)
        self.addCleanup(self.db.close)
        self.hub = H.Hub(self.db, None, dict({'clients': []}, **opts), clock=self.clock, news_opener=self.fake.opener())

    def test_parse_clean_and_image_allowlist(self):
        s = N.parse(BBC, 'bbc', 'uk')
        self.assertEqual([x['title'] for x in s], ['Storm & flood', 'Older'])      # insecure link dropped
        self.assertEqual(s[0]['summary'], 'Heavy rain')
        self.assertEqual(s[0]['image_url'], 'https://ichef.bbci.co.uk/a.jpg')       # the narrower image is on a disallowed host
        self.assertEqual(s[0]['published'], '2026-12-07T10:00:00Z')

    def test_merge_newest_first_and_dedupe(self):
        self.make()
        code, b = self.hub.get('news', {'topic': 'uk'}, 'a')
        d = b['data']
        self.assertEqual((code, d['feeds'], d['feeds_failed']), (200, 2, 0))
        self.assertEqual([s['title'] for s in d['stories']], ['Guardian lead', 'Storm & flood', 'Older'])
        self.assertNotIn('stale', d)

    def test_source_limit_and_bad_params(self):
        self.make()
        d = self.hub.get('news', {'source': 'bbc', 'topic': 'world', 'limit': '1'}, 'a')[1]['data']
        self.assertEqual([s['source'] for s in d['stories']], ['bbc'])
        self.assertEqual(len(d['stories']), 1)
        self.assertEqual(self.hub.get('news', {'topic': 'zzz'}, 'a')[0], 400)
        self.assertEqual(self.hub.get('news', {'source': 'zzz'}, 'a')[0], 400)
        self.assertEqual(self.hub.get('news', {'limit': 'x'}, 'a')[0], 400)
        self.assertEqual(len(self.hub.get('news', {'limit': '999'}, 'a')[1]['data']['stories']), 3)

    def test_feed_cache(self):
        self.make()
        self.hub.get('news', {'topic': 'uk'}, 'a')
        n = len(self.fake.seen)
        self.clock.t += 60                       # past the hub's 30 s cache, inside the feed cache
        self.hub.get('news', {'topic': 'uk'}, 'a')
        self.assertEqual(len(self.fake.seen), n)
        self.clock.t += 600
        self.hub.get('news', {'topic': 'uk'}, 'a')
        self.assertEqual(len(self.fake.seen), n + 2)

    def test_failure_serves_stale_then_503(self):
        self.make()
        self.hub.get('news', {'topic': 'uk'}, 'a')
        self.fake.fail = True
        self.clock.t += 700
        code, b = self.hub.get('news', {'topic': 'uk'}, 'a')
        self.assertEqual((code, b['data']['stale']), (200, True))
        self.assertEqual(len(b['data']['stories']), 3)
        self.assertIn('older stories', b['data']['notice'])
        self.clock.t += N.STALE_KEEP_S
        self.assertEqual(self.hub.get('news', {'topic': 'uk'}, 'a')[0], 503)

    def test_never_fetched_and_failing_is_503(self):
        self.make()
        self.fake.fail = True
        self.assertEqual(self.hub.get('news', {}, 'a')[0], 503)

    def test_configured_feeds_and_host_allowlist(self):
        feeds = N.parse_feeds(['bbc:Top:https://feeds.bbci.co.uk/news/rss.xml', 'x:evil:https://evil.example/rss', 'y:plain:http://www.bbc.co.uk/rss', 'bad line'])
        self.assertEqual(feeds, [('bbc', 'top', 'https://feeds.bbci.co.uk/news/rss.xml')])
        self.assertEqual(len(N.parse_feeds([])), len(N.DEFAULT_FEEDS))
        self.assertEqual(len(N.parse_feeds(None)), len(N.DEFAULT_FEEDS))
        self.make(news_feeds=['bbc:top:https://feeds.bbci.co.uk/news/rss.xml'])
        self.assertEqual(self.hub.get('news', {'topic': 'uk'}, 'a')[0], 400)
        self.assertEqual(len(self.hub.get('news', {'topic': 'top'}, 'a')[1]['data']['stories']), 2)

    def test_redirect_to_other_host_refused(self):
        with self.assertRaises(ValueError):
            N._SafeRedirect().redirect_request(urllib.request.Request('https://www.bbc.co.uk/x'), None, 302, 'm', {}, 'https://evil.example/y')

    def test_text_and_listing(self):
        self.make()
        b = self.hub.get('news', {'topic': 'uk'}, 'a')[1]
        self.assertIn('- [guardian] Guardian lead', self.hub.text('news', b))
        self.assertIn('news', [t['topic'] for t in self.hub.topics()])


if __name__ == '__main__':
    unittest.main()

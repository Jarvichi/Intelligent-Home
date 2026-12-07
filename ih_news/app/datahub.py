"""Headlines from the ih_data hub (GET <data_url>/data/news?topic=uk&source=<bbc|guardian>&limit=30, bearer data_token = this add-on's entry in ih_data `clients`).
Only used for the two default UK feed URLs; any other feed URL is read directly. Anything that goes wrong (no url or token, hub down, empty or bad answer) gives
None and the feed is read directly as before. Answers are cached for 30 s."""
import json, time, urllib.request

CACHE_S = 30
MAX_BYTES = 1024 * 1024
HUB_FEEDS = {'https://feeds.bbci.co.uk/news/uk/rss.xml': 'bbc', 'https://www.theguardian.com/uk/rss': 'guardian'}


class Hub:
    def __init__(self, url='', token='', opener=None, clock=time.time):
        self.url, self.token = str(url or '').rstrip('/'), str(token or '')
        self.opener, self.clock, self._cache = opener or urllib.request.urlopen, clock, {}

    @property
    def enabled(self):
        return bool(self.url.startswith(('http://', 'https://')) and self.token)

    def stories(self, feed_url, limit=30):
        """Story dicts (same keys as feed.parse) for a default feed URL, or None when the hub cannot supply them."""
        source = HUB_FEEDS.get(str(feed_url or '').strip())
        if not self.enabled or not source:
            return None
        hit = self._cache.get(source)
        if hit and self.clock() - hit[0] < CACHE_S:
            return hit[1]
        out = None
        try:
            req = urllib.request.Request('%s/data/news?topic=uk&source=%s&limit=%d' % (self.url, source, limit), headers={'Authorization': 'Bearer ' + self.token})
            with self.opener(req, timeout=6) as r:
                doc = json.loads(r.read(MAX_BYTES))
            rows = (doc.get('data') or {}).get('stories') if isinstance(doc, dict) and doc.get('ok') else None
            res = []
            for s in rows or []:
                if not isinstance(s, dict):
                    continue
                title, link = str(s.get('title') or '').strip()[:200], str(s.get('link') or '').strip()
                if title and link.startswith('https://'):
                    res.append({'guid': link[:300], 'source': source, 'title': title, 'summary': str(s.get('summary') or '')[:400], 'link': link[:500],
                                'image_url': str(s.get('image_url') or '')[:500], 'published': str(s.get('published') or '')[:40]})
            out = res or None
        except (OSError, ValueError, AttributeError):
            out = None
        self._cache[source] = (self.clock(), out)
        return out

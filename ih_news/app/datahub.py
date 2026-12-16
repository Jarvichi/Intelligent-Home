"""Headlines from the ih_data hub (GET <data_url>/data/news?topic=uk&source=<bbc|guardian>&limit=30, bearer data_token = this add-on's entry in ih_data `clients`).
This is the only source of headlines: there is no direct RSS fetching. Anything that goes wrong (no url or token, hub down, bad or empty answer) raises HubError
with a plain message. Good answers are cached for 30 s."""
import json, time, urllib.request

CACHE_S = 30
MAX_BYTES = 1024 * 1024
SOURCES = ('bbc', 'guardian')


class HubError(Exception):
    """The ih_data hub could not supply headlines. str(e) is a short, plain reason."""


class Hub:
    def __init__(self, url='', token='', opener=None, clock=time.time):
        self.url, self.token = str(url or '').rstrip('/'), str(token or '')
        self.opener, self.clock, self._cache = opener or urllib.request.urlopen, clock, {}

    @property
    def enabled(self):
        return bool(self.url.startswith(('http://', 'https://')) and self.token)

    def stories(self, source, limit=30):
        """Story dicts (guid, source, title, summary, link, image_url, published) for 'bbc' or 'guardian'. Raises HubError."""
        if source not in SOURCES:
            raise HubError('unknown news source %r' % (source,))
        if not self.enabled:
            raise HubError('ih_data hub not configured: set data_url (http://...) and data_token in the add-on options')
        hit = self._cache.get(source)
        if hit and self.clock() - hit[0] < CACHE_S:
            return hit[1]
        try:
            req = urllib.request.Request('%s/data/news?topic=uk&source=%s&limit=%d' % (self.url, source, limit), headers={'Authorization': 'Bearer ' + self.token})
            with self.opener(req, timeout=6) as r:
                doc = json.loads(r.read(MAX_BYTES))
        except (OSError, ValueError) as e:
            raise HubError('ih_data hub unreachable or sent bad data (%s)' % type(e).__name__)
        if not isinstance(doc, dict) or not doc.get('ok'):
            raise HubError('ih_data hub refused the request (check data_token)')
        rows = (doc.get('data') or {}).get('stories') if isinstance(doc.get('data'), dict) else None
        res = []
        for s in rows or []:
            if not isinstance(s, dict):
                continue
            title, link = str(s.get('title') or '').strip()[:200], str(s.get('link') or '').strip()
            if title and link.startswith('https://'):
                res.append({'guid': link[:300], 'source': source, 'title': title, 'summary': str(s.get('summary') or '')[:400], 'link': link[:500],
                            'image_url': str(s.get('image_url') or '')[:500], 'published': str(s.get('published') or '')[:40]})
        if not res:
            raise HubError('ih_data hub returned no %s stories' % source)
        self._cache[source] = (self.clock(), res)
        return res

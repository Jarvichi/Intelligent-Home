"""News provider: headlines from public RSS feeds (BBC, Guardian). Fetch and parse ported from ih_news (feed.py); choosing, summarising and
pictures stay in ih_news. Feed list from the `news_feeds` option (lines `<source>:<topic>:<https url>`), or the defaults below.
Only https URLs on the allowed hosts are fetched, also across redirects. Each feed is cached; when a feed fails its last stories are served flagged stale (up to 6 h).
"""
import html, re, threading, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import timezone

TOPIC = 'news'
DESCRIPTION = 'UK headlines from BBC and Guardian RSS feeds (title, summary, link, published). params: topic=uk|world|technology|business|... (default all), source=bbc|guardian, limit=1..30 (default 10).'
UA = 'IntelligentHome-Data/0.5 (home RSS reader)'
MAX_FEED = 2 * 1024 * 1024
ALLOWED_HOSTS = ('bbci.co.uk', 'bbc.co.uk', 'bbc.com', 'theguardian.com')
ALLOWED_IMAGE_HOSTS = ALLOWED_HOSTS + ('guim.co.uk',)
NS = {'media': 'http://search.yahoo.com/mrss/'}
TAG_RE = re.compile(r'<[^>]+>')
WS_RE = re.compile(r'\s+')
WORD = re.compile(r'^[a-z0-9][a-z0-9_-]{0,29}$')
DEFAULT_FEEDS = [
    'bbc:uk:https://feeds.bbci.co.uk/news/uk/rss.xml',
    'bbc:world:https://feeds.bbci.co.uk/news/world/rss.xml',
    'bbc:technology:https://feeds.bbci.co.uk/news/technology/rss.xml',
    'bbc:business:https://feeds.bbci.co.uk/news/business/rss.xml',
    'guardian:uk:https://www.theguardian.com/uk/rss',
    'guardian:world:https://www.theguardian.com/world/rss',
    'guardian:technology:https://www.theguardian.com/uk/technology/rss',
    'guardian:business:https://www.theguardian.com/uk/business/rss',
]
STALE_KEEP_S = 6 * 3600       # how long a failed feed's last stories are still served (flagged stale)
MAX_LIMIT = 30


def host_ok(url, hosts=ALLOWED_HOSTS):
    u = urllib.parse.urlparse(url or '')
    h = (u.hostname or '').lower()
    return u.scheme == 'https' and any(h == x or h.endswith('.' + x) for x in hosts)


def parse_feeds(raw):
    """option lines -> [(source, topic, url)]. Bad lines and hosts not on the allowed list are ignored. Empty/None -> the defaults."""
    out = []
    for line in (raw if raw else DEFAULT_FEEDS):
        source, _, rest = str(line).partition(':')
        topic, _, url = rest.partition(':')
        source, topic, url = source.strip().lower(), topic.strip().lower(), url.strip()
        if WORD.match(source) and WORD.match(topic) and host_ok(url):
            out.append((source, topic, url))
    return out


# ---- ported from ih_news/app/feed.py ----
def clean(text, limit):
    return WS_RE.sub(' ', html.unescape(TAG_RE.sub(' ', text or ''))).strip()[:limit]


def to_iso(s):
    try:
        d = parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except (TypeError, ValueError):
        return ''


def _best_image(item):
    best, bw = '', -1
    for el in item.findall('media:thumbnail', NS) + item.findall('media:content', NS):
        url = el.get('url') or ''
        if (el.get('medium') or 'image') != 'image' or not url:
            continue
        try:
            w = int(el.get('width') or 0)
        except ValueError:
            w = 0
        if w > bw:
            best, bw = url, w
    if not best:
        enc = item.find('enclosure')
        if enc is not None and (enc.get('type') or '').startswith('image/'):
            best = enc.get('url') or ''
    return best if host_ok(best, ALLOWED_IMAGE_HOSTS) else ''


def parse(xml_bytes, source, topic):
    """RSS bytes -> [story dict]. Bad items are skipped; a broken feed raises ET.ParseError."""
    root = ET.fromstring(xml_bytes)
    out = []
    for it in root.iter('item'):
        title = clean(it.findtext('title'), 200)
        link = (it.findtext('link') or '').strip()
        if not title or not link.startswith('https://'):
            continue
        out.append({'source': source, 'topic': topic, 'title': title, 'summary': clean(it.findtext('description'), 400), 'link': link[:500],
                    'image_url': _best_image(it), 'published': to_iso(it.findtext('pubDate'))})
    return out


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_ok(newurl):
            raise ValueError('redirect host not allowed')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class News:
    def __init__(self, opts, clock=time.time, opener=None):
        self.feeds = parse_feeds(opts.get('news_feeds'))
        try:
            self.cache_s = max(60, min(3600, int(opts.get('news_cache_s', 600))))
        except (TypeError, ValueError):
            self.cache_s = 600
        self.clock = clock
        self.opener = opener or urllib.request.build_opener(_SafeRedirect).open
        self.lock = threading.Lock()
        self.cache = {}       # url -> (fetched_at, [stories])

    def topics(self):
        return sorted({t for _, t, _ in self.feeds})

    def sources(self):
        return sorted({s for s, _, _ in self.feeds})

    def _fetch(self, url):
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/rss+xml, application/xml'})
        with self.opener(req, timeout=15) as r:
            return r.read(MAX_FEED + 1)[:MAX_FEED]

    def feed(self, source, topic, url, now):
        """-> (stories, fetched_at, stale). Cached cache_s; on failure the last stories (< STALE_KEEP_S old) are served stale, else raises."""
        with self.lock:
            hit = self.cache.get(url)
            if hit and now - hit[0] < self.cache_s:
                return hit[1], hit[0], False
            try:
                stories = parse(self._fetch(url), source, topic)
            except Exception:
                if hit and now - hit[0] <= STALE_KEEP_S:
                    return hit[1], hit[0], True
                raise LookupError('feed unavailable') from None
            self.cache[url] = (now, stories)
            return stories, now, False


def check(news, params):
    topic = str(params.get('topic') or '').strip().lower()
    source = str(params.get('source') or '').strip().lower()
    if topic and topic not in news.topics():
        raise ValueError('unknown topic (one of: %s)' % ', '.join(news.topics()))
    if source and source not in news.sources():
        raise ValueError('unknown source (one of: %s)' % ', '.join(news.sources()))
    limit = 10
    if params.get('limit') not in (None, ''):
        try:
            limit = max(1, min(MAX_LIMIT, int(params['limit'])))
        except ValueError:
            raise ValueError('limit must be a number') from None
    return topic, source, limit


def get(news, params, now):
    topic, source, limit = check(news, params)
    use = [f for f in news.feeds if (not topic or f[1] == topic) and (not source or f[0] == source)]
    if not use:
        raise ValueError('no feed for that topic and source')
    stories, failed, stale, fetched = [], 0, False, now
    for s, t, url in use:
        try:
            rows, at, st = news.feed(s, t, url, now)
        except LookupError:
            failed += 1
            continue
        stories.extend(rows)
        stale = stale or st
        fetched = min(fetched, at)
    if failed == len(use):
        raise LookupError('no news available')
    seen, out = set(), []
    for st in sorted(stories, key=lambda x: x['published'], reverse=True):
        if st['link'] in seen:
            continue
        seen.add(st['link'])
        out.append(st)
    d = {'topic': topic or 'all', 'stories': out[:limit], 'updated_at': fetched, 'feeds': len(use), 'feeds_failed': failed}
    if stale or failed:
        d['stale'] = bool(stale)
        d['notice'] = 'Some feeds unavailable' + (', older stories shown.' if stale else '.')
    return d


def text(d):
    if not d.get('stories'):
        return 'No news stories.'
    return '\n'.join('- [%s] %s' % (s['source'], s['title']) for s in d['stories'])

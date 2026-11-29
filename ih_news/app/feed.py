"""RSS reading for the news add-on. Plain xml.etree; no network code here except fetch()."""
import html, re, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import timezone

UA = 'IntelligentHome-News/0.1 (home RSS reader)'
MAX_FEED = 2 * 1024 * 1024
ALLOWED_FEED_HOSTS = ('bbci.co.uk', 'bbc.co.uk', 'bbc.com', 'theguardian.com')
ALLOWED_ARTICLE_HOSTS = ('bbc.co.uk', 'bbc.com', 'theguardian.com')
MAX_ARTICLE = 1536 * 1024
ALLOWED_IMAGE_HOSTS = ALLOWED_FEED_HOSTS + ('guim.co.uk', 'ichef.bbci.co.uk')
NS = {'media': 'http://search.yahoo.com/mrss/'}
TAG_RE = re.compile(r'<[^>]+>')
WS_RE = re.compile(r'\s+')


def host_ok(url, hosts):
    u = urllib.parse.urlparse(url or '')
    h = (u.hostname or '').lower()
    return u.scheme == 'https' and any(h == x or h.endswith('.' + x) for x in hosts)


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


def parse(xml_bytes, source):
    """-> list of story dicts (guid, source, title, summary, link, image_url, published). Bad items are skipped."""
    root = ET.fromstring(xml_bytes)    # raises ET.ParseError on a broken feed
    out = []
    for it in root.iter('item'):
        title = clean(it.findtext('title'), 200)
        link = (it.findtext('link') or '').strip()
        if not title or not link.startswith('https://'):
            continue
        out.append({'guid': (it.findtext('guid') or link).strip()[:300], 'source': source, 'title': title,
                    'summary': clean(it.findtext('description'), 400), 'link': link[:500],
                    'image_url': _best_image(it), 'published': to_iso(it.findtext('pubDate'))})
    return out


def fetch(url, opener=None, timeout=15):
    if not host_ok(url, ALLOWED_FEED_HOSTS):
        raise ValueError('feed host not allowed')
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/rss+xml, application/xml'})
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        return r.read(MAX_FEED + 1)[:MAX_FEED]


def fetch_image(url, limit, opener=None, timeout=15):
    if not host_ok(url, ALLOWED_IMAGE_HOSTS):
        raise ValueError('image host not allowed')
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError('image too large')
    return data


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Every redirect hop must stay https on an allowed article host."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_ok(newurl, ALLOWED_ARTICLE_HOSTS):
            raise ValueError('redirect host not allowed')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_article(url, opener=None, timeout=15):
    """-> page text (str), at most MAX_ARTICLE bytes. https and bbc/guardian hosts only, also across redirects."""
    if not host_ok(url, ALLOWED_ARTICLE_HOSTS):
        raise ValueError('article host not allowed')
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html'})
    op = opener or urllib.request.build_opener(_SafeRedirect).open
    with op(req, timeout=timeout) as r:
        data = r.read(MAX_ARTICLE + 1)[:MAX_ARTICLE]
    return data.decode('utf-8', 'replace')

"""Picture and article page fetching for the news add-on (headlines come from the ih_data hub, see datahub.py)."""
import urllib.request, urllib.parse

UA = 'IntelligentHome-News/0.1 (home RSS reader)'
ALLOWED_ARTICLE_HOSTS = ('bbc.co.uk', 'bbc.com', 'theguardian.com')
MAX_ARTICLE = 1536 * 1024
ALLOWED_IMAGE_HOSTS = ('bbci.co.uk', 'bbc.co.uk', 'bbc.com', 'theguardian.com', 'guim.co.uk', 'ichef.bbci.co.uk')


def host_ok(url, hosts):
    u = urllib.parse.urlparse(url or '')
    h = (u.hostname or '').lower()
    return u.scheme == 'https' and any(h == x or h.endswith('.' + x) for x in hosts)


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

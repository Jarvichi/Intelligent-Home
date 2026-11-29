"""Readable article text for the news add-on. Stdlib html.parser only; no network code here."""
import html, re
from html.parser import HTMLParser

VOID = {'br', 'hr', 'img', 'input', 'meta', 'link', 'source', 'area', 'base', 'col', 'embed', 'wbr', 'track', 'param'}
SKIP_TAGS = {'script', 'style', 'noscript', 'template', 'svg', 'iframe', 'form', 'button', 'nav', 'footer', 'header',
             'aside', 'figure', 'figcaption', 'select', 'textarea'}
# BBC blocks inside the article that are not story text.
SKIP_COMPONENTS = {'ad-slot', 'links-block', 'related-content', 'tags', 'topic-list', 'byline-block', 'media-block', 'image-block',
                   'video-block', 'embed-block', 'caption-block', 'social-embed-block', 'headline-block', 'metadata-block',
                   'unsupported-block', 'advert', 'most-read', 'more-on-this-story'}
WS_RE = re.compile(r'\s+')


class _Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.skip, self.tb, self.gu, self.art = [], 0, 0, 0, 0
        self.cur, self.ctx = None, None
        self.out = {'tb': [], 'gu': [], 'art': []}
        self.meta = ''
        self.title = ''
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'meta':
            k = (a.get('property') or a.get('name') or '').lower()
            if k in ('og:description', 'description', 'twitter:description') and not self.meta:
                self.meta = WS_RE.sub(' ', a.get('content') or '').strip()
            return
        if tag in VOID:
            return
        if tag == 'title':
            self.in_title = True
        kind = None
        comp = (a.get('data-component') or '').lower()
        if tag in SKIP_TAGS or comp in SKIP_COMPONENTS or 'ad-slot' in (a.get('class') or '') or a.get('data-gu-name') in ('related', 'rich-link', 'standfirst'):
            kind = 'skip'; self.skip += 1
        elif comp == 'text-block':
            kind = 'tb'; self.tb += 1
        elif tag == 'div' and a.get('data-gu-name') == 'body':
            kind = 'gu'; self.gu += 1
        elif tag == 'article':
            kind = 'art'; self.art += 1
        self.stack.append((tag, kind))
        if tag == 'p' and not self.skip and self.cur is None:
            self.cur = []
            self.ctx = ('tb' if self.tb else 'gu' if self.gu else 'art' if self.art else None)

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False
        if tag in VOID or not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            t, kind = self.stack.pop()
            if kind == 'skip': self.skip -= 1
            elif kind == 'tb': self.tb -= 1
            elif kind == 'gu': self.gu -= 1
            elif kind == 'art': self.art -= 1
            if t == 'p' and self.cur is not None:
                text = WS_RE.sub(' ', ''.join(self.cur)).strip()
                if text and self.ctx and (not self.out[self.ctx] or self.out[self.ctx][-1] != text):
                    self.out[self.ctx].append(text)
                self.cur = None
            if t == tag:
                break

    def handle_data(self, data):
        if self.in_title and not self.title:
            self.title = data.strip()
        if self.cur is not None and not self.skip:
            self.cur.append(data)


def extract(page, max_chars=20000):
    """-> (paragraphs, full). full=False means only the page's meta description was usable (or nothing: empty list)."""
    p = _Extract()
    try:
        p.feed(page or '')
        p.close()
    except Exception:
        pass
    paras = p.out['tb'] or p.out['gu'] or p.out['art']
    full = bool(paras)
    if not paras and p.meta:
        paras = [p.meta]
    res, total = [], 0
    for t in paras:
        if total + len(t) > max_chars:
            if not res:
                res.append(t[:max_chars])
            break
        res.append(t)
        total += len(t)
    return res, full

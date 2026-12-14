"""News, rail and streaming from the ih_data hub (task #644). Capabilities `news` (UK headlines, BBC and Guardian), `rail` (train departures) and
`streaming` (where a film or series can be watched in the UK).
No key: it needs the add-on options data_url and data_token (the same hub client as showtimes). It answers only from the hub; when it cannot
(hub not set, down, nothing relevant, rail without station codes) it says no, and the router then uses the old path (web search). Starts in shadow:
the hub is asked and the size of the answer is logged, but nothing is returned. Settings: {"shadow": false} to go live."""
import re
from .base import Provider

HUB_TIMEOUT_S = 15
STOP = set('the a an and or of in on at to for is are was what whats latest news headline headlines today tonight any about me tell show get give top '
           'story stories breaking current currently now please there happening anything new uk'.split())
_STATION = re.compile(r'\b(?:from|between)\s+([A-Za-z]{3})\s+(?:to|and)\s+([A-Za-z]{3})\b', re.I)
_WATCH = re.compile(r"(?:\bwatch|\bstream(?:ing)?|\bsee|\bfind)\s+(?:the\s+)?(?:film|movie|series|show)?\s*(.+)", re.I)
_IS_ON = re.compile(r"^\s*(?:is|are)\s+(?:the\s+)?(?:film|movie|series|show)?\s*(.+?)\s+(?:on|available|streaming|in)\b", re.I)
_TAIL = re.compile(r"\s+(?:(?:in|on) (?:the )?(?:uk|netflix|prime(?: video)?|disney\+?|iplayer|now tv|apple tv\+?|streaming)|online|tonight|today|right now|now|please|anywhere)\s*$", re.I)
_DEPART = re.compile(r'\b(?:from|at)\s+([A-Za-z]{3})\b', re.I)


def topic_words(text):
    return [w for w in re.findall(r'[a-z0-9]{3,}', str(text or '').lower()) if w not in STOP]


def format_news(stories, text, limit=6):
    """Headlines as text with links. A topic in the question (words not in STOP) keeps only matching stories; none match -> None (use web search)."""
    stories = [s for s in stories if isinstance(s, dict) and s.get('title')]
    words = topic_words(text)
    if words:
        stories = [s for s in stories if any(w in (str(s['title']) + ' ' + str(s.get('summary') or '')).lower() for w in words)]
    if not stories:
        return None
    lines = []
    for s in stories[:limit]:
        lines.append('- %s (%s)%s' % (str(s['title'])[:200], str(s.get('source') or 'news')[:20], ('\n  ' + str(s['link'])[:300]) if str(s.get('link') or '').startswith('https://') else ''))
    return 'Headlines (BBC / Guardian):\n' + '\n'.join(lines)


def streaming_title(text, ctx=None):
    """'Where can we watch Inception?' -> 'Inception'. context.title wins. None when no title can be found."""
    t = str((ctx or {}).get('title') or '').strip()
    if not t:
        s = re.sub(r'<[@#][!&]?\d+>|https?://\S+', ' ', str(text or '')).strip(' ?!.,\n')
        m = _IS_ON.match(s) or _WATCH.search(s)
        t = m.group(1) if m else ''
        for _ in range(3):
            t = _TAIL.sub('', t.strip(' ?!.,"\'`'))
        t = re.sub(r'^(?:the\s+)?(?:film|movie|series|show)\s+', '', t.strip(' ?!.,"\'`'), flags=re.I)
    t = ' '.join(t.strip(' ?!.,"\'`').split())
    return t[:100] if t else None


def format_streaming(d, limit=2):
    """Hub streaming answer -> short plain text: subscription services first, then rent/buy. None when nothing was found."""
    ms = [m for m in (d.get('matches') or []) if isinstance(m, dict) and m.get('title')][:limit]
    if not ms:
        return None
    lines = []
    for m in ms:
        opts = [o for o in (m.get('options') or []) if isinstance(o, dict) and o.get('service')]
        inc = list(dict.fromkeys(o['service'] for o in opts if o.get('kind') in ('subscription', 'free')))
        add = list(dict.fromkeys('%s (%s)' % (o['service'], o.get('addon_name') or 'add-on') for o in opts if o.get('kind') == 'addon'))
        pay = {}
        for o in opts:
            if o.get('kind') in ('rent', 'buy'):
                pay.setdefault(o['service'], o.get('price'))
        head = '%s%s' % (str(m['title'])[:80], ' (%s)' % m['year'] if m.get('year') else '')
        if not (inc or add or pay):
            lines.append('%s: not on any UK streaming service right now.' % head)
            continue
        parts = []
        if inc:
            parts.append('included with ' + ', '.join(inc))
        if add:
            parts.append('as an add-on on ' + ', '.join(add))
        if pay:
            parts.append('rent or buy on ' + ', '.join('%s%s' % (s, ' (from %s)' % p if p else '') for s, p in list(pay.items())[:4]))
        lines.append('%s: %s.' % (head, '; '.join(parts)))
    if d.get('stale'):
        lines.append('(Last known answer; the service could not be asked just now.)')
    return '\n'.join(lines)


def format_rail(d):
    svc = [s for s in (d.get('services') or []) if isinstance(s, dict)]
    if not svc:
        return None
    lines = ['Trains from %s%s:' % (d.get('from') or '?', ' to ' + d['to'] if d.get('to') else '')]
    for s in svc[:8]:
        sch, exp = str(s.get('scheduled') or '')[11:16], str(s.get('expected') or '')[11:16]
        lines.append('- %s%s to %s, platform %s%s' % (sch or '?', ' (exp %s)' % exp if exp and exp != sch else '', s.get('destination') or '?', s.get('platform') or 'n/a',
                                                      ', CANCELLED' if s.get('cancelled') else ''))
    return '\n'.join(lines)


class IhData(Provider):
    NAME, LABEL, VERSION = 'ih_data', 'IH Data hub', '0.1.0'
    CAPABILITIES = ['news', 'rail', 'streaming']
    HAS_MODELS = False
    KEY_REQUIRED = False
    DEFAULT_FREE = True
    DEFAULT_DAILY_CAP = 200

    @classmethod
    def make_opts(cls, entry, flat_key=''):
        o = super().make_opts(entry, flat_key)
        from .base import parse_settings
        if 'shadow' not in parse_settings(entry.get('settings')):
            o['shadow'] = True                 # dry first: the hub is asked, nothing is returned until shadow is set to false
        return o

    def configured(self):
        return self.hub is not None and self.hub.enabled

    def ask(self, obj, timeout=None):
        """-> {ok, answer, ...}. Never raises, never logs the text. ok false = the router should use the old path."""
        rid, cap, text = obj.get('request_id'), obj.get('capability'), str(obj.get('text') or '').strip()
        ctx = obj.get('context') if isinstance(obj.get('context'), dict) else {}
        t0 = self.clock()

        def res(ok, answer, **kw):
            self.log(self.log_line(obj, cap, text, ok, answer, kw, t0))
            return dict({'ok': ok, 'answer': answer, 'request_id': rid, 'agent': self.agent_name(), 'free': True, 'model': None}, **kw)
        self.served += 1
        if cap not in self.CAPABILITIES or not text:
            return res(False, 'This agent only does news, rail and streaming.', why='bad_request')
        if obj.get('model'):
            return res(False, 'This agent has no selectable models.', why='model_not_available', error='model_not_available')
        if self.stopped():
            return res(False, 'IH Data provider is stopped (kill switch).', why='stopped')
        if not self.configured():
            return res(False, 'The IH Data hub is not set up (data_url, data_token).', why='not_configured')
        with self.lock:
            if self.used_today() >= self.opts['daily_cap']:
                self.refused += 1
                return res(False, 'IH Data daily limit reached.', why='cap')
            self._count()
        to = min(HUB_TIMEOUT_S, timeout) if timeout else HUB_TIMEOUT_S
        try:
            answer = self.news(text, to) if cap == 'news' else self.streaming(text, ctx, to) if cap == 'streaming' else self.rail(text, ctx, to)
        except Exception as e:
            self.log('ih_data failed: %s' % type(e).__name__)
            return res(False, 'The hub did not answer.', why='upstream_error')
        if not answer:
            return res(False, 'The hub had nothing for that.', why='empty')
        self.live_calls += 1
        if self.opts['shadow']:
            self.log('ih_data shadow: cap=%s would answer %d chars (not returned)' % (cap, len(answer)))
            return res(False, '[dry] shadow mode: the hub answered but nothing is returned.', why='shadow', mode='dry')
        return res(True, answer[:self.opts['max_chars']], source='ih_data', cached=False)

    def news(self, text, timeout):
        d = self.hub.get('news', {'limit': 30}, timeout)
        return format_news((d or {}).get('stories') or [], text)

    def streaming(self, text, ctx, timeout):
        title = streaming_title(text, ctx)
        if not title:
            return None                        # no title found: the old path (web search) answers
        d = self.hub.get('streaming', {'title': title, 'country': 'gb'}, timeout)
        return format_streaming(d) if d and d.get('configured', True) else None

    def rail(self, text, ctx, timeout):
        frm, to = str(ctx.get('from') or '').strip().upper(), str(ctx.get('to') or '').strip().upper()
        if not (frm and to):
            m = _STATION.search(text)
            if m:
                frm, to = m.group(1).upper(), m.group(2).upper()
        if not re.fullmatch(r'[A-Z]{3}', frm) or (to and not re.fullmatch(r'[A-Z]{3}', to)):
            return None                        # no station codes: the old path (web search) answers
        d = self.hub.get('rail', {'from': frm, 'to': to}, timeout)
        return format_rail(d) if d else None

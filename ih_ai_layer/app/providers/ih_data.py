"""News and rail from the ih_data hub (task #644). Capabilities `news` (UK headlines, BBC and Guardian) and `rail` (train departures).
No key: it needs the add-on options data_url and data_token (the same hub client as showtimes). It answers only from the hub; when it cannot
(hub not set, down, nothing relevant, rail without station codes) it says no, and the router then uses the old path (web search). Starts in shadow:
the hub is asked and the size of the answer is logged, but nothing is returned. Settings: {"shadow": false} to go live."""
import re
from .base import Provider

HUB_TIMEOUT_S = 15
STOP = set('the a an and or of in on at to for is are was what whats latest news headline headlines today tonight any about me tell show get give top '
           'story stories breaking current currently now please there happening anything new uk'.split())
_STATION = re.compile(r'\b(?:from|between)\s+([A-Za-z]{3})\s+(?:to|and)\s+([A-Za-z]{3})\b', re.I)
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
    CAPABILITIES = ['news', 'rail']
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
            return res(False, 'This agent only does news and rail.', why='bad_request')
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
            answer = self.news(text, to) if cap == 'news' else self.rail(text, ctx, to)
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

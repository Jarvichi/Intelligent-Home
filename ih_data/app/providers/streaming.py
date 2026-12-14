"""Streaming availability provider: where can a film or series be watched (RapidAPI "Streaming Availability").

Fixed host, never taken from input. The key (option `rapidapi_key`, generic: other RapidAPI hosts reuse it) only goes into request headers; it is never
logged, returned or stored. Input is validated before it reaches the URL: title 1 to 100 characters without control characters, country from a small allow-list.
Quota (free plan: 1000 requests a month): each (title, country) answer is kept 12 h in /data/streaming.json (so a restart keeps it), calls are counted per
calendar month there too, and `streaming_monthly_cap` (default 900) stops live calls. On the cap, HTTP 429 or any upstream error the last kept answer is served
with `stale: true` and a `notice`; with none kept the topic fails (the hub then serves its own last good answer, or 503).
params: title=<name> (required), country=<2 letters, default gb>.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

TOPIC = 'streaming'
DESCRIPTION = 'Where a film or series can be watched in a country (Streaming Availability via RapidAPI, cached 12 h, monthly cap). params: title=<name>, country=<gb>.'
HOST = 'streaming-availability.p.rapidapi.com'
URL = 'https://' + HOST + '/shows/search/title'
USER_AGENT = 'IH-Data/0.3'
MAX_BODY = 2 * 1024 * 1024
TTL_S = 12 * 3600
STALE_KEEP_S = 30 * 86400
COUNTRIES = ('gb', 'ie', 'us', 'ca', 'au', 'nz', 'de', 'fr', 'es', 'it', 'nl')
MAX_MATCHES = 5
MAX_OPTIONS = 20
KINDS = ('subscription', 'free', 'addon', 'rent', 'buy')
RANK = {k: i for i, k in enumerate(KINDS)}
NOTE_NOT_CONFIGURED = 'Streaming search is not set up: add rapidapi_key to the ih_data options.'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def normalise_title(raw):
    t = ' '.join(str(raw or '').split())
    if not t or len(t) > 100 or any(ord(c) < 32 or 0x7f <= ord(c) < 0xa0 for c in str(raw or '').replace('\t', ' ')):
        raise ValueError('Enter a title of 1 to 100 characters.')
    return t


def normalise_country(raw):
    c = str(raw or 'gb').strip().lower() or 'gb'
    if c not in COUNTRIES:
        raise ValueError('country must be one of: ' + ', '.join(COUNTRIES))
    return c


def _text(v, n=80):
    return str(v).strip()[:n] if isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v).strip() else None


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _expires(v):
    n = _num(v)
    if not n or n <= 0:
        return None
    try:
        return datetime.fromtimestamp(n, timezone.utc).strftime('%Y-%m-%d')
    except (OverflowError, OSError, ValueError):
        return None


def _option(o):
    if not isinstance(o, dict):
        return None
    kind = str(o.get('type') or '').lower()
    svc = o.get('service') if isinstance(o.get('service'), dict) else {}
    name = _text(svc.get('name')) or _text(svc.get('id'))
    if kind not in KINDS or not name:
        return None
    addon = o.get('addon') if isinstance(o.get('addon'), dict) else {}
    price = o.get('price') if isinstance(o.get('price'), dict) else {}
    link = _text(o.get('link'), 300)
    return {'service': name, 'kind': kind, 'addon_name': _text(addon.get('name')) if kind == 'addon' else None,
            'price': _text(price.get('formatted'), 20) or (('%s %s' % (price.get('amount'), price.get('currency'))) if price.get('amount') else None),
            'quality': _text(o.get('quality'), 10), 'link': link if link and link.startswith('https://') else None, 'expires': _expires(o.get('expiresOn'))}


def normalise(doc, country):
    """API answer (array of shows) -> list of at most 5 matches; every field optional, bad rows dropped."""
    shows = [s for s in doc if isinstance(s, dict)] if isinstance(doc, list) else []
    out = []
    for s in shows:
        title = _text(s.get('title'), 120)
        if not title:
            continue
        so = s.get('streamingOptions') if isinstance(s.get('streamingOptions'), dict) else {}
        opts = [x for x in (_option(o) for o in (so.get(country) if isinstance(so.get(country), list) else [])) if x]
        seen, uniq = set(), []
        for x in sorted(opts, key=lambda x: (RANK[x['kind']], x['service'].lower(), x['price'] or '')):
            k = (x['service'], x['kind'], x['addon_name'], x['price'])
            if k not in seen:
                seen.add(k)
                uniq.append(x)
        year = _num(s.get('releaseYear') or s.get('firstAirYear'))
        out.append({'title': title, 'year': int(year) if year else None, 'type': _text(s.get('showType'), 12), 'imdb_id': _text(s.get('imdbId'), 16),
                    'overview': _text(s.get('overview'), 240), 'rating': _num(s.get('rating')), 'options': uniq[:MAX_OPTIONS]})
        if len(out) >= MAX_MATCHES:
            break
    return out


class Streaming:
    def __init__(self, opts, clock=time.time, opener=None, cache_path=None):
        self.clock = clock
        self.opener = opener or urllib.request.build_opener(NoRedirect()).open
        self.key = str(opts.get('rapidapi_key') or '').strip()
        try:
            self.cap = max(1, min(10000, int(opts.get('streaming_monthly_cap') or 900)))
        except (TypeError, ValueError):
            self.cap = 900
        self.path, self.lock = cache_path, threading.Lock()
        self.cache = {}                   # 'title|country' -> {'t': fetched_at, 'matches': [...]}
        self.month, self.used, self.remaining = '', 0, None
        self.blocked = (0.0, '')
        self._load()

    def configured(self):
        return bool(self.key)

    def _load(self):
        if not self.path:
            return
        try:
            with open(self.path) as f:
                d = json.load(f)
            self.cache = dict(d.get('cache') or {})
            self.month, self.used = str(d.get('month') or ''), int(d.get('used') or 0)
        except (OSError, ValueError, TypeError):
            pass

    def _save(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump({'cache': self.cache, 'month': self.month, 'used': self.used}, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def _fetch(self, title, country):
        """-> (matches, notice). Raises LookupError(notice-ish) with a plain reason on any failure."""
        q = urllib.parse.urlencode({'title': title, 'country': country})
        req = urllib.request.Request(URL + '?' + q, headers={'Accept': 'application/json', 'User-Agent': USER_AGENT, 'x-rapidapi-key': self.key, 'x-rapidapi-host': HOST})
        try:
            with self.opener(req, timeout=20) as r:
                raw = r.read(MAX_BODY + 1)
                rem = r.headers.get('X-RateLimit-API-Request-Remaining') if getattr(r, 'headers', None) else None
            if len(raw) > MAX_BODY:
                raise ValueError('too big')
            try:
                self.remaining = int(rem) if rem is not None else self.remaining
            except (TypeError, ValueError):
                pass
            return normalise(json.loads(raw) if raw.strip() else [], country)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                self.blocked = (self.clock() + 3600, 'The streaming service request limit is reached.')
                raise LookupError(self.blocked[1]) from None
            if e.code in (401, 403):
                self.blocked = (self.clock() + 6 * 3600, 'The streaming service did not accept the key or plan.')
                raise LookupError(self.blocked[1]) from None
            raise LookupError('The streaming service could not be reached (HTTP %d).' % e.code) from None
        except (OSError, ValueError, TypeError, AttributeError):
            raise LookupError('The streaming service is unavailable.') from None

    def lookup(self, title, country, now):
        if not self.configured():
            return {'title': title, 'country': country, 'configured': False, 'matches': [], 'stale': False, 'cached': False, 'updated_at': None, 'notice': NOTE_NOT_CONFIGURED}
        key = '%s|%s' % (title.lower(), country)
        with self.lock:
            hit = self.cache.get(key)
            if hit and now - hit['t'] < TTL_S:
                return self._serve(hit, title, country, cached=True)
            ym = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m')
            if self.month != ym:
                self.month, self.used, self.remaining = ym, 0, None
            why = None
            if now < self.blocked[0]:
                why = self.blocked[1]
            elif self.used >= self.cap or (self.remaining is not None and self.remaining <= 0):
                why = 'The monthly streaming request limit set here is used up.'
            if why is None:
                self.used += 1                       # counted before the call: failed calls cost quota too
                try:
                    matches = self._fetch(title, country)
                except LookupError as e:
                    why = str(e)
                else:
                    self.cache = {k: v for k, v in self.cache.items() if now - v['t'] <= STALE_KEEP_S}
                    self.cache[key] = {'t': now, 'matches': matches}
                    self._save()
                    return self._serve(self.cache[key], title, country, cached=False)
                self._save()
            if hit:
                return dict(self._serve(hit, title, country, cached=True), stale=True, notice=why + ' Showing the last answer.')
            raise LookupError(why)

    def _serve(self, hit, title, country, cached):
        return {'title': title, 'country': country, 'configured': True, 'matches': hit['matches'], 'stale': False, 'cached': cached, 'updated_at': hit['t'],
                'notice': '', 'remaining_requests': self.remaining}


def get(st, params, now):
    """Provider entry point -> dict. ValueError (bad title or country) gives 400; LookupError lets the hub serve its last good answer."""
    return st.lookup(normalise_title(params.get('title')), normalise_country(params.get('country')), now)


def text(d):
    if not d.get('configured', True):
        return d.get('notice') or ''
    if not d.get('matches'):
        return 'Nothing found for %s.\n' % d['title']
    lines = []
    for m in d['matches'][:2]:
        opts = m['options']
        inc = sorted({o['service'] for o in opts if o['kind'] in ('subscription', 'free')})
        pay = sorted({o['service'] for o in opts if o['kind'] in ('rent', 'buy', 'addon')})
        lines.append('%s%s: %s%s.' % (m['title'], ' (%s)' % m['year'] if m['year'] else '', ('on ' + ', '.join(inc)) if inc else 'not included in a subscription',
                                      ('; rent or buy on ' + ', '.join(pay)) if pay else ''))
    return '\n'.join(lines) + '\n'

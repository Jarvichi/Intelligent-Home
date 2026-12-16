"""Showtimes from the ih_data hub (GET <data_url>/data/showtimes?cinema=..&film=.., bearer data_token = this add-on's entry in ih_data `clients`).
Anything that goes wrong (no url or token, hub down, 4xx/5xx such as no SerpApi key in the hub, empty or bad answer) gives None and the caller
gives a clear error (SerpApi is no longer asked for showtimes). Rail, bus, weather and places are not fetched directly by this add-on, so nothing else is read from the hub."""
import json, urllib.parse, urllib.request

MAX_BYTES = 512 * 1024


class Hub:
    def __init__(self, url='', token='', opener=None):
        self.url, self.token = str(url or '').rstrip('/'), str(token or '')
        self.opener = opener or urllib.request.urlopen

    @property
    def enabled(self):
        return bool(self.url.startswith(('http://', 'https://')) and self.token)

    def showtimes(self, cinema='', film='', timeout=20):
        """-> list of {day, movie, type, times} (same shape as showtimes_parse.parse_showtimes), or None when the hub cannot supply an answer."""
        cinema, film = str(cinema or '').strip()[:80], str(film or '').strip()[:80]
        if not self.enabled or not (cinema or film):
            return None
        q = {k: v for k, v in (('cinema', cinema), ('film', film)) if v}
        try:
            req = urllib.request.Request('%s/data/showtimes?%s' % (self.url, urllib.parse.urlencode(q)), headers={'Authorization': 'Bearer ' + self.token})
            with self.opener(req, timeout=timeout) as r:
                doc = json.loads(r.read(MAX_BYTES))
            rows = (doc.get('data') or {}).get('showings') if isinstance(doc, dict) and doc.get('ok') else None
            out = [{'day': r.get('day'), 'movie': str(r.get('movie') or ''), 'type': r.get('type'), 'times': [str(x) for x in (r.get('times') or [])]}
                   for r in rows or [] if isinstance(r, dict) and r.get('movie')]
            return out or None
        except (OSError, ValueError, AttributeError, TypeError):
            return None

    def get(self, topic, params=None, timeout=20):
        """0.13.0: generic GET <url>/data/<topic>?<params> with this add-on's token. -> the `data` object, or None when the hub cannot supply an answer
        (not set up, hub down, 4xx/5xx, ok false, bad JSON). Never raises."""
        topic = str(topic or '')
        if not self.enabled or not topic.isalnum():
            return None
        q = {str(k): str(v)[:80] for k, v in (params or {}).items() if v not in (None, '')}
        try:
            url = '%s/data/%s%s' % (self.url, topic, '?' + urllib.parse.urlencode(q) if q else '')
            req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + self.token})
            with self.opener(req, timeout=timeout) as r:
                doc = json.loads(r.read(MAX_BYTES))
            data = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
            return data if isinstance(data, dict) else None
        except (OSError, ValueError, AttributeError, TypeError):
            return None

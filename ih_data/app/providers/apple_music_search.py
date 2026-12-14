"""Apple Music artist lookup provider (RapidAPI "Apple Music Scraper"). Not the ih_jobs apple_music plugin, which receives playlists.

Fixed host, never taken from input. The key (option `rapidapi_key`, generic) only goes into request headers; it is never logged, returned or stored.
Input is validated before it reaches the URL: q = an artist name of 1 to 80 characters without control characters.
One question costs up to 3 upstream calls: artists/search (limit 5, find the artist id), artists/detail (genre, origin, born or formed, short bio) and
artists/collections?collection=full-albums (albums, newest first). Ids and numbers from the upstream answer are validated before they are used in a URL.
Quota (the free plan is about 100 requests a month): every upstream call counts against `apple_music_monthly_cap` (default 90), calendar month, saved in
/data/apple_music.json with the cache. Each answer is kept 12 h per query. On the cap, HTTP 429/401/403 or any error the last kept answer is served
with `stale: true` and a `notice`; with none kept the topic fails (the hub then serves its own last good answer, or 503). If only the detail or album
call fails the answer is still given, with what we have, and is not cached.
params: q=<artist name> (required).
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

TOPIC = 'apple_music_search'
DESCRIPTION = 'Find an artist on Apple Music: top match, genre, origin, short bio and latest albums (Apple Music Scraper via RapidAPI, cached 12 h, monthly cap). params: q=<artist name>.'
HOST = 'apple-music-scraper.p.rapidapi.com'
BASE = 'https://' + HOST + '/api/v1/artists/'
USER_AGENT = 'IH-Data/0.3'
MAX_BODY = 2 * 1024 * 1024
TTL_S = 12 * 3600
STALE_KEEP_S = 30 * 86400
STOREFRONT = 'gb'
MAX_ALBUMS = 5
NOTE_NOT_CONFIGURED = 'Apple Music search is not set up: add rapidapi_key to the ih_data options.'
_ID = re.compile(r'^\d{1,15}$')
_TAG = re.compile(r'<[^>]*>')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def normalise_query(raw):
    s = str(raw or '')
    q = ' '.join(s.split())
    if not q or len(q) > 80 or any(ord(c) < 32 or 0x7f <= ord(c) < 0xa0 for c in s.replace('\t', ' ')):
        raise ValueError('Enter an artist name of 1 to 80 characters.')
    return q


def _text(v, n=80):
    return str(v).strip()[:n] if isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v).strip() else None


def _https(v):
    t = _text(v, 300)
    return t if t and t.startswith('https://music.apple.com/') else None


def _dig(doc, *keys):
    for k in keys:
        doc = doc.get(k) if isinstance(doc, dict) else None
    return doc


def _attrs(o):
    a = o.get('attributes') if isinstance(o, dict) else None
    return a if isinstance(a, dict) else {}


def pick_artist(doc, q):
    """Search answer -> {'id','name','url'} for the best match (exact name, case-insensitive, else the first), or None."""
    items = _dig(doc, 'data', 'artists')
    rows = []
    for o in items if isinstance(items, list) else []:
        if isinstance(o, dict) and _ID.match(str(o.get('id') or '')) and _text(_attrs(o).get('name'), 100):
            rows.append({'id': str(o['id']), 'name': _text(_attrs(o).get('name'), 100), 'url': _https(_attrs(o).get('url'))})
    for r in rows:
        if r['name'].lower() == q.lower():
            return r
    return rows[0] if rows else None


def normalise_detail(doc):
    a = _attrs(_dig(doc, 'data', 'artist'))
    bio = _TAG.sub('', str(a.get('artistBio') or '')) if isinstance(a.get('artistBio'), str) else ''
    bio = ' '.join(bio.split())
    if len(bio) > 300:
        bio = bio[:300].rsplit(' ', 1)[0] + '...'
    g = a.get('genreNames')
    return {'genres': [x for x in (_text(x, 40) for x in g) if x][:3] if isinstance(g, list) else [], 'origin': _text(a.get('origin'), 80),
            'born_or_formed': _text(a.get('bornOrFormed'), 40), 'group': a.get('isGroup') if isinstance(a.get('isGroup'), bool) else None, 'bio': bio or None}


def normalise_albums(doc):
    items = _dig(doc, 'data', 'items')
    out = []
    for o in items if isinstance(items, list) else []:
        a = _attrs(o)
        name = _text(a.get('name'), 120)
        if not name:
            continue
        rd = _text(a.get('releaseDate'), 10)
        tc = a.get('trackCount')
        tc = int(tc) if isinstance(tc, (int, str)) and not isinstance(tc, bool) and str(tc).isdigit() else None
        out.append({'name': name, 'release_date': rd if rd and re.match(r'^\d{4}(-\d{2}(-\d{2})?)?$', rd) else None, 'tracks': tc, 'url': _https(a.get('url')),
                    'kind': 'single' if str(a.get('isSingle')).lower() == 'true' else ('compilation' if str(a.get('isCompilation')).lower() == 'true' else 'album')})
    out.sort(key=lambda x: x['release_date'] or '', reverse=True)
    return out[:MAX_ALBUMS]


class AppleMusic:
    def __init__(self, opts, clock=time.time, opener=None, cache_path=None):
        self.clock = clock
        self.opener = opener or urllib.request.build_opener(NoRedirect()).open
        self.key = str(opts.get('rapidapi_key') or '').strip()
        try:
            self.cap = max(1, min(10000, int(opts.get('apple_music_monthly_cap') or 90)))
        except (TypeError, ValueError):
            self.cap = 90
        self.path, self.lock = cache_path, threading.Lock()
        self.cache = {}                   # lower-case query -> {'t': fetched_at, 'artist': {...}}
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

    def _room(self):
        return self.used < self.cap and (self.remaining is None or self.remaining > 0)

    def _call(self, path, params):
        """One counted upstream call -> decoded JSON. Raises LookupError(plain reason)."""
        self.used += 1                       # counted before the call: failed calls cost quota too
        req = urllib.request.Request(BASE + path + '?' + urllib.parse.urlencode(params), headers={'Accept': 'application/json', 'User-Agent': USER_AGENT, 'x-rapidapi-key': self.key, 'x-rapidapi-host': HOST})
        try:
            with self.opener(req, timeout=20) as r:
                raw = r.read(MAX_BODY + 1)
                rem = r.headers.get('X-RateLimit-Requests-Remaining') if getattr(r, 'headers', None) else None
            if len(raw) > MAX_BODY:
                raise ValueError('too big')
            try:
                self.remaining = int(rem) if rem is not None else self.remaining
            except (TypeError, ValueError):
                pass
            return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            if e.code == 429:
                self.blocked = (self.clock() + 3600, 'The Apple Music request limit is reached.')
                raise LookupError(self.blocked[1]) from None
            if e.code in (401, 403):
                self.blocked = (self.clock() + 6 * 3600, 'The Apple Music service did not accept the key or plan.')
                raise LookupError(self.blocked[1]) from None
            raise LookupError('The Apple Music service could not be reached (HTTP %d).' % e.code) from None
        except (OSError, ValueError, TypeError, AttributeError):
            raise LookupError('The Apple Music service is unavailable.') from None

    def _fetch(self, q):
        """-> (artist dict or None, complete). Search failure raises LookupError; detail/albums failures only mark the answer incomplete."""
        found = pick_artist(self._call('search', {'query': q, 'limit': 5}), q)
        if not found:
            return None, True
        out = {'name': found['name'], 'url': found['url'], 'genres': [], 'origin': None, 'born_or_formed': None, 'group': None, 'bio': None, 'albums': []}
        complete = True
        for fn, call in ((out.update, lambda: normalise_detail(self._call('detail', {'artist_id': found['id'], 'storefront': STOREFRONT}))),
                         (lambda v: out.update(albums=v), lambda: normalise_albums(self._call('collections', {'artist_id': found['id'], 'collection': 'full-albums', 'storefront': STOREFRONT, 'limit': 10})))):
            if not self._room():
                complete = False
                continue
            try:
                fn(call())
            except LookupError:
                complete = False
        return out, complete

    def lookup(self, q, now):
        if not self.configured():
            return {'q': q, 'configured': False, 'artist': None, 'stale': False, 'cached': False, 'updated_at': None, 'notice': NOTE_NOT_CONFIGURED}
        key = q.lower()
        with self.lock:
            hit = self.cache.get(key)
            if hit and now - hit['t'] < TTL_S:
                return self._serve(hit, q, cached=True)
            ym = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m')
            if self.month != ym:
                self.month, self.used, self.remaining = ym, 0, None
            why = None
            if now < self.blocked[0]:
                why = self.blocked[1]
            elif not self._room():
                why = 'The monthly Apple Music request limit set here is used up.'
            if why is None:
                try:
                    artist, complete = self._fetch(q)
                except LookupError as e:
                    why = str(e)
                else:
                    ent = {'t': now, 'artist': artist}
                    if complete:
                        self.cache = {k: v for k, v in self.cache.items() if now - v['t'] <= STALE_KEEP_S}
                        self.cache[key] = ent
                    self._save()
                    return self._serve(ent, q, cached=False, notice='' if complete else 'Some details are missing (limit or service problem).')
                self._save()
            if hit:
                return dict(self._serve(hit, q, cached=True), stale=True, notice=why + ' Showing the last answer.')
            raise LookupError(why)

    def _serve(self, hit, q, cached, notice=''):
        return {'q': q, 'configured': True, 'artist': hit['artist'], 'stale': False, 'cached': cached, 'updated_at': hit['t'], 'notice': notice, 'remaining_requests': self.remaining}


def get(am, params, now):
    """Provider entry point -> dict. ValueError (bad q) gives 400; LookupError lets the hub serve its last good answer."""
    return am.lookup(normalise_query(params.get('q')), now)


def text(d):
    if not d.get('configured', True):
        return d.get('notice') or ''
    a = d.get('artist')
    if not a:
        return 'No artist found for %s.\n' % d['q']
    head = a['name'] + (' (%s)' % ', '.join(x for x in (a['genres'][0] if a['genres'] else None, a['origin']) if x) if (a['genres'] or a['origin']) else '')
    lines = [head + ('. ' + a['bio'] if a.get('bio') else '.')]
    if a['albums']:
        lines.append('Latest: ' + '; '.join('%s%s' % (x['name'], ' (%s)' % x['release_date'][:4] if x['release_date'] else '') for x in a['albums'][:3]) + '.')
    return '\n'.join(lines) + '\n'

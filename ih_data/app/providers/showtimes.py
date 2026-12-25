"""Showtimes provider: cinema listings from SerpApi (Google results). Fetch and parse ported from the AI Layer's serpapi provider (serpapi.py,
showtimes_parse.py); the AI Layer keeps its own web_search and game-art uses. SerpApi is paid and limited, so this provider is deliberately frugal:
- the answer for a (film, cinema) pair is cached for `showtimes_cache_h` hours (default 12) in /data/showtimes.json, so a restart does not lose it;
- the date param only filters the cached listing (no extra call);
- at most `showtimes_daily_cap` live calls a day (default 20), counted BEFORE the call;
- when SerpApi fails or the cap is hit, the last listing is served flagged stale (up to 7 days).
The key (`serpapi_key`, empty by default) only goes into the request URL; it is never logged, returned or stored in the cache file.
params: cinema=<name> (or the showtimes_default_cinema option), film=<name> optional, date=YYYY-MM-DD optional.
"""
import json, os, threading, time, urllib.parse, urllib.request
from datetime import datetime, timedelta

TOPIC = 'showtimes'
DESCRIPTION = 'Cinema showtimes (SerpApi, cached hard). params: cinema=<name> (or the configured default), film=<name> optional, date=YYYY-MM-DD optional.'
SERP_URL = 'https://serpapi.com/search.json'
TIMEOUT_S = 30
MAX_BODY = 2000000
STALE_KEEP_S = 7 * 86400
MAX_ROWS = 60
DEFAULT_CACHE_H = 12
DEFAULT_DAILY_CAP = 20
MAX_TEXT = 80


# ---- ported from ih_ai_layer/app/providers/showtimes_parse.py ----
def parse_showtimes(data, film=None):
    """-> list of dicts {day, movie, type, times} for every film whose name contains `film` (case-insensitive; None = all films)."""
    out = []
    if not isinstance(data, dict):
        return out
    for d in data.get('showtimes') or []:
        if not isinstance(d, dict):
            continue
        for m in d.get('movies') or []:
            if not isinstance(m, dict):
                continue
            name = str(m.get('name') or '')
            if film and film.lower() not in name.lower():
                continue
            for s in m.get('showing') or []:
                if isinstance(s, dict):
                    out.append({'day': str(d.get('day') or ''), 'movie': name, 'type': s.get('type'), 'times': [str(x) for x in (s.get('time') or [])]})
    return out


def day_matches(label, date):
    """Does a SerpApi day label ('Today', 'Tomorrow', 'Tue', 'Tue, Dec 8', ...) name this date (a datetime.date)? The label layout is only partly known, so be tolerant."""
    low = label.lower().replace(',', ' ')
    words = low.split()
    wd = date.strftime('%a').lower()
    month = date.strftime('%b').lower()
    if wd in words or date.strftime('%A').lower() in words:
        nums = [w for w in words if w.isdigit()]
        return not nums or str(date.day) in nums
    return month in words and str(date.day) in words


class Showtimes:
    def __init__(self, opts, clock=time.time, opener=None, cache_path=None):
        self.key = str(opts.get('serpapi_key') or '').strip()
        self.default_cinema = str(opts.get('showtimes_default_cinema') or '').strip()[:MAX_TEXT]
        self.cache_s = self._num(opts.get('showtimes_cache_h'), DEFAULT_CACHE_H, 1, 168) * 3600
        self.cap = self._num(opts.get('showtimes_daily_cap'), DEFAULT_DAILY_CAP, 1, 250)
        self.tz = str(opts.get('timezone') or 'Europe/London')
        self.clock = clock
        self.opener = opener or urllib.request.urlopen
        self.path = cache_path
        self.lock = threading.Lock()
        self.cache = {}        # key -> {'t': fetched_at, 'rows': [...]}
        self.calls = {}        # 'YYYY-MM-DD' -> live calls that day
        self._load()

    @staticmethod
    def _num(v, default, lo, hi):
        try:
            return max(lo, min(hi, int(v)))
        except (TypeError, ValueError):
            return default

    def _load(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
            self.cache, self.calls = dict(d.get('cache') or {}), dict(d.get('calls') or {})
        except (TypeError, OSError, ValueError):
            pass

    def _save(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump({'cache': self.cache, 'calls': self.calls}, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def local_date(self, now):
        try:
            from zoneinfo import ZoneInfo
            return datetime.fromtimestamp(now, ZoneInfo(self.tz)).date()
        except Exception:
            return datetime.utcfromtimestamp(now).date()

    def _search(self, q):
        """The ONLY network call. The key goes into the URL here and nowhere else (errors are not passed on: the message could hold the URL)."""
        url = SERP_URL + '?' + urllib.parse.urlencode({'engine': 'google', 'q': q, 'gl': 'uk', 'hl': 'en', 'api_key': self.key})
        with self.opener(urllib.request.Request(url, headers={'User-Agent': 'IH-Data/0.6'}), timeout=TIMEOUT_S) as r:
            return json.loads(r.read(MAX_BODY))

    def listing(self, film, cinema, now):
        """-> (rows, fetched_at, stale). Cached; on failure or cap the last rows (< 7 days) are served stale, else LookupError."""
        key = (film.lower() + '|' + cinema.lower())
        day = self.local_date(now).isoformat()
        with self.lock:
            hit = self.cache.get(key)
            if hit and now - hit['t'] < self.cache_s:
                return hit['rows'], hit['t'], False
            fresh_ok = bool(self.key) and self.calls.get(day, 0) < self.cap
            if fresh_ok:
                self.calls = {day: self.calls.get(day, 0) + 1}      # counted before the call; older days dropped
                self._save()
                try:
                    rows = parse_showtimes(self._search(('%s showtimes %s' % (film, cinema)).strip()), film or None)[:MAX_ROWS]
                except Exception:
                    rows = None
                if rows:           # an empty answer is never cached (a parser fix must not be hidden by it)
                    self.cache = {k: v for k, v in self.cache.items() if now - v['t'] <= STALE_KEEP_S}
                    self.cache[key] = {'t': now, 'rows': rows}
                    self._save()
                    return rows, now, False
                if rows is not None and not hit:
                    return [], now, False
            if hit and now - hit['t'] <= STALE_KEEP_S:
                return hit['rows'], hit['t'], True
            raise LookupError('showtimes unavailable')


def check(sh, params):
    film = str(params.get('film') or '').strip()[:MAX_TEXT]
    cinema = str(params.get('cinema') or '').strip()[:MAX_TEXT] or sh.default_cinema
    if not cinema and not film:
        raise ValueError('cinema or film required')
    date = None
    if params.get('date') not in (None, ''):
        try:
            date = datetime.strptime(str(params['date']), '%Y-%m-%d').date()
        except ValueError:
            raise ValueError('date must be YYYY-MM-DD') from None
    return film, cinema, date


def get(sh, params, now):
    film, cinema, date = check(sh, params)
    if not sh.key:
        raise LookupError('showtimes not set up')
    rows, at, stale = sh.listing(film, cinema, now)
    if date:
        today = sh.local_date(at)      # 'Today' in the listing means the day it was fetched
        keep = []
        for r in rows:
            lab = r['day'].lower()
            if (lab == 'today' and date == today) or (lab == 'tomorrow' and date == today + timedelta(days=1)) or day_matches(r['day'], date):
                keep.append(r)
        rows = keep
    d = {'film': film, 'cinema': cinema, 'date': date.isoformat() if date else '', 'showings': rows, 'updated_at': at, 'stale': stale}
    if stale:
        d['notice'] = 'SerpApi unavailable or limit reached, older listing shown.'
    elif not rows:
        d['notice'] = 'No showtimes found.'
    return d


def text(d):
    if not d.get('showings'):
        return 'No showtimes found.'
    return '\n'.join('%s: %s%s: %s' % (r['day'], r['movie'], ' (%s)' % r['type'] if r['type'] and r['type'] != 'Standard' else '', ', '.join(r['times']) or 'no times')
                     for r in d['showings'][:12])

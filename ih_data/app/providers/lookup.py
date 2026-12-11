"""Lookup provider: GET /data/lookup/<kind>/<id>. kind=barcode (any product barcode) or kind=book (an ISBN).
Ported from ih_assets (engine.barcode_lookup). Only the number leaves the house, sent to Open Library (ISBNs) and UPCitemdb (trial API, no key).
Answers are kept (found for 30 days, not found for 6 h, in /data/lookup.json); when every upstream fails the last kept answer is served flagged stale.
UPCitemdb's free tier allows about 100 calls a day: this provider stops at `lookup_upc_daily_cap` (default 80) and then answers from what it has.
"""
import json, os, re, time, urllib.parse, urllib.request

TOPIC = 'lookup'
DESCRIPTION = 'Look up a product barcode (UPCitemdb, Open Library for ISBNs) or a book by ISBN (Open Library). Path: /data/lookup/barcode/<digits> or /data/lookup/book/<isbn>. Answer: found, value {name, ...}, source, age_s, stale.'
UA = 'IntelligentHome-Data/0.14 (home lookup)'
MAX_BODY = 512 * 1024
KINDS = ('barcode', 'book')
FOUND_KEEP_S = 30 * 86400
MISS_KEEP_S = 6 * 3600
STALE_KEEP_S = 365 * 86400        # a kept answer may still be served, flagged stale, when upstream is down
OL_URL = 'https://openlibrary.org/api/books?bibkeys=ISBN:%s&format=json&jscmd=data'
UPC_URL = 'https://api.upcitemdb.com/prod/trial/lookup?upc=%s'


def is_isbn(code):
    return len(code) in (10, 13) and (len(code) == 10 or code.startswith(('978', '979')))


class Lookup:
    def __init__(self, opts, clock=time.time, opener=None, cache_path=None):
        try:
            self.cap = max(1, min(100, int(opts.get('lookup_upc_daily_cap') or 80)))
        except (TypeError, ValueError):
            self.cap = 80
        self.clock, self.cache_path = clock, cache_path
        self.opener = opener or urllib.request.build_opener().open
        self._mem = None
        self._calls = {}      # day -> UPCitemdb calls

    def _load(self):
        if self._mem is None:
            try:
                with open(self.cache_path) as f:
                    self._mem = json.load(f)
            except (OSError, ValueError, TypeError):
                self._mem = {}
        return self._mem

    def _save(self):
        if not self.cache_path:
            return
        try:
            tmp = self.cache_path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(self._mem, f)
            os.replace(tmp, self.cache_path)
        except OSError:
            pass

    def _fetch(self, url):
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
        with self.opener(req, timeout=12) as r:
            raw = r.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise RuntimeError('too big')
        d = json.loads(raw)
        if not isinstance(d, dict):
            raise RuntimeError('bad shape')
        return d

    def _book(self, code):
        d = self._fetch(OL_URL % code).get('ISBN:' + code)
        if not isinstance(d, dict) or not d.get('title'):
            return None
        name = str(d['title']) + (': ' + str(d['subtitle']) if d.get('subtitle') else '')
        authors = [str(a.get('name')) for a in d.get('authors') or [] if isinstance(a, dict) and a.get('name')]
        return {'name': name, 'authors': authors, 'publish_date': str(d.get('publish_date') or ''), 'source': 'openlibrary'}

    def _upc(self, code, now):
        day = time.strftime('%Y-%m-%d', time.localtime(now))
        if self._calls.get(day, 0) >= self.cap:
            raise RuntimeError('daily cap')
        self._calls = {day: self._calls.get(day, 0) + 1}
        items = self._fetch(UPC_URL % code).get('items')
        if isinstance(items, list) and items and isinstance(items[0], dict) and items[0].get('title'):
            it = items[0]
            return {'name': str(it['title']), 'brand': str(it.get('brand') or ''), 'source': 'upcitemdb'}
        return None

    def find(self, kind, code, now):
        """-> (found value dict or None, failed bool): tries each upstream for this kind in turn."""
        failed = False
        if kind == 'book' or is_isbn(code):
            try:
                v = self._book(code)
                if v:
                    return v, False
            except Exception:
                failed = True
        if kind == 'barcode':
            try:
                v = self._upc(code, now)
                if v:
                    return v, False
            except Exception:
                failed = True
        return None, failed


def _answer(kind, code, entry, now, stale):
    v = entry.get('value')
    return {'kind': kind, 'id': code, 'found': bool(v), 'value': v, 'source': (v or {}).get('source'),
            'age_s': int(now - entry['at']), 'stale': stale, 'stale_reason': 'upstream unavailable' if stale else None}


def get(lk, params, now):
    """params['id'] = '<kind>/<digits>'. Bad input -> ValueError (400). All upstreams down and nothing kept -> RuntimeError (the hub serves its last good answer or 503)."""
    kind, _, raw = str(params.get('id') or '').partition('/')
    if kind not in KINDS:
        raise ValueError('kind must be barcode or book')
    code = re.sub(r'[\s-]', '', raw)
    if not code.isdigit() and not (kind == 'book' and re.fullmatch(r'\d{9}[\dXx]', code)):
        raise ValueError('id must be digits')
    code = code.upper()
    if len(code) > 20:
        raise ValueError('id too long')
    mem = lk._load()
    key = kind + '/' + code
    e = mem.get(key)
    if e and now - e['at'] < (FOUND_KEEP_S if e.get('value') else MISS_KEEP_S):
        return _answer(kind, code, e, now, False)
    value, failed = lk.find(kind, code, now)
    if value is None and failed:
        if e:
            return _answer(kind, code, e, now, True)       # last good answer, flagged
        raise RuntimeError('lookup failed')
    mem[key] = {'at': now, 'value': value}
    if len(mem) > 5000:
        for k in sorted(mem, key=lambda x: mem[x]['at'])[:500]:
            del mem[k]
    lk._save()
    return _answer(kind, code, mem[key], now, False)


def text(d):
    if not d.get('found'):
        return 'No result for %s %s.' % (d['kind'], d['id'])
    v = d['value']
    return '%s (%s)%s' % (v['name'], d['source'], ' [stale]' if d.get('stale') else '')

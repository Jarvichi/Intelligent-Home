"""Property for sale: a SAVED search against Rightmove (RapidAPI "UK Real Estate Rightmove"). Used by the ih_jobs property_alert plugin; read only.

The search comes from the REQUEST (area, min_price, max_price, min_beds, radius, added_days; the ih_jobs property_alert plugin owns its saved search). A request with NO search parameter uses the saved default below (options or Property tab) until the consumer is switched over.
Values are validated (bad value = HTTP 400; radius and days snap to the allowed lists). Quota, monthly cap, block state and the /auto-complete lookup stay global. The key and host are fixed, so a caller can only choose what to search for, never where the call goes.
Fixed host. The key (option `rapidapi_key`, generic) only goes into request headers; it is never logged, returned or stored.
Options: property_area (free text such as an outcode; resolved ONCE through /auto-complete and remembered) or property_identifier (for example OUTCODE^1234,
skips that call), property_min_price, property_max_price, property_min_beds, property_radius (miles: 0, 0.25, 0.5, 1, 3, 5, 10, 15, 20, 30, 40; default 3), property_added_days
(1, 3, 7 or 14; only listings added that recently; default 7), property_max_pages (1 to 3, default 2), property_cache_h (default 4), property_monthly_cap (default 150).
Upstream calls: GET /buy/property-for-sale (sorted newest first, page 1.., next page only when a page is full) and, once, GET /auto-complete.
The search can also be edited on the add-on page (Property tab): the saved edit lives in /data/property_settings.json (own file, atomic write) and OVERRIDES the options
area/identifier, max price, min beds, radius and days added from then on (the options stay the defaults; "Use the add-on options" deletes the override). The same file holds the
alert pause flag (`paused: true` in every answer; the ih_jobs plugin then records new listings as seen but sends nothing). No other add-on can write that file.
Quota (the free plan is 300 a month): EVERY upstream call counts against `property_monthly_cap`, calendar month, saved in /data/property_search.json with the cache.
The cache is kept `property_cache_h` hours and is dropped when the saved search changes. On the cap, HTTP 429/401/403 or any error the last kept answer is served
with `stale: true` and a `notice`; with none kept the topic fails (the hub then serves its own last good answer, or 503).
The listing row is the useful part: id, price, beds, address, type, link, date added, first photo. Promoted ("featured") copies are merged by id.
"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

TOPIC = 'property_search'
DESCRIPTION = 'Homes for sale from the saved Rightmove search in the add-on options (area, max price, min bedrooms, radius), newest first (via RapidAPI, cached, monthly cap). Optional params area, min_price, max_price, min_beds, radius, added_days pick the search; none = the saved search.'
HOST = 'uk-real-estate-rightmove.p.rapidapi.com'
BASE = 'https://' + HOST
LISTING_URL = 'https://www.rightmove.co.uk/properties/'
USER_AGENT = 'IH-Data/0.3'
MAX_BODY = 4 * 1024 * 1024
STALE_KEEP_S = 30 * 86400
MAX_LISTINGS = 60
RADII = (0.0, 0.25, 0.5, 1.0, 3.0, 5.0, 10.0, 15.0, 20.0, 30.0, 40.0)
ADDED_DAYS = (1, 3, 7, 14)
SEARCH_KEYS = ('area', 'min_price', 'max_price', 'min_beds', 'radius', 'added_days')
NOTE_NOT_CONFIGURED = 'Property search is not set up: add rapidapi_key and property_area (or property_identifier) to the ih_data options.'
_IDENT = re.compile(r'^[A-Z_]{3,20}\^\d{1,10}$')
_ID = re.compile(r'^\d{1,12}$')
_CTRL = re.compile(r'[\x00-\x1f\x7f-\x9f]')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _num(v, default, lo, hi, cast=int):
    try:
        return max(lo, min(hi, cast(float(v)))) if v not in (None, '') else default
    except (TypeError, ValueError):
        return default


def _text(v, n=120):
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        return None
    t = ' '.join(_CTRL.sub(' ', str(v)).split())[:n]
    return t or None


def _int(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def _media(v):
    t = _text(v, 400)
    return t if t and t.startswith('https://media.rightmove.co.uk') else None


def pick_identifier(doc, area):
    """/auto-complete answer -> locationIdentifier of the entry named like `area` (spaces and case ignored), else the first valid one, else None."""
    want = re.sub(r'\s+', '', str(area)).lower()
    rows = [o for o in (doc.get('data') if isinstance(doc, dict) else None) or [] if isinstance(o, dict) and _IDENT.match(str(o.get('locationIdentifier') or ''))]
    for o in rows:
        if re.sub(r'\s+', '', str(o.get('displayName') or '')).lower() == want:
            return o['locationIdentifier']
    return rows[0]['locationIdentifier'] if rows else None


def normalise_listing(o):
    """One Rightmove row -> our listing dict, or None when it has no usable id."""
    if not isinstance(o, dict) or not _ID.match(str(o.get('id') or '')):
        return None
    lid = str(o['id'])
    pr = o.get('price') if isinstance(o.get('price'), dict) else {}
    disp = pr.get('displayPrices')
    price_text = _text(disp[0].get('displayPrice'), 30) if isinstance(disp, list) and disp and isinstance(disp[0], dict) else None
    amount = _int(pr.get('amount'))
    imgs = o.get('propertyImages') if isinstance(o.get('propertyImages'), dict) else {}
    first = imgs.get('images')
    image = _media(imgs.get('mainImageSrc')) or (_media(first[0].get('srcUrl')) if isinstance(first, list) and first and isinstance(first[0], dict) else None)
    added = _text(o.get('firstVisibleDate'), 25)
    upd = o.get('listingUpdate') if isinstance(o.get('listingUpdate'), dict) else {}
    return {'id': lid, 'price': amount, 'price_text': price_text or ('£{:,}'.format(amount) if amount is not None else None), 'beds': _int(o.get('bedrooms')),
            'baths': _int(o.get('bathrooms')), 'type': _text(o.get('propertySubType'), 40), 'title': _text(o.get('propertyTypeFullDescription'), 100),
            'address': _text(o.get('displayAddress'), 160), 'url': LISTING_URL + lid, 'added': added[:10] if added and re.match(r'^\d{4}-\d{2}-\d{2}', added) else None,
            'update': _text(upd.get('listingUpdateReason'), 30), 'image': image, 'featured': o.get('featuredProperty') is True}


def normalise_listings(doc, max_price=None, min_beds=None, min_price=None):
    """Search answer -> (listings newest first, rows on the page). Duplicates merged by id (the real copy wins over the promoted one); rows outside the filters dropped."""
    rows = doc.get('data') if isinstance(doc, dict) else None
    rows = rows if isinstance(rows, list) else []
    out = {}
    for o in rows:
        n = normalise_listing(o)
        if n is None:
            continue
        if (min_price and n['price'] is not None and n['price'] < min_price) or (max_price and n['price'] is not None and n['price'] > max_price) or (min_beds and n['beds'] is not None and n['beds'] < min_beds):
            continue
        if n['id'] not in out or (out[n['id']]['featured'] and not n['featured']):
            out[n['id']] = n
    return list(out.values()), len(rows)


def clean_override(d, strict=False):
    """Edited search form -> {area, min_price, max_price, min_beds, radius, added_days}. strict: a bad value raises ValueError(plain reason); otherwise (reading the file) it is dropped."""
    def bad(why):
        if strict:
            raise ValueError(why)
        return None
    if not isinstance(d, dict):
        return bad('Send the search as a form.') or {}
    area = d.get('area')
    area = ' '.join(_CTRL.sub(' ', area).split())[:60] if isinstance(area, str) else ''
    if not area:
        return bad('Give an area or a Rightmove identifier.') or {}
    out = {'area': area}
    for key, lo, hi, cast, label in (('min_price', 0, 100_000_000, int, 'Min price'), ('max_price', 0, 100_000_000, int, 'Max price'), ('min_beds', 0, 20, int, 'Min bedrooms'), ('radius', 0.0, 40.0, float, 'Radius'), ('added_days', 1, 14, int, 'Days added')):
        v = d.get(key, 0 if cast is int and key != 'added_days' else None)
        if key == 'radius' and v is None:
            v = 3.0
        if key == 'added_days' and v is None:
            v = 7
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            return bad(label + ' must be a number.') or {}
        try:
            n = cast(float(v))
        except ValueError:
            return bad(label + ' must be a number.') or {}
        if not lo <= n <= hi:
            return bad('%s must be between %s and %s.' % (label, lo, hi)) or {}
        out[key] = n
    if out['radius'] not in RADII:
        return bad('Radius must be one of: ' + ', '.join('%g' % r for r in RADII) + ' miles.') or {}
    if out['added_days'] not in ADDED_DAYS:
        return bad('Days added must be 1, 3, 7 or 14.') or {}
    return out


class PropertySearch:
    def __init__(self, opts, clock=time.time, opener=None, cache_path=None, settings_path=None):
        self.clock = clock
        self.opener = opener or urllib.request.build_opener(NoRedirect()).open
        self.base_opts = dict(opts)
        self.settings_path = settings_path
        self.paused = False
        self.override = {}                # saved on the page: area, min_price, max_price, min_beds, radius, added_days
        self.path, self.lock = cache_path, threading.RLock()
        self._load_settings()
        self._apply()
        self.cache = {}                   # saved-search signature -> {'t', 'listings', 'total'}
        self.idents = {}                  # lower-case area text -> locationIdentifier
        self.month, self.used, self.remaining = '', 0, None
        self.blocked = (0.0, '')
        self._load()

    def _apply(self):
        """(Re)derive the search from the options, then the page override on top."""
        opts = dict(self.base_opts)
        o = self.override
        if o:
            area = o.get('area') or ''
            opts.update(property_area='' if _IDENT.match(area.upper()) else area, property_identifier=area.upper() if _IDENT.match(area.upper()) else '',
                        property_min_price=o.get('min_price', 0), property_max_price=o.get('max_price', 0), property_min_beds=o.get('min_beds', 0), property_radius=o.get('radius', 3.0), property_added_days=o.get('added_days', 7))
        self.key = str(opts.get('rapidapi_key') or '').strip()
        self.area = ' '.join(str(opts.get('property_area') or '').split())[:60]
        ident = str(opts.get('property_identifier') or '').strip().upper()
        self.ident = ident if _IDENT.match(ident) else ''
        self.min_price = _num(opts.get('property_min_price'), 0, 0, 100_000_000)
        self.max_price = _num(opts.get('property_max_price'), 0, 0, 100_000_000)
        self.min_beds = _num(opts.get('property_min_beds'), 0, 0, 20)
        r = _num(opts.get('property_radius'), 3.0, 0.0, 40.0, float)
        self.radius = min(RADII, key=lambda x: abs(x - r))
        d = _num(opts.get('property_added_days'), 7, 1, 14)
        self.added = min((x for x in ADDED_DAYS if x >= d), default=14)
        self.pages = _num(opts.get('property_max_pages'), 2, 1, 3)
        self.ttl = _num(opts.get('property_cache_h'), 4.0, 0.25, 72.0, float) * 3600
        self.cap = _num(opts.get('property_monthly_cap'), 150, 1, 10000)

    # ---- settings saved from the add-on page (own file; overrides the options) ----
    def _load_settings(self):
        if not self.settings_path:
            return
        try:
            with open(self.settings_path) as f:
                d = json.load(f)
            self.paused = d.get('paused') is True
            self.override = clean_override(d.get('search')) if isinstance(d.get('search'), dict) else {}
        except (OSError, ValueError, TypeError):
            pass

    def _save_settings(self):
        if not self.settings_path:
            return
        tmp = self.settings_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump({'paused': self.paused, 'search': self.override}, f)
        os.replace(tmp, self.settings_path)

    def get_settings(self):
        """What the page shows and edits: the search in force, whether it comes from the page or the options, and the alert pause flag."""
        with self.lock:
            return {'area': self.ident or self.area, 'min_price': self.min_price, 'max_price': self.max_price, 'min_beds': self.min_beds, 'radius': self.radius, 'added_days': self.added,
                    'source': 'page' if self.override else 'options', 'paused': self.paused, 'radii': list(RADII), 'added_choices': list(ADDED_DAYS)}

    def save_search(self, d):
        """Validate and save an edited search (the whole form). Raises ValueError(plain reason). A different search gets a new search_id, so the alert re-baselines silently."""
        o = clean_override(d, strict=True)
        with self.lock:
            old, self.override = self.override, o
            try:
                self._save_settings()
            except OSError:
                self.override = old
                raise ValueError('The search could not be saved (disk).') from None
            self._apply()

    def reset_search(self):
        """Delete the page override: the add-on options apply again."""
        with self.lock:
            old, self.override = self.override, {}
            try:
                self._save_settings()
            except OSError:
                self.override = old
                raise ValueError('The search could not be saved (disk).') from None
            self._apply()

    def set_paused(self, value):
        with self.lock:
            old, self.paused = self.paused, value is True
            try:
                self._save_settings()
            except OSError:
                self.paused = old
                raise ValueError('The setting could not be saved (disk).') from None

    def usage(self, now):
        """Upstream calls used this calendar month against the cap set in the options."""
        ym = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m')
        with self.lock:
            return {'month': ym, 'used': self.used if self.month == ym else 0, 'cap': self.cap, 'remaining_requests': self.remaining}

    def default_search(self):
        """The saved search (add-on options, or the page override on top) as one dict; used for a request with no search parameters."""
        return {'area': self.area, 'ident': self.ident, 'min_price': self.min_price, 'max_price': self.max_price, 'min_beds': self.min_beds, 'radius': self.radius, 'added': self.added}

    def resolve(self, params):
        """Request parameters -> the search to run. No search parameter given: the saved default. Otherwise validated (ValueError(plain reason) -> HTTP 400);
        radius and days added snap to the allowed lists, an absent area falls back to the saved default area. Empty values count as absent."""
        given = {k: v for k, v in (params or {}).items() if k in SEARCH_KEYS and v not in (None, '')}
        if not given:
            return self.default_search()
        d = dict(given)
        for key, lo, hi, allowed, label in (('radius', 0.0, 40.0, RADII, 'Radius'), ('added_days', 1, 14, ADDED_DAYS, 'Days added')):
            if key in d:
                try:
                    n = float(d[key])
                except (TypeError, ValueError):
                    raise ValueError(label + ' must be a number.') from None
                if not lo <= n <= hi:
                    raise ValueError('%s must be between %s and %s.' % (label, lo, hi))
                d[key] = min(allowed, key=lambda x: abs(x - n)) if key == 'radius' else min((x for x in allowed if x >= n), default=14)
        saved = self.default_search()
        if not d.get('area'):
            d['area'] = saved['ident'] or saved['area'] or 'x'
        c = clean_override(d, strict=True)
        area = c['area']
        ident = area.upper() if _IDENT.match(area.upper()) else ''
        if not given.get('area') and not (saved['ident'] or saved['area']):
            area, ident = '', ''
        return {'area': '' if ident else area, 'ident': ident, 'min_price': c['min_price'], 'max_price': c['max_price'], 'min_beds': c['min_beds'], 'radius': c['radius'], 'added': c['added_days']}

    def view(self, now):
        """For the page: the kept answer for the CURRENT search whatever its age, and never an upstream call."""
        with self.lock:
            hit = self.cache.get(self.signature(self.default_search()))
            return {'configured': self.configured(), 'search': self.describe(self.default_search()), 'settings': self.get_settings(), 'usage': self.usage(now), 'ttl_s': int(self.ttl),
                    'listings': hit['listings'] if hit else [], 'updated_at': hit['t'] if hit else None, 'notice': NOTE_NOT_CONFIGURED if not self.configured() else ''}

    def configured(self, s=None):
        s = s or self.default_search()
        return bool(self.key and (s['ident'] or s['area']))

    def _load(self):
        if not self.path:
            return
        try:
            with open(self.path) as f:
                d = json.load(f)
            self.cache, self.idents = dict(d.get('cache') or {}), dict(d.get('idents') or {})
            self.month, self.used = str(d.get('month') or ''), int(d.get('used') or 0)
        except (OSError, ValueError, TypeError):
            pass

    def _save(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump({'cache': self.cache, 'idents': self.idents, 'month': self.month, 'used': self.used}, f)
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
            with self.opener(req, timeout=25) as r:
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
                self.blocked = (self.clock() + 3600, 'The property service request limit is reached.')
                raise LookupError(self.blocked[1]) from None
            if e.code in (401, 403):
                self.blocked = (self.clock() + 6 * 3600, 'The property service did not accept the key or plan.')
                raise LookupError(self.blocked[1]) from None
            raise LookupError('The property service could not be reached (HTTP %d).' % e.code) from None
        except (OSError, ValueError, TypeError, AttributeError):
            raise LookupError('The property service is unavailable.') from None

    def _identifier(self, s):
        if s['ident']:
            return s['ident']
        area = s['area']
        known = self.idents.get(area.lower())
        if known and _IDENT.match(known):
            return known
        found = pick_identifier(self._call('/auto-complete', {'location': area}), area)
        if not found:
            raise LookupError('The property service does not know that area.')
        self.idents[area.lower()] = found
        return found

    def signature(self, s):
        return json.dumps([s['ident'] or s['area'].lower(), s['min_price'], s['max_price'], s['min_beds'], s['radius'], s['added']], sort_keys=True)

    def _fetch(self, ident, s):
        """-> (listings, complete). A first-page failure raises LookupError; a later page failing only marks the answer incomplete."""
        listings, complete, seen = {}, True, 0
        radius, added, max_price, min_beds, min_price = s['radius'], s['added'], s['max_price'], s['min_beds'], s['min_price']
        for page in range(1, self.pages + 1):
            if not self._room():
                if page == 1:
                    raise LookupError('The monthly property request limit set here is used up.')
                complete = False
                break
            q = {'identifier': ident, 'search_radius': str(radius),
                 'sort_by': 'NewestListed', 'added_to_site': str(added), 'page': page}
            if max_price:
                q['max_price'] = max_price
            if min_beds:
                q['min_bedroom'] = min_beds
            try:
                doc = self._call('/buy/property-for-sale', q)
            except LookupError:
                if page == 1:
                    raise
                complete = False
                break
            rows, n = normalise_listings(doc, max_price, min_beds, min_price)
            for r in rows:
                if r['id'] not in listings or (listings[r['id']]['featured'] and not r['featured']):
                    listings[r['id']] = r
            per = _int(doc.get('resultsPerPage')) if isinstance(doc, dict) else None
            seen += n
            if not per or n < per:
                break
            if page == self.pages:
                complete = False                 # more pages exist than we are allowed to read
        out = sorted(listings.values(), key=lambda x: (x['added'] or '', x['id']), reverse=True)
        return out[:MAX_LISTINGS], complete

    def search(self, now, params=None):
        s = self.resolve(params)
        base = {'configured': True, 'search': self.describe(s), 'stale': False, 'cached': False, 'paused': self.paused}
        if not self.configured(s):
            return dict(base, configured=False, listings=[], count=0, updated_at=None, notice=NOTE_NOT_CONFIGURED)
        sig = self.signature(s)
        with self.lock:
            hit = self.cache.get(sig)
            if hit and now - hit['t'] < self.ttl:
                return self._serve(hit, base, cached=True)
            ym = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m')
            if self.month != ym:
                self.month, self.used, self.remaining = ym, 0, None
            why = None
            if now < self.blocked[0]:
                why = self.blocked[1]
            elif not self._room():
                why = 'The monthly property request limit set here is used up.'
            if why is None:
                try:
                    ident = self._identifier(s)
                    listings, complete = self._fetch(ident, s)
                except LookupError as e:
                    why = str(e)
                else:
                    ent = {'t': now, 'listings': listings}
                    if complete:
                        self.cache = {k: v for k, v in self.cache.items() if now - v['t'] <= STALE_KEEP_S and k != sig}
                        self.cache[sig] = ent
                    self._save()
                    return self._serve(ent, base, cached=False, notice='' if complete else 'Some pages are missing (limit or service problem).')
                self._save()
            if hit:
                return dict(self._serve(hit, base, cached=True), stale=True, notice=why + ' Showing the last answer.')
            raise LookupError(why)

    def describe(self, s):
        # search_id changes whenever the saved search (area included) changes, so a consumer can tell without being told the area
        return {'search_id': hashlib.sha1(self.signature(s).encode()).hexdigest()[:10], 'min_price': s['min_price'] or None, 'max_price': s['max_price'] or None, 'min_beds': s['min_beds'] or None, 'radius_miles': s['radius'], 'added_days': s['added']}

    def _serve(self, hit, base, cached, notice=''):
        return dict(base, listings=hit['listings'], count=len(hit['listings']), cached=cached, updated_at=hit['t'], notice=notice, remaining_requests=self.remaining)


def get(ps, params, now):
    """Provider entry point -> dict. Search parameters (area, min_price, max_price, min_beds, radius, added_days) pick the search; none = the saved default. ValueError = bad value (HTTP 400). LookupError lets the hub serve its last good answer."""
    return ps.search(now, params)


def text(d):
    if not d.get('configured', True):
        return d.get('notice') or ''
    rows = d.get('listings') or []
    if not rows:
        return 'No homes match the saved search.\n'
    return '\n'.join('%s, %s bed %s, %s. %s' % (r['price_text'] or '?', r['beds'] if r['beds'] is not None else '?', (r['type'] or 'home').lower(), r['address'] or '', r['url']) for r in rows[:10]) + '\n'

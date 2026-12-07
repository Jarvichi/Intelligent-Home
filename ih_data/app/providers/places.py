"""Places provider: geocoding with OpenStreetMap Nominatim. Also holds the shared Geo helper that the `route` topic uses (OSRM).
Ported from the Jobs car_charge plugin (class Geo: full string first, then UK postcode, then the address with leading parts dropped; routes by OSRM,
straight line x 1.3 as the fallback). Only the place text goes to Nominatim and only coordinates go to OSRM; nothing else leaves the add-on.

Nominatim usage policy (https://operations.osmfoundation.org/policies/nominatim/): at most 1 request a second (we keep >= 1.1 s between calls, all clients
together), an identifying User-Agent (option `places_user_agent`, generic default; put a contact in it), results cached, no bulk use. So answers are cached
hard on disk (/data/places.json): found 90 days, not found 7 days, route 30 days; failures are never cached. An expired entry is served flagged stale if the
outside service fails.
params: q=<place text> (required, at most 200 characters).
"""
import json, os, re, threading, time, urllib.parse, urllib.request

TOPIC = 'places'
DESCRIPTION = 'Geocode a place name or UK postcode to latitude/longitude (OpenStreetMap Nominatim, cached hard, 1 request a second). params: q=<place> (required).'
GEO = 'https://nominatim.openstreetmap.org/search?format=json&limit=1&q='
ROUTE = '%s/route/v1/driving/%f,%f;%f,%f?overview=false'
DEFAULT_OSRM = 'https://router.project-osrm.org'
DEFAULT_UA = 'IntelligentHome-Data/0.7 (home automation; no contact set)'
MIN_GAP_S = 1.1
FOUND_S = 90 * 86400
MISSING_S = 7 * 86400
ROUTE_S = 30 * 86400
STALE_KEEP_S = 365 * 86400
MAX_ENTRIES = 3000
MAX_Q = 200
MAX_BODY = 200000
POSTCODE = re.compile(r'\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b')


def hav_km(a, b):
    import math
    p = math.pi / 180
    x = math.sin((b[0] - a[0]) * p / 2) ** 2 + math.cos(a[0] * p) * math.cos(b[0] * p) * math.sin((b[1] - a[1]) * p / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(x))


def tries(place):
    """Full string, then the UK postcode in it, then the address with leading parts dropped (venue names often are not in OSM)."""
    out = [place]
    pc = POSTCODE.search(place.upper())
    if pc:
        out.append(pc.group(0))
    parts = [x.strip() for x in place.split(',')]
    out += [', '.join(parts[i:]) for i in range(1, len(parts) - 1)]
    seen, res = set(), []
    for t in out:
        if t and t.lower() not in seen:
            seen.add(t.lower())
            res.append(t)
    return res


class Geo:
    def __init__(self, opts, clock=time.time, opener=None, cache_path=None, sleep=time.sleep):
        self.ua = str(opts.get('places_user_agent') or '').strip()[:200] or DEFAULT_UA
        self.codes = re.sub(r'[^a-z,]', '', str(opts.get('places_countrycodes', 'gb')).lower())[:40]
        osrm = str(opts.get('osrm_url') or DEFAULT_OSRM).strip().rstrip('/')
        self.osrm = osrm if osrm.startswith('https://') else DEFAULT_OSRM
        self.clock, self.sleep = clock, sleep
        self.opener = opener or urllib.request.urlopen
        self.path = cache_path
        self.lock = threading.Lock()       # one outside call at a time, 1.1 s apart (Nominatim's rule)
        self.last_call = 0.0
        self.cache = {}                    # key -> {'t': saved_at, 'v': value}
        try:
            with open(self.path) as f:
                self.cache = dict(json.load(f))
        except (TypeError, OSError, ValueError):
            pass

    def _save(self):
        if not self.path:
            return
        if len(self.cache) > MAX_ENTRIES:
            keep = sorted(self.cache.items(), key=lambda kv: kv[1]['t'], reverse=True)[:MAX_ENTRIES]
            self.cache = dict(keep)
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(self.cache, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def _json(self, url):
        gap = self.last_call + MIN_GAP_S - self.clock()
        if gap > 0:
            self.sleep(gap)
        self.last_call = self.clock()
        with self.opener(urllib.request.Request(url, headers={'User-Agent': self.ua, 'Accept': 'application/json'}), timeout=15) as r:
            return json.loads(r.read(MAX_BODY))

    def _cached(self, key, now, ttl):
        hit = self.cache.get(key)
        return hit, bool(hit and now - hit['t'] < ttl)

    def geocode1(self, place, now):
        """-> (value or None, stale). value = {lat, lon, name}; None = not found. Raises LookupError when it cannot be told."""
        key = 'geo:' + place.strip().lower()
        hit, fresh = self._cached(key, now, FOUND_S if (self.cache.get(key) or {}).get('v') else MISSING_S)
        if fresh:
            return hit['v'], False
        try:
            r = self._json(GEO + urllib.parse.quote(place) + ('&countrycodes=' + self.codes if self.codes else ''))
            v = {'lat': float(r[0]['lat']), 'lon': float(r[0]['lon']), 'name': str(r[0].get('display_name') or '')[:200]} if r else None
        except Exception:
            if hit and now - hit['t'] <= STALE_KEEP_S:
                return hit['v'], True
            raise LookupError('geocoder unavailable') from None
        self.cache[key] = {'t': now, 'v': v}
        self._save()
        return v, False

    def geocode(self, place, now):
        """-> (value or None, matched text, stale)."""
        stale = False
        with self.lock:
            for t in tries(place):
                v, st = self.geocode1(t, now)
                stale = stale or st
                if v:
                    return v, t, stale
        return None, '', stale

    def route(self, a, b, now):
        """-> {km, minutes, estimate}, stale. a, b = (lat, lon). OSRM driving, no traffic. On failure with nothing cached: straight line x 1.3 at 50 km/h, estimate=True (not cached)."""
        key = 'route:%.4f,%.4f:%.4f,%.4f' % (a[0], a[1], b[0], b[1])
        with self.lock:
            hit, fresh = self._cached(key, now, ROUTE_S)
            if fresh:
                return hit['v'], False
            try:
                r = self._json(ROUTE % (self.osrm, a[1], a[0], b[1], b[0]))['routes'][0]
                v = {'km': round(r['distance'] / 1000.0, 2), 'minutes': round(r['duration'] / 60.0, 1), 'estimate': False}
            except Exception:
                if hit and now - hit['t'] <= STALE_KEEP_S:
                    return hit['v'], True
                km = hav_km(a, b) * 1.3
                return {'km': round(km, 2), 'minutes': round(km / 50 * 60, 1), 'estimate': True}, True
            self.cache[key] = {'t': now, 'v': v}
            self._save()
            return v, False


def get(geo, params, now):
    q = ' '.join(str(params.get('q') or '').split())
    if not q:
        raise ValueError('q required')
    if len(q) > MAX_Q:
        raise ValueError('q too long')
    v, matched, stale = geo.geocode(q, now)
    d = {'query': q, 'found': bool(v), 'stale': stale}
    if v:
        d.update(lat=v['lat'], lon=v['lon'], name=v['name'], matched=matched)
    else:
        d['notice'] = 'Place not found.'
    return d


def text(d):
    return '%s: %.5f, %.5f' % (d['query'], d['lat'], d['lon']) if d.get('found') else 'Place not found.'

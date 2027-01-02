"""Second property source: Zoopla (RapidAPI "zoopla"). Served by the property_search topic with source=zoopla; same search parameters as Rightmove.

Own cache file (/data/property_zoopla.json), own monthly cap (`property_zoopla_monthly_cap`, free plan 500), own block state, so one source failing never affects the other.
Upstream: GET /v2/auto-complete (once per area), GET /properties/v2/search (newest first; next page only while more results exist, up to property_max_pages).
Only the `regular` results are read: the promoted ones can lie outside the radius and filters. Zoopla gives no date added, so `added` is None.
A Rightmove identifier (OUTCODE^n) means nothing to Zoopla: the answer is then configured:false.
"""
import os
import re

from providers import property_search as R

HOST = 'zoopla.p.rapidapi.com'
LISTING_URL = 'https://www.zoopla.co.uk/for-sale/details/'
NOTE_NEEDS_NAME = 'Zoopla needs an area name or postcode, not a Rightmove identifier.'
ADDED = {1: '24_hours', 3: '3_days', 7: '7_days', 14: '14_days'}
_GEO = re.compile(r'^[a-z0-9][a-z0-9/_-]{0,120}$')


def _squash(v):
    return re.sub(r'\s+', '', str(v or '')).lower()


def pick_geo(doc, area):
    """/v2/auto-complete answer -> [geoIdentifier, geoLabel]: the entry whose label (or its part before the comma) is `area`, else the first place.
    Schools and stations are never picked."""
    data = doc.get('data') if isinstance(doc, dict) else None
    rows = data.get('geoSuggestion') if isinstance(data, dict) else None
    rows = [o for o in rows or [] if isinstance(o, dict) and _GEO.match(str(o.get('geoIdentifier') or '')) and o.get('geoLabel')
            and not str(o['geoIdentifier']).startswith(('schools/', 'station/'))]
    want = _squash(area)
    for o in rows:
        label = str(o['geoLabel'])
        if want in (_squash(label), _squash(label.split(',')[0])):
            return [o['geoIdentifier'], label]
    return [rows[0]['geoIdentifier'], str(rows[0]['geoLabel'])] if rows else None


def normalise_listing(o):
    """One Zoopla row -> the same listing shape as Rightmove, or None."""
    if not isinstance(o, dict) or not R._ID.match(str(o.get('listingId') or '')):
        return None
    lid = str(o['listingId'])
    text = R._text(o.get('price'), 30)
    digits = re.sub(r'[^0-9]', '', text.split('.')[0]) if text and '\u00a3' in text else ''
    amount = int(digits) if digits else None
    title = R._text(o.get('title'), 100)
    m = re.match(r'(\d{1,2}) bed (.*?)(?: for sale)?$', title or '')
    prefix = R._text(o.get('priceTitle'), 20)
    img = o.get('image') if isinstance(o.get('image'), dict) else {}
    image = R._text(img.get('src'), 400)
    flag = R._text(o.get('flag'), 30)
    return {'id': lid, 'price': amount, 'price_text': ('%s %s' % (prefix, text)) if prefix and text else text, 'beds': int(m.group(1)) if m else None, 'baths': None,
            'type': m.group(2).capitalize() if m else None, 'title': title, 'address': R._text(o.get('address'), 160), 'url': LISTING_URL + lid + '/', 'added': None,
            'update': 'price_reduced' if flag and 'reduc' in flag.lower() else None,
            'image': image if image and image.startswith('https://lid.zoocdn.com/') else None, 'featured': False}


class ZooplaSearch(R.PropertySearch):
    host = HOST

    def __init__(self, opts, clock, opener=None, cache_path=None):
        super().__init__(opts, clock=clock, opener=opener, cache_path=cache_path)
        self.cap = R._num(opts.get('property_zoopla_monthly_cap'), 200, 1, 10000)

    def configured(self, s=None):
        if s is None:
            return bool(self.key)
        return bool(self.key and s['area'])

    def not_configured_note(self, s):
        return NOTE_NEEDS_NAME if self.key and s['ident'] else super().not_configured_note(s)

    def _geo(self, area):
        known = self.idents.get(area.lower())
        if isinstance(known, list) and len(known) == 2:
            return known
        found = pick_geo(self._call('/v2/auto-complete', {'locationPrefix': area}), area)
        if not found:
            raise LookupError('The property service does not know that area.')
        self.idents[area.lower()] = found
        return found

    def _identifier(self, s):
        return self._geo(s['area'])

    def _fetch(self, ident, s):
        listings, complete, seen = {}, True, 0
        for page in range(1, self.pages + 1):
            if not self._room():
                if page == 1:
                    raise LookupError('The monthly property request limit set here is used up.')
                complete = False
                break
            q = {'geo_identifier': ident[0], 'geo_label': ident[1], 'section': 'for-sale', 'category': 'residential',
                 'added': ADDED[s['added']], 'results_sort': 'newest_listings', 'pn': page}
            for key, name in (('radius', 'radius'), ('min_price', 'price_min'), ('max_price', 'price_max'), ('min_beds', 'beds_min')):
                if s[key]:
                    q[name] = s[key]
            try:
                doc = self._call('/properties/v2/search', q)
                try:
                    found = doc['data']['searchListings']
                    rows = found['listings']['regular'] or []
                    total = int(found['pagination']['totalResults'])
                except (KeyError, TypeError, ValueError):
                    raise LookupError('The property service gave an unexpected answer.') from None
            except LookupError:
                if page == 1:
                    raise
                complete = False
                break
            for o in rows:
                n = normalise_listing(o)
                if n is None or (s['min_beds'] and n['beds'] is not None and n['beds'] < s['min_beds']):
                    continue
                if n['price'] is not None and ((s['min_price'] and n['price'] < s['min_price']) or (s['max_price'] and n['price'] > s['max_price'])):
                    continue
                listings.setdefault(n['id'], n)
            seen += len(rows)
            if not rows or seen >= total:
                break
            if page == self.pages:
                complete = False
        out = sorted(listings.values(), key=lambda x: int(x['id']), reverse=True)
        return out[:R.MAX_LISTINGS], complete

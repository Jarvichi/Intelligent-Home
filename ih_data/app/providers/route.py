"""Route provider: driving distance and time between two points (OSRM). Shares the cache, rate gap and User-Agent of the places provider (places.Geo).
params: from=<lat,lon or place text> (required), to=<lat,lon or place text> (required). Place text is geocoded first (topic `places`).
Driving, no traffic. If OSRM is down and nothing is cached the answer is a straight-line x 1.3 estimate at 50 km/h with `estimate: true` and `stale: true`.
"""
import re

from providers import places

TOPIC = 'route'
DESCRIPTION = 'Driving distance and time between two points (OSRM, no traffic, cached). params: from=<lat,lon or place>, to=<lat,lon or place> (both required).'
LATLON = re.compile(r'^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$')
STALE_KEEP_S = places.STALE_KEEP_S


def point(geo, raw, now):
    """-> ((lat, lon), label, stale)."""
    raw = ' '.join(str(raw or '').split())
    if not raw:
        raise ValueError('from and to required')
    m = LATLON.match(raw)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if abs(lat) > 90 or abs(lon) > 180:
            raise ValueError('coordinates out of range')
        return (lat, lon), '%.5f,%.5f' % (lat, lon), False
    if len(raw) > places.MAX_Q:
        raise ValueError('place too long')
    v, _, stale = geo.geocode(raw, now)
    if not v:
        raise ValueError('place not found')
    return (v['lat'], v['lon']), raw, stale


def get(geo, params, now):
    a, la, s1 = point(geo, params.get('from'), now)
    b, lb, s2 = point(geo, params.get('to'), now)
    v, s3 = geo.route(a, b, now)
    d = {'from': la, 'to': lb, 'from_ll': list(a), 'to_ll': list(b), 'km': v['km'], 'minutes': v['minutes'], 'estimate': v['estimate'], 'stale': bool(s1 or s2 or s3)}
    if v['estimate']:
        d['notice'] = 'Routing service unavailable, straight-line estimate.'
    elif d['stale']:
        d['notice'] = 'Outside service unavailable, older answer shown.'
    return d


def text(d):
    return '%s to %s: %.1f km, about %d min by car%s' % (d['from'], d['to'], d['km'], round(d['minutes']), ' (estimate)' if d['estimate'] else '')

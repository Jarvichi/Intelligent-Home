"""Flights provider: live position of one flight from the OpenSky Network anonymous REST API (free, no key).

OpenSky only knows aircraft that are transmitting right now (ADS-B). It has NO schedules, no departure or arrival times and no airline status, so a flight
that has not taken off, has landed, or is out of receiver range is answered `found: false` with a plain note. Flights are matched by ICAO callsign (BAW123).
A flight number with a known IATA airline code (BA123) is converted with the small table below; callsigns that differ from the flight number
(for example letter suffixes such as EZY12AB) must be entered as the callsign.

The anonymous API cannot filter by callsign: one call to /states/all returns every aircraft and costs 4 of the 400 daily credits. So one snapshot is shared by all callsigns
and kept for `opensky_min_interval_s` (default 60); at most `opensky_daily_cap` calls (default 90) are made in 24 h. On HTTP 429 the add-on backs off for the time OpenSky
asks. Whenever OpenSky cannot be asked, the last snapshot is served flagged stale (up to 30 minutes old), then the topic fails.
The host is fixed in this file; the caller's text is only ever compared with callsigns, never put in a URL. The snapshot is in memory (a restart empties it).
params: callsign=<BAW123 or BA123> (required; the alias `flight` is accepted).
"""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

TOPIC = 'flights'
DESCRIPTION = 'Live position of a flight (OpenSky Network, free, live only: no schedules). params: callsign=<BAW123 or flight number BA123>.'
URL = 'https://opensky-network.org/api/states/all'
SOURCE = 'opensky'
USER_AGENT = 'IH-Data/0.3'
MAX_BODY = 40 * 1024 * 1024
STALE_MAX_S = 1800
STALE_KEEP_S = STALE_MAX_S      # the hub also keeps a last good answer; never serve a position older than this
CALLSIGN = re.compile(r'^[A-Z0-9]{3,8}$')
IATA_NUMBER = re.compile(r'^([A-Z0-9]{2})0*(\d{1,4}[A-Z]?)$')
NOTE_NOT_FOUND = ('Not airborne or not found. OpenSky shows live positions only (no schedules), so a flight that has not taken off, has landed or is out of '
                  'receiver range shows nothing. The callsign can also differ from the flight number.')
# IATA airline code -> ICAO callsign prefix (common airlines only; anything else: enter the callsign).
AIRLINES = {
    'BA': 'BAW', 'U2': 'EZY', 'FR': 'RYR', 'RK': 'RUK', 'LS': 'EXS', 'BY': 'TOM', 'W6': 'WZZ', 'VS': 'VIR', 'EI': 'EIN', 'BE': 'LOG', 'KL': 'KLM',
    'AF': 'AFR', 'LH': 'DLH', 'EK': 'UAE', 'QR': 'QTR', 'EY': 'ETD', 'TK': 'THY', 'AA': 'AAL', 'DL': 'DAL', 'UA': 'UAL', 'AC': 'ACA', 'IB': 'IBE',
    'VY': 'VLG', 'SK': 'SAS', 'LX': 'SWR', 'OS': 'AUA', 'AY': 'FIN', 'TP': 'TAP', 'SQ': 'SIA', 'CX': 'CPA', 'QF': 'QFA', 'SN': 'BEL', 'AZ': 'ITY',
    'A3': 'AEE', 'FI': 'ICE', 'EW': 'EWG', 'WN': 'SWA', 'AI': 'AIC', 'ET': 'ETH', 'SV': 'SVA',
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def normalise(raw):
    """User text -> ICAO callsign. Raises ValueError when it cannot be a callsign or flight number."""
    text = re.sub(r'[\s-]+', '', str(raw or '')).upper()
    if not CALLSIGN.fullmatch(text):
        raise ValueError('Enter a callsign such as BAW123 or a flight number such as BA123.')
    m = IATA_NUMBER.fullmatch(text)
    if m and m.group(1) in AIRLINES:
        return AIRLINES[m.group(1)] + m.group(2)
    return text


def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if isinstance(ts, (int, float)) else None


def _num(v, digits=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return round(v, digits) if digits is not None else v


def parse(doc):
    """OpenSky /states/all body -> {callsign: compact row}. The best row wins for a repeated callsign (airborne, then newest contact)."""
    states = doc.get('states') if isinstance(doc, dict) else None
    if not isinstance(states, list):
        raise ValueError('unexpected OpenSky answer')
    out = {}
    for s in states:
        if not isinstance(s, list) or len(s) < 11 or not isinstance(s[1], str):
            continue
        cs = s[1].strip().upper()
        if not cs:
            continue
        row = {'country': str(s[2] or '')[:60], 'contact': s[4] if isinstance(s[4], (int, float)) else 0, 'lon': _num(s[5], 4), 'lat': _num(s[6], 4),
               'baro': _num(s[7]), 'ground': bool(s[8]), 'speed': _num(s[9]), 'heading': _num(s[10]), 'geo': _num(s[13]) if len(s) > 13 else None}
        old = out.get(cs)
        if old is None or (old['ground'], -old['contact']) > (row['ground'], -row['contact']):
            out[cs] = row
    return out


class Flights:
    def __init__(self, opts, clock=time.time, opener=None):
        self.clock = clock
        self.opener = opener or urllib.request.build_opener(NoRedirect()).open
        self.min_interval = self._int(opts.get('opensky_min_interval_s'), 60, 10, 3600)
        self.cap = self._int(opts.get('opensky_daily_cap'), 90, 1, 100)
        self.lock = threading.Lock()
        self.snap = None          # (fetched_at, {callsign: row})
        self.calls = []           # times of calls made in the last 24 h (failed ones count too)
        self.blocked_until = 0.0

    @staticmethod
    def _int(v, default, lo, hi):
        try:
            return max(lo, min(hi, int(v)))
        except (TypeError, ValueError):
            return default

    def _fetch(self):
        req = urllib.request.Request(URL, headers={'Accept': 'application/json', 'User-Agent': USER_AGENT})
        with self.opener(req, timeout=30) as r:
            raw = r.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError('too big')
        return parse(json.loads(raw))

    def snapshot(self, now):
        """-> (index, fetched_at, stale, notice). Raises LookupError when OpenSky cannot be asked and nothing recent is kept."""
        with self.lock:
            snap = self.snap
            if snap and now - snap[0] < self.min_interval:
                return snap[1], snap[0], False, ''
            notice = ''
            self.calls = [t for t in self.calls if t > now - 86400]
            if now < self.blocked_until:
                notice = 'OpenSky asked us to wait; showing the last position.'
            elif len(self.calls) >= self.cap:
                notice = 'The daily OpenSky request limit is used up; showing the last position.'
            else:
                self.calls.append(now)
                try:
                    index = self._fetch()
                    self.snap = (now, index)
                    return index, now, False, ''
                except urllib.error.HTTPError as e:
                    if e.code == 429:
                        try:
                            wait = int(e.headers.get('X-Rate-Limit-Retry-After-Seconds') or e.headers.get('Retry-After') or 3600)
                        except (TypeError, ValueError):
                            wait = 3600
                        self.blocked_until = now + max(60, min(86400, wait))
                        notice = 'OpenSky is rate limiting requests; showing the last position.'
                    else:
                        notice = 'OpenSky could not be reached (HTTP %d); showing the last position.' % e.code
                except (OSError, ValueError):
                    notice = 'OpenSky is unavailable; showing the last position.'
            if snap and now - snap[0] <= STALE_MAX_S:
                return snap[1], snap[0], True, notice
            raise LookupError('opensky unavailable')


def get(fl, params, now):
    """Provider entry point -> dict. ValueError (bad callsign) gives 400; LookupError (OpenSky down, nothing recent kept) lets the hub serve its last good answer."""
    requested = params.get('callsign') or params.get('flight') or ''
    cs = normalise(requested)
    index, fetched, stale, notice = fl.snapshot(now)
    out = {'callsign': cs, 'source': SOURCE, 'updated_at': fetched, 'stale': stale}
    if notice:
        out['notice'] = notice
    row = index.get(cs)
    if row is None:
        out.update(found=False, state='not_found', airborne=False, note=NOTE_NOT_FOUND)
        return out
    alt = row['geo'] if row['geo'] is not None else row['baro']
    out.update(found=True, state='ground' if row['ground'] else 'airborne', airborne=not row['ground'], lat=row['lat'], lon=row['lon'],
               altitude_m=round(alt) if alt is not None else None, speed_kmh=round(row['speed'] * 3.6) if row['speed'] is not None else None,
               heading_deg=round(row['heading']) if row['heading'] is not None else None, last_contact=_iso(row['contact']),
               origin_country=row['country'], note='Live position only: OpenSky has no schedule, departure or arrival times.')
    return out


def text(d):
    if not d.get('found'):
        return '%s: %s\n' % (d['callsign'], d['note'])
    return '%s is %s at %s m, %s km/h, heading %s, position %s,%s (last contact %s).\n' % (
        d['callsign'], d['state'], d['altitude_m'] if d['altitude_m'] is not None else '?', d['speed_kmh'] if d['speed_kmh'] is not None else '?',
        d['heading_deg'] if d['heading_deg'] is not None else '?', d['lat'], d['lon'], d['last_contact'] or '?')

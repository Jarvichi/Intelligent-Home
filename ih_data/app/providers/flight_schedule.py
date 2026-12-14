"""Flight schedule provider: scheduled times, terminal, gate, status and delay of one flight on one date, weeks ahead.

AeroDataBox (RapidAPI, option `aerodatabox_key`) is asked first; Aviationstack (option `aviationstack_key`, free plan is HTTP only) only when AeroDataBox
fails or has no data. Hosts are fixed in this file; the flight number is validated (3 to 8 letters and digits) and the date is a real ISO date before either
goes into a URL. Keys are only sent in request headers (AeroDataBox) or the query string of the fixed Aviationstack URL, and are never logged or returned.

Quota: answers are kept in memory (6 h per flight and date, 1 h on the flight day itself, 3 h when a provider had no data). Calls are counted per 24 h and
per calendar month (memory only: a restart resets the counts). `flight_schedule_daily_cap` (default 20) and `flight_schedule_monthly_cap` (default 150) apply
to AeroDataBox; Aviationstack is also held to 90 a month. On HTTP 429 or a quota / plan error the provider is skipped for a while and the last kept answer is
served with `stale: true` and a `notice`.
params: flight=<BA2037> (required), date=<YYYY-MM-DD> (required).
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date as Date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TOPIC = 'flight_schedule'
DESCRIPTION = 'Scheduled times, terminal, gate, status and delay of a flight on a date (AeroDataBox, then Aviationstack). params: flight=<BA2037>, date=<YYYY-MM-DD>.'
ADB_URL = 'https://aerodatabox.p.rapidapi.com/flights/number/%s/%s'
ADB_HOST = 'aerodatabox.p.rapidapi.com'
AVS_URL = 'http://api.aviationstack.com/v1/flights'
USER_AGENT = 'IH-Data/0.3'
MAX_BODY = 2 * 1024 * 1024
FLIGHT = re.compile(r'^[A-Z0-9]{3,8}$')
ISO_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
TTL_S = 6 * 3600
TTL_DAY_S = 3600
TTL_EMPTY_S = 3 * 3600
STALE_KEEP_S = 14 * 86400         # the hub's own last-good fallback; the provider also keeps its answers in memory
AVS_MONTH_MAX = 90
LONDON = ZoneInfo('Europe/London')
STATUS_TEXT = {'scheduled': 'Scheduled', 'expected': 'Expected', 'check_in': 'Check-in open', 'boarding': 'Boarding', 'gate_closed': 'Gate closed', 'departed': 'Departed',
               'en_route': 'In the air', 'active': 'In the air', 'delayed': 'Delayed', 'approaching': 'Approaching', 'arrived': 'Landed', 'landed': 'Landed',
               'canceled': 'Cancelled', 'cancelled': 'Cancelled', 'canceled_uncertain': 'Possibly cancelled', 'diverted': 'Diverted', 'incident': 'Incident', 'unknown': 'Unknown'}
NOTE_NOT_CONFIGURED = 'Flight schedules are not set up: add aerodatabox_key (and optionally aviationstack_key) to the ih_data options.'
NOTE_NOT_FOUND = 'No schedule found for this flight on this date. Airlines publish schedules a few months ahead, and codeshare numbers may differ.'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Unusable(Exception):
    """A provider cannot be used for a while (bad key, plan, quota). Carries the seconds to skip it and a plain notice."""
    def __init__(self, notice, wait):
        super().__init__(notice)
        self.notice, self.wait = notice, wait


def normalise_flight(raw):
    text = re.sub(r'[\s-]+', '', str(raw or '')).upper()
    if not FLIGHT.fullmatch(text):
        raise ValueError('Enter a flight number such as BA2037 (3 to 8 letters and digits).')
    return text


def normalise_date(raw, now):
    text = str(raw or '')
    if not ISO_DATE.fullmatch(text):
        raise ValueError('Enter the date as yyyy-mm-dd.')
    try:
        day = Date.fromisoformat(text)
    except ValueError:
        raise ValueError('Enter a real date.') from None
    today = datetime.fromtimestamp(now, timezone.utc).date()
    if day < today - timedelta(days=7) or day > today + timedelta(days=365):
        raise ValueError('The date must be within the last 7 days and the next 365 days.')
    return text


def _dt(text, tz=None):
    """ISO-ish text ('2027-07-30 10:05+01:00', '...Z', or a naive wall time with `tz`) -> aware datetime or None."""
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.strip().replace(' ', 'T', 1)
    if t.endswith('Z'):
        t = t[:-1] + '+00:00'
    try:
        d = datetime.fromisoformat(t)
    except ValueError:
        return None
    if tz is not None:
        d = d.replace(tzinfo=None).replace(tzinfo=tz)       # Aviationstack labels airport wall time as +00:00: use the airport zone instead
    return d if d.tzinfo else None


def _times(sched, revised, tz=None):
    """-> (scheduled_local, scheduled_utc, revised_local, delay_minutes) as strings / int / None."""
    s, r = _dt(sched, tz), _dt(revised, tz)
    out_local = lambda d: d.replace(microsecond=0).isoformat(timespec='minutes') if d else None
    out_utc = lambda d: d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%MZ') if d else None
    delay = round((r - s).total_seconds() / 60) if s and r else None
    return out_local(s), out_utc(s), out_local(r), delay


def _text(v, n=80):
    return str(v).strip()[:n] if isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v).strip() else None


def _status(v):
    s = re.sub(r'[^a-z]+', '_', str(v or '').lower()).strip('_') or 'unknown'
    return s, STATUS_TEXT.get(s, s.replace('_', ' ').capitalize())


def _side_adb(side):
    side = side if isinstance(side, dict) else {}
    ap = side.get('airport') if isinstance(side.get('airport'), dict) else {}
    sched = side.get('scheduledTime') if isinstance(side.get('scheduledTime'), dict) else {}
    rev = side.get('revisedTime') if isinstance(side.get('revisedTime'), dict) else (side.get('predictedTime') if isinstance(side.get('predictedTime'), dict) else {})
    sl, su, rl, delay = _times(sched.get('local') or sched.get('utc'), rev.get('local') or rev.get('utc'))
    return {'airport': {'iata': _text(ap.get('iata'), 4), 'name': _text(ap.get('name')), 'city': _text(ap.get('municipalityName')), 'timezone': _text(ap.get('timeZone'))},
            'scheduled_local': sl, 'scheduled_utc': su, 'revised_local': rl, 'terminal': _text(side.get('terminal'), 12), 'gate': _text(side.get('gate'), 12),
            'baggage_belt': _text(side.get('baggageBelt'), 12)}, delay


def normalise_adb(doc, flight, day):
    """AeroDataBox answer (array of flights) -> normalised dict or None when there is nothing for the date."""
    rows = [f for f in doc if isinstance(f, dict)] if isinstance(doc, list) else []
    if not rows:
        return None
    def when(f):
        d = f.get('departure')
        t = d.get('scheduledTime') if isinstance(d, dict) else None
        return str(t.get('utc') or '') if isinstance(t, dict) else ''
    rows.sort(key=when)
    f = rows[0]
    dep, d1 = _side_adb(f.get('departure'))
    arr, d2 = _side_adb(f.get('arrival'))
    if not (dep['scheduled_local'] or arr['scheduled_local'] or dep['airport']['iata']):
        return None
    status, status_text = _status(f.get('status'))
    airline = f.get('airline') if isinstance(f.get('airline'), dict) else {}
    aircraft = f.get('aircraft') if isinstance(f.get('aircraft'), dict) else {}
    return {'flight': flight, 'date': day, 'found': True, 'airline': _text(airline.get('name')), 'departure': dep, 'arrival': arr, 'status': status, 'status_text': status_text,
            'delay_minutes': d2 if d2 is not None else d1, 'aircraft': _text(aircraft.get('model')), 'legs': len(rows)}


def _side_avs(side):
    side = side if isinstance(side, dict) else {}
    zone = None
    try:
        zone = ZoneInfo(side['timezone']) if isinstance(side.get('timezone'), str) and side['timezone'] else None
    except Exception:
        zone = None
    sl, su, rl, _ = _times(side.get('scheduled'), side.get('estimated') or side.get('actual'), zone)
    if zone is None:        # no airport zone: the wall time cannot be trusted as local or UTC
        sl = su = rl = None
    delay = side.get('delay') if isinstance(side.get('delay'), (int, float)) and not isinstance(side.get('delay'), bool) else None
    return {'airport': {'iata': _text(side.get('iata'), 4), 'name': _text(side.get('airport')), 'city': None, 'timezone': _text(side.get('timezone'))},
            'scheduled_local': sl, 'scheduled_utc': su, 'revised_local': rl, 'terminal': _text(side.get('terminal'), 12), 'gate': _text(side.get('gate'), 12),
            'baggage_belt': _text(side.get('baggage'), 12)}, (round(delay) if delay is not None else None)


def normalise_avs(doc, flight, day):
    rows = doc.get('data') if isinstance(doc, dict) else None
    rows = [f for f in rows if isinstance(f, dict) and f.get('flight_date') == day] if isinstance(rows, list) else []     # the free plan may ignore flight_date
    if not rows:
        return None
    f = rows[0]
    dep, d1 = _side_avs(f.get('departure'))
    arr, d2 = _side_avs(f.get('arrival'))
    status, status_text = _status(f.get('flight_status'))
    airline = f.get('airline') if isinstance(f.get('airline'), dict) else {}
    aircraft = f.get('aircraft') if isinstance(f.get('aircraft'), dict) else {}
    return {'flight': flight, 'date': day, 'found': True, 'airline': _text(airline.get('name')), 'departure': dep, 'arrival': arr, 'status': status, 'status_text': status_text,
            'delay_minutes': d2 if d2 is not None else d1, 'aircraft': _text(aircraft.get('iata') or aircraft.get('icao')), 'legs': len(rows)}


class FlightSchedule:
    def __init__(self, opts, clock=time.time, opener=None):
        self.clock = clock
        self.opener = opener or urllib.request.build_opener(NoRedirect()).open
        self.adb_key = str(opts.get('aerodatabox_key') or '').strip()
        self.avs_key = str(opts.get('aviationstack_key') or '').strip()
        self.daily_cap = self._int(opts.get('flight_schedule_daily_cap'), 20, 1, 500)
        self.monthly_cap = self._int(opts.get('flight_schedule_monthly_cap'), 150, 1, 5000)
        self.lock = threading.Lock()
        self.cache = {}              # (flight, date) -> (fetched_at, answer dict or None for 'no data')
        self.calls = {'adb': [], 'avs': []}      # call times in the last 24 h (failed calls count)
        self.month = {'adb': ('', 0), 'avs': ('', 0)}
        self.blocked = {'adb': (0.0, ''), 'avs': (0.0, '')}    # until, notice

    @staticmethod
    def _int(v, default, lo, hi):
        try:
            return max(lo, min(hi, int(v)))
        except (TypeError, ValueError):
            return default

    def configured(self):
        return bool(self.adb_key or self.avs_key)

    def _ttl(self, day, now, empty):
        if empty:
            return TTL_EMPTY_S
        return TTL_DAY_S if day == datetime.fromtimestamp(now, LONDON).strftime('%Y-%m-%d') else TTL_S

    def _quota(self, prov, now):
        """True when a call may be made (and counts it); else False."""
        self.calls[prov] = [t for t in self.calls[prov] if t > now - 86400]
        ym = datetime.fromtimestamp(now, timezone.utc).strftime('%Y-%m')
        if self.month[prov][0] != ym:
            self.month[prov] = (ym, 0)
        cap_month = self.monthly_cap if prov == 'adb' else min(self.monthly_cap, AVS_MONTH_MAX)
        if len(self.calls[prov]) >= self.daily_cap or self.month[prov][1] >= cap_month:
            return False
        self.calls[prov].append(now)
        self.month[prov] = (ym, self.month[prov][1] + 1)
        return True

    def _open(self, req):
        with self.opener(req, timeout=20) as r:
            raw = r.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError('too big')
        return json.loads(raw) if raw.strip() else None

    def _fetch_adb(self, flight, day):
        req = urllib.request.Request(ADB_URL % (urllib.parse.quote(flight, safe=''), day), headers={
            'Accept': 'application/json', 'User-Agent': USER_AGENT, 'x-rapidapi-key': self.adb_key, 'x-rapidapi-host': ADB_HOST})
        try:
            return normalise_adb(self._open(req), flight, day)
        except urllib.error.HTTPError as e:
            if e.code in (204, 404):
                return None
            if e.code == 429:
                raise Unusable('AeroDataBox request limit reached.', 3600) from None
            if e.code in (401, 403):
                raise Unusable('AeroDataBox did not accept the key or plan.', 6 * 3600) from None
            raise Unusable('AeroDataBox could not be reached (HTTP %d).' % e.code, 300) from None
        except (OSError, ValueError):
            raise Unusable('AeroDataBox is unavailable.', 300) from None
        except (TypeError, AttributeError, KeyError):
            raise Unusable('AeroDataBox gave an unexpected answer.', 1800) from None

    def _fetch_avs(self, flight, day):
        query = urllib.parse.urlencode({'access_key': self.avs_key, 'flight_iata': flight, 'flight_date': day})
        req = urllib.request.Request(AVS_URL + '?' + query, headers={'Accept': 'application/json', 'User-Agent': USER_AGENT})
        try:
            doc = self._open(req)
        except urllib.error.HTTPError as e:
            try:
                doc = json.loads(e.read(65536)) if e.fp else None
            except Exception:
                doc = None
            if not (isinstance(doc, dict) and doc.get('error')):
                raise Unusable('Aviationstack could not be reached (HTTP %d).' % e.code, 300 if e.code != 429 else 3600) from None
        except (OSError, ValueError):
            raise Unusable('Aviationstack is unavailable.', 300) from None
        if isinstance(doc, dict) and doc.get('error'):
            err = doc['error'] if isinstance(doc['error'], dict) else {}
            code = str(err.get('code') or err.get('type') or '')
            if code in ('usage_limit_reached', 'rate_limit_reached', 'too_many_requests'):
                raise Unusable('Aviationstack request limit reached.', 6 * 3600)
            if code in ('function_access_restricted', 'https_access_restricted', 'missing_access_key', 'invalid_access_key', 'inactive_user'):
                raise Unusable('Aviationstack plan does not allow this request.', 24 * 3600)
            raise Unusable('Aviationstack could not answer.', 1800)
        try:
            return normalise_avs(doc, flight, day)
        except (TypeError, ValueError, KeyError):
            raise Unusable('Aviationstack gave an unexpected answer.', 1800) from None

    def lookup(self, flight, day, now):
        """-> answer dict. Raises LookupError when no provider could answer and nothing is kept."""
        if not self.configured():
            return {'flight': flight, 'date': day, 'configured': False, 'found': False, 'source': None, 'stale': False, 'cached': False, 'updated_at': None, 'notice': NOTE_NOT_CONFIGURED}
        key = (flight, day)
        with self.lock:
            hit = self.cache.get(key)
            if hit and now - hit[0] < self._ttl(day, now, hit[1] is None or not hit[1].get('found')):
                return self._serve(hit, flight, day, cached=True)
            notices, empty = [], False
            for prov, keyset, fetch, label in (('adb', self.adb_key, self._fetch_adb, 'AeroDataBox'), ('avs', self.avs_key, self._fetch_avs, 'Aviationstack')):
                if not keyset:
                    continue
                until, why = self.blocked[prov]
                if now < until:
                    notices.append(why)
                    continue
                if not self._quota(prov, now):
                    notices.append('The %s request limit set here is used up.' % label)
                    continue
                try:
                    ans = fetch(flight, day)
                except Unusable as u:
                    self.blocked[prov] = (now + u.wait, u.notice)
                    notices.append(u.notice)
                    continue
                if ans:
                    ans['source'] = 'aerodatabox' if prov == 'adb' else 'aviationstack'
                    self.cache[key] = (now, ans)
                    self._trim()
                    return self._serve(self.cache[key], flight, day, cached=False)
                empty = True
            if hit and hit[1]:
                return dict(self._serve(hit, flight, day, cached=True), stale=True, notice=' '.join(notices) + ' Showing the last answer.')
            if empty:      # at least one source answered and had nothing: remember that for a while (an unreachable one is not "nothing")
                self.cache[key] = (now, None)
                return dict(self._serve(self.cache[key], flight, day, cached=False), notice=' '.join(notices))
            raise LookupError('flight schedule unavailable: ' + ' '.join(notices))

    def _trim(self):
        if len(self.cache) > 300:
            for k in sorted(self.cache, key=lambda k: self.cache[k][0])[:100]:
                del self.cache[k]

    def _serve(self, hit, flight, day, cached):
        at, ans = hit
        if not ans:
            return {'flight': flight, 'date': day, 'configured': True, 'found': False, 'source': None, 'stale': False, 'cached': cached, 'updated_at': at, 'notice': '', 'note': NOTE_NOT_FOUND}
        return dict(ans, configured=True, stale=False, cached=cached, updated_at=at, notice='')


def get(fs, params, now):
    """Provider entry point -> dict. ValueError (bad flight or date) gives 400; LookupError lets the hub serve its last good answer."""
    flight = normalise_flight(params.get('flight') or params.get('callsign'))
    day = normalise_date(params.get('date'), now)
    return fs.lookup(flight, day, now)


def text(d):
    if not d.get('configured', True) or not d.get('found'):
        return '%s on %s: %s\n' % (d['flight'], d['date'], d.get('notice') or d.get('note') or '')
    dep, arr = d['departure'], d['arrival']

    def place(x):
        extra = ''.join(', %s %s' % (k, x[k]) for k in ('terminal', 'gate') if x.get(k))
        return '%s %s%s' % (x['airport']['iata'] or '?', x.get('revised_local') or x['scheduled_local'] or '?', extra)
    return '%s %s: %s -> %s, %s%s.\n' % (d['flight'], d['date'], place(dep), place(arr), d['status_text'], (', %+d min' % d['delay_minutes']) if d.get('delay_minutes') else '')

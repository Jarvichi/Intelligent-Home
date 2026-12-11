"""Met Office source inside ih_data (task 643): ih_data fetches the Met Office DataHub forecast itself instead of reading the Jobs sensors.
Fetch and build are ported from the Jobs metoffice job (same API, same maths), so the answer is the same. Modes (option `weather_direct`):
  off    (default) nothing is fetched; weather reads the Jobs sensors as before.
  shadow the old answer is served; the Met Office is also fetched here and compared with it. Results are kept (`/data/metoffice_shadow.json`).
  live   the direct answer is served only while the last MATCH_NEEDED comparisons matched; otherwise the old answer is served (fallback).
The key (`met_office_key`) is never logged, returned or cached. The API is called at most once per MIN_AGE_MIN."""
import json, os, time, urllib.parse, urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

MIN_AGE_MIN = 55
MATCH_NEEDED = 3        # live mode needs this many matching comparisons in a row
TEMP_TOL = 1.0         # degrees C: highs/lows within this count as the same
KEEP = 50              # comparisons kept
BASE = 'https://data.hub.api.metoffice.gov.uk/mo-blended-prob-forecast-feature-svc/2.0.0/collections/uk-spot-percentiles/instances/blended/position'
PARAMS = ['airTemperature1p5m', 'lweThicknessOfPrecipitationAmountSumPt01h', 'relativeHumidity1p5m', 'windSpeed10m',
          'windFromDirection10mMean', 'cloudAreaFraction', 'ultravioletIndex', 'weatherCodePt01h']
WC = {0: 'clear-night', 1: 'sunny', 2: 'partlycloudy', 3: 'partlycloudy', 5: 'fog', 6: 'fog', 7: 'cloudy', 8: 'cloudy',
      9: 'rainy', 10: 'rainy', 11: 'rainy', 12: 'rainy', 13: 'pouring', 14: 'pouring', 15: 'pouring', 16: 'snowy-rainy',
      17: 'snowy-rainy', 18: 'snowy-rainy', 19: 'hail', 20: 'hail', 21: 'hail', 22: 'snowy', 23: 'snowy', 24: 'snowy',
      25: 'snowy', 26: 'snowy', 27: 'snowy', 28: 'lightning-rainy', 29: 'lightning-rainy', 30: 'lightning-rainy'}
MODES = ('off', 'shadow', 'live')
DEFAULT_ZONE = 'zone.home'


def parse_raw(raw, now):
    """DataHub JSON -> {'fetched_at', 'series'} (ported from the Jobs job; values are laid out time-major, checked 22 Oct 2026)."""
    out = {'fetched_at': now, 'series': {}}
    for cv in raw['coverages']:
        name = list(cv['ranges'])[0]
        rg = cv['ranges'][name]
        ax = cv['domain']['axes']
        times, vals = ax['t']['values'], rg['values']
        if rg.get('axisNames', ['t'])[0] == 'percentiles':
            pc = ax['percentiles']['values']
            n, P = len(times), len(pc)
            out['series'][name] = {'t': times, 'pc': pc, 'v': [[vals[P * i + j] for i in range(n)] for j in range(P)]}
        else:
            out['series'][name] = {'t': times, 'pc': None, 'v': [vals]}
    return out


def _med(s, i):
    return s['v'][0][i] if s['pc'] is None else s['v'][s['pc'].index('50')][i]


def build(c, tz):
    """cache -> (hourly, daily) lists in Home Assistant forecast format (ported unchanged from the Jobs job)."""
    S = c['series']
    T = S['airTemperature1p5m']['t']
    pr = S['lweThicknessOfPrecipitationAmountSumPt01h']
    hourly = []
    for i, t in enumerate(T):
        dt = datetime.fromisoformat(t.replace('Z', '+00:00'))
        row = {'datetime': dt.isoformat()}

        def g(n, f=lambda x: x, nd=1):
            s = S.get(n)
            if not s or t not in s['t']:
                return None
            v = _med(s, s['t'].index(t))
            return None if v is None else round(f(v), nd)
        row['temperature'] = g('airTemperature1p5m', lambda k: k - 273.15)
        mm = g('lweThicknessOfPrecipitationAmountSumPt01h', lambda x: x * 1000, 2)
        row['precipitation'] = mm
        vs = [r[pr['t'].index(t)] for r in pr['v']] if t in pr['t'] else []
        row['precipitation_probability'] = round(100 * sum(1 for v in vs if v is not None and v * 1000 >= 0.1) / len(vs)) if vs else None
        code = g('weatherCodePt01h', lambda x: x, 0)
        row['condition'] = WC.get(int(code)) if code is not None else None
        if row['condition'] is None and mm is not None:
            row['condition'] = 'rainy' if mm >= 0.2 else 'cloudy'
        hourly.append(row)
    days = {}
    for h in hourly:
        d = datetime.fromisoformat(h['datetime']).astimezone(tz)
        days.setdefault(d.date(), []).append((d, h))
    daily = []
    for day, rows in sorted(days.items()):
        if len(rows) < 12 and daily:
            continue
        temps = [h['temperature'] for _, h in rows if h['temperature'] is not None]
        if not temps:
            continue
        conds = [h['condition'] for d, h in rows if 8 <= d.hour <= 20 and h['condition']] or [h['condition'] for _, h in rows if h['condition']]
        if not conds:
            continue
        wet = [c2 for c2 in conds if c2 not in ('sunny', 'clear-night', 'partlycloudy', 'cloudy', 'fog')]
        cond = Counter(wet).most_common(1)[0][0] if len(wet) * 4 >= len(conds) else Counter(conds).most_common(1)[0][0]
        daily.append({'datetime': datetime(day.year, day.month, day.day, 12, tzinfo=tz).isoformat(), 'condition': cond,
                      'temperature': max(temps), 'templow': min(temps), 'precipitation': round(sum(h['precipitation'] or 0 for _, h in rows), 1),
                      'precipitation_probability': max([h['precipitation_probability'] or 0 for _, h in rows])})
    return hourly, daily


def compare(old, new):
    """Two weather answers (build() dicts) -> {'match': bool, 'days': n, 'max_diff_c': x, 'condition_diffs': n}. Match = same days, highs and lows within TEMP_TOL."""
    od = {d['date']: d for d in (old or {}).get('days', [])}
    nd = {d['date']: d for d in (new or {}).get('days', [])}
    common = sorted(set(od) & set(nd))[:3]
    worst, cdiff = 0.0, 0
    for k in common:
        for f in ('high_c', 'low_c'):
            a, b = od[k].get(f), nd[k].get(f)
            if a is None or b is None:
                worst = 99.0
            else:
                worst = max(worst, abs(a - b))
        cdiff += od[k].get('condition') != nd[k].get('condition')
    return {'match': bool(common) and worst <= TEMP_TOL, 'days': len(common), 'max_diff_c': round(worst, 1), 'condition_diffs': cdiff}


class MetOffice:
    def __init__(self, opts, clock=time.time, opener=None, state_path=None, log=lambda *a: None):
        opts = opts or {}
        self.key = str(opts.get('met_office_key') or '').strip()
        mode = str(opts.get('weather_direct') or 'off').strip().lower()
        self.mode = mode if mode in MODES else 'off'
        self.zone = str(opts.get('zone_entity') or '').strip() or DEFAULT_ZONE
        try:
            self.tz = ZoneInfo(str(opts.get('timezone') or 'Europe/London'))
        except Exception:
            self.tz = ZoneInfo('Europe/London')
        self.clock, self.opener, self.path, self.log = clock, opener, state_path, log
        self.cache = None          # {'fetched_at', 'series'}
        self.history = []          # comparisons, newest last
        self._load()

    def enabled(self):
        return self.mode != 'off' and bool(self.key)

    def _load(self):
        try:
            with open(self.path) as f:
                d = json.load(f)
            self.cache, self.history = d.get('cache'), d.get('history') or []
        except Exception:
            pass

    def _save(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump({'cache': self.cache, 'history': self.history[-KEEP:]}, f)
            os.replace(tmp, self.path)
        except Exception as e:
            self.log('metoffice cache save failed (%s)' % type(e).__name__)

    def fetch(self, ha):
        z = ha.get('states/' + self.zone, 5)['attributes']
        url = BASE + '?coords=' + urllib.parse.quote('POINT(%s %s)' % (z['longitude'], z['latitude'])) + '&parameter-name=' + ','.join(PARAMS)
        req = urllib.request.Request(url, headers={'apikey': self.key, 'User-Agent': 'IntelligentHome-Data/0.14'})
        with (self.opener or urllib.request.urlopen)(req, timeout=60) as r:
            raw = json.load(r)
        return parse_raw(raw, self.clock())

    def refresh(self, ha):
        """Fetch if the cache is older than MIN_AGE_MIN. A failure keeps the old cache and never raises."""
        now = self.clock()
        if self.cache and now - self.cache['fetched_at'] < MIN_AGE_MIN * 60:
            return self.cache
        try:
            self.cache = self.fetch(ha)
            self._save()
        except Exception as e:
            self.log('metoffice fetch failed (%s)' % type(e).__name__)      # never the message: it could hold the url
        return self.cache

    def states(self, ha):
        """-> (best, met) in the same shape as the Jobs sensors, or (None, None) with no data."""
        c = self.refresh(ha)
        if not c:
            return None, None
        hourly, daily = build(c, self.tz)
        nowdt = datetime.fromtimestamp(self.clock(), timezone.utc)
        hourly = [h for h in hourly if datetime.fromisoformat(h['datetime']) > nowdt]
        today = nowdt.astimezone(self.tz).date()
        daily = [d for d in daily if datetime.fromisoformat(d['datetime']).date() >= today]
        fetched = datetime.fromtimestamp(c['fetched_at'], timezone.utc).isoformat()
        best = {'state': 'met_office', 'attributes': {'source': 'met_office', 'daily': daily[:3], 'hourly': hourly[:12]}}
        return best, {'attributes': {'fetched_at': fetched}}

    def record(self, old, new):
        r = compare(old, new)
        r['at'] = self.clock()
        self.history.append(r)
        self.history = self.history[-KEEP:]
        self._save()
        return r

    def matching(self):
        h = self.history[-MATCH_NEEDED:]
        return len(h) == MATCH_NEEDED and all(x['match'] for x in h)

    def status(self):
        """Numbers and words only (shown on the ingress page)."""
        h = self.history
        return {'mode': self.mode, 'key_set': bool(self.key), 'comparisons': len(h), 'matched': sum(1 for x in h if x['match']),
                'last': h[-1] if h else None, 'live_ok': self.mode == 'live' and self.matching()}

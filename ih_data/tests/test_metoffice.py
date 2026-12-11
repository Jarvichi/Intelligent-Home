"""ih_data Met Office source: parse/build with a fake DataHub reply, shadow compare, live fallback, rate limit, key never leaks. No network."""
import io, json, os, sys, tempfile, unittest
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
from providers import metoffice as M
from providers import weather as W

KEY = 'MO-SECRET-KEY-XYZ'
NOW = datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc).timestamp()
HOURS = 72
START = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)


def times():
    return [datetime.fromtimestamp(START.timestamp() + h * 3600, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') for h in range(HOURS)]


def cov(name, fn, pct=True):
    t = times()
    ax = {'t': {'values': t}}
    if pct:
        pc = ['10', '50', '90']
        ax['percentiles'] = {'values': pc}
        vals = [fn(i) * m for i in range(len(t)) for m in (0.9, 1.0, 1.1)]       # time-major, as the real API
        return {'domain': {'axes': ax}, 'ranges': {name: {'axisNames': ['percentiles', 't'], 'values': vals}}}
    return {'domain': {'axes': ax}, 'ranges': {name: {'axisNames': ['t'], 'values': [fn(i) for i in range(len(t))]}}}


def reply(offset=0.0, code=7):
    return {'coverages': [cov('airTemperature1p5m', lambda i: 273.15 + 5 + offset + (i % 24) / 4.0 - 0.0, pct=False),
                          cov('lweThicknessOfPrecipitationAmountSumPt01h', lambda i: 0.0, pct=True),
                          cov('weatherCodePt01h', lambda i: code, pct=False)]}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self, body=None, fail=False):
        self.body, self.fail, self.calls, self.headers = body or reply(), fail, 0, []

    def __call__(self, req, timeout=0):
        self.calls += 1
        self.headers.append(req.get_header('Apikey'))
        if self.fail:
            raise OSError('down ' + req.full_url)
        return Resp(json.dumps(self.body).encode())


class FakeHA:
    def get(self, path, timeout=30):
        if path == 'states/zone.home':
            return {'attributes': {'latitude': 51.0, 'longitude': -2.0}}
        raise OSError('404')

    def post(self, path, data=None, timeout=30):
        return {'service_response': {}}


class Clock:
    t = NOW
    def __call__(self): return self.t


def mk(mode='shadow', opener=None, clock=None, key=KEY, path=None):
    return M.MetOffice({'weather_direct': mode, 'met_office_key': key}, clock=clock or Clock(), opener=opener or Opener(), state_path=path)


class TBuild(unittest.TestCase):
    def test_parse_and_build(self):
        c = M.parse_raw(reply(), NOW)
        hourly, daily = M.build(c, M.ZoneInfo('Europe/London'))
        self.assertEqual(len(hourly), HOURS)
        self.assertEqual(hourly[0]['condition'], 'cloudy')          # code 7
        self.assertEqual(len(daily), 3)
        self.assertAlmostEqual(daily[0]['temperature'], 5 + 5.75, delta=0.1)
        self.assertAlmostEqual(daily[0]['templow'], 5.0, places=1)
        self.assertEqual(hourly[0]['precipitation_probability'], 0)

    def test_rain_code_is_wet_day(self):
        _, daily = M.build(M.parse_raw(reply(code=10), NOW), M.ZoneInfo('Europe/London'))
        self.assertEqual(daily[0]['condition'], 'rainy')


class TModes(unittest.TestCase):
    def old(self, offset=0.0):
        o = mk('shadow', Opener(reply(offset)))
        b, m = o.states(FakeHA())
        return W.build(b, m, [], None, NOW, 3)

    def test_off_never_fetches(self):
        op = Opener()
        o = mk('off', op)
        self.assertFalse(o.enabled())
        W.get(_OldHA(self.old()), {'days': 3}, NOW, mo=o)
        self.assertEqual(op.calls, 0)

    def test_no_key_never_fetches(self):
        op = Opener()
        o = mk('shadow', op, key='')
        self.assertFalse(o.enabled())

    def test_shadow_serves_old_and_records_match(self):
        op = Opener()
        o = mk('shadow', op)
        ha = _OldHA(self.old())
        s = W.get(ha, {'days': 3}, NOW, mo=o)
        self.assertEqual(s['source'], 'Met Office')
        self.assertEqual(len(o.history), 1)
        self.assertTrue(o.history[0]['match'])
        self.assertEqual(op.headers[0], KEY)

    def test_shadow_records_mismatch_and_serves_old(self):
        o = mk('shadow', Opener(reply(5.0)))
        old = self.old(0.0)
        ha = _OldHA(old)
        s = W.get(ha, {'days': 3}, NOW, mo=o)
        self.assertEqual(s['days'][0]['high_c'], old['days'][0]['high_c'])       # old answer served
        self.assertFalse(o.history[0]['match'])
        self.assertGreater(o.history[0]['max_diff_c'], 1.0)

    def test_live_falls_back_until_three_matches(self):
        o = mk('live', Opener(reply(5.0)))
        old = self.old(0.0)
        ha = _OldHA(old)
        for _ in range(4):
            s = W.get(ha, {'days': 3}, NOW, mo=o)
        self.assertEqual(s['days'][0]['high_c'], old['days'][0]['high_c'])
        self.assertFalse(o.status()['live_ok'])

    def test_live_serves_direct_after_matches(self):
        o = mk('live')
        ha = _OldHA(self.old())
        for _ in range(3):
            W.get(ha, {'days': 3}, NOW, mo=o)
        self.assertTrue(o.status()['live_ok'])

    def test_fetch_failure_keeps_old_answer_and_hides_key(self):
        logs = []
        o = M.MetOffice({'weather_direct': 'shadow', 'met_office_key': KEY}, clock=Clock(), opener=Opener(fail=True), log=logs.append)
        s = W.get(_OldHA(self.old()), {'days': 3}, NOW, mo=o)
        self.assertEqual(s['source'], 'Met Office')
        self.assertEqual(o.history, [])
        self.assertTrue(logs and all(KEY not in x for x in logs))

    def test_rate_limit_and_disk_cache(self):
        op = Opener()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'm.json')
            clk = Clock()
            o = mk('shadow', op, clk, path=p)
            o.states(FakeHA()); o.states(FakeHA())
            self.assertEqual(op.calls, 1)
            o2 = mk('shadow', op, clk, path=p)       # restart: cache read from disk, still no new call
            o2.states(FakeHA())
            self.assertEqual(op.calls, 1)
            self.assertNotIn(KEY, open(p).read())
            clk.t = NOW + 56 * 60
            o2.states(FakeHA())
            self.assertEqual(op.calls, 2)

    def test_bad_mode_is_off(self):
        self.assertEqual(M.MetOffice({'weather_direct': 'banana', 'met_office_key': KEY}).mode, 'off')


class _OldHA:
    """Plays the Jobs sensors from an already built answer: returns the same days as sensor.weather_forecast_best."""
    def __init__(self, old):
        self.old = old

    def get(self, path, timeout=30):
        e = path.split('/', 1)[1]
        if e == W.BEST:
            return {'state': 'met_office', 'attributes': {'source': 'met_office', 'hourly': [], 'daily': [
                {'datetime': d['date'] + 'T12:00:00+00:00', 'condition': next(k for k, v in W.CONDITIONS.items() if v == d['condition']),
                 'temperature': d['high_c'], 'templow': d['low_c'], 'precipitation_probability': d['rain_chance_pct'], 'precipitation': d['rain_mm']}
                for d in self.old['days']]}}
        if e == W.MET:
            return {'attributes': {'fetched_at': datetime.fromtimestamp(NOW - 600, timezone.utc).isoformat()}}
        if e == 'weather.forecast_home':
            return {'state': 'cloudy', 'attributes': {'temperature': 7.5}}
        if e == 'zone.home':
            return {'attributes': {'latitude': 51.0, 'longitude': -2.0}}
        raise OSError('404')

    def post(self, path, data=None, timeout=30):
        return {'service_response': {}}


if __name__ == '__main__':
    unittest.main()

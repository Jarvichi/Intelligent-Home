"""ih_data flight_schedule topic: validation, AeroDataBox/Aviationstack parsing, fallback, cache, quota, stale, not configured. No network."""
import io, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
from providers import flight_schedule as F
from ihlib import db as ihdb

NOW = 1_796_660_000.0       # 2026-12-07
TOK = 'client-token-0123456789'
DAY = '2027-01-20'
ADB = [{'number': 'BA 2037', 'status': 'Expected', 'airline': {'name': 'British Airways'}, 'aircraft': {'model': 'Airbus A320'},
        'departure': {'airport': {'iata': 'LHR', 'name': 'London Heathrow', 'municipalityName': 'London', 'timeZone': 'Europe/London'},
                      'scheduledTime': {'utc': '2027-01-20 09:00Z', 'local': '2027-01-20 09:00+00:00'}, 'terminal': '5', 'quality': ['Basic']},
        'arrival': {'airport': {'iata': 'AGP', 'name': 'Malaga', 'municipalityName': 'Malaga', 'timeZone': 'Europe/Madrid'},
                    'scheduledTime': {'utc': '2027-01-20 12:10Z', 'local': '2027-01-20 13:10+01:00'},
                    'revisedTime': {'utc': '2027-01-20 12:35Z', 'local': '2027-01-20 13:35+01:00'}, 'terminal': '2', 'gate': 'B4'}}]
AVS = {'data': [{'flight_date': DAY, 'flight_status': 'scheduled', 'airline': {'name': 'British Airways'}, 'aircraft': {'iata': 'A320'},
                 'departure': {'airport': 'Heathrow', 'timezone': 'Europe/London', 'iata': 'LHR', 'terminal': '5', 'gate': None, 'delay': 10,
                               'scheduled': '2027-01-20T09:00:00+00:00', 'estimated': '2027-01-20T09:10:00+00:00'},
                 'arrival': {'airport': 'Malaga', 'timezone': 'Europe/Madrid', 'iata': 'AGP', 'terminal': '2', 'delay': None, 'scheduled': '2027-01-20T13:10:00+00:00'}},
                {'flight_date': '2027-01-19', 'flight_status': 'landed', 'departure': {}, 'arrival': {}}]}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Opener:
    def __init__(self): self.reqs, self.adb, self.avs = [], ADB, AVS
    def __call__(self, req, timeout=0):
        self.reqs.append(req)
        host = req.full_url.split('/')[2]
        r = self.adb if 'aerodatabox' in host else self.avs
        if isinstance(r, int):
            raise urllib.error.HTTPError(req.full_url, r, 'x', {}, io.BytesIO(b'{}'))
        if isinstance(r, Exception): raise r
        return Resp(json.dumps(r).encode())
    def n(self, host): return len([q for q in self.reqs if host in q.full_url])


class T(unittest.TestCase):
    def make(self, opts=None):
        self.t, self.op = [NOW], Opener()
        d = tempfile.mkdtemp()
        o = dict({'clients': ['t:' + TOK], 'aerodatabox_key': 'adbkey-secret', 'aviationstack_key': 'avskey-secret'}, **(opts or {}))
        return H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), None, o, clock=lambda: self.t[0], flight_schedule_opener=self.op)

    def ask(self, h, flight='BA2037', day=DAY):
        return h.get('flight_schedule', {'flight': flight, 'date': day}, 't')

    def test_validation(self):
        h = self.make()
        for f, d in (('', DAY), ('AB', DAY), ('BA2037/x', DAY), ('BA2037?a=1', DAY), ('http://x', DAY), ('BA2037', ''), ('BA2037', '2027-02-30'), ('BA2037', '2027-1-2'),
                     ('BA2037', '2020-01-01'), ('BA2037', '2031-01-01'), ('BA2037', DAY + 'T1')):
            st, b = self.ask(h, f, d)
            self.assertEqual(st, 400, (f, d))
        self.assertEqual(self.op.reqs, [])

    def test_adb_normalised_and_headers(self):
        h = self.make()
        st, b = self.ask(h, 'ba 2037')
        d = b['data']
        self.assertEqual((st, d['found'], d['source'], d['flight'], d['date'], d['airline'], d['aircraft']), (200, True, 'aerodatabox', 'BA2037', DAY, 'British Airways', 'Airbus A320'))
        self.assertEqual((d['departure']['airport']['iata'], d['departure']['scheduled_local'], d['departure']['terminal'], d['departure']['gate']), ('LHR', '2027-01-20T09:00+00:00', '5', None))
        self.assertEqual((d['arrival']['scheduled_local'], d['arrival']['scheduled_utc'], d['arrival']['revised_local'], d['arrival']['gate']), ('2027-01-20T13:10+01:00', '2027-01-20T12:10Z', '2027-01-20T13:35+01:00', 'B4'))
        self.assertEqual((d['delay_minutes'], d['status'], d['status_text'], d['stale'], d['cached'], d['updated_at']), (25, 'expected', 'Expected', False, False, NOW))
        q = self.op.reqs[0]
        self.assertEqual(q.full_url, 'https://aerodatabox.p.rapidapi.com/flights/number/BA2037/' + DAY)
        self.assertEqual((q.get_header('X-rapidapi-key'), q.get_header('X-rapidapi-host')), ('adbkey-secret', 'aerodatabox.p.rapidapi.com'))
        self.assertNotIn('adbkey-secret', json.dumps(b)); self.assertNotIn('avskey-secret', json.dumps(b))
        self.assertEqual(self.op.n('aviationstack'), 0)

    def test_cache_6h_then_refetch_and_day_ttl(self):
        h = self.make()
        self.ask(h); self.t[0] += 120
        st, b = self.ask(h); self.assertEqual(self.op.n('aerodatabox'), 1)
        self.t[0] += 3600; h._cache.clear()
        self.assertTrue(self.ask(h)[1]['data']['cached']); self.assertEqual(self.op.n('aerodatabox'), 1)
        self.t[0] += 6 * 3600; h._cache.clear(); self.ask(h); self.assertEqual(self.op.n('aerodatabox'), 2)
        # on the flight day itself the answer is only kept 1 h
        self.t[0] = 1_800_000_000.0 + 0; day = __import__('datetime').datetime.fromtimestamp(self.t[0], __import__('datetime').timezone.utc).strftime('%Y-%m-%d')
        self.ask(h, 'BA2037', day); self.t[0] += 3601; h._cache.clear(); self.ask(h, 'BA2037', day); self.assertEqual(self.op.n('aerodatabox'), 4)

    def test_fallback_to_aviationstack_on_failure_and_on_empty(self):
        for adb in (500, OSError('down'), [], 429, 403):
            h = self.make(); self.op.adb = adb
            d = self.ask(h)[1]['data']
            self.assertEqual((d['found'], d['source']), (True, 'aviationstack'), adb)
            self.assertEqual((d['departure']['scheduled_local'], d['departure']['revised_local'], d['delay_minutes'], d['arrival']['scheduled_utc'], d['aircraft']), ('2027-01-20T09:00+00:00', '2027-01-20T09:10+00:00', 10, '2027-01-20T12:10Z', 'A320'), adb)
            self.assertEqual(d['arrival']['scheduled_local'], '2027-01-20T13:10+01:00')
            self.assertIn('avskey', self.op.reqs[-1].full_url)

    def test_aviationstack_plan_error_is_unusable_and_remembered(self):
        h = self.make(); self.op.adb = 500; self.op.avs = {'error': {'code': 'function_access_restricted', 'message': 'x'}}
        st, b = self.ask(h); self.assertEqual(st, 503)
        self.t[0] += 60; h._cache.clear()
        self.assertEqual(self.ask(h)[0], 503); self.assertEqual(self.op.n('aviationstack'), 1)     # not asked again for a day

    def test_aviationstack_wrong_date_is_no_data(self):
        h = self.make(); self.op.adb = []; 
        st, b = self.ask(h, 'BA2037', '2027-01-21')
        self.assertEqual((st, b['data']['found']), (200, False)); self.assertIn('note', b['data'])

    def test_no_data_cached_3h(self):
        h = self.make(); self.op.adb = []; self.op.avs = {'data': []}
        self.assertFalse(self.ask(h)[1]['data']['found']); self.t[0] += 3000; h._cache.clear(); self.ask(h)
        self.assertEqual(self.op.n('aerodatabox'), 1)

    def test_not_configured(self):
        h = self.make({'aerodatabox_key': '', 'aviationstack_key': ''})
        st, b = self.ask(h)
        self.assertEqual((st, b['data']['configured'], b['data']['found']), (200, False, False)); self.assertIn('not set up', b['data']['notice']); self.assertEqual(self.op.reqs, [])

    def test_only_aviationstack_key(self):
        h = self.make({'aerodatabox_key': ''}); self.assertEqual(self.ask(h)[1]['data']['source'], 'aviationstack'); self.assertEqual(self.op.n('aerodatabox'), 0)

    def test_429_serves_stale_cache_with_notice(self):
        h = self.make(); self.ask(h)
        self.t[0] += 7 * 3600; h._cache.clear(); self.op.adb = 429; self.op.avs = 500
        st, b = self.ask(h); d = b['data']
        self.assertEqual((st, d['found'], d['stale'], d['source']), (200, True, True, 'aerodatabox')); self.assertIn('limit', d['notice']); self.assertTrue(b['stale'])

    def test_daily_cap_and_monthly_cap(self):
        h = self.make({'flight_schedule_daily_cap': 2, 'aviationstack_key': ''})
        for n in range(4): self.ask(h, 'BA20%d' % (30 + n))
        self.assertEqual(self.op.n('aerodatabox'), 2)
        st, b = self.ask(h, 'BA2099'); self.assertEqual(st, 503)
        self.t[0] += 86401; h._cache.clear(); self.assertEqual(self.ask(h, 'BA2099')[0], 200)
        h = self.make({'flight_schedule_monthly_cap': 1, 'aviationstack_key': ''}); self.ask(h, 'BA2031'); self.t[0] += 90000; self.assertEqual(self.ask(h, 'BA2032')[0], 503)

    def test_ssrf_and_hosts_fixed(self):
        h = self.make(); self.ask(h)
        for q in self.op.reqs: self.assertTrue(q.full_url.startswith(('https://aerodatabox.p.rapidapi.com/', 'http://api.aviationstack.com/')))

    def test_text(self):
        h = self.make(); self.ask(h)
        st, b = self.ask(h); t = h.text('flight_schedule', b); self.assertIn('LHR', t); self.assertIn('terminal', t)

    def test_bad_adb_shapes_do_not_crash(self):
        for adb in ({'x': 1}, [None, 3], [{'departure': 'x', 'arrival': []}], [{'status': 7, 'departure': {'scheduledTime': {'local': 'junk'}}}]):
            h = self.make(); self.op.adb = adb; self.op.avs = {'data': []}
            self.assertEqual(self.ask(h)[0], 200)


if __name__ == '__main__':
    unittest.main()

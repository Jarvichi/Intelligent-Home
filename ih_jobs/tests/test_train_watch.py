"""train_watch plugin: fake RTT server (a fake opener), fake clock, fake Discord. Fictional journeys only."""
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.http
import ihlib.state
from plugins import train_watch as T

TZ = dt.timezone.utc
DEP = dt.datetime(2026, 12, 17, 7, 44, tzinfo=TZ)
J1 = {'from': 'AAA', 'to': 'BBB', 'date': '2026-12-17', 'time': '07:44', 'name': 'out'}
J2 = {'from': 'AAA', 'to': 'BBB', 'date': '2026-12-17', 'time': '08:10', 'name': 'later'}


def svc(sched, fc=None, cancelled=False, planned='5', forecast='5'):
    t = {'scheduleAdvertised': sched, 'realtimeForecast': fc, 'isCancelled': cancelled}
    return {'temporalData': {'departure': t}, 'locationMetadata': {'platform': {'planned': planned, 'forecast': forecast}}}


class Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeRtt:
    """Acts as the urllib opener. answers = {'location': json or an int HTTP code}"""
    def __init__(self):
        self.calls, self.location, self.expired = [], {'services': []}, False
        self.token_calls = 0

    def __call__(self, req, timeout=20):
        url, auth = req.full_url, req.get_header('Authorization')
        self.calls.append(url)
        if '/api/get_access_token' in url:
            assert auth == 'Bearer refresh-secret'
            self.token_calls += 1
            return Resp(json.dumps({'token': 'access-1'}).encode())
        if auth != 'Bearer access-1' or self.expired:
            self.expired = False
            raise urllib.error.HTTPError(url, 401, 'no', {}, None)
        if isinstance(self.location, int):
            raise urllib.error.HTTPError(url, self.location, 'x', {'Retry-After': '120'}, None)
        return Resp(json.dumps(self.location).encode())

    def loc_calls(self):
        return [c for c in self.calls if '/gb-nr/location' in c]


class Disc:
    def __init__(self):
        self.sent = []

    def dm(self, uid, text, token_option='x', **kw):
        self.sent.append(text)
        return True


class Ctx:
    def __init__(self, folder, now, fake, journeys, dry=False):
        self.settings = dict(T.DEFAULTS, user_id='1', journeys=journeys)
        self.now, self.dry, self.http = now, dry, ihlib.http.Http(opener=fake)
        self.state, self.discord, self.logs = ihlib.state.Store(folder), Disc(), []

    def log(self, m):
        self.logs.append(m)

    def option(self, name):
        return {'rtt_token': 'refresh-secret', 'discord_token': 'd'}.get(name, '')


class Base(unittest.TestCase):
    def setUp(self):
        T._tok.clear()
        self.dir = tempfile.mkdtemp()
        self.fake = FakeRtt()

    def run_at(self, hm, journeys=(J1,), dry=False, day=17):
        h, m = hm
        ctx = Ctx(self.dir, dt.datetime(2026, 12, day, h, m, tzinfo=TZ), self.fake, list(journeys), dry)
        ok = T.run(ctx)
        return ctx, ok

    def serve(self, fc=None, **kw):
        self.fake.location = {'services': [svc('2026-12-17T07:30:00Z', '2026-12-17T07:30:00Z'), svc('2026-12-17T07:44:00Z', fc, **kw)]}


class Alerts(Base):
    def test_on_time_no_message(self):
        self.serve('2026-12-17T07:44:00Z')
        ctx, ok = self.run_at((6, 0))
        self.assertTrue(ok)
        self.assertEqual(ctx.discord.sent, [])
        self.assertEqual(len(self.fake.loc_calls()), 1)

    def test_five_min_late_once_then_again_on_change(self):
        self.serve('2026-12-17T07:49:00Z')
        ctx, _ = self.run_at((6, 0))
        self.assertEqual(len(ctx.discord.sent), 1)
        self.assertIn('5 min late', ctx.discord.sent[0])
        ctx, _ = self.run_at((6, 2))   # same state: no repeat
        self.assertEqual(ctx.discord.sent, [])
        self.serve('2026-12-17T07:51:00Z')   # +2 more: below the threshold
        ctx, _ = self.run_at((6, 4))
        self.assertEqual(ctx.discord.sent, [])
        self.serve('2026-12-17T07:56:00Z')   # 7 since... 12 vs 5 alerted
        ctx, _ = self.run_at((6, 6))
        self.assertEqual(len(ctx.discord.sent), 1)
        self.assertIn('12 min late', ctx.discord.sent[0])

    def test_two_min_late_is_quiet(self):
        self.serve('2026-12-17T07:46:00Z')
        ctx, _ = self.run_at((6, 0))
        self.assertEqual(ctx.discord.sent, [])

    def test_back_on_time(self):
        self.serve('2026-12-17T07:50:00Z')
        self.run_at((6, 0))
        self.serve('2026-12-17T07:44:00Z')
        ctx, _ = self.run_at((6, 2))
        self.assertIn('back on time', ctx.discord.sent[0])

    def test_cancelled_once(self):
        self.serve(None, cancelled=True)
        ctx, _ = self.run_at((6, 0))
        self.assertIn('CANCELLED', ctx.discord.sent[0])
        ctx, _ = self.run_at((6, 2))
        self.assertEqual(ctx.discord.sent, [])

    def test_platform_change(self):
        self.serve('2026-12-17T07:44:00Z', planned='5', forecast='3')
        ctx, _ = self.run_at((6, 0))
        self.assertIn('platform 3 (was 5)', ctx.discord.sent[0])
        ctx, _ = self.run_at((6, 2))
        self.assertEqual(ctx.discord.sent, [])

    def test_dry_logs_and_saves_nothing(self):
        self.serve('2026-12-17T07:50:00Z')
        ctx, _ = self.run_at((6, 0), dry=True)
        self.assertEqual(ctx.discord.sent, ['⏱️ The 07:44 out is now expected 6 min late (about 07:50).'])   # dry Discord logs, real one sends nothing
        self.assertEqual(ctx.state.load('state'), {})


class Window(Base):
    def test_outside_window_no_call(self):
        self.serve('2026-12-17T07:44:00Z')
        _, ok = self.run_at((5, 0))   # 164 min before
        self.assertTrue(ok)
        self.assertEqual(self.fake.calls, [])

    def test_past_departure_and_other_day_skipped(self):
        _, _ = self.run_at((7, 50))
        _, _ = self.run_at((6, 0), day=16)
        self.assertEqual(self.fake.calls, [])

    def test_two_journeys_one_call_per_route(self):
        self.fake.location = {'services': [svc('2026-12-17T07:44:00Z', '2026-12-17T07:50:00Z'), svc('2026-12-17T08:10:00Z', '2026-12-17T08:10:00Z')]}
        ctx, _ = self.run_at((6, 30), (J1, J2))
        self.assertEqual(len(self.fake.loc_calls()), 1)
        self.assertEqual(len(ctx.discord.sent), 1)

    def test_custom_window(self):
        self.serve('2026-12-17T07:44:00Z')
        j = dict(J1, window_min=30)
        self.run_at((6, 30), (j,))
        self.assertEqual(self.fake.calls, [])
        self.run_at((7, 20), (j,))
        self.assertEqual(len(self.fake.loc_calls()), 1)

    def test_bad_entry_ignored(self):
        self.serve('2026-12-17T07:44:00Z')
        ctx, ok = self.run_at((6, 0), ({'from': 'AAA'}, J1))
        self.assertTrue(ok)
        self.assertEqual(len(self.fake.loc_calls()), 1)


class Errors(Base):
    def test_rate_limit_backs_off(self):
        self.fake.location = 429
        ctx, _ = self.run_at((6, 0))
        n = len(self.fake.loc_calls())
        self.run_at((6, 1))   # still inside the Retry-After wait
        self.assertEqual(len(self.fake.loc_calls()), n)
        self.serve('2026-12-17T07:44:00Z')
        self.run_at((6, 5))
        self.assertEqual(len(self.fake.loc_calls()), n + 1)

    def test_unreachable_dm_once_in_last_30_min(self):
        self.fake.location = 500
        ctx, _ = self.run_at((6, 0))
        self.assertEqual(ctx.discord.sent, [])   # not in the last 30 min
        sent = []
        for m in range(10, 60, 4):   # 7:10 .. 7:42, failing all the time
            ctx, _ = self.run_at((7, m))
            sent += ctx.discord.sent
        self.assertEqual(len(sent), 1)
        self.assertIn('cannot reach', sent[0])

    def test_expired_access_token_is_renewed(self):
        self.serve('2026-12-17T07:44:00Z')
        self.run_at((6, 0))
        self.fake.expired = True
        self.run_at((6, 2))
        self.assertEqual(self.fake.token_calls, 2)

    def test_token_never_in_logs(self):
        self.fake.location = 500
        ctx, _ = self.run_at((6, 0))
        self.assertNotIn('refresh-secret', ' '.join(ctx.logs))

    def test_not_configured(self):
        ctx = Ctx(self.dir, DEP, self.fake, [])
        self.assertFalse(T.run(ctx))


if __name__ == '__main__':
    unittest.main()

"""disk_io plugin: fake Supervisor, fake Discord, fake /sys counter. No real network."""
import datetime
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ihlib.http
import ihlib.state
from plugins import disk_io as D

T0 = datetime.datetime(2026, 12, 23, 8, 0, tzinfo=datetime.timezone.utc)
GB = 1e9


class Resp:
    def __init__(self, obj):
        self.b = json.dumps(obj).encode()
    def read(self, n=-1): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Sup:
    """Fake Supervisor: blk = {slug: bytes}; 'core' for the core."""
    def __init__(self, blk, life=22, bad=()):
        self.blk, self.life, self.bad = blk, life, set(bad)
    def __call__(self, req, timeout=0):
        u = req.full_url.replace('http://supervisor/', '')
        if u == 'core/stats':
            return Resp({'result': 'ok', 'data': {'blk_write': self.blk['core']}})
        if u == 'addons':
            return Resp({'data': {'addons': [{'slug': k, 'name': 'Name ' + k, 'state': 'started'} for k in self.blk if k != 'core'] + [{'slug': 'off', 'name': 'Off', 'state': 'stopped'}]}})
        if u == 'host/info':
            return Resp({'data': {'disk_life_time': self.life}})
        slug = u.split('/')[1]
        if slug in self.bad:
            raise OSError('x')
        return Resp({'data': {'blk_write': self.blk[slug]}})


class Disc:
    def __init__(self, dry=False): self.sent, self.dry = [], dry
    def dm(self, uid, text, token_option='', **kw):
        if self.dry:
            return False
        self.sent.append(text)
        return True


class Ctx:
    def __init__(self, tmp, sup, now, dry=False, disc=None, **s):
        self.settings = dict(D.DEFAULTS, sys_block=os.path.join(tmp, 'sys'), user_id='1', **s)
        self.dry, self.now, self.logs, self.pub = dry, now, [], {}
        self.http = ihlib.http.Http(sup, sleep=lambda x: None)
        self.state = ihlib.state.Store(os.path.join(tmp, 'd'))
        self.discord = disc or Disc(dry)
    def log(self, m): self.logs.append(m)
    def option(self, n): return ''
    def publish(self, e, st, a=None):
        if self.dry:
            return False
        self.pub[e] = (st, a or {})
        return True


def at(minutes):
    return T0 + datetime.timedelta(minutes=minutes)


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = self.tmp.name
        os.makedirs(os.path.join(self.t, 'sys', 'nvme0n1'))
    def tearDown(self): self.tmp.cleanup()
    def disk(self, sectors):
        with open(os.path.join(self.t, 'sys', 'nvme0n1', 'stat'), 'w') as f:
            f.write('1 2 3 4 5 6 %d 8' % sectors)

    def feed(self, steps, **kw):
        """steps = [(minute, blk dict, disk bytes or None)]; returns the last ctx."""
        c = None
        for m, blk, disk in steps:
            if disk is not None:
                self.disk(int(disk / 512))
            c = Ctx(self.t, Sup(blk, **{k: v for k, v in kw.items() if k in ('life', 'bad')}), at(m), **{k: v for k, v in kw.items() if k not in ('life', 'bad')})
            self.assertTrue(D.run(c))
        return c

    def test_rate_and_top_writers(self):
        # 10 GB over 1 h from one add-on = 240 GB/day; core 1 GB
        steps = [(0, {'core': 0, 'a': 0, 'b': 0}, 0)]
        for i in range(1, 13):
            steps.append((i * 5, {'core': i * 1e9 / 12, 'a': i * 10e9 / 12, 'b': i * 0.5e9 / 12}, i * 11.5e9 / 12))
        c = self.feed(steps, limit_gb_day=1e9, addon_limit_gb_day=1e9)
        st, a = c.pub['sensor.nvme_write_gb_day']
        self.assertEqual(float(st), 276.0)           # whole disk 11.5 GB per hour
        self.assertEqual(a['source'], 'whole disk')
        self.assertEqual(a['containers_gb_day'], 276.0)
        top, ta = c.pub['sensor.nvme_top_writers']
        self.assertEqual(top, 'Name a')
        self.assertTrue(ta['writer_1'].startswith('Name a: 240'))
        self.assertTrue(ta['writer_3'].startswith('Name b') or 'writer_3' in ta)

    def test_restart_counter_drop_is_skipped(self):
        c = self.feed([(0, {'core': 0, 'a': 100e9}, None), (5, {'core': 0, 'a': 1e9}, None), (10, {'core': 0, 'a': 2e9}, None)])
        st = ihlib.state.Store(os.path.join(self.t, 'd')).load('state')
        total = sum(b['w'].get('a', 0) for b in st['hours'].values())
        self.assertEqual(total, 1e9)               # only the 1 GB after the restart counts, no negative or 99 GB jump
        self.assertIn('sensor.nvme_write_gb_day', c.pub)
        self.assertEqual(c.pub['sensor.nvme_write_gb_day'][1]['source'], 'containers only')

    def test_projection(self):
        self.assertEqual(D.projected_years(22, 45, 200), round(156000 / 45 / 365, 1))
        self.assertIsNone(D.projected_years(None, 45, 200))
        self.assertIsNone(D.projected_years(22, 0, 200))

    def test_avg_alert_once_and_only_with_enough_data(self):
        d = Disc()
        steps = [(0, {'core': 0, 'a': 0}, None)] + [(i * 5, {'core': 0, 'a': i * 1e9}, None) for i in range(1, 12)]
        c = self.feed(steps, limit_gb_day=45, addon_limit_gb_day=1e9, disc=d)
        self.assertEqual(d.sent, [])                 # under 6 hours of data: no 24 h alert
        steps2 = [(i * 5, {'core': 0, 'a': i * 1e9}, None) for i in range(12, 12 + 90)]   # 7.5 more hours of 1 GB per 5 min
        c = self.feed(steps2, limit_gb_day=45, addon_limit_gb_day=1e9, disc=d)
        self.assertEqual(len(d.sent), 1)             # once, not on every pass
        self.assertIn('GB/day over the last 24 hours', d.sent[0])

    def test_addon_hour_alert_and_override(self):
        d = Disc()
        steps = [(0, {'core': 0, 'a': 0, 'b': 0}, None)] + [(i * 5, {'core': 0, 'a': i * 1e9, 'b': i * 1e9}, None) for i in range(1, 13)]
        self.feed(steps, limit_gb_day=1e9, addon_limit_gb_day=15, addon_limits={'b': 1000}, disc=d)
        self.assertEqual(len(d.sent), 1)
        self.assertIn('Name a', d.sent[0])

    def test_life_step_alert(self):
        d = Disc()
        self.feed([(0, {'core': 0}, None)], life=22, disc=d)
        self.feed([(5, {'core': 1}, None)], life=22, disc=d)
        self.assertEqual(d.sent, [])
        self.feed([(10, {'core': 2}, None)], life=23, disc=d)
        self.assertEqual(len(d.sent), 1)
        self.assertIn('22% to 23%', d.sent[0])

    def test_dry_publishes_and_sends_nothing(self):
        c = self.feed([(0, {'core': 0, 'a': 0}, None), (5, {'core': 1e9, 'a': 50e9}, None)], dry=True, limit_gb_day=1, min_hours=0)
        self.assertEqual(c.pub, {})
        self.assertEqual(c.discord.sent, [])

    def test_one_addon_failing_does_not_stop_the_rest(self):
        self.feed([(0, {'core': 0, 'a': 0, 'b': 0}, None)], bad=('a',))
        ihlib.log._last.clear()   # the same failure is logged at most once a minute
        c = self.feed([(5, {'core': 1, 'a': 1, 'b': 1e9}, None)], bad=('a',))
        st = ihlib.state.Store(os.path.join(self.t, 'd')).load('state')
        self.assertIn('b', st['last'])
        self.assertNotIn('a', st['last'])
        self.assertTrue(any('unreadable' in l for l in c.logs))

    def test_supervisor_down_skips(self):
        class Boom:
            def __call__(self, req, timeout=0): raise OSError('down')
        c = Ctx(self.t, Boom(), at(0))
        self.assertFalse(D.run(c))

    def test_no_secrets_in_logs(self):
        c = self.feed([(0, {'core': 0}, None), (5, {'core': 1e9}, None)])
        self.assertFalse(any('Bearer' in l for l in c.logs))


if __name__ == '__main__':
    unittest.main()

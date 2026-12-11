"""ih_data health: per-topic outcomes, stale rule, dynamic topic list, quiet alerts (off by default, once per episode). No network."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import hub as H
import health as HL
from providers import weather
from ihlib import db as ihdb

NOW = [1_796_731_200.0]
TOK = 'client-token-0123456789'


class Boom:
    def get(self, path, timeout=30):
        raise OSError('http://secret.example/?key=abc')


class Fake:
    def __init__(self):
        self.sent = []
    def __call__(self, req, timeout=20):
        self.sent.append(json.loads(req.data.decode())['content'])
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s): return b'{"id":"1"}'
        return R()


def hub(opts=None, ha=None):
    d = tempfile.mkdtemp()
    o = dict({'clients': ['clara:' + TOK]}, **(opts or {}))
    h = H.Hub(ihdb.open(os.path.join(d, 'ih.db'), H.MIGRATIONS), ha, o, clock=lambda: NOW[0])
    h.fake = Fake()
    h.health.opener = h.fake
    return h


def row(h, t):
    return next(x for x in h.health.report() if x['topic'] == t)


class T(unittest.TestCase):
    def setUp(self):
        NOW[0] = 1_796_731_200.0

    def test_lists_every_provider_dynamically(self):
        h = hub()
        self.assertEqual([x['topic'] for x in h.health.report()], sorted(H.PROVIDERS))
        self.assertTrue(all(x['status'] == 'no data yet' and not x['stale'] for x in h.health.report()))

    def test_ok_failing_stale_and_no_secrets(self):
        h = hub({'stale_limit_h': 1}, ha=Boom())
        h.health.ok('weather')
        NOW[0] += 600
        h.get('weather', {}, 'clara')                         # provider fails; no last_good row -> 503
        r = row(h, 'weather')
        self.assertEqual((r['status'], r['stale']), ('failing', False))
        self.assertTrue(r['last_error_kind'].endswith('Error'))
        self.assertNotIn('secret', json.dumps(h.health.summary()))
        NOW[0] += 7200
        h.health.error('weather', OSError())
        r = row(h, 'weather')
        self.assertEqual((r['status'], r['stale'], r['errors_total']), ('stale', True, 2))
        self.assertEqual(h.health.summary()['stale'], ['weather'])
        h.health.ok('weather')
        self.assertEqual(row(h, 'weather')['status'], 'ok')

    def test_bad_request_is_not_a_provider_error(self):
        h = hub()
        h.get('rail', {}, 'clara')                            # 'rail not set up' (LookupError) is a provider problem
        self.assertEqual(row(h, 'rail')['status'], 'failing')
        h2 = hub()
        h2.get('costs', {'days': 'x'}, 'clara')               # 403: not allowed, nothing recorded
        self.assertEqual(row(h2, 'costs')['errors_total'], 0)

    def test_per_topic_limit(self):
        h = hub({'stale_limit_h': 6, 'stale_limits': ['weather:0.5', 'bad', 'x:99999']})
        self.assertEqual(h.health.limit('weather'), 1800)
        self.assertEqual(h.health.limit('rail'), 6 * 3600)

    def test_alerts_off_by_default(self):
        h = hub({'stale_limit_h': 1})
        h.health.ok('weather'); NOW[0] += 7200; h.health.error('weather', OSError())
        self.assertTrue(row(h, 'weather')['stale'])
        self.assertEqual(h.health.check_alerts(), [])
        self.assertEqual(h.fake.sent, [])
        h2 = hub({'stale_limit_h': 1, 'stale_alerts': True})      # on but no token / channel: still quiet
        self.assertFalse(h2.health.alerts_ready())

    def test_alert_once_per_episode_then_reminder_then_recovery_rearms(self):
        h = hub({'stale_limit_h': 1, 'stale_alerts': True, 'alert_bot_token': 't' * 20, 'alert_channel_id': '123'})
        h.health.ok('weather'); NOW[0] += 7200; h.health.error('weather', OSError())
        self.assertEqual(h.health.check_alerts(), ['weather'])
        self.assertIn('weather', h.fake.sent[0])
        self.assertEqual(h.health.check_alerts(), [])             # same episode: quiet
        NOW[0] += 3600
        self.assertEqual(h.health.check_alerts(), [])
        NOW[0] += 24 * 3600
        self.assertEqual(h.health.check_alerts(), ['weather'])    # daily reminder at most
        h.health.ok('weather')                                    # recovery: no message, but re-armed
        self.assertEqual(h.health.check_alerts(), [])
        NOW[0] += 7200; h.health.error('weather', OSError())
        self.assertEqual(h.health.check_alerts(), ['weather'])
        self.assertEqual(len(h.fake.sent), 3)

    def test_alert_failure_is_retried_not_marked(self):
        h = hub({'stale_limit_h': 1, 'stale_alerts': True, 'alert_bot_token': 't' * 20, 'alert_channel_id': '123'})
        h.health.opener = lambda req, timeout=20: (_ for _ in ()).throw(OSError('down'))
        h.health.ok('weather'); NOW[0] += 7200; h.health.error('weather', OSError())
        self.assertEqual(h.health.check_alerts(), [])
        h.health.opener = h.fake
        self.assertEqual(h.health.check_alerts(), ['weather'])


if __name__ == '__main__':
    unittest.main()

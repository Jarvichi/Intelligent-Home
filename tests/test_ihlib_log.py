import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from ihlib import log as L


class Report(unittest.TestCase):
    def test_type_message_and_rate_limit(self):
        L._last.clear(); out = []; t = [100.0]; clock = lambda: t[0]
        e = RuntimeError('database is locked')
        self.assertEqual(L.report(out.append, 'usage count', e, clock=clock), 'usage count failed: RuntimeError: database is locked')
        self.assertIsNone(L.report(out.append, 'usage count', e, clock=clock)); self.assertIsNone(L.report(out.append, 'usage count', e, clock=clock))
        self.assertIsNotNone(L.report(out.append, 'other', e, clock=clock))
        t[0] = 161.0
        self.assertTrue(L.report(out.append, 'usage count', e, clock=clock).endswith('(+2 more)'))
        self.assertEqual(len(out), 3)

    def test_secrets_scrubbed_and_never_raises(self):
        L._last.clear()
        self.assertNotIn('hunter22', L.report(lambda m: None, 'x', ValueError('key hunter22'), secrets=['hunter22']))
        def bad(_): raise OSError('sink broke')
        self.assertIsNone(L.report(bad, 'y', ValueError('z')))

    def test_startup(self):
        out = []; line = L.startup(out.append, 'ih_data', '1.0', secrets=['abcd1234'], db='/data/ih.db', api_token='abcd1234')
        self.assertEqual(line, 'ih_data 1.0 starting: db=/data/ih.db'); self.assertEqual(out, [line])


if __name__ == '__main__':
    unittest.main()

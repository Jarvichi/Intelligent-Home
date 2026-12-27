"""SSD wear (27 Dec 2026): the Supervisor writes one journal line per API call. The manager and the watchdog reuse an
add-on's /info answer while the /addons list shows the same state and version, instead of asking every 20 s."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import manager, watchdog

PFX = 'abcd1234'


class Sup:
    def __init__(self):
        self.calls = []
        self.addons = {PFX + '_ih_a': {'state': 'started', 'version': '1', 'boot': 'auto', 'ingress': True, 'ingress_port': 8000, 'ip_address': '1.2.3.4'}}

    def __call__(self, method, path):
        self.calls.append(path)
        if path == '/addons':
            return {'addons': [{'slug': k, 'state': v['state'], 'version': v['version']} for k, v in self.addons.items()]}
        if path.endswith('/info'):
            return dict(self.addons[path.split('/')[2]])
        return {}

    def info_calls(self):
        return sum(1 for c in self.calls if c.endswith('/info'))


class T(unittest.TestCase):
    def setUp(self):
        self.now = [1000.0]
        self.sup = Sup()
        self.m = manager.Manager([], sup=self.sup, clock=lambda: self.now[0], usage_path=os.path.join(tempfile.mkdtemp(), 'u.json'))
        self.full = PFX + '_ih_a'

    def test_reused_while_list_unchanged(self):
        self.m.installed_map(PFX)
        self.m.addon_info(self.full)
        for _ in range(9):
            self.now[0] += 60
            self.m.installed_map(PFX)
            self.assertEqual(self.m.addon_info(self.full)['ip_address'], '1.2.3.4')
        self.assertEqual(self.sup.info_calls(), 1)

    def test_asks_again_after_ttl(self):
        self.m.installed_map(PFX); self.m.addon_info(self.full)
        self.now[0] += manager.INFO_TTL_S + 1
        self.m.installed_map(PFX); self.m.addon_info(self.full)
        self.assertEqual(self.sup.info_calls(), 2)

    def test_state_or_version_change_asks_again(self):
        self.m.installed_map(PFX); self.m.addon_info(self.full)
        self.sup.addons[self.full].update(state='stopped')
        self.m.installed_map(PFX)
        self.assertEqual(self.m.addon_info(self.full)['state'], 'stopped')
        self.sup.addons[self.full].update(state='started', version='2', ip_address='5.6.7.8')
        self.m.installed_map(PFX)
        self.assertEqual(self.m.addon_info(self.full)['ip_address'], '5.6.7.8')
        self.assertEqual(self.sup.info_calls(), 3)

    def test_old_list_does_not_vouch(self):
        self.m.installed_map(PFX); self.m.addon_info(self.full)
        self.now[0] += manager.LIST_FRESH_S + 1
        self.m.addon_info(self.full)
        self.assertEqual(self.sup.info_calls(), 2)

    def test_fresh_always_asks(self):
        self.m.installed_map(PFX); self.m.addon_info(self.full)
        self.m.addon_info(self.full, fresh=True)
        self.assertEqual(self.sup.info_calls(), 2)

    def test_copy_is_returned(self):
        self.m.installed_map(PFX)
        self.m.addon_info(self.full)['ip_address'] = 'changed'
        self.assertEqual(self.m.addon_info(self.full)['ip_address'], '1.2.3.4')

    def test_warm_every_minute(self):
        import inspect
        self.assertEqual(inspect.signature(manager.Manager.warm).parameters['every'].default, 60)


class WatchdogFreshOnFail(unittest.TestCase):
    """A cached address that went stale (container restarted, new IP) must not count as a failure."""
    def test_rechecks_with_fresh_info(self):
        now = [1000000.0]
        sup = Sup()
        m = manager.Manager([], sup=sup, clock=lambda: now[0], usage_path=os.path.join(tempfile.mkdtemp(), 'u.json'))
        full = PFX + '_ih_a'
        m.installed_map(PFX)
        m.addon_info(full)                                      # cached with 1.2.3.4
        sup.addons[full]['ip_address'] = '5.6.7.8'              # same state and version, new address
        seen = []

        def http(url, t, ok):
            seen.append(url)
            return {'type': 'http', 'ok': '5.6.7.8' in url, 'detail': 'HTTP 200' if '5.6.7.8' in url else 'timeout'}
        wd = watchdog.Watchdog(watchdog.DB(os.path.join(tempfile.mkdtemp(), 'w.db')), sup, lambda: [('ih_a', full, 'A')],
                               lambda s: (202, {}), lambda s: '', None, lambda msg: None, None, lambda: dict(watchdog.DEFAULTS, watchdog_mode='live'),
                               lambda: now[0], http, info=m.addon_info)
        row = wd.check('ih_a', full, 'A', dict(watchdog.DEFAULTS, watchdog_mode='live'))
        self.assertEqual(row['state'], 'OK')
        self.assertEqual(row['fails'], 0)
        self.assertEqual(len(seen), 2)


if __name__ == '__main__':
    unittest.main()

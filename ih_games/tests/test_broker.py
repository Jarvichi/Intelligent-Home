import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import brokerlookup  # noqa: E402
import main  # noqa: E402

SECRETS = [p[1] for p in brokerlookup.PAIRS]


class Fake:
    """Stands in for ihlib.broker.Broker: hands out 'BROKER-<name>' for every secret in `have`."""

    def __init__(self, have=(), error=None):
        self.have, self.error, self.asked, self.last_error = set(have), error, [], None

    def get_secret(self, name):
        self.asked.append(name)
        self.last_error = None if name in self.have else (self.error or 'http_403')
        return 'BROKER-' + name if name in self.have else None

    def find_addon(self, name):
        return {'url': 'http://broker-host-%s:1/' % name.replace('_', '-')}


def load(**o):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'options.json')
        with open(p, 'w') as f:
            json.dump(o, f)
        return main.load_options(p)


def run(fake, **o):
    opts = load(broker_url='http://b:8790', broker_key='MODKEY-1234', **o)
    lines = []
    link = brokerlookup.Lookup(opts, lines.append, client=fake)
    return opts, link, link.refresh(), lines


class BrokerTest(unittest.TestCase):
    def test_empty_options_take_the_broker_values(self):
        opts, _, src, _ = run(Fake(SECRETS))
        for key, secret, _, url_key, addon in brokerlookup.PAIRS:
            self.assertEqual((opts[key], src[key]), ('BROKER-' + secret, 'broker'), key)
            self.assertEqual(opts[url_key], 'http://broker-host-%s:1' % addon.replace('_', '-'))

    def test_matching_option_uses_broker_and_keeps_a_filled_address(self):
        opts, _, src, _ = run(Fake(SECRETS), tasks_api_token='BROKER-ih_tasks_api_token', tasks_api_url='http://mine:5')
        self.assertEqual((src['tasks_api_token'], src['tasks_api_url'], opts['tasks_api_url']), ('broker', 'option', 'http://mine:5'))

    def test_different_option_is_kept_with_its_address(self):
        opts, _, src, lines = run(Fake(SECRETS), assistant_token='OWN-TOKEN-1')
        self.assertEqual((opts['assistant_token'], src['assistant_token'], opts['assistant_url']), ('OWN-TOKEN-1', 'differs', ''))
        self.assertIn('Assistant token: differs', lines)

    def test_broker_not_set_up_keeps_every_option(self):
        opts = load(assistant_token='OWN-TOKEN-1')
        before = dict(opts)
        fake = Fake(SECRETS)
        brokerlookup.Lookup(opts, lambda line: None, client=fake).refresh()
        self.assertEqual((opts, fake.asked), (before, []))

    def test_unreachable_broker_is_asked_once_at_start(self):
        fake = Fake(error='URLError')
        opts, _, src, _ = run(fake, assistant_token='OWN-TOKEN-1')
        self.assertEqual(len(fake.asked), 1)
        self.assertEqual((opts['assistant_token'], set(src.values())), ('OWN-TOKEN-1', {'option'}))

    def test_refusal_does_not_stop_the_other_names(self):
        fake = Fake(['ih_tasks_api_token'])
        _, _, src, _ = run(fake)
        self.assertEqual((len(fake.asked), src['tasks_api_token']), (len(SECRETS), 'broker'))

    def test_late_broker_is_picked_up(self):
        fake = Fake(error='URLError')
        opts, link, _, _ = run(fake)

        class Stop(Exception):
            pass
        ticks = []

        def sleep(s):
            if ticks:
                raise Stop()
            ticks.append(s)
            fake.have = set(SECRETS)
        with self.assertRaises(Stop):
            link.follow(sleep=sleep)
        self.assertEqual(opts['tasks_api_token'], 'BROKER-ih_tasks_api_token')

    def test_log_has_no_values(self):
        _, link, _, lines = run(Fake(SECRETS), assistant_token='OWN-TOKEN-1')
        link.refresh()
        for line in lines:
            self.assertIn(line.rsplit(': ', 1)[1], ('broker', 'option', 'differs'))
        for bad in ('BROKER-', 'OWN-TOKEN', 'MODKEY', 'broker-host'):
            self.assertNotIn(bad, ' '.join(lines))
        self.assertEqual(len(lines), len(set(lines)))   # unchanged answers are not logged again

    def test_manifest_declares_every_name(self):
        with open(os.path.join(os.path.dirname(brokerlookup.__file__), 'manifest.json')) as f:
            declared = json.load(f)['declares_secrets']
        self.assertEqual(set(SECRETS) - set(declared), set())


if __name__ == '__main__':
    unittest.main()

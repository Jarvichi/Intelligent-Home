import io, json, os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import brokerlookup  # noqa: E402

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


def run(fake, **o):
    opts = dict(o, broker_url='http://b:8790', broker_key='MODKEY-1234')
    lines = []
    link = brokerlookup.Lookup(opts, lines.append, client=fake)
    return opts, link, link.refresh(), lines


class BrokerTest(unittest.TestCase):
    def test_empty_options_take_the_broker_values(self):
        opts, _, src, _ = run(Fake(SECRETS), bods_api_key='', ai_layer_token='', ai_layer_url='')
        self.assertEqual((opts['bods_api_key'], opts['ai_layer_token']), ('BROKER-bods_api_key', 'BROKER-ai_layer_api_token'))
        self.assertEqual(opts['ai_layer_url'], 'http://broker-host-ih-ai-layer:1')
        self.assertEqual(set(src.values()), {'broker'})

    def test_matching_option_uses_broker_and_keeps_a_filled_address(self):
        opts, _, src, _ = run(Fake(SECRETS), ai_layer_token='BROKER-ai_layer_api_token', ai_layer_url='http://mine:5')
        self.assertEqual((src['ai_layer_token'], src['ai_layer_url'], opts['ai_layer_url']), ('broker', 'option', 'http://mine:5'))

    def test_different_option_is_kept_with_its_address(self):
        opts, _, src, lines = run(Fake(SECRETS), ai_layer_token='OWN-TOKEN-1', bods_api_key='OWN-KEY-2')
        self.assertEqual((opts['ai_layer_token'], opts['bods_api_key'], set(src[p[0]] for p in brokerlookup.PAIRS)),
                         ('OWN-TOKEN-1', 'OWN-KEY-2', {'differs'}))
        self.assertNotIn('ai_layer_url', opts)
        self.assertIn('BODS key: differs', lines)

    def test_broker_not_set_up_leaves_options_alone(self):
        for extra in ({}, {'broker_url': 'http://b:8790'}, {'broker_key': 'MODKEY-1234'}):
            opts = dict(extra, ai_layer_token='OWN-TOKEN-1')
            before, fake = dict(opts), Fake(SECRETS)
            self.assertEqual(brokerlookup.Lookup(opts, lambda line: None, client=fake).refresh(), {})
            self.assertEqual((opts, fake.asked), (before, []))

    def test_unreachable_broker_is_asked_once_at_start(self):
        fake = Fake(error='URLError')
        opts, _, src, _ = run(fake, bods_api_key='OWN-KEY-2')
        self.assertEqual(len(fake.asked), 1)
        self.assertEqual((opts['bods_api_key'], set(src.values())), ('OWN-KEY-2', {'option'}))

    def test_refusal_does_not_stop_the_other_names(self):
        fake = Fake(['ai_layer_api_token'])
        _, _, src, _ = run(fake)
        self.assertEqual((len(fake.asked), src['ai_layer_token']), (len(SECRETS), 'broker'))

    def test_fallback_restores_the_empty_options(self):
        fake = Fake(SECRETS)
        opts, link, _, _ = run(fake, ai_layer_url='')
        fake.have = set()
        link.refresh()
        self.assertEqual((opts.get('ai_layer_token'), opts.get('ai_layer_url'), opts.get('bods_api_key')), (None, '', None))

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
        self.assertEqual(opts['bods_api_key'], 'BROKER-bods_api_key')

    def test_log_has_no_values(self):
        _, link, _, lines = run(Fake(SECRETS), ai_layer_token='OWN-TOKEN-1')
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

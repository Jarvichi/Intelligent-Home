"""The broker values reach the shared IH Data hub client. No live broker is used."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import ailayer
import datahub
import main as APP


class Provider:
    def __init__(self, hub):
        self.hub = hub


class TestWiring(unittest.TestCase):
    def test_options_keep_the_broker_settings(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'o.json')
            with open(p, 'w') as f:
                json.dump({'broker_url': ' http://b:1 ', 'broker_key': 'kk'}, f)
            o = ailayer.load_options(p)
        self.assertEqual((o['broker_url'], o['broker_key']), ('http://b:1', 'kk'))

    def test_hub_follows_opts(self):
        hub = datahub.Hub('', '')
        layer = type('L', (), {'providers': {'a': Provider(hub), 'b': Provider(None)}})()
        APP.apply_hub(layer, {'data_url': 'http://hub:1/', 'data_token': 'T'})
        self.assertEqual((hub.url, hub.token, hub.enabled), ('http://hub:1', 'T', True))
        APP.apply_hub(layer, {'data_url': '', 'data_token': ''})
        self.assertFalse(hub.enabled)


if __name__ == '__main__':
    unittest.main()

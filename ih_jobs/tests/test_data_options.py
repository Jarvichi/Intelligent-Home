import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import main as M


class DataOptions(unittest.TestCase):
    def test_data_url_and_token_reach_plugins(self):
        """0.45.1: load_options dropped data_url / data_token, so ctx.option('data_url') was always empty."""
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'options.json')
            json.dump({'data_url': 'http://hub:8870/', 'data_token': 'x' * 20}, open(p, 'w'))
            o = M.load_options(p)
        self.assertEqual(o['data_url'], 'http://hub:8870')
        self.assertEqual(o['data_token'], 'x' * 20)

    def test_unset_is_empty(self):
        with tempfile.TemporaryDirectory() as d:
            o = M.load_options(os.path.join(d, 'none.json'))
        self.assertEqual((o['data_url'], o['data_token']), ('', ''))


if __name__ == '__main__':
    unittest.main()

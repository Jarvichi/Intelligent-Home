"""The wrappers in main.py really feed the broker values into the running child. No live broker is used."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import brokerlookup
import jobs_child
import main as APP


class TestWiring(unittest.TestCase):
    def test_child_gets_broker_values_and_keeps_them_fresh(self):
        saved = jobs_child.Child.__init__, jobs_child.Child.register, brokerlookup._broker.Broker
        values = {'jobs_register_key': 'RK', 'ai_layer_api_token': 'AT'}

        class Fake:
            last_error = None

            def __init__(self, *a, **k):
                pass

            def get_secret(self, name):
                return values.get(name)

            def find_addon(self, name):
                return {'url': 'http://%s:1' % name}
        try:
            brokerlookup._broker.Broker = Fake
            APP._with_broker()
            with tempfile.TemporaryDirectory() as d:
                opts = jobs_child.load_options(os.path.join(d, 'none.json'), extra_str=[('broker_url', 'http://b'), ('broker_key', 'k'), ('ai_layer_url', 'http://own'), ('ai_layer_token', '')])
                child = jobs_child.Child({'job': 'trust', 'source': 'x', 'version': '1', 'port': 1, 'slug': 'x', 'title': 't', 'runner': lambda c: True},
                                         opts, data=d, log=lambda m: None)
                self.assertEqual((opts['register_key'], opts['ai_layer_token']), ('RK', 'AT'))
                self.assertEqual((opts['parent_url'], opts['ai_layer_url']), ('http://ih_jobs:1', 'http://ih_ai_layer:1'))
                values.clear()
                child.register(opener=lambda *a, **k: (_ for _ in ()).throw(OSError()))
                self.assertEqual((opts['register_key'], opts['ai_layer_url']), ('', 'http://own'))
        finally:
            jobs_child.Child.__init__, jobs_child.Child.register, brokerlookup._broker.Broker = saved


if __name__ == '__main__':
    unittest.main()

"""Privacy guard and /ask_many fan-out. Fake providers, no network."""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ailayer
import guard


class Fake:
    CAPABILITIES = ['general_qa']
    VERSION = '1'

    def __init__(self, mode='ok', local_only=False, delay=0):
        self.mode, self.delay, self.calls = mode, delay, 0
        if local_only:
            self.LOCAL_ONLY = True

    def ask(self, obj, timeout=None):
        self.calls += 1
        if self.delay:
            time.sleep(self.delay)
        if self.mode == 'fail':
            return {'ok': False, 'request_id': obj['request_id'], 'why': 'upstream'}
        return {'ok': True, 'request_id': obj['request_id'], 'answer': 'answer from ' + self.mode}


def make(agents, **opts):
    o = {'shadow': False, 'rate_per_min': 100, 'max_tries': 2, 'agent_timeout_s': 5, 'providers': [], 'provider_keys': {}}
    o.update(opts)
    layer = ailayer.Layer(o, data=tempfile.mkdtemp())
    for n, a in agents.items():
        layer.agents[n] = {'models': [], 'url': None, 'capabilities': ['general_qa'], 'version': '1', 'healthy': True, 'seen': layer.clock(), 'local': a}
    return layer


class GuardTests(unittest.TestCase):
    def test_blocked(self):
        for text, why in [('why is 192.168.1.20 offline', 'network'), ('device aa:bb:cc:dd:ee:ff', 'network'), ('mail bob@example.com', 'email'),
                          ('we live at SW1A 1AA', 'address'), ('12 Station Road is it far', 'address'), ('what does my doctor symptoms mean', 'health'),
                          ('my sort code is 12-34-56', 'money'), ('help with my mortgage', 'money')]:
            self.assertEqual(guard.check(text), why, text)

    def test_allowed(self):
        for text in ['What is the capital of France?', 'Explain how a heat pump works', 'version 1.2.3 released', 'Recipe for lasagne with 500g mince']:
            self.assertIsNone(guard.check(text), text)

    def test_names_from_option_only(self):
        self.assertIsNone(guard.check('Tell me about Zebediah'))
        self.assertEqual(guard.check('Tell me about Zebediah', ['zebediah']), 'name')
        self.assertIsNone(guard.check('Zebediahs', 'zebediah'))   # whole words only


class LayerGuardTests(unittest.TestCase):
    def test_request_blocked_for_external_not_local(self):
        ext, loc = Fake('ext'), Fake('loc', local_only=True)
        layer = make({'ih_ai_layer_groq': ext})
        code, r = layer.request({'text': 'my sort code is 12-34-56', 'capability': 'general_qa'})
        self.assertFalse(r['ok'])
        self.assertEqual(ext.calls, 0)
        self.assertEqual(r.get('error'), 'guard_money')
        layer2 = make({'ih_ai_layer_x': loc})
        code, r = layer2.request({'text': 'my sort code is 12-34-56', 'capability': 'general_qa'})
        self.assertTrue(r['ok'])

    def test_guard_off_option(self):
        ext = Fake('ext')
        layer = make({'ih_ai_layer_groq': ext}, guard=False)
        self.assertTrue(layer.request({'text': 'my sort code is 12-34-56', 'capability': 'general_qa'})[1]['ok'])

    def test_guard_words_option(self):
        o = ailayer.load_options('/nonexistent')
        self.assertTrue(o['guard'])
        layer = make({'ih_ai_layer_groq': Fake('ext')}, guard_words=['zebediah'])
        self.assertFalse(layer.request({'text': 'about Zebediah', 'capability': 'general_qa'})[1]['ok'])


class FanoutTests(unittest.TestCase):
    def test_all_ok(self):
        layer = make({'ih_ai_layer_a': Fake('a'), 'ih_ai_layer_b': Fake('b')})
        code, r = layer.ask_many({'text': 'hello there', 'providers': ['a', 'ih_ai_layer_b']})
        self.assertEqual(code, 200)
        self.assertTrue(r['ok'])
        self.assertEqual(sorted(r['answers']), ['a', 'ih_ai_layer_b'])
        self.assertEqual(r['errors'], {})

    def test_one_fails_one_unknown(self):
        layer = make({'ih_ai_layer_a': Fake('a'), 'ih_ai_layer_b': Fake('fail')})
        code, r = layer.ask_many({'text': 'hello there', 'providers': ['a', 'b', 'nope']})
        self.assertTrue(r['ok'])
        self.assertEqual(list(r['answers']), ['a'])
        self.assertEqual(r['errors'], {'b': 'upstream', 'nope': 'not_available'})

    def test_one_times_out(self):
        layer = make({'ih_ai_layer_a': Fake('a'), 'ih_ai_layer_b': Fake('slow', delay=3)})
        t0 = time.time()
        code, r = layer.ask_many({'text': 'hello there', 'providers': ['a', 'b'], 'timeout_s': 1})
        self.assertLess(time.time() - t0, 2.5)
        self.assertEqual(list(r['answers']), ['a'])
        self.assertEqual(r['errors'], {'b': 'timeout'})

    def test_guard_applies_per_provider(self):
        ext, loc = Fake('ext'), Fake('loc', local_only=True)
        layer = make({'ih_ai_layer_a': ext, 'ih_ai_layer_b': loc})
        code, r = layer.ask_many({'text': 'router at 10.0.0.1 is slow', 'providers': ['a', 'b']})
        self.assertEqual(ext.calls, 0)
        self.assertEqual(r['errors'], {'a': 'guard_network'})
        self.assertIn('b', r['answers'])

    def test_bad_input_and_shadow(self):
        layer = make({'ih_ai_layer_a': Fake('a')})
        self.assertEqual(layer.ask_many({'text': 'x', 'providers': []})[0], 400)
        self.assertEqual(layer.ask_many({'text': 'x', 'providers': ['a'] * 7})[0], 400)
        self.assertEqual(layer.ask_many({'providers': ['a']})[0], 400)
        sh = make({'ih_ai_layer_a': Fake('a')}, shadow=True)
        code, r = sh.ask_many({'text': 'hello', 'providers': ['a']})
        self.assertEqual(sh.agents['ih_ai_layer_a']['local'].calls, 0)
        self.assertEqual(r['answers']['a']['mode'], 'dry')


if __name__ == '__main__':
    unittest.main()

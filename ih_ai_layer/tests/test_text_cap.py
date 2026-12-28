import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import ailayer, main
from providers import base


def reply(text):
    class R:
        def read(self, n=-1): return json.dumps({'choices': [{'message': {'content': text}}]}).encode()
        def __enter__(self): return self
        def __exit__(self, *a): return False
    return R()


def build(answer='ok', settings='{"free_tier": true}'):
    o = {'api_token': 'tok', 'shadow': False, 'rate_per_min': 100, 'max_tries': 2, 'agent_timeout_s': 5, 'provider_keys': {},
         'providers': [{'name': 'groq', 'enabled': True, 'key': 'k', 'model': '', 'settings': settings}]}
    layer = ailayer.Layer(o, data=tempfile.mkdtemp())
    sent = []

    def opener(req, timeout=None):
        sent.append(json.loads(req.data)['messages'][1]['content'])
        return reply(answer)
    layer.providers['ih_ai_layer_groq'].opener = opener
    return layer, sent


class TextCap(unittest.TestCase):
    def test_long_text_allowed(self):
        self.assertGreaterEqual(ailayer.MAX_TEXT, 100000)

    def test_planning_size_prompt_arrives_whole(self):
        layer, sent = build()
        text = 'word ' * 4000 + 'LASTWORD'                   # about 20,000 characters, the question at the end
        code, r = layer.request({'text': text, 'capability': 'general_qa'})
        self.assertEqual((code, r['ok']), (200, True))
        code, r = layer.ask_many({'text': text, 'providers': ['groq']})
        self.assertTrue(r['ok'])
        self.assertEqual(sent, [text, text])

    def test_too_long_is_refused_not_cut(self):
        layer, sent = build()
        text = 'a ' * base.MAX_IN
        for code, r in (layer.request({'text': text}), layer.ask_many({'text': text, 'providers': ['groq']})):
            self.assertEqual((code, r['ok'], r['error'], r['max_chars']), (413, False, 'too_long', base.MAX_IN))
        self.assertEqual(sent, [])
        self.assertEqual(layer.health.status(), {})
        r = layer.providers['ih_ai_layer_groq'].ask({'text': text, 'capability': 'general_qa'})
        self.assertEqual((r['ok'], r['error']), (False, 'too_long'))

    def test_long_answer_whole_by_default(self):
        layer, _ = build('y' * 9000)
        code, r = layer.request({'text': 'hi', 'capability': 'general_qa'})
        self.assertEqual(len(r['answer']), 9000)
        self.assertNotIn('answer_cut', r)

    def test_cut_answer_is_marked(self):
        layer, _ = build('y' * 500, '{"free_tier": true, "max_chars": 100}')
        code, r = layer.request({'text': 'hi', 'capability': 'general_qa'})
        self.assertEqual((len(r['answer']), r['answer_cut']), (100, True))
        code, r = layer.ask_many({'text': 'hi', 'providers': ['groq']})
        self.assertTrue(r['answers']['groq']['answer_cut'])

    def test_http_body_holds_a_full_prompt(self):
        layer, sent = build()
        srv = ThreadingHTTPServer(('127.0.0.1', 0), main.make_handler(layer))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        text = '\u00e9 ' * (base.MAX_IN // 2 - 1) + 'z'        # escaped to 6 bytes a character on the wire
        req = urllib.request.Request('http://127.0.0.1:%d/ask_many' % srv.server_port, data=json.dumps({'text': text, 'providers': ['groq']}).encode(),
                                     method='POST', headers={'Authorization': 'Bearer tok'})
        with urllib.request.urlopen(req, timeout=20) as x:
            self.assertTrue(json.load(x)['ok'])
        self.assertEqual(sent, [text])


if __name__ == '__main__':
    unittest.main()

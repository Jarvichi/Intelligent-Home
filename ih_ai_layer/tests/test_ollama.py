"""Ollama provider: fake opener, no network."""
import json, os, socket, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from providers import REGISTRY
from providers.ollama import Ollama, private_base_url


class R:
    def __init__(s, d): s.d = d
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def read(s, n=-1): return json.dumps(s.d).encode()


def make(settings, tags=None, chat=None, fail=None, seen=None):
    seen = [] if seen is None else seen

    def opener(req, timeout=None):
        seen.append((req.get_method(), req.full_url, timeout))
        if fail:
            raise fail
        if req.full_url.endswith('/api/tags'):
            return R(tags if tags is not None else {'models': [{'name': 'llama3.2:latest'}]})
        return R(chat if chat is not None else {'message': {'role': 'assistant', 'content': ' Hello. '}})
    s = dict({'shadow': False}, **settings)
    o = Ollama.make_opts({'name': 'ollama', 'enabled': True, 'settings': s})
    return Ollama(o, tempfile.mkdtemp(), opener=opener)


ASK = {'request_id': 'a', 'capability': 'general_qa', 'text': 'Hi?'}
OK = {'base_url': 'http://10.20.30.50:11434'}


class T(unittest.TestCase):
    def test_works(self):
        seen = []
        r = make(OK, seen=seen).ask(ASK)
        self.assertTrue(r['ok'], r)
        self.assertEqual(r['answer'], 'Hello.')
        self.assertTrue(r['free'])
        self.assertEqual([x[1] for x in seen], ['http://10.20.30.50:11434/api/tags', 'http://10.20.30.50:11434/api/chat'])
        self.assertLessEqual(seen[0][2], 3)      # the probe is short

    def test_empty_url_skipped_without_calls(self):
        seen = []
        p = make({}, seen=seen)
        self.assertFalse(p.healthy())
        r = p.ask(ASK)
        self.assertFalse(r['ok'])
        self.assertEqual(seen, [])

    def test_public_address_refused(self):
        for bad in ('http://8.8.8.8:11434', 'http://example.com:11434', 'http://evil.local.example.com', 'ftp://10.20.30.5', 'http://user:pw@10.20.30.5'):
            seen = []
            p = make({'base_url': bad}, seen=seen)
            r = p.ask(ASK)
            self.assertFalse(r['ok'], bad)
            self.assertIn('refused', r['answer'])
            self.assertEqual(seen, [], bad)
            self.assertFalse(p.healthy())

    def test_private_forms_accepted(self):
        for good, out in (('http://10.20.30.5:11434/', 'http://10.20.30.5:11434'), ('http://10.0.0.2', 'http://10.0.0.2'),
                          ('http://172.16.4.4:1', 'http://172.16.4.4:1'), ('http://gpu-box.local:11434', 'http://gpu-box.local:11434'),
                          ('https://127.0.0.1:11434', 'https://127.0.0.1:11434')):
            self.assertEqual(private_base_url(good), out)
        self.assertEqual(private_base_url('http://.local'), '')

    def test_host_off_is_upstream_error(self):
        for e in (urllib.error.URLError('down'), socket.timeout(), ConnectionRefusedError()):
            r = make(OK, fail=e).ask(ASK)
            self.assertFalse(r['ok'])
            self.assertEqual(r['why'], 'upstream_error')

    def test_http_500(self):
        e = urllib.error.HTTPError('http://x', 500, 'err', {}, None)
        r = make(OK, fail=e).ask(ASK)
        self.assertEqual((r['ok'], r['why']), (False, 'upstream_error'))

    def test_model_missing_does_not_chat(self):
        seen = []
        r = make(OK, tags={'models': [{'name': 'other:7b'}]}, seen=seen).ask(ASK)
        self.assertFalse(r['ok'])
        self.assertEqual([x[1].rsplit('/', 1)[1] for x in seen], ['tags'])

    def test_empty_answer(self):
        r = make(OK, chat={'message': {}}).ask(ASK)
        self.assertEqual((r['ok'], r['why']), (False, 'empty'))

    def test_scrubs_private_text(self):
        seen = []
        captured = []
        p = make(OK, seen=seen)
        orig = p.opener

        def op(req, timeout=None):
            if req.data:
                captured.append(json.loads(req.data))
            return orig(req, timeout)
        p.opener = op
        p.ask(dict(ASK, text='mail me at a@b.com from 10.20.30.9'))
        msg = captured[0]['messages'][1]['content']
        self.assertNotIn('a@b.com', msg)
        self.assertNotIn('10.20.30.9', msg)

    def test_registered_and_no_vision(self):
        self.assertIs(REGISTRY['ollama'], Ollama)
        self.assertNotIn('vision', Ollama.CAPABILITIES)

    def test_status_has_no_address(self):
        s = make(OK).status()
        self.assertNotIn('10.20', json.dumps(s))
        self.assertTrue(s['host_set'])


if __name__ == '__main__':
    unittest.main()

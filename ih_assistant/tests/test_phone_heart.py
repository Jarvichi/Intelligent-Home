import io, json, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
from main import Assistant, parse_phone_tokens

TOK = 'clara-phone-token-0123456789'
LATEST = {'person': 'pa', 'metrics': {
    'heart_rate': {'value': '71', 'unit': 'bpm', 'at': 100}, 'resting_heart_rate': {'value': '58', 'unit': 'bpm', 'at': 90},
    'walking_heart_rate': {'value': '99', 'unit': 'bpm', 'at': 80}, 'heart_pulse': {'value': '64', 'unit': 'bpm', 'at': 70},
    'weight': {'value': '80', 'unit': 'kg', 'at': 60}, 'zone': {'value': 'home', 'unit': None, 'at': 60}}}


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def make(opener=None, tokens=None, personas=None):
    a = Assistant.__new__(Assistant)
    a.opts = {'phone_tokens': parse_phone_tokens(['clara:pa:' + TOK]) if tokens is None else tokens, 'phone_url': 'http://x:8864',
              'personas': personas if personas is not None else [{'key': 'clara'}, {'key': 'hearth', 'household': True}, {'key': 'rob'}]}
    a.logs = []; a.log = lambda *x: a.logs.append(' '.join(str(i) for i in x))
    a.phone_opener = opener
    return a


class PhoneHeartTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_phone_tokens(['Clara:PA:' + TOK, 'bad', 'rob:pb:short', 'x y:pa:' + TOK]), {'clara': ('pa', TOK)})

    def test_own_token_only_heart_metrics(self):
        seen = {}
        def op(req, timeout=None):
            seen['url'] = req.full_url; seen['auth'] = req.get_header('Authorization')
            return Resp(json.dumps(LATEST).encode())
        a = make(op)
        c, r = a.phone_heart_view('clara')
        self.assertTrue(r['ok']); self.assertTrue(r['private'])
        self.assertEqual(set(r['heart']), {'heart_rate', 'resting_heart_rate', 'walking_heart_rate', 'heart_pulse'})
        self.assertEqual(seen['url'], 'http://x:8864/phone/pa/latest'); self.assertEqual(seen['auth'], 'Bearer ' + TOK)
        self.assertNotIn('weight', json.dumps(r)); self.assertNotIn('home', json.dumps(r))

    def test_privacy_other_personas_get_nothing_and_no_call(self):
        calls = []
        def op(req, timeout=None):
            calls.append(req); return Resp(json.dumps(LATEST).encode())
        a = make(op)
        for k in ('rob', 'hearth', 'unknown'):
            c, r = a.phone_heart_view(k)
            self.assertFalse(r['ok']); self.assertNotIn('heart', r); self.assertNotIn('71', json.dumps(r))
        self.assertEqual(calls, [])
        # even with a token, a household persona (Hearth) is refused
        a2 = make(op, tokens={'hearth': ('pa', TOK)})
        self.assertFalse(a2.phone_heart_view('hearth')[1]['ok']); self.assertEqual(calls, [])

    def test_numbers_and_token_never_logged(self):
        a = make(lambda req, timeout=None: Resp(json.dumps(LATEST).encode()))
        a.phone_heart_view('clara')
        def deny(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 403, 'no', {}, io.BytesIO(b'{}'))
        a.phone_opener = deny
        c, r = a.phone_heart_view('clara')
        self.assertFalse(r['ok'])
        log = ' '.join(a.logs)
        self.assertNotIn(TOK, log); self.assertNotIn('71', log); self.assertIn('403', log)

    def test_no_readings_and_bad_answer(self):
        c, r = make(lambda req, timeout=None: Resp(json.dumps({'metrics': {'weight': {}}}).encode())).phone_heart_view('clara')
        self.assertFalse(r['ok'])
        c, r = make(lambda req, timeout=None: Resp(b'not json')).phone_heart_view('clara')
        self.assertFalse(r['ok'])

    def test_tool_is_claras_only(self):
        from mcp_toolbox import tools_for
        self.assertIn('heart_rate', [t['name'] for t in tools_for('clara')])
        for k in ('rob', 'claire', 'hearth_pa'):
            self.assertNotIn('heart_rate', [t['name'] for t in tools_for(k)])


if __name__ == '__main__':
    unittest.main()

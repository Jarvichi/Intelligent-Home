"""MCP toolbox (task #737 P2). Synthetic data only."""
import io, json, os, sys, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import mcp_toolbox as M


class Resp(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False


class App:
    def __init__(self, live=True):
        self.opts = {'api_token': 'api-tok-xyz', 'speaker_url': 'http://spk.test', 'speaker_token': 'spk-tok'}
        self.live = live; self.logs = []
    def log(self, m): self.logs.append(m)
    def remember_chat(self, k, who, text, msg_id=None, utc_ts=None): pass
    def is_live(self, key): return self.live
    def sleep(self, s): pass


class T(unittest.TestCase):
    def box(self, answers, live=True):
        self.sent = []
        def opener(req, timeout=None):
            self.sent.append((req.get_method(), req.full_url, req.get_header('Authorization'), json.loads(req.data) if req.data else None))
            a = answers.pop(0)
            if isinstance(a, int):
                raise urllib.error.HTTPError(req.full_url, a, 'x', {}, io.BytesIO(json.dumps({'ok': False, 'stale': True, 'newer': [1, 2]}).encode()))
            return Resp(json.dumps(a).encode())
        return M.Toolbox(App(live), 8830, opener)

    def rpc(self, tb, key, method, params=None, mid=1):
        return tb.handle(key, {'jsonrpc': '2.0', 'id': mid, 'method': method, 'params': params or {}})

    def test_token_is_per_persona_and_checked(self):
        a, b = M.persona_token('k', 'clara'), M.persona_token('k', 'rob')
        self.assertNotEqual(a, b)
        self.assertTrue(M.token_ok('k', 'clara', 'Bearer ' + a))
        self.assertFalse(M.token_ok('k', 'rob', 'Bearer ' + a))        # clara's token does not open rob's toolbox
        self.assertFalse(M.token_ok('', 'clara', 'Bearer ' + a)); self.assertFalse(M.token_ok('k', 'clara', None))

    def test_protocol_basics(self):
        tb = self.box([])
        c, r = self.rpc(tb, 'clara', 'initialize'); self.assertEqual(r['result']['protocolVersion'], M.PROTOCOL)
        self.assertEqual(tb.handle('clara', {'jsonrpc': '2.0', 'method': 'notifications/initialized'}), (202, None))
        self.assertEqual(self.rpc(tb, 'clara', 'nope')[1]['error']['code'], -32601)
        self.assertEqual(tb.handle('clara', 'junk')[0], 400)

    def test_voice_note_for_each_persona_to_their_own_person(self):
        tb = self.box([])
        names = lambda k: {t['name'] for t in self.rpc(tb, k, 'tools/list')[1]['result']['tools']}
        for k in ('clara', 'rob', 'claire'):
            self.assertIn('send_voice_note', names(k))
        r = self.rpc(tb, 'hearth', 'tools/call', {'name': 'send_voice_note', 'arguments': {'text': 'hi'}})[1]['result']
        self.assertTrue(r['isError']); self.assertEqual(self.sent, [])     # a persona without a voice mapping gets nothing
        for k, who in (('clara', 'andrew'), ('rob', 'rob'), ('claire', 'claire')):
            tb = self.box([{'status': 'sent'}])
            self.rpc(tb, k, 'tools/call', {'name': 'send_voice_note', 'arguments': {'text': 'hi'}})
            self.assertEqual(self.sent[0][3]['discord_user'], who)

    def test_send_message_maps_to_reply_route(self):
        tb = self.box([{'ok': True, 'sent': True}])
        r = self.rpc(tb, 'claire', 'tools/call', {'name': 'send_message', 'arguments': {'text': 'hello', 'reply_to': '55', 'gif': 'cat', 'correction': True}})[1]['result']
        self.assertEqual(r['content'][0]['text'], 'sent'); self.assertFalse(r['isError'])
        m, url, auth, body = self.sent[0]
        self.assertEqual((m, url, auth), ('POST', 'http://127.0.0.1:8830/persona/claire/reply', 'Bearer api-tok-xyz'))
        self.assertEqual(body, {'text': 'hello', 'reply_to': '55', 'gif': 'cat', 'stale_ok': True})

    def test_stale_hold_is_explained(self):
        tb = self.box([409])
        r = self.rpc(tb, 'rob', 'tools/call', {'name': 'send_message', 'arguments': {'text': 'x'}})[1]['result']
        self.assertTrue(r['isError']); self.assertIn('STALE, NOT SENT: 2 newer', r['content'][0]['text'])

    def test_voice_note_calls_speaker(self):
        tb = self.box([{'status': 'sent', 'voice': 'v'}])
        r = self.rpc(tb, 'clara', 'tools/call', {'name': 'send_voice_note', 'arguments': {'text': 'hi there'}})[1]['result']
        self.assertFalse(r['isError'])
        m, url, auth, body = self.sent[0]
        self.assertEqual((url, auth), ('http://spk.test/speak', 'Bearer spk-tok'))
        self.assertEqual((body['discord_user'], body['to'], body['dry_run']), ('andrew', 'discord', False))
        tb2 = self.box([{'status': 'dry'}], live=False)
        self.rpc(tb2, 'clara', 'tools/call', {'name': 'send_voice_note', 'arguments': {'text': 'hi'}})
        self.assertTrue(self.sent[0][3]['dry_run'])                      # a dry persona never really speaks

    def test_tell_cannot_target_self_or_unknown(self):
        tb = self.box([])
        for to in ('claire', 'hearth'):
            r = self.rpc(tb, 'claire', 'tools/call', {'name': 'tell_assistant', 'arguments': {'to': to, 'text': 'x'}})[1]['result']
            self.assertTrue(r['isError'])
        self.assertEqual(self.sent, [])


if __name__ == '__main__':
    unittest.main()


class Brain(unittest.TestCase):
    def box(self, answers, token='brain-tok'):
        self.sent = []
        app = App(); app.opts.update({'brain_url': 'http://brain.test:8820', 'brain_persona_token': token})
        def opener(req, timeout=None):
            self.sent.append((req.full_url, req.get_header('Authorization'), json.loads(req.data)))
            return Resp(json.dumps(answers.pop(0)).encode())
        return M.Toolbox(app, 8830, opener)

    def call(self, tb, key, name, args):
        return tb.handle(key, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})[1]['result']

    def test_search_goes_to_the_persona_door_with_its_own_token(self):
        tb = self.box([{'jsonrpc': '2.0', 'id': 1, 'result': {'content': [{'type': 'text', 'text': '- house/boiler.md'}]}}])
        r = self.call(tb, 'rob', 'brain_search', {'query': 'boiler', 'limit': 3})
        self.assertEqual(r['content'][0]['text'], '- house/boiler.md'); self.assertFalse(r['isError'])
        url, auth, body = self.sent[0]
        self.assertEqual((url, auth), ('http://brain.test:8820/persona-mcp', 'Bearer brain-tok'))
        self.assertEqual(body['params'], {'name': 'brain_search', 'arguments': {'query': 'boiler', 'limit': 3}})

    def test_missing_token_and_brain_errors_are_plain_errors(self):
        r = self.call(self.box([], token=''), 'rob', 'brain_read', {'path': 'a.md'})
        self.assertTrue(r['isError']); self.assertIn('brain_persona_token', r['content'][0]['text'])
        tb = self.box([{'jsonrpc': '2.0', 'id': 1, 'error': {'code': -32601, 'message': 'nope'}}])
        self.assertTrue(self.call(tb, 'rob', 'brain_read', {'path': 'a.md'})['isError'])

    def test_inbox_add_uses_the_existing_route(self):
        tb = self.box([{'ok': True}])
        r = self.call(tb, 'claire', 'brain_inbox_add', {'text': 'a note'})
        self.assertFalse(r['isError'])
        self.assertEqual(self.sent[0][0], 'http://127.0.0.1:8830/persona/claire/inbox_add')

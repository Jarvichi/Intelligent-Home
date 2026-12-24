"""Toolbox host-side tools (task #737 P2c). Synthetic data only."""
import io, json, os, sys, tempfile, unittest, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import assistantdb
import mcp_toolbox as M


class Resp(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False


class HA:
    def __init__(self, have=()):
        self.have, self.calls = list(have), []
    def post(self, path, data=None, timeout=30):
        self.calls.append((path, data))
        return {'service_response': {'todo.shopping_list': {'items': [{'summary': h} for h in self.have]}}}
    def call_service(self, d, s, data=None):
        self.calls.append((d + '.' + s, data))


class App:
    def __init__(self, adb, live=True, **opts):
        self.opts = {'api_token': 'tok', 'inbox_url': 'http://inbox.test', 'inbox_token': 'it', 'email_url': 'http://mail.test', 'email_token': 'et', 'email_enabled': ['claire'],
                     'serper_key': 'sk', 'health_url': 'http://h.test', 'health_token': 'ht', 'speaker_url': 'http://spk.test', 'speaker_token': 'st'}
        self.opts.update(opts); self.adb, self.live, self.ha, self.t, self.logs = adb, live, HA(), 1_800_000_000.0, []
    def clock(self): return self.t
    def log(self, m): self.logs.append(m)
    def is_live(self, k): return self.live
    def sleep(self, s): pass


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adb = assistantdb.get(self.tmp.name, clock=lambda: 1_800_000_000.0); self.adb.open()
        self.sent, self.answers = [], []
    def tearDown(self):
        assistantdb.forget(self.tmp.name); self.tmp.cleanup()

    def box(self, **kw):
        self.app = App(self.adb, **kw)
        def opener(req, timeout=None):
            self.sent.append((req.full_url, req.get_header('Authorization') or req.get_header('X-api-key'), json.loads(req.data) if req.data else None))
            a = self.answers.pop(0) if self.answers else {}
            if a == 'boom':
                raise urllib.error.URLError('down')
            return Resp(json.dumps(a).encode())
        return M.Toolbox(self.app, 8830, opener)

    def call(self, tb, key, name, args):
        r = tb.handle(key, {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})[1]['result']
        return r['content'][0]['text'], r['isError']

    def test_handoff_posts_to_inbox_and_rate_limits(self):
        tb = self.box()
        txt, err = self.call(tb, 'rob', 'handoff', {'text': 'please check the boiler'})
        self.assertEqual((txt, err), ('handed over', False))
        url, auth, body = self.sent[0]
        self.assertEqual((url, auth, body['kind'], body['source']), ('http://inbox.test/events', 'Bearer it', 'handoff', 'persona_handoff'))
        self.assertIn('rob: please check the boiler', body['text'])
        for _ in range(5):
            self.call(tb, 'rob', 'handoff', {'text': 'x'})
        self.assertIn('slow down', self.call(tb, 'rob', 'handoff', {'text': 'x'})[0])
        self.assertTrue(self.call(tb, 'claire', 'handoff', {'text': 'y' * 301})[1])

    def test_shop_add_skips_duplicates_and_caps(self):
        tb = self.box(); self.app.ha = HA(have=['Milk'])
        txt, err = self.call(tb, 'claire', 'shop_add', {'items': ['milk', 'Eggs']})
        self.assertFalse(err); self.assertIn('added: Eggs', txt); self.assertIn('already on the list: milk', txt)
        self.assertEqual([c for c in self.app.ha.calls if c[0] == 'todo.add_item'], [('todo.add_item', {'entity_id': 'todo.shopping_list', 'item': 'Eggs'})])
        self.assertTrue(self.call(tb, 'claire', 'shop_add', {'items': ['a'] * 16})[1])
        self.assertTrue(self.call(tb, 'claire', 'shop_add', {'items': ['z' * 81]})[1])
        tb = self.box(live=False)
        self.assertTrue(self.call(tb, 'claire', 'shop_add', {'items': ['tea']})[0].startswith('dry'))
        self.assertEqual(self.app.ha.calls, [])

    def test_phone_lookup_clara_only_and_validated(self):
        tb = self.box()
        self.assertTrue(self.call(tb, 'rob', 'phone_lookup', {'number': '01234567890'})[1])
        self.assertTrue(self.call(tb, 'clara', 'phone_lookup', {'number': 'DROP TABLE'})[1])
        self.answers.append({'organic': [{'title': 'Acme Ltd', 'snippet': 'a firm', 'link': 'http://x.test'}]})
        txt, err = self.call(tb, 'clara', 'phone_lookup', {'number': '01234 567890'})
        self.assertFalse(err); self.assertIn('Acme Ltd', txt); self.assertIn('unverified', txt)
        self.assertEqual(self.sent[0][2]['q'], '"01234567890" OR "+441234567890" OR "01234 567890"')

    def test_email_switch_limits_and_dry(self):
        tb = self.box()
        good = {'to': ['a@b.co'], 'subject': 'Hi', 'body': 'Hello there', 'return_to': 'me@x.co'}
        self.assertIn('OFF', self.call(tb, 'rob', 'send_email', good)[0])
        self.assertTrue(self.call(tb, 'claire', 'send_email', dict(good, to=['bad']))[1])
        self.assertTrue(self.call(tb, 'claire', 'send_email', dict(good, return_to='nope'))[1])
        txt, err = self.call(tb, 'claire', 'send_email', good)
        self.assertEqual((txt, err), ('sent', False))
        url, auth, body = self.sent[0]
        self.assertEqual((url, auth, body['confirmed']), ('http://mail.test/send', 'Bearer et', True))
        self.assertIn('Please reply to: me@x.co', body['body']); self.assertIn("Claire's personal assistant", body['body'])
        for _ in range(4):
            self.call(tb, 'claire', 'send_email', good)
        self.assertIn('daily limit', self.call(tb, 'claire', 'send_email', good)[0])
        tb = self.box(live=False, email_enabled=['rob'])
        self.assertIn('[dry]', self.call(tb, 'rob', 'send_email', good)[0])

    def test_system_status_and_speaker(self):
        tb = self.box(health_token='')
        self.assertTrue(self.call(tb, 'rob', 'system_status', {})[0].startswith('UNKNOWN'))
        tb = self.box(); self.answers += [{'status': 'cached'}, {'status': 'dry'}]
        txt, err = self.call(tb, 'rob', 'speak_aloud', {'speaker': 'kitchen', 'text': 'tea is ready'})
        self.assertFalse(err); self.assertEqual(self.sent[0][2]['speaker'], 'kitchen')
        self.assertTrue(self.call(tb, 'rob', 'speak_aloud', {'speaker': 'attic', 'text': 'x'})[1])

    def test_clara_only_mail_and_gifts(self):
        tb = self.box(jobs_url='http://jobs.test', jobs_token='jt')
        self.assertTrue(self.call(tb, 'rob', 'check_mail', {})[1])
        self.answers.append({'plugin': 'mail_inbox', 'ok': True, 'mode': 'live'})
        self.assertEqual(self.call(tb, 'clara', 'check_mail', {}), ('mail_inbox: ok (mode live)', False))
        self.assertEqual(self.sent[0][0], 'http://jobs.test/plugin/mail_inbox/run')
        self.assertTrue(self.call(tb, 'claire', 'gift_append', {'text': 'x'})[1])
        self.assertEqual(self.call(tb, 'clara', 'gift_append', {'text': 'Socks for Dad'}), ('saved', False))
        self.assertIn('Socks for Dad', self.call(tb, 'clara', 'gift_read', {})[0])

    def test_hearth_house_chat_gets_a_smaller_toolbox(self):
        names = {x['name'] for x in M.tools_for('hearth_rob')}
        self.assertTrue({'where_is', 'system_status', 'handoff', 'shop_add', 'brain_search', 'send_message'} <= names)
        for banned in ('send_email', 'send_voice_note', 'calendar_add', 'calendar_delete', 'tell_assistant', 'gift_read', 'check_mail', 'phone_lookup'):
            self.assertNotIn(banned, names)
        self.assertIn('send_email', {x['name'] for x in M.tools_for('rob')})

    def test_hearth_prompt_names_the_person_and_house_role(self):
        import mcp_prompt
        s = mcp_prompt.setup('hearth_claire')
        self.assertIn('This chat is with Claire only', s); self.assertIn('YOU ARE HEARTH', mcp_prompt.header('hearth_claire', 'x'))
        self.assertNotIn('HEARTH (the house', mcp_prompt.setup('rob'))

    def test_voice_choice_list_sample_set_and_use(self):
        tb = self.box()
        self.assertTrue(self.call(tb, 'hearth_rob', 'list_voices', {})[1])          # not for the house chat
        txt, err = self.call(tb, 'claire', 'list_voices', {})
        self.assertFalse(err); self.assertIn('cori: British female', txt); self.assertNotIn('alba', txt); self.assertIn('brimstone: game-character style voice [medium quality]', txt); self.assertLess(txt.index('mei:'), txt.index('picard:')); self.assertIn('default voice', txt)
        self.answers.append({'status': 'sent', 'voice': 'en_GB-alba-medium', 'delivery': 'voice_message'})
        self.assertFalse(self.call(tb, 'claire', 'voice_sample', {'voice': 'cori'})[1])
        self.assertEqual(self.sent[-1][2]['voice'], 'en_GB-cori-high')
        self.assertTrue(self.call(tb, 'claire', 'voice_sample', {'voice': 'nobody'})[1])
        self.assertTrue(self.call(tb, 'claire', 'voice_sample', {'voice': 'alba'})[1])       # not in the library
        self.assertIn('picard: Captain Picard', txt)
        self.assertEqual(self.call(tb, 'claire', 'set_voice', {'voice': 'jarvis'}), ('saved: your voice notes and what you say on the house speakers now use jarvis', False))
        self.assertIn('(yours now)', self.call(tb, 'claire', 'list_voices', {})[0])
        self.answers.append({'status': 'sent'})
        self.call(tb, 'claire', 'send_voice_note', {'text': 'hello'})
        self.assertEqual(self.sent[-1][2]['voice'], 'en_gb-jarvis-high')               # her choice, not the default
        self.answers.append({'status': 'sent'})
        self.call(tb, 'rob', 'send_voice_note', {'text': 'hi'})
        self.assertEqual(self.sent[-1][2]['voice'], 'rob')                              # others keep their default

    def test_speak_aloud_uses_the_chosen_voice(self):
        tb = self.box()
        say = {'speaker': 'kitchen', 'text': 'hello'}
        self.answers += [{'status': 'cached'}, {'status': 'spoken'}]
        self.call(tb, 'claire', 'speak_aloud', say)
        self.assertEqual((self.sent[-1][2]['persona'], self.sent[-1][2]['voice']), ('claire', 'claire'))   # no choice yet: her default
        self.call(tb, 'claire', 'set_voice', {'voice': 'cori'})
        self.answers += [{'status': 'cached'}, {'status': 'spoken'}]
        self.call(tb, 'claire', 'speak_aloud', say)
        self.assertEqual((self.sent[-1][2]['persona'], self.sent[-1][2]['voice']), ('claire', 'en_GB-cori-high'))
        self.answers += [{'status': 'cached'}, {'status': 'spoken'}]
        self.call(tb, 'rob', 'speak_aloud', say)
        self.assertEqual(self.sent[-1][2]['voice'], 'rob')                              # one person's choice never changes another's

    def test_speak_aloud_asks_for_a_filler_only_when_the_clip_must_be_rendered(self):
        say = {'speaker': 'kitchen', 'text': 'hello'}
        tb = self.box()
        self.answers += [{'status': 'dry'}, {'status': 'spoken'}]                        # not cached yet
        self.call(tb, 'rob', 'speak_aloud', say)
        (u1, _, pre), (u2, _, real) = self.sent
        self.assertEqual((u1, pre['dry_run'], 'filler' in pre), ('http://spk.test/prepare', True, False))
        self.assertEqual((u2, real['dry_run'], real['filler']), ('http://spk.test/speak', False, 'One moment'))
        for first in ({'status': 'cached'}, {'status': 'blocked'}, {'status': 'error'}, 'boom'):
            self.sent.clear(); self.answers += [first, {'status': 'spoken'}]
            self.assertFalse(self.call(tb, 'rob', 'speak_aloud', say)[1])
            self.assertEqual(self.sent[-1][0], 'http://spk.test/speak')
            self.assertNotIn('filler', self.sent[-1][2], first)
        tb = self.box(live=False); self.sent.clear(); self.answers.append({'status': 'dry'})
        self.call(tb, 'rob', 'speak_aloud', say)                                         # dry assistant: no question, no filler
        self.assertEqual([(u, 'filler' in b) for u, _, b in self.sent], [('http://spk.test/speak', False)])

    def test_voice_samples_are_rate_limited(self):
        tb = self.box()
        for _ in range(4):
            self.answers.append({'status': 'sent'}); self.assertFalse(self.call(tb, 'rob', 'voice_sample', {'voice': 'ryan'})[1])
        self.assertIn('4 samples', self.call(tb, 'rob', 'voice_sample', {'voice': 'ryan'})[0])


if __name__ == '__main__':
    unittest.main()

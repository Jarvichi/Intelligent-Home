"""Buttons (0.33.0): a click on the Gateway is answered and queued; someone else's click is ignored. All fakes, no network."""
import os, sys, tempfile, threading, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import gateway as gw
from discord_io import DiscordError
from store import PersonaStore
from main import Assistant

PERSON, OTHER = '42', '77'


def interaction(user=PERSON, cid='ih:yes', guild=None):
    d = {'id': '900', 'token': 'tok/en', 'type': 3, 'user': {'id': user}, 'data': {'custom_id': cid},
         'message': {'id': '555', 'content': 'Shall I?'}}
    if guild:
        d['guild_id'] = guild
    return {'op': gw.OP_DISPATCH, 's': 5, 't': 'INTERACTION_CREATE', 'd': d}


class FakeDiscord:
    def __init__(self):
        self.answers, self.sent, self.fail_buttons, self.fail_answer = [], [], False, False
    def answer_click(self, iid, token, text=None):
        if self.fail_answer:
            raise DiscordError('http 500')
        self.answers.append((iid, text))
    def send_buttons(self, ch, text, buttons):
        if self.fail_buttons:
            raise DiscordError('http 500')
        self.sent.append(buttons); return '777'
    def call(self, m, p, b=None):
        return {'id': '888'}
    def react(self, *a):
        pass


class ClickTests(unittest.TestCase):
    def make(self):
        a = Assistant.__new__(Assistant)
        self.tmp = tempfile.TemporaryDirectory()
        a.clock = lambda: 1000.0; a.log = lambda *x: None
        a.cfg = {'pp': {'user_id': PERSON, 'live': True}}; a.opts = {'mode': 'live'}
        a.stores = {'pp': PersonaStore(self.tmp.name, 'pp', a.clock)}
        a.discord = {'pp': FakeDiscord()}; a._channel = lambda k: 'ch'
        a.wake_events = {'pp': threading.Event()}
        a._count_out = lambda *x: None
        return a

    def test_session_turns_own_click_into_action(self):
        s = gw.Session('t', PERSON)
        acts = s.on_payload(interaction(), 0)
        self.assertEqual(acts[0][0], gw.A_CLICK)
        self.assertTrue(acts[0][1]['mine']); self.assertEqual(acts[0][1]['msg_id'], '555')

    def test_session_marks_other_user_and_skips_server_clicks(self):
        s = gw.Session('t', PERSON)
        self.assertFalse(s.on_payload(interaction(user=OTHER), 0)[0][1]['mine'])
        self.assertEqual(s.on_payload(interaction(guild='9'), 0), [])

    def test_no_new_intent(self):
        self.assertEqual(gw.INTENTS, gw.INTENT_DIRECT_MESSAGES | gw.INTENT_DIRECT_MESSAGE_REACTIONS)

    def info(self, user=PERSON, cid='ih:no'):
        s = gw.Session('t', PERSON)
        return s.on_payload(interaction(user=user, cid=cid), 0)[0][1]

    def test_own_click_is_answered_and_queued(self):
        a = self.make()
        self.assertTrue(a.handle_click('pp', self.info()))
        self.assertIn('No', a.discord['pp'].answers[0][1])
        st = a.stores['pp']
        lines = st._lines('inbox')
        self.assertEqual(len(lines), 1); self.assertIn('"button"', lines[0]); self.assertIn('"no"', lines[0])
        self.assertTrue(a.wake_events['pp'].is_set())

    def test_other_users_click_is_acknowledged_and_ignored(self):
        a = self.make()
        self.assertFalse(a.handle_click('pp', self.info(user=OTHER)))
        self.assertEqual(a.discord['pp'].answers, [('900', None)])
        self.assertEqual(a.stores['pp']._lines('inbox'), [])

    def test_unknown_button_is_ignored(self):
        a = self.make()
        self.assertFalse(a.handle_click('pp', self.info(cid='ih:evil')))
        self.assertEqual(a.stores['pp']._lines('inbox'), [])

    def test_failed_answer_queues_nothing(self):
        a = self.make(); a.discord['pp'].fail_answer = True
        self.assertFalse(a.handle_click('pp', self.info()))
        self.assertEqual(a.stores['pp']._lines('inbox'), [])

    def test_ask_with_buttons_and_fallback(self):
        a = self.make()
        a.is_live = lambda k: True; a._auto_reply = lambda k, b: False
        code, r = a.ask('pp', {'text': 'Shall I?', 'buttons': True})
        self.assertEqual((code, r['msg_id']), (200, '777'))
        self.assertEqual([b[1] for b in a.discord['pp'].sent[0]], ['ih:yes', 'ih:no', 'ih:unsure'])
        a.discord['pp'].fail_buttons = True
        code, r = a.ask('pp', {'text': 'Shall I?', 'buttons': True})
        self.assertEqual((code, r['msg_id']), (200, '888'))   # emoji path


if __name__ == '__main__':
    unittest.main()

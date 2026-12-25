"""Spoken chat (task 760): /voice/ask waits for voice_reply; late replies are refused; only allowed personas."""
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import voicechat
import persona_work


class Store:
    def __init__(self): self.events = []
    def append_event(self, ev):
        ev = dict(ev, id=len(self.events) + 1); self.events.append(ev); return ev


class App:
    def __init__(self): self.stores = {'clara': Store(), 'rob': Store()}


class T(unittest.TestCase):
    def test_answer_comes_back(self):
        app = App(); v = voicechat.VoiceChat(app, wait_s=5)
        def persona():
            for _ in range(100):
                if app.stores['clara'].events:
                    break
                time.sleep(0.01)
            ev = app.stores['clara'].events[0]
            self.assertEqual(ev['type'], 'voice')
            self.assertEqual(v.reply('clara', ev['voice_id'], 'It is  sunny.'), ('spoken reply handed over', False))
        th = threading.Thread(target=persona); th.start()
        code, res = v.ask({'persona': 'clara', 'text': 'What is the weather?', 'device': 'kitchen screen'})
        th.join()
        self.assertEqual(code, 200)
        self.assertTrue(res['answered'])
        self.assertEqual(res['reply'], 'It is sunny.')
        self.assertEqual(v.slots, {})

    def test_timeout_then_late_reply_refused(self):
        app = App(); v = voicechat.VoiceChat(app, wait_s=0.05)
        code, res = v.ask({'persona': 'clara', 'text': 'hello'})
        self.assertFalse(res['answered'])
        self.assertEqual(res['reply'], voicechat.LATE)
        vid = app.stores['clara'].events[0]['voice_id']
        msg, err = v.reply('clara', vid, 'hi')
        self.assertTrue(err)
        self.assertIn('too late', msg)

    def test_other_persona_cannot_answer_or_be_asked(self):
        app = App(); v = voicechat.VoiceChat(app, wait_s=0.05)
        self.assertEqual(v.ask({'persona': 'rob', 'text': 'hi'})[0], 404)
        self.assertEqual(v.ask({'persona': 'nobody', 'text': 'hi'})[0], 404)
        self.assertEqual(v.ask({'persona': 'clara', 'text': '  '})[0], 400)
        v.slots['abc'] = {'key': 'clara', 'evt': threading.Event(), 'reply': None}
        self.assertTrue(v.reply('rob', 'abc', 'hi')[1])
        self.assertTrue(v.reply('clara', 'abc', '')[1])
        self.assertFalse(v.reply('clara', 'abc', 'ok')[1])
        self.assertTrue(v.reply('clara', 'abc', 'again')[1])   # only one answer

    def test_render_and_device_cleaned(self):
        app = App(); v = voicechat.VoiceChat(app, wait_s=0.01)
        v.ask({'persona': 'clara', 'text': 'x' * 900, 'device': 'kitchen<script>'})
        ev = app.stores['clara'].events[0]
        self.assertEqual(len(ev['text']), voicechat.TEXT_MAX)
        self.assertEqual(ev['device'], 'kitchenscript')
        line = persona_work.Work.render(persona_work.Work.__new__(persona_work.Work), 'clara', ev)
        self.assertIn('SPOKEN', line)
        self.assertIn('voice_reply(voice_id=%s' % ev['voice_id'], line)
        self.assertIn('never say private things', line)


if __name__ == '__main__':
    unittest.main()

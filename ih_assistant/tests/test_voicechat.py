"""Spoken chat (task 760): /voice/ask waits for voice_reply; late replies are refused; only allowed personas."""
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import voicechat
import persona_work
import mcp_extra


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

    def test_speak_aloud_on_the_screen_is_refused_only_in_a_spoken_turn(self):
        class Tb(mcp_extra.ExtraTools):
            def _post_json(self, url, tok, path, body, timeout):
                sent.append(body['speaker']); return 200, {'status': 'spoken'}
            def chosen_voice(self, key): return None
        sent, docs = [], {}
        app = App(); app.opts = {'speaker_url': 'http://spk.test', 'speaker_token': 't'}; app.is_live = lambda k: False; app.clock = lambda: 1000.0
        app.voice = voicechat.VoiceChat(app, wait_s=0.01); app.work = persona_work.Work(app)
        app.work.state = lambda k: docs.get(k, {})
        tb = Tb(); tb.app = app
        say = lambda sp: tb.t_speak_aloud('clara', {'speaker': sp, 'text': 'hello'})
        say('clara_screen')                                                                  # a reminder, nobody talking
        app.voice.slots['v'] = {'key': 'clara', 'evt': threading.Event(), 'reply': None}      # question waiting
        msg, err = say('clara_screen')
        self.assertIn('not played', msg); self.assertFalse(err)
        app.voice.slots.clear(); docs['clara'] = {'inflight': {'at': 999.0, 'spoken': True}}  # answered, same turn
        self.assertIn('not played', say('clara_screen')[0])
        say('kitchen')
        docs['clara'] = {'inflight': {'at': 999.0, 'spoken': False}}
        say('clara_screen')
        self.assertEqual(sent, ['clara_screen', 'kitchen', 'clara_screen'])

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


class FollowUp(unittest.TestCase):
    def ask(self, v, app, device='kitchen', answer=True):
        class Now(Store):
            def append_event(s, ev):
                if answer:
                    v.reply('clara', ev['voice_id'], 'ok')
                return ev
        app.stores['clara'] = Now()
        return v.ask({'persona': 'clara', 'text': 'hi', 'device': device})[1]['continue']

    def test_three_in_a_row_then_stop(self):
        t = [1000.0]
        app = App(); v = voicechat.VoiceChat(app, wait_s=0.01, clock=lambda: t[0])
        self.assertEqual([self.ask(v, app) for _ in range(5)], [True, True, True, False, True])

    def test_pause_or_other_screen_starts_again_and_late_stops(self):
        t = [1000.0]
        app = App(); v = voicechat.VoiceChat(app, wait_s=0.01, clock=lambda: t[0])
        for _ in range(3):
            self.ask(v, app)
        self.assertTrue(self.ask(v, app, device='snug'))
        t[0] += 600
        self.assertEqual([self.ask(v, app) for _ in range(4)], [True, True, True, False])
        self.assertFalse(self.ask(v, app, answer=False))


class Closing(unittest.TestCase):
    def talk(self, v, app, text, reply='Here you are.'):
        class Now(Store):
            def append_event(s, ev):
                s.events.append(ev)
                v.reply('clara', ev['voice_id'], reply)
                return ev
        app.stores['clara'] = Now()
        res = v.ask({'persona': 'clara', 'text': text, 'device': 'kitchen'})[1]
        return res['reply'], res['continue'], app.stores['clara'].events

    def test_what_ends_a_conversation(self):
        for text, kind in (('Okay.', 'thanks'), ('Thanks, Clara.', 'thanks'), ('Okay, bye!', 'bye'), ('Good night, love', 'bye'),
                           ("No, that's all.", 'done'), ('Never mind', 'done'), ('No thanks', 'thanks')):
            self.assertEqual(voicechat.closing(text, False), kind, text)
        for text in ('Okay, what is the weather?', 'Thanks for that, now tell me about Gerald', 'Stop the timer', 'Next', 'Clara', 'Yes'):
            self.assertEqual(voicechat.closing(text, False), '', text)
        self.assertEqual(voicechat.closing('Okay, thanks.', True), '')     # an answer to her question
        self.assertEqual(voicechat.closing("No, that's all", True), 'done')

    def test_a_closing_follow_up_gets_no_turn_and_no_mic(self):
        for text, said in (('Okay.', ' '), ('Thanks Clara', "You're welcome!"), ('Okay bye', 'Bye!'), ('Night night', 'Night night!')):
            app = App(); v = voicechat.VoiceChat(app, wait_s=1)
            self.assertTrue(self.talk(v, app, 'How are you?')[1])
            reply, again, events = self.talk(v, app, text)
            self.assertEqual((reply, again, events, v.chains), (said, False, [], {}), text)

    def test_okay_to_her_question_is_an_answer(self):
        app = App(); v = voicechat.VoiceChat(app, wait_s=1)
        self.talk(v, app, 'I am bored', 'Shall we go to the garden?')
        reply, again, events = self.talk(v, app, 'Okay', 'Off we go.')
        self.assertEqual((reply, again, len(events)), ('Off we go.', True, 1))

    def test_a_goodbye_that_opens_gets_a_turn_but_no_mic(self):
        app = App(); v = voicechat.VoiceChat(app, wait_s=1)
        reply, again, events = self.talk(v, app, 'Good night', 'Sleep tight.')
        self.assertEqual((reply, again), ('Sleep tight.', False))
        self.assertIn('ending the conversation', voicechat.render(events[0]))

    def test_her_goodbye_closes_the_mic(self):
        for said in ('Right, I am off. Bye!', 'See you later, Andrew.', 'Night night.'):
            app = App(); v = voicechat.VoiceChat(app, wait_s=1)
            self.assertFalse(self.talk(v, app, 'I am going out', said)[1], said)
        app = App(); v = voicechat.VoiceChat(app, wait_s=1)
        self.assertTrue(self.talk(v, app, 'hello', 'Did you say bye to Gerald?')[1])


class Noise(unittest.TestCase):
    def test_noise_gets_no_turn_and_silence_back(self):
        app = App(); v = voicechat.VoiceChat(app, wait_s=5)
        for text in ('Thank you.', ' you', '...', '\u041e, \u043d\u0435\u0442.', '[BLANK_AUDIO]', '(music)', 'Um, uh...', 'Thanks for watching!', 'the the the the the the the the'):
            code, res = v.ask({'persona': 'clara', 'text': text})
            self.assertEqual((code, res['reply'], res['continue']), (200, ' ', False), text)
        self.assertEqual(app.stores['clara'].events, [])
        self.assertEqual(v.slots, {})

    def test_short_real_answers_pass(self):
        for text in ('Yes.', 'No', 'Okay.', 'Okay, thanks.', 'Stop', 'Uh huh', 'Thank you, that was lovely', 'No no no', '5'):
            self.assertEqual(voicechat.noise(text), '', text)

    def test_noise_ends_the_follow_up_chain(self):
        app = App(); v = voicechat.VoiceChat(app, wait_s=0.01)
        v.chains[('clara', 'kitchen')] = (2, 10 ** 9, False)
        v.ask({'persona': 'clara', 'text': 'Thank you.', 'device': 'kitchen'})
        self.assertEqual(v.chains, {})

    def test_persona_is_told_it_may_be_misheard(self):
        self.assertIn('may be misheard', voicechat.render({'id': 1, 'text': 'x', 'voice_id': 'a'}))


class ADB:
    def __init__(self, rows=None, fail=False): self.rows, self.fail = rows or [], fail
    def journal_rows(self, persona, limit, before=None, kind=None):
        if self.fail: raise RuntimeError('db')
        assert persona == 'clara'
        return self.rows[:limit]


class ScreenJournal(unittest.TestCase):
    def app(self, **kw):
        a = App(); a.adb = ADB(**kw); return a

    def test_newest_and_older(self):
        rows = [{'id': 2, 'day': '2026-12-25', 'kind': 'poem', 'text': 'Snow  on the\nhob'}, {'id': 1, 'day': '2026-12-24', 'kind': 'noticing', 'text': 'x'}]
        self.assertEqual(voicechat.screen_journal(self.app(rows=rows)), (200, 'poem, 2026-12-25\nSnow on the hob'))
        self.assertEqual(voicechat.screen_journal(self.app(rows=rows), 1)[1].split('\n')[0], 'noticing, 2026-12-24')
        self.assertEqual(voicechat.screen_journal(self.app(rows=rows), 5), (200, 'That is my oldest entry.'))

    def test_empty_long_and_db_down(self):
        self.assertEqual(voicechat.screen_journal(self.app()), (200, 'My journal is empty so far.'))
        code, txt = voicechat.screen_journal(self.app(rows=[{'id': 1, 'day': 'd', 'kind': 'other', 'text': 'y' * 2000}]))
        self.assertTrue(txt.endswith('...'))
        self.assertLessEqual(len(txt.split('\n', 1)[1]), voicechat.SCREEN_MAX)
        self.assertEqual(voicechat.screen_journal(self.app(fail=True))[0], 503)


if __name__ == '__main__':
    unittest.main()

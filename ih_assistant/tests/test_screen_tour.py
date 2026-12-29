"""Room tours on Clara's screen: walk first, describe after. Fake Home Assistant and clock; no threads left to chance."""
import os, sys, unittest, urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import mcp_toolbox as M
import screen_tour
import voicechat

PLACE = 'select.clara_screen_clara_place'
START = 'services/assist_satellite/start_conversation'
ANNOUNCE = 'services/assist_satellite/announce'


class HA:
    def __init__(self):
        self.calls, self.states, self.refuse = [], {PLACE: 'library', screen_tour.SATELLITE: 'idle', screen_tour.VOICE_STATE: 'idle'}, False
        self.states.update({e: want for e, want, _ in screen_tour.NEEDED})

    def state(self, e): return self.states.get(e)

    def call_service(self, domain, service, data=None):
        self.calls.append((service, data.get('option') or data.get('name')))

    def post(self, path, data=None, timeout=30):
        if self.refuse and path == START:
            raise urllib.error.HTTPError(path, 500, 'no', {}, None)
        self.calls.append((path, data.get('start_message') or data.get('message')))


class Store:
    def __init__(self): self.events = []
    def append_event(self, ev): self.events.append(ev)


class App:
    def __init__(self):
        self.ha, self.live, self.t, self.opts, self.stores = HA(), True, 0.0, {'api_token': 't'}, {'clara': Store()}
        self.tour = screen_tour.Tour(self)
        self.voice = voicechat.VoiceChat(self)

    def log(self, m): pass
    def is_live(self, k): return self.live
    def clock(self): return self.t
    def sleep(self, s): self.t += s


class Base(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.jobs = []
        p = mock.patch.object(screen_tour.threading, 'Thread', lambda target, args, daemon: mock.Mock(start=lambda: self.jobs.append(args[0])))
        p.start()
        self.addCleanup(p.stop)

    def face(self, **a):
        r = M.Toolbox(self.app, 8830).call('clara', 'screen_face', a)
        return r['content'][0]['text'], r['isError']

    def waiting(self):
        self.app.voice.slots['v1'] = {'key': 'clara', 'evt': mock.Mock(), 'reply': None, 'tour': None}

    def tour(self):
        self.waiting()
        text, err = self.face(place='ballroom', then_say='It has a sprung floor. Next?')
        self.assertFalse(err, text)
        return text, self.jobs[-1]


class Tours(Base):
    def test_walks_first_then_describes(self):
        text, job = self.tour()
        self.assertIn('Let me take you to the ballroom', text)
        self.assertEqual(self.app.ha.calls, [])          # nothing moves while she is thinking
        self.assertIs(self.app.voice.slots['v1']['tour'], job)
        self.app.tour.heard(job)
        self.app.tour.run(job)
        self.assertEqual(self.app.ha.calls, [('select_option', 'ballroom'), (START, 'It has a sprung floor. Next?')])
        self.assertGreaterEqual(self.app.t, screen_tour.WALK_S)
        self.assertEqual(self.app.tour.after(), 'ballroom')

    def test_normal_description_when_there_is_no_walk(self):
        cases = [(PLACE, 'ballroom')] + [(e, 'unavailable') for e, _, _ in screen_tour.NEEDED]
        for entity, value in cases:
            self.setUp()
            self.app.ha.states[entity] = value
            self.waiting()
            text, err = self.face(place='ballroom', then_say='x')
            self.assertFalse(err)
            self.assertIn('NOT used', text, entity)
            self.assertEqual((self.jobs, self.app.ha.calls), ([], [('select_option', 'ballroom')]), entity)

    def test_not_in_a_spoken_conversation(self):
        self.assertIn('NOT used', self.face(place='ballroom', then_say='x')[0])
        self.assertEqual(self.jobs, [])

    def test_bad_input_and_dry(self):
        self.waiting()
        for bad in ({'gesture': 'nod', 'then_say': 'x'}, {'place': 'ballroom', 'then_say': ' '}, {'place': 'ballroom', 'then_say': 'x' * 501}):
            self.assertTrue(self.face(**bad)[1], bad)
        self.app.live = False
        self.face(place='ballroom', then_say='x')
        self.assertEqual((self.jobs, self.app.ha.calls), ([], []))

    def test_newer_line_drops_the_description_but_she_still_moves(self):
        _, job = self.tour()
        self.app.tour.heard(job)
        self.app.tour.hush()
        self.app.tour.run(job)
        self.assertEqual(self.app.ha.calls, [('select_option', 'ballroom')])

    def test_newer_place_replaces_it(self):
        _, job = self.tour()
        self.face(place='attic')
        self.app.tour.run(job)
        self.assertEqual(self.app.ha.calls, [('select_option', 'attic')])

    def test_busy_screen_says_nothing(self):
        _, job = self.tour()
        self.app.tour.heard(job)
        self.app.ha.states[screen_tour.SATELLITE] = 'listening'
        self.app.tour.run(job)
        self.assertEqual(self.app.ha.calls, [('select_option', 'ballroom')])

    def test_talk_during_the_walk_drops_it(self):
        _, job = self.tour()
        self.app.tour.heard(job)
        nap = self.app.sleep

        def sleep(s):
            if s == screen_tour.WALK_S:
                self.app.ha.states[screen_tour.SATELLITE] = 'listening'
            nap(s)
        self.app.sleep = sleep
        self.app.tour.run(job)
        self.assertEqual(self.app.ha.calls, [('select_option', 'ballroom')])

    def test_refused_start_is_announced(self):
        _, job = self.tour()
        self.app.tour.heard(job)
        self.app.ha.refuse = True
        self.app.tour.run(job)
        self.assertEqual(self.app.ha.calls[-1], (ANNOUNCE, 'It has a sprung floor. Next?'))


class Asking(Base):
    def test_tour_answer_does_not_reopen_the_mic_and_the_next_line_has_context(self):
        app, jobs = self.app, self.jobs

        def append(store, ev):      # stands in for the persona: it answers at once
            self.face(place='ballroom', then_say='Look up.')
            app.voice.reply('clara', ev['voice_id'], 'Let me take you to the ballroom')
        app.stores['clara'] = type('Persona', (), {'append_event': append})()
        code, res = app.voice.ask({'persona': 'clara', 'text': 'show me round'})
        self.assertEqual((code, res['continue'], res['answered']), (200, False, True))
        self.assertTrue(jobs[0]['heard'].is_set() and not jobs[0]['hush'])
        app.tour.run(jobs[0])
        app.stores['clara'] = store = Store()
        app.voice.wait_s = 0
        app.voice.ask({'persona': 'clara', 'text': 'next'})
        self.assertEqual(store.events[0]['after_tour'], 'ballroom')
        self.assertIn('just described the ballroom', voicechat.render(dict(store.events[0], id=1)))


if __name__ == '__main__':
    unittest.main()

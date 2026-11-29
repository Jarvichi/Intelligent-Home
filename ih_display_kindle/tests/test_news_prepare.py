"""Kindle news: prepare the speech ahead (POST /prepare on ih_speaker), filler on READ ALOUD. Fakes only: no network, no audio."""
import io
import json
import os
import sys
import threading
import unittest
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import news_speaker  # noqa: E402
import news_pages  # noqa: E402
from test_news import FakeNews, Response, SurfaceTests, STORIES  # noqa: E402

STORY = {'title': 'Head.', 'summary': 'The summary.'}


class Recorder:
    def __init__(self, answer=b'{"status": "prepared", "duration_s": 3.2}', fail=None):
        self.calls, self.answer, self.fail = [], answer, fail

    def __call__(self, request, timeout=0):
        self.calls.append((request.full_url, json.loads(request.data), request.get_header('Authorization'), timeout))
        if self.fail:
            raise self.fail(request)
        return Response(self.answer)


def speaker(opener, now=lambda: 1000.0, logs=None, **kw):
    return news_speaker.NewsSpeaker('http://speaker.test:8831', 'tok', opener=opener, clock=now, background=False, log=(logs.append if logs is not None else lambda t: None), **kw)


def http404(request):
    return urllib.error.HTTPError(request.full_url, 404, 'Not Found', {}, io.BytesIO(b'{"ok": false}'))


class PrepareTests(unittest.TestCase):
    def test_request_shape_has_no_play_fields(self):
        rec, logs = Recorder(), []
        s = speaker(rec, logs=logs)
        s.choose(2)
        self.assertTrue(s.prepare(STORY))
        url, body, auth, timeout = rec.calls[0]
        self.assertEqual((url, auth), ('http://speaker.test:8831/prepare', 'Bearer tok'))
        self.assertEqual(body, {'text': 'Head. The summary.', 'persona': 'hearth', 'speaker': 'snug', 'voice': 'en_gb-jarvis-high', 'dry_run': False})
        self.assertGreaterEqual(timeout, 60)
        self.assertEqual(logs, ['news prepare: prepared for snug 3.2s'])
        self.assertNotIn('Head', logs[0])

    def test_once_per_story_and_voice_then_again_after_it_expires(self):
        rec, clock = Recorder(), [1000.0]
        s = speaker(rec, now=lambda: clock[0])
        s.prepare(STORY)
        s.prepare(STORY)
        s.choose(3)   # another speaker, same voice: the clip is the same
        s.prepare(STORY)
        self.assertEqual(len(rec.calls), 1)
        s.voice = 'other-voice'
        s.prepare(STORY)
        self.assertEqual(len(rec.calls), 2)
        clock[0] += news_speaker.PREPARE_KEEP_S + 1
        s.prepare(STORY)
        self.assertEqual(len(rec.calls), 3)

    def test_a_failed_prepare_is_retried_later_not_at_once(self):
        rec, clock = Recorder(b'{"status": "error", "reason": "clip not ready"}'), [1000.0]
        logs = []
        s = speaker(rec, now=lambda: clock[0], logs=logs)
        s.prepare(STORY)
        s.prepare(STORY)
        self.assertEqual(len(rec.calls), 1)
        self.assertEqual(logs, ['news prepare: error for kitchen (clip not ready)'])
        clock[0] += news_speaker.PREPARE_RETRY_S + 1
        s.prepare(STORY)
        self.assertEqual(len(rec.calls), 2)

    def test_old_speaker_without_prepare_degrades_quietly(self):
        rec, clock, logs = Recorder(fail=http404), [1000.0], []
        s = speaker(rec, now=lambda: clock[0], logs=logs)
        self.assertTrue(s.prepare(STORY))
        self.assertFalse(s.prepare({'title': 'Another', 'summary': 'One.'}))   # left alone for a while
        self.assertEqual(len(rec.calls), 1)
        self.assertEqual(len(logs), 1)
        self.assertIn('no /prepare', logs[0])
        clock[0] += news_speaker.PREPARE_OFF_S + 1
        s.prepare({'title': 'Another', 'summary': 'One.'})
        self.assertEqual(len(rec.calls), 2)

    def test_network_errors_never_raise(self):
        s = speaker(Recorder(fail=lambda r: TimeoutError('slow')))
        self.assertTrue(s.prepare(STORY))
        bad = speaker(lambda *a, **k: (_ for _ in ()).throw(ValueError('x')))
        bad.prepare(STORY)
        self.assertFalse(s.prepare(None))
        self.assertFalse(s.prepare({'title': '', 'summary': ''}))
        s.log = lambda t: (_ for _ in ()).throw(RuntimeError('log broke'))
        s.prepare({'title': 'X', 'summary': 'Y.'})   # even a broken logger does not escape

    def test_dry_speaker_sends_nothing(self):
        rec = Recorder()
        s = news_speaker.NewsSpeaker('', '', opener=rec, background=False)
        self.assertFalse(s.prepare(STORY))
        self.assertEqual(rec.calls, [])

    def test_bounded_concurrency_and_never_blocks(self):
        gate, started = threading.Event(), []

        def slow(request, timeout=0):
            started.append(1)
            gate.wait(5)
            return Response(b'{"status": "prepared"}')
        s = news_speaker.NewsSpeaker('http://speaker.test', 'tok', opener=slow, background=True, log=lambda t: None)
        self.addCleanup(gate.set)
        results = [s.prepare({'title': 'T%d' % i, 'summary': 'S.'}) for i in range(5)]   # returns at once although every call waits
        self.assertEqual(results.count(True), news_speaker.PREPARE_PARALLEL)
        for _ in range(100):
            if len(started) == news_speaker.PREPARE_PARALLEL:
                break
            threading.Event().wait(0.02)
        self.assertEqual(len(started), news_speaker.PREPARE_PARALLEL)
        gate.set()

    def test_quiet_hours_do_not_stop_a_silent_prepare(self):
        import datetime
        night = datetime.datetime(2026, 12, 1, 2, 0).astimezone().timestamp()
        rec = Recorder()
        s = speaker(rec, now=lambda: night)
        self.assertTrue(s.prepare(STORY))


class ReadAloudTests(unittest.TestCase):
    def test_read_sends_the_filler_and_returns_at_once(self):
        gate = threading.Event()
        seen = []

        def opener(request, timeout=0):
            seen.append(json.loads(request.data))
            gate.wait(5)
            return Response(b'{"status": "spoken"}')
        s = news_speaker.NewsSpeaker('http://speaker.test', 'tok', opener=opener, clock=lambda: __import__('datetime').datetime(2026, 12, 1, 12).timestamp(), background=True, log=lambda t: None)
        self.addCleanup(gate.set)
        self.assertEqual(s.read(STORY), {'ok': True})   # does not wait for the speaker
        for _ in range(100):
            if seen:
                break
            threading.Event().wait(0.02)
        self.assertEqual(seen[0]['filler'], 'one moment')
        gate.set()


class SurfaceHooks(unittest.TestCase):
    """Drawing the screens prepares the speech. Re-uses the surface fakes of test_news."""
    make = SurfaceTests.make

    def make_with(self, rec):
        s = speaker(rec)
        return self.make(news=FakeNews(), speaker=s), s

    def texts(self, rec):
        return [c[1]['text'] for c in rec.calls if c[0].endswith('/prepare')]

    def test_story_page_one_prepares_its_own_read_aloud_text(self):
        rec = Recorder()
        surface, s = self.make_with(rec)
        _, zones = surface.build('story', 10, 'asap')
        read = [z['action'] for z in zones if z['action'].get('kind') == 'news_read'][0]
        self.assertEqual(self.texts(rec), [news_speaker.speech({'title': read['title'], 'summary': read['summary']})])   # exactly what the tap will send
        surface.build('story', 10, 'asap')
        self.assertEqual(len(rec.calls), 1)   # once

    def test_later_article_pages_prepare_nothing(self):
        rec = Recorder()
        surface, s = self.make_with(rec)
        surface.build('story', 11, 'asap')   # story 1, article page 2 (page number = story * 10 + page)
        # the one-page sample article is clamped to page 1, so force a longer text
        long_text = ' '.join(['Sentence number %d is here.' % i for i in range(120)])
        surface.news = type('N', (FakeNews,), {'story_text': lambda self, i: [long_text]})()
        rec.calls.clear()
        _, zones = surface.build('story', 31, 'asap')
        self.assertEqual(self.texts(rec), [])

    def test_list_page_prepares_the_first_three_stories(self):
        rec = Recorder()
        surface, s = self.make_with(rec)
        surface.build('news', 0, 'asap')
        self.assertEqual(len(self.texts(rec)), 3)
        self.assertEqual(self.texts(rec)[0], news_speaker.speech({'title': STORIES[0]['title'], 'summary': STORIES[0]['summary']}))
        surface.build('news', 0, 'asap')
        self.assertEqual(len(rec.calls), 3)

    def test_a_missing_prepare_does_not_change_the_frame(self):
        rec = Recorder(fail=http404)
        surface, s = self.make_with(rec)
        image, zones = surface.build('news', 0, 'asap')
        self.assertTrue(image)
        self.assertTrue(zones)
        surface.build('story', 10, 'asap')

    def test_no_speaker_no_calls(self):
        surface = self.make(news=FakeNews(), speaker=None)
        surface.build('news', 0, 'asap')
        surface.build('story', 10, 'asap')


if __name__ == '__main__':
    unittest.main()

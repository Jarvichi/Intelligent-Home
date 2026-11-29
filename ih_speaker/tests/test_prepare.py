"""ih_speaker /prepare, no streaming fallback for long text, richer status, readable HA errors, WAV header repair. Fakes only: no network, no audio."""
import io
import json
import os
import struct
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'))
import main as appmain   # noqa: E402
import speaker as sp     # noqa: E402
from test_cache import BED, FakeTTS, PlayHA, build   # noqa: E402
from test_speaker import req   # noqa: E402

LONG = 'This is a long news story that goes on and on. ' * 8   # about 380 characters


def no_sound(ha):
    return [c for c in ha.calls if c[1] in ('play_media', 'speak', 'volume_set', 'media_stop')]


class Prepare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def test_prepare_stores_the_clip_and_plays_nothing(self):
        s, ha, tts, c, _ = build(self.tmp.name)
        r = s.prepare(req(text=LONG))
        self.assertEqual(r['status'], 'prepared')
        self.assertTrue(r['ok'])
        self.assertIn('duration_s', r)
        self.assertEqual(no_sound(ha), [])
        self.assertEqual(c.total()[1], 1)

    def test_prepare_is_idempotent_and_cheap_when_cached(self):
        s, ha, tts, c, _ = build(self.tmp.name)
        self.assertEqual(s.prepare(req(text=LONG))['status'], 'prepared')
        self.assertEqual(s.prepare(req(text=LONG))['status'], 'cached')
        self.assertEqual(len(tts.calls), 1)

    def test_speak_after_prepare_uses_the_cached_clip_without_rendering(self):
        s, ha, tts, c, _ = build(self.tmp.name)
        s.prepare(req(text=LONG))
        r = s.speak(req(text=LONG))
        self.assertEqual((r['status'], r['via']), ('spoken', 'cached clip'))
        self.assertEqual(len(tts.calls), 1)
        self.assertEqual([e for e in ha.events if e[1] == 'speak'], [])

    def test_prepare_ignores_quiet_hours_but_not_permissions_or_length(self):
        s, ha, tts, c, _ = build(self.tmp.name, now=lambda: __import__('datetime').datetime(2026, 11, 18, 2, 0, tzinfo=__import__('datetime').timezone.utc))
        self.assertEqual(s.prepare(req())['status'], 'prepared')
        self.assertEqual(s.prepare(req(speaker='nowhere'))['status'], 'blocked')
        self.assertEqual(s.prepare(req(persona='stranger'))['status'], 'blocked')
        self.assertEqual(s.prepare(req(persona='guest', speaker='bedroom'))['status'], 'blocked')
        self.assertEqual(s.prepare(req(text='x' * 601))['status'], 'blocked')
        self.assertEqual(s.prepare(req(text=' '))['status'], 'blocked')
        self.assertEqual(s.prepare(req(voice='no such voice'))['status'], 'blocked')

    def test_prepare_dry_run_and_dry_mode_store_nothing(self):
        s, ha, tts, c, _ = build(self.tmp.name)
        self.assertEqual(s.prepare(req(dry_run=True))['status'], 'dry')
        self.assertEqual((tts.calls, c.total()[1]), ([], 0))
        s2, ha2, tts2, c2, _ = build(os.path.join(self.tmp.name), mode='dry')
        self.assertEqual(s2.prepare(req())['status'], 'dry')

    def test_prepare_error_has_a_reason(self):
        s, ha, tts, c, _ = build(self.tmp.name, tts=FakeTTS(fail=True))
        r = s.prepare(req(text=LONG))
        self.assertEqual(r['status'], 'error')
        self.assertIn('tts down', r['reason'])

    def test_two_prepares_of_the_same_clip_render_once(self):
        gate, started = threading.Event(), threading.Event()

        class Slow(FakeTTS):
            def __call__(self, e, t, v):
                started.set()
                gate.wait(5)
                return super().__call__(e, t, v)
        s, ha, tts, c, _ = build(self.tmp.name, tts=Slow())
        out = []
        t1 = threading.Thread(target=lambda: out.append(s.prepare(req(text=LONG))['status']))
        t1.start()
        started.wait(5)
        t2 = threading.Thread(target=lambda: out.append(s.prepare(req(text=LONG))['status']))
        t2.start()
        gate.set()
        t1.join(5)
        t2.join(5)
        self.assertEqual(sorted(out), ['cached', 'prepared'])
        self.assertEqual(len(tts.calls), 1)


class LongText(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def test_long_text_never_streams_when_the_render_fails(self):
        s, ha, tts, c, _ = build(self.tmp.name, tts=FakeTTS(fail=True))
        r = s.speak(req(text=LONG))
        self.assertEqual(r['status'], 'error')
        self.assertTrue(r['reason'].startswith('clip not ready'))
        self.assertEqual([e for e in ha.events if e[1] == 'speak'], [])
        self.assertEqual([e for e in ha.events if e[1] == 'play_media'], [])
        self.assertEqual(ha.states[BED]['attributes']['volume_level'], 0.55)   # volume restored

    def test_long_text_never_streams_when_the_render_is_too_slow(self):
        gate = threading.Event()

        class Slow(FakeTTS):
            def __call__(self, e, t, v):
                gate.wait(5)
                return super().__call__(e, t, v)
        old = sp.OBTAIN_WAIT_S
        sp.OBTAIN_WAIT_S = 0.1
        self.addCleanup(setattr, sp, 'OBTAIN_WAIT_S', old)
        self.addCleanup(gate.set)
        s, ha, tts, c, _ = build(self.tmp.name, tts=Slow())
        r = s.speak(req(text=LONG))
        self.assertEqual(r['status'], 'error')
        self.assertIn('still being made', r['reason'])
        self.assertEqual([e for e in ha.events if e[1] in ('speak', 'play_media')], [])

    def test_short_text_still_falls_back_to_tts_speak(self):
        s, ha, tts, c, _ = build(self.tmp.name, tts=FakeTTS(fail=True))
        r = s.speak(req(text='Hello there'))
        self.assertEqual((r['status'], r['via']), ('spoken', 'tts.speak'))
        self.assertIn('tts down', r['clip_note'])

    def test_long_text_without_base_url_keeps_the_old_behaviour(self):
        s, ha, tts, c, _ = build(self.tmp.name, base_url='')
        r = s.speak(req(text=LONG))
        self.assertEqual((r['status'], r['via']), ('spoken', 'tts.speak'))

    def test_filler_then_cached_clip_for_long_text(self):
        s, ha, tts, c, _ = build(self.tmp.name)
        s.seed('voice-h')
        r = s.speak(req(text=LONG, voice='hearth', filler='one moment'))
        self.assertEqual((r['status'], r['via']), ('spoken', 'cached clip'))
        self.assertTrue(r['filler'].startswith('played'))


class Status(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def test_history_records_via(self):
        s, ha, tts, c, _ = build(self.tmp.name)
        s.speak(req())
        self.assertEqual(list(s.history)[-1]['via'], 'cached clip')

    def test_ha_http_error_text_has_status_and_message(self):
        class HTTPFail(PlayHA):
            def call_service(self, d, sv, data=None):
                if sv == 'play_media':
                    body = io.BytesIO(json.dumps({'message': 'Failed to init decoder'}).encode())
                    raise urllib.error.HTTPError('http://supervisor/core/api/services/x?sig=abc123', 500, 'Internal Server Error', {}, body)
                super().call_service(d, sv, data)
        s, ha, tts, c, _ = build(self.tmp.name, ha=HTTPFail())
        r = s.speak(req())
        self.assertEqual(r['status'], 'error')
        self.assertIn('HTTP 500: Failed to init decoder', r['reason'])
        h = list(s.history)[-1]
        self.assertIn('HTTP 500', h['error'])
        self.assertEqual(h['via'], 'cached clip')

    def test_describe_error_hides_secrets_and_is_short(self):
        e = RuntimeError('failed http://h/clip/1.mp3?exp=1&sig=deadbeef with Bearer abc.def and tok-1234 ' + 'x' * 500)
        out = sp.describe_error(e, ('tok-1234',))
        self.assertNotIn('deadbeef', out)
        self.assertNotIn('abc.def', out)
        self.assertNotIn('tok-1234', out)
        self.assertLessEqual(len(out), sp.ERROR_MAX)
        self.assertTrue(out.startswith('RuntimeError: '))
        h = urllib.error.HTTPError('u', 400, 'Bad', {}, io.BytesIO(b'plain text body'))
        self.assertEqual(sp.describe_error(h), 'HTTP 400: plain text body')


class FixWav(unittest.TestCase):
    @staticmethod
    def wav(riff, data_size, pcm=b'\x01\x00' * 100):
        fmt = struct.pack('<4sIHHIIHH', b'fmt ', 16, 1, 1, 22050, 44100, 2, 16)
        return b'RIFF' + struct.pack('<I', riff) + b'WAVE' + fmt + b'data' + struct.pack('<I', data_size) + pcm

    def test_streamed_header_is_repaired(self):
        w = self.wav(0xFFFFFFFF, 0xFFFFFFFF)
        out = sp.fix_wav(w)
        self.assertEqual(struct.unpack('<I', out[4:8])[0], len(w) - 8)
        self.assertEqual(struct.unpack('<I', out[40:44])[0], 200)

    def test_good_wav_and_other_formats_unchanged(self):
        good = self.wav(36 + 200, 200)
        self.assertEqual(sp.fix_wav(good), good)
        self.assertEqual(sp.fix_wav(b'ID3abc'), b'ID3abc')


class Http(unittest.TestCase):
    def test_prepare_route(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        s, ha, tts, c, _ = build(tmp.name)
        srv = ThreadingHTTPServer(('127.0.0.1', 0), appmain.make_handler(s))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        def post(path, body, tok='tok-1234'):
            rq = urllib.request.Request('http://127.0.0.1:%d%s' % (srv.server_address[1], path), data=json.dumps(body).encode(),
                                        headers={'Authorization': 'Bearer ' + tok}, method='POST')
            try:
                with urllib.request.urlopen(rq, timeout=5) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, None
        code, out = post('/prepare', req(text=LONG))
        self.assertEqual((code, out['status']), (200, 'prepared'))
        self.assertEqual(post('/prepare', req(text=LONG))[1]['status'], 'cached')
        self.assertEqual(post('/prepare', req(), tok='wrong')[0], 401)
        self.assertEqual(no_sound(ha), [])


if __name__ == '__main__':
    unittest.main()

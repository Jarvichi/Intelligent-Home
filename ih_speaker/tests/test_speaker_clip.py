"""A clip too large for pyatv is given to the speaker as FLAC. Fake ffmpeg: no audio is made or played. tests/pyatv_check.py does the real decode."""
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'app'))
import main as appmain   # noqa: E402
import voice             # noqa: E402
from test_cache import build   # noqa: E402

INFO = bytes(range(34))
AUDIO = b'\xff\xf8audio-frames'


def block(kind, body, last=False):
    return bytes([kind | (0x80 if last else 0)]) + len(body).to_bytes(3, 'big') + body


FFMPEG_FLAC = b'fLaC' + block(0, INFO) + block(4, b'tags') + block(1, bytes(64), last=True) + AUDIO
BARE_FLAC = b'fLaC' + block(0, INFO, last=True) + AUDIO


def fake_ffmpeg(cmd, **kw):
    with open(cmd[-1], 'wb') as f:
        f.write(FFMPEG_FLAC)
    return subprocess.CompletedProcess(cmd, 0, b'', b'')


class Flac(unittest.TestCase):
    def test_only_streaminfo_is_kept(self):
        self.assertEqual(voice.strip_flac_metadata(FFMPEG_FLAC), BARE_FLAC)
        self.assertEqual(voice.strip_flac_metadata(BARE_FLAC), BARE_FLAC)
        for bad in (b'', b'ID3nonsense', b'fLaC' + block(0, INFO)):
            with self.assertRaises(voice.VoiceError):
                voice.strip_flac_metadata(bad)

    def test_convert(self):
        self.assertEqual(voice.to_speaker_flac(b'x', run=fake_ffmpeg), BARE_FLAC)
        with self.assertRaises(voice.VoiceError):
            voice.to_speaker_flac(b'x', run=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, b'', b''))


class ServedClip(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.spk, _, _, self.cache, _ = build(self.tmp.name)
        self.spk.clock = time.time   # the server checks the link's expiry against the real clock
        srv = ThreadingHTTPServer(('127.0.0.1', 0), appmain.make_handler(self.spk))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.local = 'http://127.0.0.1:%d' % srv.server_port
        real = voice.subprocess.run
        voice.subprocess.run = fake_ffmpeg
        self.addCleanup(setattr, voice.subprocess, 'run', real)

    def fetch(self, size, text):
        data = b'ID3' + bytes(size - 3)
        url = self.spk.clip_url(self.cache.put('tts.piper', '', text, data))
        with urllib.request.urlopen(self.local + url[len(self.spk.cfg['base_url']):]) as r:
            return url, r.headers['Content-Type'], r.read(), data

    def test_small_clip_is_served_as_stored(self):
        url, mime, body, data = self.fetch(voice.SPEAKER_SAFE_BYTES, 'short')
        self.assertIn('.mp3?', url)
        self.assertEqual((mime, body), ('audio/mpeg', data))

    def test_large_clip_is_served_as_flac(self):
        url, mime, body, _ = self.fetch(voice.SPEAKER_SAFE_BYTES + 1, 'long')
        self.assertIn('.flac?', url)
        self.assertEqual((mime, body), ('audio/flac', BARE_FLAC))


class Version(unittest.TestCase):
    def test_reported_version_matches_the_add_on(self):
        with open(os.path.join(HERE, '..', 'config.yaml')) as f:
            self.assertIn('version: "%s"' % appmain.VERSION, f.read())


if __name__ == '__main__':
    unittest.main()

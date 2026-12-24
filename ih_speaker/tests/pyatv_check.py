"""Real check of the clip link with the code Home Assistant uses to stream it: pyatv's InternetSource (with its miniaudio decoder).
No speaker and no sound. Run it by hand: it is not part of the stdlib test run, because it needs `pip install pyatv==0.18.0` and ffmpeg.

It shows that a large MP3 served as it is cannot be started, and that the add-on's own link for the same clip can be, and plays to the end."""
import asyncio
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'app'))
import main as appmain   # noqa: E402
import voice             # noqa: E402
from test_cache import build   # noqa: E402
from pyatv.protocols.raop.audio_source import InternetSource   # noqa: E402

RATE = 44100


def mp3(seconds):
    """Noise as a mono 22050 Hz MP3 (the shape of a Piper clip)."""
    return subprocess.run([voice.FFMPEG, '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'anoisesrc=r=22050:a=0.2:d=%s' % seconds,
                           '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '112k', '-f', 'mp3', 'pipe:1'], check=True, stdout=subprocess.PIPE).stdout


def serve(handler):
    srv = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d' % srv.server_port


def as_stored(data):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header('Content-Type', 'audio/mpeg')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except OSError:
                pass
    return H


async def play(url):
    """Open the link and read every frame, as pyatv does while streaming. -> (seconds of audio, seconds it took to start)."""
    began = time.monotonic()
    source = await InternetSource.open(url, RATE, 2, 2)
    started, got = time.monotonic() - began, 0
    try:
        while True:
            frames = await source.readframes(352)
            if not frames:
                return got / (RATE * 4), started
            got += len(frames)
    finally:
        await source.close()


def main():
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        spk, _, _, cache, _ = build(tmp, cache_mb=50)
        spk.clock = time.time
        srv, local = serve(appmain.make_handler(spk))
        for seconds in (1.5, 6, 12, 40):
            data = mp3(seconds)
            plain, plain_url = serve(as_stored(data))
            try:
                asyncio.run(play(plain_url + '/clip.mp3'))
                before = 'plays'
            except Exception as e:
                before = type(e).__name__
            plain.shutdown()
            url = spk.clip_url(cache.put('tts.piper', '', 'clip of %s s' % seconds, data))
            try:
                got, started = asyncio.run(play(local + url[len(spk.cfg['base_url']):]))
                after = 'plays %.1f s, started after %.1f s' % (got, started)
                ok = abs(got - seconds) < 0.5 and started < 5
            except Exception as e:
                after, ok = type(e).__name__, False
            large = len(data) > voice.SPEAKER_SAFE_BYTES
            ok = ok and (before != 'plays') == large   # the plain link fails exactly when the clip is over the limit
            print('%s %5.1f s clip, MP3 %7d bytes | as stored: %-12s | add-on link: %s' % ('ok  ' if ok else 'FAIL', seconds, len(data), before, after), flush=True)
            if not ok:
                failed.append(seconds)
        srv.shutdown()
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())

"""Pollinations (OpenAI-compatible chat completions). The service works without a key, so no key is needed.
PUBLIC service: prompts are public, use it for generic non-private jobs only. Default plan is free."""
import re, urllib.error, urllib.parse, urllib.request
from .base import USER_AGENT, ChatProvider, scrub

IMAGE_KEYED = 'https://gen.pollinations.ai/image/'       # with a key (Bearer header)
IMAGE_FREE = 'https://image.pollinations.ai/prompt/'     # no key: about one picture per 45 s per address, may carry a logo
FREE_SPACING_S = 45
IMAGE_TIMEOUT_S = 90
IMAGE_MAX_BYTES = 4000000


def image_type(data):
    return 'image/jpeg' if data[:3] == b'\xff\xd8\xff' else 'image/png' if data[:8] == b'\x89PNG\r\n\x1a\n' else None


class Pollinations(ChatProvider):
    NAME, LABEL, VERSION = 'pollinations', 'Pollinations', '0.1.2'
    API_URL = 'https://text.pollinations.ai/openai'     # UNVERIFIED endpoint (OpenAI-compatible chat completions, no key needed)
    DEFAULT_MODEL = 'openai'
    KEY_OPTION = 'pollinations_key'
    KEY_REQUIRED = False
    DEFAULT_FREE = True

    last_free = None      # clock time of the last keyless picture

    @classmethod
    def extra_opts(cls, s, num):
        m = str(s.get('image_model') or 'flux')
        return {'image_model': m if re.fullmatch(cls.MODEL_PATTERN, m) else 'flux'}

    def image(self, prompt, width, height, seed=None):
        """One picture from a text prompt. Same gates as a text ask (kill switch, shadow, daily cap, paid cap, counted before the call).
        -> dict {ok, why?, mode?, data?, content_type?, model}. Never raises; never logs the prompt or the key."""
        model = self.opts.get('image_model', 'flux')

        def res(ok, **kw):
            return dict({'ok': ok, 'model': model}, **kw)
        if self.stopped():
            return res(False, why='stopped')
        if self.opts['shadow']:
            return res(True, mode='dry')
        key = self.opts['key']
        with self.lock:
            if not key and self.last_free is not None and self.clock() - self.last_free < FREE_SPACING_S:
                return res(False, why='busy', retry_after=int(FREE_SPACING_S - (self.clock() - self.last_free)) + 1)
            if self.used_today() >= self.opts['daily_cap']:
                self.refused += 1
                return res(False, why='cap')
            if not self.spend_ok():
                self.refused += 1
                return res(False, why='spend_cap')
            self._count()
            if not key:
                self.last_free = self.clock()
        q = {'width': width, 'height': height, 'model': model, 'nologo': 'true', 'private': 'true', 'safe': 'true'}
        if seed is not None:
            q['seed'] = seed
        url = (IMAGE_KEYED if key else IMAGE_FREE) + urllib.parse.quote(scrub(prompt), safe='') + '?' + urllib.parse.urlencode(q)
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        if key:
            req.add_unredirected_header('Authorization', 'Bearer ' + key)     # never follows a redirect to another host
        try:
            with self.opener(req, timeout=IMAGE_TIMEOUT_S) as x:
                data = x.read(IMAGE_MAX_BYTES + 1)
        except urllib.error.HTTPError as e:
            self.log('pollinations image failed: http %d' % e.code)
            return res(False, why='busy' if e.code == 429 else 'upstream_error')
        except Exception as e:
            self.log('pollinations image failed: %s' % type(e).__name__)
            return res(False, why='upstream_error')
        ct = image_type(data)
        if ct is None or len(data) > IMAGE_MAX_BYTES:
            return res(False, why='not_an_image')
        self.live_calls += 1
        return res(True, data=data, content_type=ct)

    def headers(self):
        hdr = {'Content-Type': 'application/json'}
        if self.opts['key']:      # optional
            hdr['Authorization'] = 'Bearer ' + self.opts['key']
        return hdr

    def status(self):
        s = super().status()
        s.update({'configured': True, 'key_set': bool(self.opts['key']), 'public_prompts': True})
        return s

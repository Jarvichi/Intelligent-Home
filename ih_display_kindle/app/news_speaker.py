"""Read a news story aloud through the ih_speaker add-on. Only a tap on the Kindle ever gets here.

The request shape is the one ih_assistant uses: POST <speaker_url>/speak with a bearer token and {text, persona, speaker, voice, dry_run}.
With speaker_url or speaker_token empty nothing is sent: the request is only logged (a dry run). Quiet hours stay silent. Never raises.
"""
import datetime
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.request

HOMEPODS = ('Kitchen', 'Dining', 'Snug', 'Bedroom')   # chip labels on the story page; the lower-case name is the speaker name in ih_speaker
DEFAULT_HOMEPOD = 0
NEWS_PER_PAGE = 5   # stories on one list page (the zones in device_surface and the template rows follow)


def news_pages(count):
    return max(1, -(-count // NEWS_PER_PAGE))


QUIET_START = 23 * 60   # 23:00 to 06:00 nothing is spoken
QUIET_END = 6 * 60


def quiet(now):
    """True from 23:00 to 06:00 local time. `now` is a timestamp."""
    when = datetime.datetime.fromtimestamp(now).astimezone()
    minutes = when.hour * 60 + when.minute
    return minutes >= QUIET_START or minutes < QUIET_END


FILLER = 'one moment'   # a short cached phrase ih_speaker plays at once while the real clip finishes
PREPARE_TIMEOUT_S = 240   # a long Piper render can take a while; it runs in the background
PREPARE_PARALLEL = 2      # at most this many /prepare calls at the same time
PREPARE_KEEP_S = 3600     # a prepared story is not asked for again for this long
PREPARE_RETRY_S = 120     # ... a failed one after this long
PREPARE_OFF_S = 600       # no /prepare on the speaker (404, older ih_speaker): leave it alone for this long
PREPARE_MEMORY = 200

MAX_SPEECH = 550   # ih_speaker refuses text over 600 characters (MAX_TEXT); stay well under it
SENTENCE_END = re.compile(r'(?<=[.!?…])\s+')


def cut_words(text, limit):
    """text cut at a word boundary at or under `limit` characters (a single word longer than that is cut hard)."""
    text = ' '.join(str(text or '').split())
    if len(text) <= limit:
        return text
    head = text[:limit + 1]
    space = head.rfind(' ')
    return (head[:space] if space > 0 else text[:limit]).rstrip()


def fit_sentences(text, limit):
    """Whole sentences from the start of `text` that fit in `limit` characters; the tail sentences are dropped.
    A first sentence that is itself too long is cut at a word boundary."""
    text = ' '.join(str(text or '').split())
    if len(text) <= limit:
        return text
    out = ''
    for sentence in SENTENCE_END.split(text):
        joined = (out + ' ' + sentence).strip()
        if len(joined) > limit:
            break
        out = joined
    return out or cut_words(text, limit)


def display(text, limit):
    """Text for the screen: whole sentences up to `limit` characters, with an ellipsis when something was left out."""
    text = ' '.join(str(text or '').split())
    if len(text) <= limit:
        return text
    return fit_sentences(text, limit - 1).rstrip('.!?… ') + '…' if fit_sentences(text, limit - 1) else cut_words(text, limit - 1) + '…'


def speech(story):
    """The text spoken: headline, then as many whole summary sentences as fit under MAX_SPEECH. Never longer than that."""
    title = cut_words(str(story.get('title') or '').strip().rstrip('.'), MAX_SPEECH)
    summary = ' '.join(str(story.get('summary') or '').split())
    if not summary:
        return title
    room = MAX_SPEECH - len(title) - 2
    body = fit_sentences(summary, room) if room > 20 else ''
    return (title + '. ' + body if body else title)[:MAX_SPEECH]


class NewsSpeaker:
    def __init__(self, url='', token='', voice='en_gb-jarvis-high', persona='hearth', opener=None, clock=time.time, log=lambda text: print(text, flush=True), background=True):
        self.url = url.strip().rstrip('/') if isinstance(url, str) else ''
        self.token = token if isinstance(token, str) else ''
        self.voice = voice if isinstance(voice, str) and voice else 'en_gb-jarvis-high'
        self.persona = persona if isinstance(persona, str) and persona else 'hearth'
        self.opener = opener or urllib.request.urlopen
        self.clock = clock
        self.log = log
        self.background = background   # the speaker answers only when the message has been spoken (up to minutes): do not hold the tap
        self.chosen = DEFAULT_HOMEPOD
        self.lock = threading.Lock()
        self.prepared = {}        # (voice, text) -> time before which it is not asked for again
        self.prepare_off_until = 0.0
        self.prepare_slots = threading.BoundedSemaphore(PREPARE_PARALLEL)

    def dry(self):
        return not (self.url.startswith('http://') or self.url.startswith('https://')) or not self.token

    def choose(self, index):
        if type(index) is int and 0 <= index < len(HOMEPODS):
            self.chosen = index
        return self.chosen

    def request(self, story, index=None):
        i = self.chosen if index is None else index
        return {'text': speech(story), 'persona': self.persona, 'speaker': HOMEPODS[i].lower(), 'voice': self.voice,
                'urgency': 'normal', 'skip_if_playing': True, 'filler': FILLER, 'dry_run': self.dry()}

    def prepare_request(self, story, index=None):
        i = self.chosen if index is None else index
        return {'text': speech(story), 'persona': self.persona, 'speaker': HOMEPODS[i].lower(), 'voice': self.voice, 'dry_run': self.dry()}

    def prepare(self, story, index=None):
        """Ask ih_speaker to render this story's speech ahead of the tap (POST /prepare). Once per story and voice, at most PREPARE_PARALLEL at a time,
        always in the background (with background=False in tests: inline). Never blocks a frame, never raises. -> True when a call was started."""
        try:
            if self.dry() or not isinstance(story, dict):
                return False
            request = self.prepare_request(story, index)
            text = request['text']
            if not text:
                return False
            key = (request['voice'], text)
            now = self.clock()
            with self.lock:
                if now < self.prepare_off_until or self.prepared.get(key, 0) > now:
                    return False
                if len(self.prepared) >= PREPARE_MEMORY:
                    for old in [k for k, until in self.prepared.items() if until <= now] or list(self.prepared)[:PREPARE_MEMORY // 2]:
                        self.prepared.pop(old, None)
                if not self.prepare_slots.acquire(blocking=False):
                    return False   # busy: the next draw asks again
                self.prepared[key] = now + PREPARE_RETRY_S   # also stops a second call while this one runs
            if self.background:
                threading.Thread(target=self._prepare_run, args=(request, key), daemon=True).start()
            else:
                self._prepare_run(request, key)
            return True
        except Exception as exc:   # a news nicety must never break a frame
            try:
                self.log('news prepare failed: ' + type(exc).__name__)
            except Exception:
                pass
            return False

    def _prepare_run(self, request, key):
        try:
            result = self.send(request, path='/prepare', timeout=PREPARE_TIMEOUT_S)
            status = str(result.get('status'))
            now = self.clock()
            with self.lock:
                if result.get('http') == 404:
                    self.prepare_off_until = now + PREPARE_OFF_S
                    self.prepared.pop(key, None)
                    line = 'news prepare: ih_speaker has no /prepare (update it); trying again in %d min' % (PREPARE_OFF_S // 60)
                elif status in ('prepared', 'cached'):
                    self.prepared[key] = now + PREPARE_KEEP_S
                    line = None
                else:
                    self.prepared[key] = now + PREPARE_RETRY_S
                    line = None
            if line is None:
                line = 'news prepare: ' + status + ' for ' + request['speaker']
                reason = str(result.get('reason') or result.get('why') or '')[:120]
                if reason:
                    line += ' (' + reason + ')'
                if result.get('duration_s') is not None:
                    line += ' %ss' % result['duration_s']
            self.log(line)
        except Exception as exc:
            try:
                self.log('news prepare failed: ' + type(exc).__name__)
            except Exception:
                pass
        finally:
            self.prepare_slots.release()

    def send(self, request, path='/speak', timeout=200):
        """-> the ih_speaker answer as a dict; a failure is {'status': 'error', ...}. Nothing is sent while dry."""
        if self.dry():
            return {'status': 'dry', 'reason': 'speaker_url or speaker_token not set'}
        try:
            call = urllib.request.Request(self.url + path, data=json.dumps(request).encode(), method='POST',
                                          headers={'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'})
            with self.opener(call, timeout=timeout) as response:
                value = json.loads(response.read() or b'{}')
        except urllib.error.HTTPError as exc:   # 401 / 403 / 503 ...: the speaker's own words matter
            try:
                body = exc.read().decode('utf-8', 'replace')
            except (OSError, ValueError, AttributeError):
                body = ''
            return {'status': 'error', 'reason': 'speaker call failed: HTTP %s' % exc.code, 'http': exc.code, 'body': body[:120]}
        except (OSError, ValueError, TypeError, urllib.error.URLError, http.client.HTTPException) as exc:
            return {'status': 'error', 'reason': 'speaker call failed: ' + type(exc).__name__}
        if not isinstance(value, dict):
            return {'status': 'error', 'reason': 'bad answer'}
        if not value.get('status'):   # an answer without a status: allowed and no error means it went through
            value = dict(value, status='error' if value.get('error') or value.get('allowed') is False or value.get('ok') is False else 'spoken')
        return value

    def read(self, story, index=None):
        """A tap on READ ALOUD. -> {'ok': bool, 'why'?: short code}. The speaking itself finishes in the background."""
        if not isinstance(story, dict) or not speech(story):
            return {'ok': False, 'why': 'nothing to read'}
        if quiet(self.clock()):
            return {'ok': False, 'why': 'quiet hours'}
        request = self.request(story, index)

        def run():
            result = self.send(request)
            line = 'news read aloud: ' + str(result.get('status')) + ' on ' + request['speaker']
            reason = str(result.get('reason') or result.get('why') or result.get('error') or '')[:120]
            if reason:
                line += ' (' + reason + ')'
            if result.get('body'):
                line += ' body=' + str(result['body'])[:120]
            self.log(line)
        if self.background:
            threading.Thread(target=run, daemon=True).start()
        else:
            run()
        return {'ok': True}

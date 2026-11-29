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

    def dry(self):
        return not (self.url.startswith('http://') or self.url.startswith('https://')) or not self.token

    def choose(self, index):
        if type(index) is int and 0 <= index < len(HOMEPODS):
            self.chosen = index
        return self.chosen

    def request(self, story, index=None):
        i = self.chosen if index is None else index
        return {'text': speech(story), 'persona': self.persona, 'speaker': HOMEPODS[i].lower(), 'voice': self.voice,
                'urgency': 'normal', 'skip_if_playing': True, 'dry_run': self.dry()}

    def send(self, request):
        """-> the ih_speaker answer as a dict; a failure is {'status': 'error', ...}. Nothing is sent while dry."""
        if self.dry():
            return {'status': 'dry', 'reason': 'speaker_url or speaker_token not set'}
        try:
            call = urllib.request.Request(self.url + '/speak', data=json.dumps(request).encode(), method='POST',
                                          headers={'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'})
            with self.opener(call, timeout=200) as response:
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

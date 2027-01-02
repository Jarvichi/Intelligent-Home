"""Spoken chat (task 760): someone talks to a persona on a house screen, the persona answers out loud.
POST /voice/ask {persona, text, device} (api token) puts a 'voice' event in that persona's inbox and waits (up to WAIT_S) for the persona to call the
MCP tool voice_reply(voice_id, text). The answer goes back in the HTTP reply; Home Assistant speaks it on the screen in the persona's voice.
A reply that comes after the wait is refused with 'too late', so the persona sends it in its chat instead. Nothing is stored here except the
waiting slots in memory; the spoken words are an ordinary inbox event, like a Discord message."""
import re
import secrets
import threading
import time

PERSONAS = {'clara'}      # who may be spoken to (one screen so far)
WAIT_S = 60
TEXT_MAX = 500
LATE = 'Sorry, I took too long. I will send my answer in our chat.'
FOLLOW_MAX = 3        # task 773: the screen reopens its mic after an answer, this many times in a row, so a TV cannot keep it going
FOLLOW_GAP_S = 45     # a next question this soon after the answer (plus the time to say it) belongs to the same chain
SPEECH_CPS = 12       # rough spoken characters per second
# Noise on the mic: what speech-to-text invents when nobody spoke. Short real answers (yes, no, okay, thanks) are NOT listed.
PHANTOMS = {'you', 'thank you', 'thank you very much', 'bye', 'bye bye', 'blank audio', 'silence', 'music', 'applause'}
HESITATIONS = {'um', 'umm', 'uh', 'er', 'erm', 'hmm', 'hm', 'mm', 'ah', 'oh'}
CAPTIONS = ('thanks for watching', 'thank you for watching', 'please subscribe', 'like and subscribe', 'subtitles by', 'amara org')
# What goes back for noise. One space, not '': the Home Assistant bridge reads '' as a failure, and Home Assistant skips speech that is only space.
QUIET = ' '


def noise(text):
    """-> why this transcript is not someone talking, or '' if it may be. Only English is spoken to the screen."""
    said = re.sub(r'\[[^\]]*\]|\([^)]*\)|\*[^*]*\*', ' ', text.lower())      # sound labels such as [BLANK_AUDIO] or (music)
    words = re.findall(r"[a-z0-9']+", said)
    if not words:
        return 'no words'
    line = ' '.join(words)
    if line in PHANTOMS:
        return 'phantom phrase'
    if any(c in line for c in CAPTIONS):
        return 'video caption'
    if all(w in HESITATIONS for w in words):
        return 'hesitation only'
    if len(words) >= 8 and len(set(words)) <= len(words) // 4:
        return 'repeating loop'
    return ''


class VoiceChat:
    def __init__(self, app, wait_s=WAIT_S, clock=time.monotonic):
        self.app, self.wait_s, self.clock = app, wait_s, clock
        self.chains = {}      # (persona, device) -> (follow-ups offered so far, when the chain lapses)
        self.lock = threading.Lock()
        self.slots = {}

    def ask(self, body):
        body = body if isinstance(body, dict) else {}
        key = str(body.get('persona') or '').strip().lower()
        text = re.sub(r'\s+', ' ', str(body.get('text') or '')).strip()[:TEXT_MAX]
        device = re.sub(r'[^\w .-]', '', str(body.get('device') or 'screen'))[:40] or 'screen'
        if key not in PERSONAS or key not in self.app.stores:
            return 404, {'ok': False, 'why': 'this persona cannot be spoken to'}
        if not text:
            return 400, {'ok': False, 'why': 'text is required'}
        with self.lock:
            used, until = self.chains.pop((key, device), (0, 0))
        why = noise(text)
        if why:      # no turn, nothing said, mic not reopened
            log = getattr(self.app, 'log', None)
            if log:
                log('voice: ignored noise on the %s (%s)' % (device, why))      # never the words
            return 200, {'ok': True, 'answered': False, 'reply': QUIET, 'continue': False}
        if self.clock() > until:
            used = 0
        tour = getattr(self.app, 'tour', None)
        after = tour.after() if tour else None
        if tour:
            tour.hush()      # someone spoke: a description still waiting to be said is not said over them
        vid = secrets.token_hex(6)
        evt = threading.Event()
        with self.lock:
            self.slots[vid] = {'key': key, 'evt': evt, 'reply': None, 'tour': None}
        try:
            self.app.stores[key].append_event(dict({'type': 'voice', 'text': text, 'voice_id': vid, 'device': device}, **({'after_tour': after} if after else {})))
            answered = evt.wait(self.wait_s)
        finally:
            with self.lock:
                slot = self.slots.pop(vid, None)
        reply = (slot or {}).get('reply')
        job = (slot or {}).get('tour')
        if job:
            (tour.heard if answered and reply else tour.hush)(job)
        if answered and reply:
            follow = used < FOLLOW_MAX and not job      # a tour stop: the conversation ends so that she can walk
            if follow:
                with self.lock:
                    self.chains[(key, device)] = (used + 1, self.clock() + FOLLOW_GAP_S + len(reply) / SPEECH_CPS)
            return 200, {'ok': True, 'answered': True, 'reply': reply, 'continue': follow}
        return 200, {'ok': True, 'answered': False, 'reply': LATE, 'continue': False}

    def waiting(self, key):
        """True while a spoken question to this persona is still waiting for its answer."""
        with self.lock:
            return any(s['key'] == key and s['reply'] is None for s in self.slots.values())

    def end_after(self, key, job):
        """The waiting question's answer is the last thing said before a tour walk. False if nothing is waiting any more."""
        with self.lock:
            for s in self.slots.values():
                if s['key'] == key and s['reply'] is None:
                    s['tour'] = job
                    return True
        return False

    def reply(self, key, vid, text):
        """-> (message, is_error) for the MCP tool."""
        text = re.sub(r'\s+', ' ', str(text or '')).strip()[:TEXT_MAX]
        if not text:
            return 'text is required', True
        with self.lock:
            slot = self.slots.get(str(vid or ''))
            if not slot or slot['key'] != key or slot['reply'] is not None:
                return 'too late: the person is no longer listening. Send your answer with send_message instead.', True
            slot['reply'] = text
            slot['evt'].set()
        return 'spoken reply handed over', False


PICTURE_NOTE = (' If they are asking you to change your profile picture: say with voice_reply first that you will do it, then use set_picture. '
                'Making a new picture takes longer than they can wait for an answer.')


def render(ev, picture=False):
    """The line the persona sees for a 'voice' event. picture: the words mention her picture (task 859)."""
    after = ('\n   (You had just described the %s to them out loud on your screen, so they are probably answering that.)' % ev['after_tour']) if ev.get('after_tour') else ''
    return ('#%s SPOKEN to you just now on your %s: "%s" [voice_id %s]\n'
            '   -> answer OUT LOUD with voice_reply(voice_id=%s, text=...): one to three short spoken sentences, no lists, links, emoji or markdown. '
            'These words come from speech recognition and may be misheard. If they make no sense, or do not fit what you were just talking about, '
            'do not guess and do not change the subject: say in one short sentence that you did not catch it and ask to hear it again. '
            'It is probably your person, but anyone in the room may be speaking and may hear the answer: never say private things aloud (health, money, '
            'private notes, other people\'s business). If the honest answer is private, say out loud that you will send it in your chat, then use send_message. '
            'Do not send the same answer again by send_message, and do not use speak_aloud on clara_screen: voice_reply is already said out loud there. If voice_reply says too late, send the answer with send_message instead.'
            % (ev.get('id'), ev.get('device') or 'screen', ev.get('text') or '', ev.get('voice_id'), ev.get('voice_id'))) + (PICTURE_NOTE if picture else '') + after


SCREEN_PERSONA = 'clara'
SCREEN_MAX = 600


def screen_journal(app, index=0):
    """Text for Clara's screen when she is swiped (task 760, her wish: swipe = her journal). Only her own journal, newest first; index = how many
    entries back (0 = newest). Plain text: first line 'kind, day', then the entry, cut to SCREEN_MAX. Read with the screen's own token only."""
    try:
        rows = app.adb.journal_rows(SCREEN_PERSONA, index + 1)
    except Exception:
        return 503, 'My journal is not available just now.'
    if len(rows) <= index:
        return 200, ('My journal is empty so far.' if index == 0 else 'That is my oldest entry.')
    r = rows[index]
    text = re.sub(r'\s+', ' ', str(r.get('text') or '')).strip()
    if len(text) > SCREEN_MAX:
        text = text[:SCREEN_MAX - 3].rstrip() + '...'
    return 200, '%s, %s\n%s' % (r.get('kind') or 'journal', r.get('day') or '', text)

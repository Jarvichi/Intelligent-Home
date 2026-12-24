"""Behaviour tuning that used to live on the Pi in persona_levels.py (task #737 P3a, Andrew 21 Dec 2026: functionality lives in IH).

  - overrides: single levels set in a chat ("set rob gif 3", Andrew for any persona, a person for their own) or moved by a calibration answer.
    Stored in the add-on database; they win over the options; CAPS still apply; 11 is the Spinal Tap "one louder" (shown as 10 plus a prompt line).
  - chat commands: parse_command / can_edit / run_command, exact shapes only so ordinary chat is never a command.
  - calibration: at most one rare, natural, style-only question per persona per 7 days (never the first message of a chat, never at night, never
    during a check-in); a short answer moves the level a small step (max 2).
Pure logic over a tiny store (doc_get / doc_set), so it is easy to test. Never raises into the caller's reply path."""
import datetime, random, re, time

import levels as L

ELEVEN = 11
OWNERS = {'clara': 'andrew', 'house': 'andrew', 'hearth': 'andrew', 'claire': 'claire', 'rob': 'rob',
          'hearth_andrew': 'andrew', 'hearth_rob': 'rob', 'hearth_claire': 'claire'}   # persona -> the person whose assistant it is
ADMIN = 'andrew'
KEY_RE = re.compile(r'^[a-z][a-z0-9_]{1,20}$')
ALIASES = {'humor': 'humour', 'emojis': 'emoji', 'gifs': 'gif', 'checkins': 'checkin', 'reminder': 'reminders', 'voice_notes': 'voice', 'voicenotes': 'voice'}
CMD_RE = re.compile(r'^\s*(set|levels?)\s+([A-Za-z][A-Za-z0-9_]{1,20})(?:\s+([A-Za-z_]+)\s+(\d{1,2}))?\s*[.!]?\s*$', re.I)
LOG_KEEP = 200
ASK_GAP, ANSWER_WINDOW, CHAT_GAP, MAX_STEP, ASK_CHANCE = 7 * 86400, 2 * 86400, 6 * 3600, 2, 0.2
QUESTIONS = (
    ('gif_level', 'Are my GIFs getting annoying? 1-10 (1 = please stop, 10 = more!)'),
    ('funny_level', 'Funny or serious today? 1 = serious, 10 = funny'),
    ('emoji_level', 'Am I using too many emoji? 1-10 (1 = none please, 10 = loads)'),
    ('verbosity_level', 'Are my replies too long or too short? 1 = one line, 10 = full detail'),
    ('warm_level', 'How do I sound: businesslike or friendly? 1 = businesslike, 10 = very warm'),
    ('banter_level', 'Do you like a bit of teasing? 1 = none, 10 = lots'),
    ('sarcastic_level', 'Is a bit of sarcasm ok? 1 = never, 10 = go for it'),
    ('blunt_level', 'Straight to the point, or softer? 1 = softer, 10 = blunt'),
    ('formality_level', 'Casual or proper? 1 = like a friend texting, 10 = formal'),
)
_WORDS = (('serious', 2), ('funny', 8), ('annoying', 2), ('stop', 1), ('less', 3), ('more', 8), ('too many', 2), ('too long', 2), ('too short', 8), ('fine', None))


class Tuning:
    def __init__(self, store, clock=time.time, rng=random.random):
        """store needs doc_get(name) -> dict|None and doc_set(name, dict)."""
        self.store, self.clock, self.rng = store, clock, rng

    def _get(self, name):
        v = self.store.doc_get(name)
        return v if isinstance(v, dict) else {}

    # ---- overrides ----
    def overrides(self, key):
        o = self._get('overrides').get(key)
        return {k: v for k, v in (o.items() if isinstance(o, dict) else []) if k in L.NAMES and isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= ELEVEN}

    def effective(self, key, base):
        """base = the persona's levels from the options. -> (levels with overrides applied, caps kept, 0..10; sorted list of names set to 11)."""
        ov = self.overrides(key)
        out = dict(base)
        out.update({k: L.clamp(v, base.get(k, 5)) for k, v in ov.items()})
        return L.apply_caps(key, out), sorted(k for k, v in ov.items() if v == ELEVEN)

    # ---- chat command ----
    def parse_command(self, text):
        m = CMD_RE.match(text or '')
        if not m:
            return None
        verb, persona, setting, n = m.group(1).lower(), m.group(2).lower(), m.group(3), m.group(4)
        if verb.startswith('level'):
            return ('show', persona) if not setting else None
        if not setting:
            return None
        s = ALIASES.get(setting.lower(), setting.lower())
        name = s if s in L.NAMES else s + '_level'
        if name not in L.NAMES or not 0 <= int(n) <= ELEVEN:
            return None
        return ('set', persona, name, int(n))

    @staticmethod
    def can_edit(chat_key, persona):
        user = OWNERS.get(chat_key)
        return bool(user) and (user == ADMIN or user == OWNERS.get(persona))

    def run_command(self, text, chat_key, base_for):
        """chat_key = the persona whose chat the message arrived in. base_for(persona) -> that persona's option levels (or None if unknown).
        -> one reply line for the persona to pass on, or None when text is not a command."""
        cmd = self.parse_command(text)
        if not cmd:
            return None
        persona = cmd[1]
        if not KEY_RE.match(persona):
            return None
        if not self.can_edit(chat_key, persona):
            return "not allowed: you can only change your own assistant's levels"
        base = base_for(persona)
        if base is None:
            return None
        if cmd[0] == 'show':
            lv, _ = self.effective(persona, base)
            ov = self.overrides(persona)
            lv = dict(lv); lv.update({k: v for k, v in ov.items()})
            return '%s levels: %s%s' % (persona, ', '.join('%s %d' % (k[:-6], lv[k]) for k in L.NAMES), ' (overrides: %s)' % ', '.join(sorted(ov)) if ov else '')
        name, val = cmd[2], cmd[3]
        cap = L.CAPS.get(persona, {}).get(name)
        note = ''
        if cap is not None and val > cap:
            val, note = cap, ' (capped at %d for %s: cheeky, never mean)' % (cap, persona)
        o = self._get('overrides'); o.setdefault(persona, {})[name] = val
        self.store.doc_set('overrides', o)
        return 'set %s %s to %d%s%s' % (persona, name[:-6], val, ' (one louder than 10!)' if val == ELEVEN else '', note)

    # ---- calibration ----
    def _cal(self):
        return self._get('calibration')

    def note_activity(self, key, now=None):
        """On each incoming message batch. -> True when it is the FIRST message of a chat (gap over 6 h, or never seen)."""
        now = now or self.clock()
        c = self._cal(); st = c.setdefault(key, {})
        first = 'last_seen' not in st or now - float(st['last_seen']) > CHAT_GAP
        st['last_seen'] = now; self.store.doc_set('calibration', c)
        return first

    def next_question(self, key, first_of_chat=False, checkin=False, now=None):
        """-> (setting, question) or None."""
        now = now or self.clock()
        if first_of_chat or checkin or key not in OWNERS:
            return None
        h = datetime.datetime.fromtimestamp(now).hour
        if h >= 22 or h < 8:
            return None
        st = self._cal().get(key, {})
        if st.get('pending') and now - float(st['pending'].get('ts', 0)) < ANSWER_WINDOW:
            return None
        if now - float(st.get('last_asked', 0) or 0) < ASK_GAP:
            return None
        if self.rng() >= ASK_CHANCE:
            return None
        pool = [q for q in QUESTIONS if q[0] in L.NAMES]
        return pool[int(st.get('next_index', 0)) % len(pool)] if pool else None

    def mark_asked(self, key, setting, now=None):
        now = now or self.clock()
        names = [q[0] for q in QUESTIONS]
        if setting not in names:
            return False
        c = self._cal(); st = c.setdefault(key, {})
        st['last_asked'] = now; st['pending'] = {'setting': setting, 'ts': now}
        st['next_index'] = (names.index(setting) + 1) % len(names)
        self.store.doc_set('calibration', c)
        return True

    @staticmethod
    def parse_answer(text):
        """-> target level 1..10, or None (0 is not on the scale). A short reply only: a number 1-10 or a few clear words."""
        t = (text or '').strip().lower()
        if not t or len(t.split()) > 8:
            return None
        m = re.search(r'(?<![\d.])(10|[1-9])(?![\d.])', t)
        if m:
            return int(m.group(1))
        for w, v in _WORDS:
            if w in t:
                return v
        return None

    def apply_answer(self, key, text, current_levels, now=None):
        """current_levels = the persona's effective levels now. -> note line for the persona, or None."""
        now = now or self.clock()
        c = self._cal(); st = c.get(key, {}); pend = st.get('pending')
        if not pend:
            return None
        if now - float(pend.get('ts', 0)) > ANSWER_WINDOW:
            st.pop('pending', None); self.store.doc_set('calibration', c); return None
        t = (text or '').strip().lower()
        target = self.parse_answer(text)
        if target is None and 'fine' not in t:
            return None
        name = pend['setting']
        st.pop('pending', None); self.store.doc_set('calibration', c)
        if target is None:
            return 'calibration: %s answered "fine", no change to %s' % (key, name[:-6])
        cur = L.clamp(current_levels.get(name), 5)
        new = L.clamp(cur + max(-MAX_STEP, min(MAX_STEP, target - cur)), cur)
        cap = L.CAPS.get(key, {}).get(name)
        if cap is not None:
            new = min(new, cap)
        o = self._get('overrides'); o.setdefault(key, {})[name] = new
        log = o.setdefault('_log', [])
        log.append({'date': datetime.datetime.fromtimestamp(now).strftime('%Y-%m-%d'), 'persona': key, 'setting': name, 'old': cur, 'new': new, 'answer': target, 'source': 'asked'})
        o['_log'] = log[-LOG_KEEP:]
        self.store.doc_set('overrides', o)
        return 'calibration: %s %s %d -> %d (they answered %d; small step, source asked)' % (key, name[:-6], cur, new, target)

    def calibration_lines(self, key, evs, current_levels):
        """The lines `wait` printed after the events: answers applied, and maybe ONE optional question. Never raises."""
        out = []
        try:
            msgs = [e for e in evs if e.get('type') == 'message']
            for e in msgs:
                note = self.apply_answer(key, e.get('text') or '', current_levels)
                if note:
                    out.append(note)
            if not msgs:
                return out
            first = self.note_activity(key)
            q = self.next_question(key, first_of_chat=first, checkin=any(e.get('type') == 'checkin_due' for e in evs))
            if q:
                out.append('OPTIONAL calibration (at most one question per week; skip it if the moment is wrong, e.g. they are upset or busy): after your reply, work this question '
                           'in naturally, in your own voice: "%s". If you ask it, call the tool calibration_asked with setting=%s.' % (q[1], q[0]))
        except Exception:
            pass
        return out

    # ---- settings held by the assistant (task #636): set one dial, or move option levels into the database ----
    def set_level(self, key, name, value, source='api', now=None):
        """Store one dial for a persona in the database. value 0..11 (11 = one louder). -> the stored int, or None when name or value is not valid."""
        if name not in L.NAMES or isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= ELEVEN:
            return None
        val = int(round(value))
        cap = L.CAPS.get(key, {}).get(name)
        if cap is not None:
            val = min(val, cap)
        now = now or self.clock()
        o = self._get('overrides'); cur = o.setdefault(key, {}).get(name)
        o[key][name] = val
        log = o.setdefault('_log', [])
        log.append({'date': datetime.datetime.fromtimestamp(now).strftime('%Y-%m-%d'), 'persona': key, 'setting': name, 'old': cur, 'new': val, 'source': source})
        o['_log'] = log[-LOG_KEEP:]
        self.store.doc_set('overrides', o)
        return val

    def import_levels(self, values, overwrite=False):
        """One-time import: values = {persona: {name_level: 0..11}} (the levels the options or the old host file held).
        Existing database values win unless overwrite. -> {persona: [names written]}."""
        done = {}
        if not isinstance(values, dict):
            return done
        for key, d in values.items():
            if not isinstance(key, str) or not KEY_RE.match(key) or not isinstance(d, dict):
                continue
            have = self.overrides(key)
            for name, v in d.items():
                if name in have and not overwrite:
                    continue
                if self.set_level(key, name, v, source='import') is not None:
                    done.setdefault(key, []).append(name)
        return done

    # ---- one-time import from the Pi's files ----
    def import_files(self, overrides, calibration):
        if isinstance(overrides, dict):
            self.store.doc_set('overrides', overrides)
        if isinstance(calibration, dict):
            self.store.doc_set('calibration', calibration)

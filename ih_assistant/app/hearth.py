"""Hearth: the shared household assistant (everyone in the house, no servant role-play). It decides WHAT to say and asks ih_speaker to speak it.
Two jobs, ported from the Home Assistant versions that stay switched on until each cut-over is approved:
  1. the bedtime message when the alarm is armed (or fails to arm);
  2. a welcome from the Picard voice when a person has just arrived home and the kitchen door opens.
Everything outside is injectable for tests: ha (get, calendar_events), speak (callable), now, sleep, log. Nothing here talks to a speaker directly."""
import datetime
import json
import random
import re
import threading
import urllib.parse
import urllib.error
import urllib.request

import welcome as W

ENTITY = re.compile(r'^[a-z_]+\.[a-z0-9_]+$')
HHMM = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
ARMED = ('armed_home', 'armed_away', 'armed_night')
DISHWASHER_READY = ('Ready', 'Inactive', 'Finished')
AWAKE_GRACE_S = 300
CHECK_WAIT_S = 12
OFF_PATTERN = r'off work|holiday|annual leave|day off|A/L'
DEFAULT_LINES = W.DEFAULT_LINES


def _ents(v):
    return [e.strip() for e in (v or []) if isinstance(e, str) and ENTITY.match(e.strip())] if isinstance(v, list) else []


def _ent(v):
    return v.strip() if isinstance(v, str) and ENTITY.match(v.strip()) else ''


def _pairs(v):
    """['entity=spoken name'] -> [(entity, name)] (bad entries skipped)."""
    out = []
    for x in (v or []) if isinstance(v, list) else []:
        if isinstance(x, str) and '=' in x:
            e, n = (t.strip() for t in x.split('=', 1))
            if ENTITY.match(e) and n:
                out.append((e, n[:60]))
    return out


def _name(v, d=''):
    return v.strip()[:40] if isinstance(v, str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,39}', v.strip()) else d


def _hhmm(v, d):
    return v if isinstance(v, str) and HHMM.match(v) else d


def _num(v, lo, hi, d):
    try:
        return min(hi, max(lo, float(v)))
    except (TypeError, ValueError):
        return d


def parse_options(o):
    """The `hearth` option -> a clean config. Disabled (and harmless) unless `enabled` is true. Bad entries are dropped."""
    o = o if isinstance(o, dict) else {}
    pc = o.get('picard') if isinstance(o.get('picard'), dict) else {}
    try:
        re.compile(str(o.get('off_pattern') or OFF_PATTERN))
        off = str(o.get('off_pattern') or OFF_PATTERN)[:200]
    except re.error:
        off = OFF_PATTERN
    return {
        'enabled': o.get('enabled') is True,
        'persona': _name(o.get('persona'), 'hearth').lower(),
        'speaker': _name(o.get('speaker')), 'voice': _name(o.get('voice')),
        'alarm_entity': _ent(o.get('alarm_entity')),
        'bedroom_lamps': _ents(o.get('bedroom_lamps')),
        'locks': _pairs(o.get('locks')), 'doors': _pairs(o.get('doors')),
        'lock_door_pairs': [(a, b) for a, b in _pairs(o.get('lock_door_pairs')) if ENTITY.match(b)],   # 'lock.x=binary_sensor.y'
        'check_door_label': str(o.get('check_door_label') or 'the back door')[:40],
        'lights_downstairs': _ents(o.get('lights_downstairs')), 'lights_outside': _ents(o.get('lights_outside')),
        'dishwasher_state_entity': _ent(o.get('dishwasher_state_entity')), 'dishwasher_unload_entity': _ent(o.get('dishwasher_unload_entity')),
        'forecast_entity': _ent(o.get('forecast_entity')), 'frost_at': _num(o.get('frost_at'), -30, 15, 2.0),
        'greet_room': _name(o.get('greet_room'), 'bedroom').lower(),
        'greet_people': [(a.strip().lower()[:32], b) for a, b in _pairs_named(o.get('greet_people'))],   # 'andrew=light.his_bedside_lamp'
        'diary_owner': _name(o.get('diary_owner')).lower(),
        'workday_calendar': _ent(o.get('workday_calendar')), 'own_calendar': _ent(o.get('own_calendar')),
        'event_calendars': _ents(o.get('event_calendars')), 'wake_up_entity': _ent(o.get('wake_up_entity')), 'off_pattern': off,
        'picard': {
            'enabled': pc.get('enabled') is True,
            'door_entity': _ent(pc.get('door_entity')), 'person_switch': _ent(pc.get('person_switch')),
            'person_name': _name(pc.get('person_name'), 'there'),
            'speaker': _name(pc.get('speaker')), 'voice': _name(pc.get('voice'), 'picard'),
            'home_minutes': _num(pc.get('home_minutes'), 1, 120, 10),
            'window_start': _hhmm(pc.get('window_start'), '07:00'), 'window_end': _hhmm(pc.get('window_end'), '22:00'),
            'min_gap_min': _num(pc.get('min_gap_min'), 1, 1440, 60),
            'lines': [x.strip()[:200] for x in (pc.get('lines') if isinstance(pc.get('lines'), list) else []) if isinstance(x, str) and x.strip()][:20],
            **W.parse(pc),
        },
    }


def _pairs_named(items):
    """'name=entity.id' strings -> [(name, entity)]; bad entries are dropped."""
    out = []
    for x in items if isinstance(items, list) else []:
        a, sep, b = str(x).partition('=')
        if sep and a.strip() and ENTITY.match(b.strip()):
            out.append((a.strip(), b.strip()))
    return out


def clock_words(hhmm):
    """'07:00' -> '7', '06:45' -> '6:45'."""
    h, m = int(hhmm[:2]), int(hhmm[3:5])
    return '%d%s' % (h % 12 or 12, ':%02d' % m if m else '')


SEASONAL = {(10, 31): 'Happy Halloween.', (11, 5): 'Happy bonfire night.', (12, 24): 'Happy Christmas Eve.', (12, 25): 'Hope Christmas was a good one.',
            (12, 26): "Hope Boxing Day's been a good one.", (12, 31): 'Happy New Year for later.', (1, 1): 'Happy New Year.'}


def join_and(items):
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ', and ' + items[-1]


def _tmin(s):
    return int(s[:2]) * 60 + int(s[3:])


def make_speaker_client(url, token, opener=None, timeout=200):
    """-> callable(request dict) -> ih_speaker answer. Never raises: a failure comes back as status 'error'."""
    base = str(url or '').strip().rstrip('/')

    def speak(req):
        if not (base.startswith('http://') or base.startswith('https://')) or not token:
            return {'status': 'error', 'reason': 'speaker_url or speaker_token not set'}
        r = urllib.request.Request(base + '/speak', data=json.dumps(req).encode(), method='POST',
                                   headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        try:
            with (opener or urllib.request.urlopen)(r, timeout=timeout) as resp:
                out = json.loads(resp.read() or b'{}')
            return out if isinstance(out, dict) else {'status': 'error', 'reason': 'bad answer'}
        except Exception as e:
            return {'status': 'error', 'reason': 'speaker call failed: %s' % type(e).__name__}
    return speak


def news_digest(stories, n=5):
    """Short spoken-style list of headlines with the source, newest first. Pure text, never raises."""
    out = []
    for st in (stories if isinstance(stories, list) else []):
        if not isinstance(st, dict):
            continue
        title = ' '.join(str(st.get('title') or '').split())
        if not title:
            continue
        src = ' '.join(str(st.get('source') or '').split())
        out.append('%s (%s)' % (title, src) if src else title)
        if len(out) >= max(1, int(n)):
            break
    if not out:
        return 'There is no news to report right now.'
    return 'Top headlines: ' + '; '.join('%d. %s' % (i + 1, t) for i, t in enumerate(out)) + '.'


def make_news_client(url, token, opener=None, timeout=5):
    """-> callable(limit=5, unseen=False) -> {'ok', 'available', 'text', 'stories'}. Read only (GET /stories, never /seen). Never raises:
    a failure comes back as a plain sentence in 'text'. The token is sent as a bearer header and never put in a message."""
    base = str(url or '').strip().rstrip('/')

    def news(limit=5, unseen=False):
        if not (base.startswith('http://') or base.startswith('https://')) or not token:
            return {'ok': False, 'available': False, 'text': 'News lookup is not set up yet.', 'stories': []}
        try:
            limit = max(1, min(20, int(limit)))
        except (TypeError, ValueError):
            limit = 5
        q = urllib.parse.urlencode({'limit': limit, 'unseen': 1 if unseen else 0})
        r = urllib.request.Request(base + '/stories?' + q, headers={'Authorization': 'Bearer ' + token})
        try:
            with (opener or urllib.request.urlopen)(r, timeout=timeout) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return {'ok': False, 'available': False, 'text': 'The news service refused the lookup (HTTP %s), so I cannot read the news right now.' % e.code, 'stories': []}
        except Exception:
            return {'ok': False, 'available': False, 'text': 'I could not reach the news service just now.', 'stories': []}
        rows = data.get('stories') if isinstance(data, dict) else None
        if not isinstance(rows, list):
            return {'ok': False, 'available': False, 'text': 'The news service gave an answer I could not read.', 'stories': []}
        stories = [{'title': str(x.get('title') or ''), 'source': str(x.get('source') or ''), 'summary': str(x.get('summary') or ''),
                    'published': str(x.get('published') or ''), 'seen': bool(x.get('seen'))} for x in rows if isinstance(x, dict)][:limit]
        return {'ok': True, 'available': True, 'text': news_digest(stories, limit), 'stories': stories}
    return news


class Hearth:
    def __init__(self, ha, cfg, speak, now, sleep, log, live, store=None, rng=None, ai=None):
        """live: callable -> bool (add-on live AND the Hearth persona live). store: PersonaStore-like (state(), update_state(fn)) or None."""
        self.ha, self.cfg, self.speak, self.now, self.sleep, self.log = ha, cfg, speak, now, sleep, log
        self.live, self.store, self.rng, self.ai = live, store, rng, ai
        self.where = None                  # optional callable -> {person: {'home':.., 'room':..}} from ih_where; None = off
        self.news = None                   # optional news client (make_news_client); None = off
        self.lock = threading.Lock()       # bedtime messages one at a time, in order
        self._mem = {}

    def news_digest(self, n=5):
        """Headlines as one short sentence for Hearth to say. Read only."""
        if not self.news:
            return 'News lookup is not set up yet.'
        return self.news(n, False)['text']

    # ---- reading Home Assistant ----
    def _st(self, entity):
        try:
            return self.ha.get('states/' + entity) or {}
        except Exception:
            return {}

    def _state(self, entity):
        return self._st(entity).get('state')

    def _on(self, entity):
        return self._state(entity) == 'on'

    def _age_s(self, st):
        try:
            t = datetime.datetime.fromisoformat(str(st.get('last_changed')))
            n = self.now()
            return (n - (t if t.tzinfo else t.replace(tzinfo=n.tzinfo))).total_seconds()
        except (TypeError, ValueError):
            return None

    # ---- bedtime ----
    def awake(self):
        """Bedroom lamps on now, or off for less than 5 minutes."""
        for e in self.cfg['bedroom_lamps']:
            st = self._st(e)
            if st.get('state') == 'on':
                return True
            age = self._age_s(st)
            if st.get('state') == 'off' and age is not None and age < AWAKE_GRACE_S:
                return True
        return False

    def suspect(self):
        """A locked door whose sensor still reads open (the lock re-sends 'lock' on arming and the sensor can lag): [(lock, door)]."""
        return [(a, b) for a, b in self.cfg['lock_door_pairs'] if self._state(a) == 'locked' and self._on(b)]

    def items(self):
        out = []
        for e, n in self.cfg['locks']:
            if self._state(e) not in ('locked', 'unavailable', 'unknown', None):
                out.append('%s is unlocked' % n)
        for e, n in self.cfg['doors']:
            if self._on(e):
                out.append('%s is open' % n)
        for key, where in (('lights_downstairs', 'downstairs'), ('lights_outside', 'outside')):
            k = sum(1 for e in self.cfg[key] if self._on(e))
            if k:
                out.append('%s still on %s' % ('a light is' if k == 1 else '%d lights are' % k, where))
        ds, ub = self.cfg['dishwasher_state_entity'], self.cfg['dishwasher_unload_entity']
        if ds and ub and str(self._state(ds) or '').split('.')[-1] in DISHWASHER_READY and self._state(ub) == 'off':
            out.append("you haven't scheduled the dishwasher")
        return out

    def frost_low(self):
        """Forecast low for today if it is at or below the frost limit, else None."""
        e = self.cfg['forecast_entity']
        if not e:
            return None
        try:
            low = float((self._st(e).get('attributes', {}).get('daily') or [{}])[0].get('templow'))
        except (TypeError, ValueError, IndexError, AttributeError):
            return None
        return low if low <= self.cfg['frost_at'] else None

    def _day0(self):
        n = self.now()
        return (n if n.hour < 4 else n + datetime.timedelta(days=1)).date()

    def _events(self, entity, day):
        tz = self.now().tzinfo
        start = datetime.datetime.combine(day, datetime.time(0, 0), tz)
        return self.ha.calendar_events(entity, start, start + datetime.timedelta(days=1)) or []

    def tomorrow_line(self):
        """'Tomorrow is a work day...' or the lie-in line with the first event before 12:00. Empty when the calendars cannot be read."""
        c, day0 = self.cfg, self._day0()
        if not c['workday_calendar']:
            return ''
        off = re.compile(c['off_pattern'], re.I)
        try:
            work = any((ev.get('start') or {}).get('date') == day0.isoformat() for ev in self._events(c['workday_calendar'], day0))
            off_day = bool(c['own_calendar']) and any(off.search(str(ev.get('summary') or '')) for ev in self._events(c['own_calendar'], day0))
            first = None
            if not (work and not off_day):
                tz = self.now().tzinfo
                for cal in c['event_calendars']:
                    for ev in self._events(cal, day0):
                        dt = (ev.get('start') or {}).get('dateTime')
                        if not dt or off.search(str(ev.get('summary') or '')):
                            continue
                        t = datetime.datetime.fromisoformat(dt)
                        t = t.replace(tzinfo=tz) if t.tzinfo is None else t.astimezone(tz)
                        if t.hour < 12 and (first is None or t < first[0]):
                            first = (t, str(ev.get('summary') or '').strip())
        except Exception as e:
            self.log('hearth: calendars unreadable (%s)' % type(e).__name__)
            return ''
        if work and not off_day:
            wake = str(self._state(c['wake_up_entity']) or '')[:5] if c['wake_up_entity'] else ''
            if not HHMM.match(wake):
                return 'Work tomorrow.'
            return self._pick("Up at %s, so don't stay up.", 'Work tomorrow, the alarm goes at %s.') % clock_words(wake)
        if first:
            t, name = first
            return 'No alarm tomorrow, but you need to be up for %s at %d%s %s.' % (name, t.hour % 12 or 12, ':%02d' % t.minute if t.minute else '', 'am' if t.hour < 12 else 'pm')
        return self._pick('No alarm tomorrow, enjoy the lie in.', 'No alarm tomorrow, have a lie in.')

    def _pick(self, *choices):
        roll = (self.rng or random.random)()          # rng: callable -> [0, 1), as in the rest of the add-on
        return choices[int(roll * len(choices)) % len(choices)]

    def _people(self):
        if not self.where:
            return {}
        try:
            return self.where() or {}
        except Exception as e:
            self.log('hearth: who is where unreadable (%s)' % type(e).__name__)
            return {}

    def in_room(self):
        """Who the message is for: people the location add-on puts in the speaker's room, or whose own bedside lamp is on.
        Nobody placed -> the only one of them at home, if there is exactly one. Names are lower case."""
        known, people = self.cfg['greet_people'], self._people()
        here, home = [], []
        for name, lamp in known:
            p = people.get(name) or {}
            if p.get('home') is False:
                continue
            if p.get('home'):
                home.append(name)
            if p.get('room') == self.cfg['greet_room'] or self._on(lamp):
                here.append(name)
        return here or (home if len(home) == 1 else [])

    def evening(self):
        h = self.now().hour
        return h >= 19 or h < 5

    def greeting(self, names):
        word = 'Night' if self.evening() else 'Right'
        if len(names) == 1:
            return '%s, %s.' % (word, names[0].capitalize())
        if len(names) == 2:
            return '%s, you two.' % word
        return word + '.'

    def seasonal(self):
        """A touch of the day: the date's own line, or now and then a Friday one. Evenings only."""
        n = self.now()
        if not self.evening():
            return ''
        d = n - datetime.timedelta(hours=5)     # after midnight still counts as the day before
        line = SEASONAL.get((d.month, d.day), '')
        if not line and d.weekday() == 4 and self._pick(True, False, False):
            line = 'Happy Friday.'
        return line

    def nudge(self, items):
        """One thing to act on, most important first (doors and locks come before lights and the dishwasher)."""
        first = items[0]
        text = self._pick('%s, worth a look.', 'Just one thing: %s.')
        text = text % (first[0].upper() + first[1:] if text.startswith('%s') else first)
        if any(i.endswith((' is unlocked', ' is open')) for i in items[1:]):
            text += " That's not the only door, so have a check round."
        return text

    def build(self, event, checked=False):
        """The spoken text. checked = the 'just checking' two-step was done, so say what the check found."""
        if event == 'failed':
            return 'Arming the alarm failed. Please check the doors and windows.'
        items = self.items()
        names = self.in_room()
        parts = [self.greeting(names)]
        if checked:
            label = self.cfg['check_door_label']
            sus_names = {n for e, n in self.cfg['doors'] if e in {b for _, b in self.cfg['lock_door_pairs']}}
            still = [i for i in items if i in ['%s is open' % n for n in sus_names]]
            items = [i for i in items if i not in still]
            parts.append('I checked to see if %s was open, and %s.' % (label, 'it is still open' if still else "it's ok"))
            if items:
                parts.append(self.nudge(items))
        elif not items:
            parts.append(self._pick("Alarm's on and the house is shut up.", "Alarm's on and everything's locked up.", "Alarm's set, all shut up for you."))
        else:
            parts.append(self._pick("Alarm's on.", "Alarm's set."))
            parts.append(self.nudge(items))
        low = self.frost_low()
        if low is not None:
            d = int(round(low))
            parts.append("There's a frost tonight, going down to %d %s." % (d, 'degree' if d == 1 else 'degrees'))
        owner = self.cfg['diary_owner']
        if not (owner and names and owner not in names):    # someone else's wake-up is no use to this room
            parts.append(self.tomorrow_line())
        parts.append(self.seasonal())
        return ' '.join(p for p in parts if p)

    def _say(self, text, dry, **extra):
        req = {'text': text, 'persona': self.cfg['persona'], 'speaker': self.cfg['speaker'], 'voice': self.cfg['voice'], 'dry_run': dry}
        req.update(extra)
        return self.speak(req)

    def bedtime(self, event, force_dry=False):
        """Alarm armed / failed -> maybe speak. Returns what happened (also in dry mode, where nothing is played)."""
        with self.lock:
            dry = force_dry or not self.live()
            awake = self.awake()
            if event != 'failed' and not awake:
                return {'event': event, 'spoke': False, 'why': 'bedroom is dark: silent'}
            checked = False
            if event != 'failed' and self.suspect():
                t0 = self.now()
                first = self._say('Alarm armed, just checking a few other things.', dry, urgency='normal')
                if not dry and first.get('status') in ('spoken',):
                    checked = True
                    waited = (self.now() - t0).total_seconds()
                    while self.suspect() and waited < CHECK_WAIT_S:
                        self.sleep(1)
                        waited += 1
                elif dry:
                    checked = True
            text = self.build(event, checked)
            res = self._say(text, dry, urgency='alert' if event == 'failed' else 'normal')
            self.log('hearth: bedtime %s %s (%s)' % (event, 'dry' if dry else 'live', res.get('status')))
            return {'event': event, 'spoke': res.get('status') == 'spoken', 'dry': dry, 'checked': checked, 'text': text, 'speaker': res.get('status'), 'reason': res.get('reason', '')}

    # ---- Picard welcome ----
    def _last_welcome(self):
        if self.store is not None:
            try:
                return float(self.store.state().get('hearth_picard_at') or 0)
            except (TypeError, ValueError):
                return 0.0
        return float(self._mem.get('picard_at', 0))

    def _mark_welcome(self, at):
        self._mem['picard_at'] = at
        if self.store is not None:
            self.store.update_state(lambda s: s.__setitem__('hearth_picard_at', at))

    def picard(self, force_dry=False):
        """Door opened. Spoken only if: person home < N minutes, inside the window, not welcomed in the last hour. The speaker skips itself while playing."""
        p = self.cfg['picard']
        if not p['enabled'] or not p['person_switch']:
            return {'spoke': False, 'why': 'off'}
        sw = self._st(p['person_switch'])
        age = self._age_s(sw)
        if sw.get('state') != 'on' or age is None or age >= p['home_minutes'] * 60:
            return {'spoke': False, 'why': 'person did not just arrive'}
        n = self.now()
        nm = n.hour * 60 + n.minute
        if not (_tmin(p['window_start']) <= nm < _tmin(p['window_end'])):
            return {'spoke': False, 'why': 'outside the welcome hours'}
        ts = n.timestamp()
        if ts - self._last_welcome() <= p['min_gap_min'] * 60:
            return {'spoke': False, 'why': 'welcomed less than %d minutes ago' % p['min_gap_min']}
        dry = force_dry or not self.live()
        line, source = W.welcome_text(self, p['person_name'], ts)
        res = self.speak({'text': line, 'persona': self.cfg['persona'], 'speaker': p['speaker'] or self.cfg['speaker'], 'voice': p['voice'],
                          'volume': 'keep', 'skip_if_playing': True, 'dry_run': dry})
        st = res.get('status')
        if st == 'spoken':
            self._mark_welcome(ts)
        elif dry and st == 'dry':
            self._mem['picard_at'] = ts     # dry: remember in memory only, so a dry run does not use up the hour on disk
        self.log('hearth: welcome %s (%s, %s)' % ('dry' if dry else 'live', st, source))
        return {'spoke': st == 'spoken', 'dry': dry, 'text': line, 'source': source, 'speaker': st, 'reason': res.get('reason', '')}

    def picard_after_delay(self):
        """Door opened: wait `delay_s` (she is still coming in), then run the normal checks, so the welcome is not fired the instant the door opens."""
        d = self.cfg['picard']['delay_s']
        if d:
            self.sleep(d)
        return self.picard()

    # ---- events ----
    def on_state_change(self, data):
        """data of a Home Assistant state_changed event. Starts the work on its own thread (the listener must not block)."""
        e = data.get('entity_id')
        old, new = (data.get('old_state') or {}).get('state'), (data.get('new_state') or {}).get('state')
        if not self.cfg['enabled']:
            return None
        if e and e == self.cfg['alarm_entity'] and old != new:
            if new in ARMED and old in ('arming', 'disarmed'):
                return self._spawn(self.bedtime, 'armed')
            if old == 'arming' and new == 'disarmed':
                return self._spawn(self.bedtime, 'failed')
        if e and e == self.cfg['picard']['door_entity'] and old == 'off' and new == 'on':
            return self._spawn(self.picard_after_delay)
        return None

    def _spawn(self, fn, *a):
        def run():
            try:
                fn(*a)
            except Exception as ex:
                self.log('hearth: %s failed (%s)' % (fn.__name__, type(ex).__name__))
        t = threading.Thread(target=run, daemon=True)
        t.start()
        return t

    def listen(self, stop):
        """Thread body: follow state_changed events; reconnect after a drop. `stop` is a threading.Event."""
        while not stop.is_set():
            try:
                self.ha.subscribe_events('state_changed', self.on_state_change, max_seconds=600)
            except Exception as ex:
                self.log('hearth: event listener dropped (%s), retrying' % type(ex).__name__)
                stop.wait(10)

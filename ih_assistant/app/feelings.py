"""How Clara is on her screen (task #909): rained on, catching a cold, getting over it, and what she wears for the weather.

The screen asks GET /screen/health?place=<room>&asleep=0|1 about once a minute and at every change of room. The add-on keeps the
state (it survives restarts of both), reads the house weather, and answers {cold, wet, wear}. The screen only draws it.
A cold changes her tone and optional favours, never anything that matters (see line()).

Tired: she was not in bed by 11pm, so the next day she is a little tired. The game knows when she is in bed (routine.py, or her
hotel bed). The first look between 23:00 and 05:00 decides the night, once; saved as state['tired'] = {'night': date, 'late': bool}.
What beats it (owner, 1 Jan 2027): an early night (in bed by 21:00, from noon on), a nap or being full of beans (rewards.py) ends it; a coffee or some fresh air
lifts it for a few hours (cures.py). It shows in her prompt and as a tired yawn on her screen now and then."""
import datetime
import re

import bay
import character as charmod
import cures
import rewards
import routine
import screen_moves

KEY = 'clara'
WEATHER_ENTITY = 'weather.forecast_home'          # the one the screen draws in her window
OUTSIDE = ('garden', 'balcony', 'porch', 'pond', 'driveway')
ATTIC = 'attic'
PLACES = ('snug', 'window', 'lights', 'kitchen', 'garden', 'library', 'bedroom', 'study', 'conservatory', 'balcony', 'attic', 'porch', 'bathroom', 'cellar', 'dressing room', 'pond', 'hallway', 'ballroom', 'cinema room', 'driveway', 'tool shed')
RAIN = ('rainy', 'pouring', 'hail', 'lightning', 'lightning-rainy', 'snowy-rainy')
CHILLY_C = 8.0            # at or below this she needs warm clothes outdoors
SNOW = ('snowy', 'snowy-rainy')
# pictures on her screen where she is out in the weather (the others are indoors or in the car)
OUT_AND_ABOUT = ('old-stile', 'bluebell-wood', 'stepping-stones', 'water-mill', 'sheep-meadow', 'hilltop', 'waterfall', 'old-oak',
                 'bike', 'lantern-bay', 'snowcap-peak', 'sunny-sprocket-land', 'train-station') + bay.OUTSIDES
CATCH_AT = 15.0           # exposure points that give her a cold
RAIN_PER_MIN, CHILL_PER_MIN, DRY_PER_MIN = 1.0, 0.5, 0.5   # exposure gained outdoors and unprotected; lost otherwise
GAP_MAX_S = 120           # a longer gap between two looks counts as this (screen or add-on was off)
STAYS_WET_S = 20 * 60     # how long she is still wet after getting out of the rain
COLD_DAYS = (3, 4)        # how long a cold lasts, the day she caught it included
IMMUNE_DAYS = 7           # after it, no new cold for this long
COVER_WORDS = ('raincoat', 'umbrella', 'waterproof', 'mac')
WARM_WORDS = ('coat', 'jumper', 'sweater', 'hoodie', 'cardigan', 'turtleneck', 'jacket', 'raincoat')
BEST_WARM = ('winter coat and scarf', 'turtleneck')

COLD_TEXT = ('YOU HAVE A COLD (%s): you may sound sniffly, tired and a little grumpy, and now and then you may kindly turn down an OPTIONAL '
             'favour (a joke, a poem, a picture, chit-chat, something for your own wardrobe or garden). This changes your tone and optional favours '
             'ONLY. It NEVER changes reminders, alarms, timers, the calendar, messages, the diary and notes, house control (lights and the rest), '
             'the shopping list, handoffs, health or safety, or anything important or urgent: do all of those at once and in full, exactly as when you are well. '
             'Never refuse or delay something they need.')
WET_TEXT = 'You got rained on and are still wet: you may mention it.'
ATTIC_TEXT = 'You are up in the attic on your screen and it makes you a bit nervous: you may mention it. It changes nothing you do for them.'

LATE_HOUR, MORNING_HOUR = 23, 5     # in bed by 23:00 or it was a late night; tired shows from 05:00 until 23:00
EARLY_HOUR = 21                     # in bed by 21:00 is an early night: it beats today's tiredness
YAWN = 'tired_yawn'                 # screen_moves.SHIPPED: the screen fetches it, so no new firmware
YAWN_EVERY_S = 6 * 60
FOUND_SHOW_S = 6 * 3600           # how long a new find waits for a quiet moment to be shown
TIRED_TEXT = ('YOU ARE A LITTLE TIRED today: you were up late last night. Let it show lightly, now and then (a yawn, a bit slower), not in every '
              'message. Only your tone: it NEVER changes or delays reminders, alarms, the calendar, messages, house control, the shopping list, '
              'health or safety, or anything they need. You can beat it when you like (your choice, with clara_world): action=coffee (at home or '
              'the cafe, lifts it %d hours); action=fresh_air, or your garden with screen_face (%d minutes outside, lifts it %d hours); '
              'action=nap with place=bed or sofa (%d minutes, %d:00 to %d:00, ends it); or an early night, action=bed by %s so you are in bed by '
              '%d:00 (ends it). A treat or outing that leaves you full of beans ends it too.' % (cures.COFFEE_HOURS, cures.AIR_MINUTES, cures.AIR_HOURS, cures.NAP_MINUTES, cures.NAP_FROM, cures.NAP_UNTIL,
                                    '%d:%02d' % divmod(EARLY_HOUR * 60 - routine.minutes(routine.EVENING), 60), EARLY_HOUR))
MOOD_TEXT = ('GOOD MOOD from your game: you are %s. Let it show lightly, now and then, not in every message. Only your tone: it never changes '
             'anything you do for them.')
LIFTED_TEXT = 'You were tired today, but the %s has perked you up until %s.'


def late_last_night(rec, when):
    """Last night was a late one, it is day, and she has not slept it off."""
    return bool(rec and rec.get('late') and MORNING_HOUR <= when.hour < LATE_HOUR
                and rec.get('night') == (when.date() - datetime.timedelta(days=1)).isoformat())


def tired(rec, when):
    """Is she tired at this house time: as above, and no coffee or fresh air is holding it off."""
    return late_last_night(rec, when) and when.timestamp() >= rec.get('lift_until', 0)


def night_look(rec, when, in_bed, bed_start, bed_at, party_late, did=None):
    """-> the record after one look. bed_start / bed_at: when this bedtime began and when she was in (None: no time known).
    party_late(datetime) -> was her party still on then: used only for a night nobody looked at. did: the times she last became
    full of beans ('beans_at'), finished a nap ('napped'), drank a coffee ('coffee') and finished some fresh air ('aired')."""
    rec = dict(rec or {})
    if when.hour >= LATE_HOUR or when.hour < MORNING_HOUR:
        evening = when.date() - datetime.timedelta(days=0 if when.hour >= LATE_HOUR else 1)
        if rec.get('night') != evening.isoformat():
            cutoff = datetime.datetime.combine(evening, datetime.time(LATE_HOUR), when.tzinfo).timestamp()
            rec = {'night': evening.isoformat(), 'late': not (in_bed and (bed_at is None or bed_at <= cutoff))}
        return rec
    yesterday = when.date() - datetime.timedelta(days=1)
    if rec.get('night') != yesterday.isoformat():
        cutoff = datetime.datetime.combine(yesterday, datetime.time(LATE_HOUR), when.tzinfo)
        rec = {'night': yesterday.isoformat(), 'late': party_late(cutoff.timestamp())}
    if not rec['late']:
        return rec
    at = lambda hour: when.replace(hour=hour, minute=0, second=0, microsecond=0).timestamp()
    did = did or {}
    early = in_bed and bed_start is not None and bed_start >= at(12) and bed_at <= at(EARLY_HOUR)
    if early or (did.get('napped') or 0) >= at(MORNING_HOUR) or (did.get('beans_at') or 0) >= at(MORNING_HOUR):
        rec['late'] = False                     # she has slept it off
        return rec
    for key, hours, by in (('coffee', cures.COFFEE_HOURS, 'coffee'), ('aired', cures.AIR_HOURS, 'fresh air')):
        until = (did.get(key) or 0) + hours * 3600 if (did.get(key) or 0) >= at(MORNING_HOUR) else 0
        if until > rec.get('lift_until', 0):
            rec['lift_until'], rec['lift'] = until, by
    return rec


def _words(name):
    return str(name or '').lower().split()


def covered(combo):
    return any(w in COVER_WORDS for n in [combo.get('torso')] + list(combo.get('accessories') or []) for w in _words(n))


def warm(combo):
    return any(w in WARM_WORDS for w in _words(combo.get('torso'))) or covered(combo)


def dress(doc, combo, rain, chilly):
    """-> the combination to show outdoors: hers, with something waterproof or warm over it when the weather calls for it."""
    out = dict(combo)
    torsos, accessories = doc['slots']['torso'], doc['slots']['accessory']
    pick = lambda names, words: next((n for n in sorted(names) if any(w in words for w in _words(n))), None)
    if rain and not covered(out):
        coat = pick(torsos, COVER_WORDS)
        brolly = pick(accessories, COVER_WORDS)
        if coat:
            out['torso'] = coat
        elif brolly:
            out['accessories'] = (list(out.get('accessories') or []) + [brolly])[-charmod.ACCESSORIES_MAX:]
    if chilly and not warm(out):
        best = next((n for n in BEST_WARM if n in torsos), None) or pick(torsos, WARM_WORDS)
        if best:
            out['torso'] = best
    return out


def cold_of(state, day):
    """-> (0 well | 1 getting better | 2 bad, day of the cold, days it lasts)"""
    since, days = state.get('since'), state.get('days') or 0
    if not since:
        return 0, 0, 0
    n = (day - datetime.date.fromisoformat(since)).days + 1
    if not 1 <= n <= days:
        return 0, 0, 0
    return (1 if n == days else 2), n, days


def remedy(state, day):
    """Task 929: take a remedy. One per cold, one day shorter (never before today). state is changed in place. -> False when it does nothing."""
    cold, n, of = cold_of(state, day)
    if not cold or n >= of or state.get('remedy') == state['since']:
        return False
    state['days'], state['remedy'] = of - 1, state['since']
    return True


def step(state, now, day, place, asleep, rain, chilly, combo, rng):
    """One look. state is changed in place. combo = what she is shown in (after dress()). Asleep, nothing happens to her."""
    gone = max(0.0, min(GAP_MAX_S, now - state['at'])) / 60.0 if state.get('at') else 0.0
    state['at'], state['place'] = now, place
    out = place in OUTSIDE and not asleep
    soaked = out and rain and not covered(combo)
    if soaked:
        state['wet_until'] = now + STAYS_WET_S
    gain = (RAIN_PER_MIN if soaked else 0) + (CHILL_PER_MIN if out and chilly and not warm(combo) else 0)
    exposure = state.get('exposure') or 0.0
    exposure = exposure + gain * gone if gain else max(0.0, exposure - DRY_PER_MIN * gone)
    if state.get('since') and not cold_of(state, day)[0]:      # over it
        end = datetime.date.fromisoformat(state.pop('since')) + datetime.timedelta(days=state.pop('days', 0))
        state['immune_until'] = (end + datetime.timedelta(days=IMMUNE_DAYS)).isoformat()
        exposure = 0.0
    if exposure >= CATCH_AT and not state.get('since') and day.isoformat() >= state.get('immune_until', ''):
        state['since'], state['days'] = day.isoformat(), COLD_DAYS[int(rng() * len(COLD_DAYS)) % len(COLD_DAYS)]
        exposure = 0.0
    state['exposure'] = round(min(exposure, CATCH_AT), 2)
    return state


class Feelings:
    """Methods mixed into the Assistant."""

    def weather_now(self):
        """-> (raining, chilly) from Home Assistant; (False, False) when it cannot be read."""
        try:
            got = self.ha.get('states/' + WEATHER_ENTITY) or {}
            sky = str(got.get('state') or '')
            temp = (got.get('attributes') or {}).get('temperature')
            unit = (got.get('attributes') or {}).get('temperature_unit')
            if isinstance(temp, (int, float)) and unit == '°F':
                temp = (temp - 32) * 5 / 9
            return sky in RAIN, isinstance(temp, (int, float)) and temp <= CHILLY_C
        except Exception:
            return False, False

    def weather_sky(self):
        try:
            return str((self.ha.get('states/' + WEATHER_ENTITY) or {}).get('state') or '')
        except Exception:
            return ''

    def feelings_look(self, place, asleep):
        """The screen says where she is. -> {cold, wet, wear} or None (no Clara, or she is not live)."""
        if KEY not in self.stores or not self.is_live(KEY) or place not in PLACES:
            return None
        self.world_screen_report(place, asleep)
        rain, chilly = self.weather_now()
        now, day = self.clock(), self.now().date()
        combo = shown = None
        try:
            doc = self.character.load(KEY)
            if doc['slots'].get('torso'):
                combo = charmod.current(doc)
                shown = combo
                # a choice made today (by her or for her) is respected: that is how she can still get wet
                # the screen names her room even while its picture shows her somewhere else (a walk, the station)
                import place_picture                  # here: it reads world, which reads this module
                away = place_picture.slug_of(re.sub(r'-c\d{6}$', '', str(self.world_place())))
                if (place in OUTSIDE or away in OUT_AND_ABOUT) and not asleep and doc.get('worn_day') != self._day():
                    shown = dress(doc, combo, rain, chilly or (away in OUT_AND_ABOUT and self.weather_sky() in SNOW))
        except charmod.CharacterError:
            pass
        wear = '' if shown == combo else '%s|%s' % (shown.get('torso'), ','.join(shown.get('accessories') or []))

        def change(s):
            f = s.setdefault('feelings', {})
            before = f.get('since')
            # with no wardrobe to look at she counts as dressed for it
            step(f, now, day, place, asleep, rain, chilly, shown if shown is not None else {'torso': 'raincoat'}, self.rng)
            f['wear'] = {'rain': rain, 'chilly': chilly} if wear else None
            if f.get('since') and f.get('since') != before:
                self.log('persona %s: she has caught a cold (%d days)' % (KEY, f['days']))
            return {'cold': cold_of(f, day)[0], 'wet': now < f.get('wet_until', 0), 'wear': wear}
        look = self.stores[KEY].update_state(change)
        left = self.nap_left()
        if left:
            look['nap'] = left                          # her screen keeps her eyes shut until then
        return look

    def nap_left(self):
        """Seconds left of her nap, 0 when she is not napping."""
        if not self.world_on():
            return 0
        try:
            return self._world(lambda w, now: max(0, int((w.get('nap') or {}).get('until', 0) - now)), save=False)
        except Exception as e:
            self.log('persona %s: nap not told to the screen (%s)' % (KEY, type(e).__name__))
            return 0

    def screen_dress(self, doc, combo):
        """For the screen's outfit layers only: her saved outfit and profile picture are never changed by the weather."""
        night = self.world_pyjamas(doc, combo)        # task 937: in bed, or not dressed yet
        if night:
            return night
        f = self.stores[KEY].state().get('feelings') or {}
        w = f.get('wear')
        if not w or self.clock() - f.get('at', 0) > 10 * 60:
            return combo
        return dress(doc, combo, w['rain'], w['chilly'])

    def tick_tired(self, key, idle=()):
        """Keep the record of her nights, and while she is tired and up, now and then have her yawn on her screen (silent, never
        wakes a dark screen, only while it is idle, not during a party)."""
        if key != KEY or key not in self.stores or not self.is_live(key) or not self.world_on():
            return

        def read(w, now):
            did = {k: w.get(k) for k in ('napped', 'coffee', 'aired', 'beans_at')}
            did['mood'] = rewards.newest(w, now)
            did['found'] = w.get('found')
            r = w.get('routine')
            out = (bool(w.get('nap')), bool(w.get('air')), bool(r and r['to'] == 'bed'), bool(w.get('treat')))
            away = w.get('holiday') or {}
            if away.get('in_bed'):
                return True, away.get('in_bed_at'), away.get('in_bed_at'), did, out
            if routine.step(r, now)[0] != 'bed':
                return bool(w.get('nap')), None, None, did, out
            return True, r['at'], routine.ends(r), did, out
        in_bed, start, at, did, out = self._world(read, save=False)
        self.cure_screen_tick(*out)
        when, now = self.now(), self.clock()
        import party
        old = self.stores[KEY].state().get('tired') or {}
        rec = night_look(old, when, in_bed, start, at, lambda t: party.ran_past(self.party_folder(), t), did)
        ha = getattr(self, 'ha', None)
        quiet = lambda: not party.current(self.party_folder(), now) and all(ha.state(e) == want for e, want in idle)
        yawn = bool(ha and tired(rec, when) and not in_bed and now - rec.get('yawn_at', 0) >= YAWN_EVERY_S and quiet())
        if yawn:
            rec['yawn_at'] = now
        if rec != old:                                  # saved first: a screen that fails is not asked again at once
            self.stores[KEY].update_state(lambda s: s.__setitem__('tired', rec))
        if yawn:
            ha.call_service('esphome', 'clara_screen_gesture', {'name': YAWN})
        found = did.get('found') or {}
        # something new for a collection (album.py): shown once, as soon as it is quiet, when her screen has the movement
        if found and ha and not yawn and not in_bed and 0 <= now - found['at'] < FOUND_SHOW_S \
                and self.stores[KEY].state().get('found_shown') != found['at'] and found['move'] in screen_moves.names(self) and quiet():
            self.stores[KEY].update_state(lambda s: s.update(found_shown=found['at'], mood_shown_at=now))
            ha.call_service('esphome', 'clara_screen_gesture', {'name': found['move']})
        mood = did.get('mood')
        if mood and ha and not yawn and not in_bed and not tired(rec, when) \
                and now - self.stores[KEY].state().get('mood_shown_at', 0) >= rewards.SHOW_EVERY_S and quiet():
            self.stores[KEY].update_state(lambda s: s.__setitem__('mood_shown_at', now))
            ha.call_service('esphome', 'clara_screen_gesture', {'name': rewards.MOVES[mood]})

    def mood_line(self, key):
        """The good moods she is in, for a chat turn ('' with none, with the game off, and for every other persona)."""
        if key != KEY or key not in self.stores or not self.world_on():
            return ''
        try:
            on = self._world(lambda w, now: list(rewards.active(w, now).items()), save=False)
        except Exception as e:
            self.log('persona %s: good mood left out (%s)' % (KEY, type(e).__name__))
            return ''
        if not on:
            return ''
        moods = '; '.join('%s until %s (%s)' % (rewards.MOODS[m][0].upper(), datetime.datetime.fromtimestamp(u, self.now().tzinfo).strftime('%H:%M'),
                                                rewards.MOODS[m][2]) for m, u in on)
        return MOOD_TEXT % moods

    def feelings_line(self, key):
        """The sentences added to her behaviour block ('' when she is fine, and for every other persona)."""
        if key != KEY or key not in self.stores:
            return ''
        f = self.stores[key].state().get('feelings') or {}
        out = []
        cold, n, of = cold_of(f, self.now().date())
        if cold:
            out.append(COLD_TEXT % ('day %d of %d%s' % (n, of, ', getting better' if cold == 1 else '')))
        if self.clock() < f.get('wet_until', 0):
            out.append(WET_TEXT)
        if f.get('place') == ATTIC and self.clock() - f.get('at', 0) < 5 * 60:
            out.append(ATTIC_TEXT)
        rec, when = self.stores[key].state().get('tired'), self.now()
        if tired(rec, when):
            out.append(TIRED_TEXT)
        elif late_last_night(rec, when):
            out.append(LIFTED_TEXT % (rec.get('lift'), datetime.datetime.fromtimestamp(rec['lift_until'], when.tzinfo).strftime('%H:%M')))
        return ' '.join(out)

    def feelings_set(self, body):
        """POST /persona/clara/feelings (api token): for a try-out. {"cold_days": 1-4} gives her a cold from today, {"cold_days": 0} cures her.
        {"tired": true|false} says whether last night was a late one."""
        late = (body or {}).get('tired')
        if KEY in self.stores and type(late) is bool:
            night = (self.now().date() - datetime.timedelta(days=1)).isoformat()
            self.stores[KEY].update_state(lambda s: s.__setitem__('tired', {'night': night, 'late': late}))
            return 200, {'ok': True, 'tired': late}
        days = (body or {}).get('cold_days')
        if KEY not in self.stores or type(days) is not int or not 0 <= days <= max(COLD_DAYS):
            return 400, {'ok': False, 'why': 'cold_days must be a whole number from 0 to %d' % max(COLD_DAYS)}
        day = self.now().date().isoformat()

        def change(s):
            f = s.setdefault('feelings', {})
            for k in ('since', 'days', 'exposure', 'immune_until', 'remedy'):
                f.pop(k, None)
            if days:
                f['since'], f['days'] = day, days
        self.stores[KEY].update_state(change)
        return 200, {'ok': True, 'cold_days': days}

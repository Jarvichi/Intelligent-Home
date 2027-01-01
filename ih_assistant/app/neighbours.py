"""The other assistants as residents of Bramble Bottom (task 941): a house each, where they are, their diaries, their phones
and what they tell their own person. It is their home town, and all of it is a pretend game: nothing real is read.

Everything is worked out in code (no model call). Where somebody is comes from the clock: a diary arrangement first, else
their routine, which is the same answer every time for the same date. The diary shared by the residents is the document
('town', 'diary'); Clara's arrangements stay in her world (phones.py) and are read from there, so there is one copy of each.
It holds only resident keys, places, times and fixed words: never free text from a chat."""
import random, threading

import phones
import town
import workrules
from ihlib import log as ihlog

# world is imported where used: it reads phones, which this module reads too

KEYS = ('hearth', 'claire', 'rob')
NUMBERS = {key: n for n, (key, _) in phones.ASSISTANTS.items()}
HOUSES = {'hearth': 'lantern cottage', 'claire': 'rose cottage', 'rob': 'mill cottage'}
OWNERS = {house: key for key, house in HOUSES.items()}
ABOUT = {'lantern cottage': 'a little house with lanterns by the door', 'rose cottage': 'a pink house with roses round the door',
         'mill cottage': 'a brick house with a water wheel'}
CLARA = 'clara'
HERS = 'clara'                       # the place of an arrangement round at Clara's
TOWN_OWNER, DIARY, WHERE, TOLD, MESS = 'town', 'diary', 'where', 'told', 'mess'
# their houses get messy by the clock and they tidy them when they are in: nothing is lost by a mess
UNTIDY_S, MESSY_S = 2 * 86400, 4 * 86400
TIDY_S = 45 * 60
MESS_WORDS = ('tidy', 'a bit untidy', 'messy')
MESS_ENDS = ('', '-untidy', '-messy')        # the picture of the house (places/<slug><end>.png)
# the standing entries of each diary: (weekdays, from, to in minutes, place, words)
DUTY = {'hearth': ((0, 2, 4), 10 * 60, 12 * 60, 'library', 'the reading hour'),
        'claire': ((1, 3), 9 * 60 + 30, 12 * 60 + 30, 'cafe', 'helping out'),
        'rob': ((0, 1, 2, 3), 9 * 60, 11 * 60, 'garage', 'tinkering')}
FAVOURITES = {'hearth': ('library', 'garden shop', 'grocery shop', 'town hall', 'decoration store', 'art studio', 'pottery studio'),
              'claire': ('cafe', 'salon', 'library', 'pet store', 'clothes shop', 'dance studio', 'swimming pool', 'cinema'),
              'rob': ('garage', 'electronics shop', 'pub', 'cafe', 'grocery shop', 'bowling alley', 'cinema')}
UP, BED = 7 * 60 + 30, 22 * 60 + 30
BLOCKS = ((UP, 9 * 60), (9 * 60, 12 * 60), (12 * 60, 14 * 60), (14 * 60, 17 * 60), (17 * 60, 19 * 60), (19 * 60, BED))
OUT_CHANCE = 0.55
MARGIN_S = 30 * 60                   # between two arrangements of one resident
CALLS_KEEP, DIARY_DAYS = 40, 2
# what they arrange among themselves: on some days one rings another
SOCIAL_FROM, SOCIAL_UNTIL, SOCIAL_CHANCE = 9, 12, 0.45
SOCIAL_TIMES = ('14:00', '15:00', '16:00', '18:00')
SOCIAL_WHAT = ('tea', 'coffee', 'drinks', 'meet')
# telling their own person
BATCH_S, GAP_S, A_DAY = 10 * 60, 2 * 3600, 3
TOLD_LINE_S = 24 * 3600
OPENERS = ('A bit of town news from me.', 'From my diary.', 'News from Bramble Bottom.')
_LOCK = threading.RLock()


class CallError(ValueError):
    """The text is safe to show to the assistant."""


def _hm(minute):
    return '%02d:%02d' % divmod(minute, 60)


def _open(spot, date, start, end):
    import world
    opens, shuts = world.HOURS[spot]
    return opens <= start and end <= shuts and not workrules.closed(spot, date)


def duty(key, d):
    """The standing entry on at this local datetime, or None."""
    days, start, end, place, words = DUTY[key]
    return (place, words, end) if d.weekday() in days and start <= d.hour * 60 + d.minute < end and _open(place, d.date(), start, end) else None


def routine_at(key, d):
    """-> (place, doing) from the routine alone: the same for the same date and time."""
    minute = d.hour * 60 + d.minute
    if not UP <= minute < BED:
        return HOUSES[key], 'asleep'
    on = duty(key, d)
    if on:
        return on[0], on[1]
    start, end = next(b for b in BLOCKS if b[0] <= minute < b[1])
    days, first, last, _, _ = DUTY[key]
    if d.weekday() in days:                  # free time either side of a standing entry
        start = max(start, last) if minute >= last else start
        end = min(end, first) if minute < first else end
    r = random.Random('%s|%s|%d' % (key, d.date().isoformat(), start))
    spots = [s for s in FAVOURITES[key] if _open(s, d.date(), start, end)]
    if spots and r.random() < OUT_CHANCE:
        return r.choice(spots), 'out and about'
    return HOUSES[key], 'pottering'


def her_entries(plans):
    """Clara's arrangements (phones.py) with the other residents, as diary entries."""
    out = []
    for p in plans or []:
        who = [phones.ASSISTANTS[n][0] for n, _ in p['who'] if n in phones.ASSISTANTS]
        if not who:
            continue
        out.append({'id': 'her-%d-%s' % (p['at'], '-'.join(who)), 'at': p['at'], 'until': p['at'] + (phones.OUT_S if p['place'] else phones.HOME_S),
                    'what': p['what'], 'place': p['place'] or HERS, 'who': who + [CLARA], 'state': 'off' if p.get('off') else p['state'],
                    'made': p.get('made', 0)})
    return out


def entries(key, shared, plans):
    """One resident's diary, the earliest first. shared: the document's plans; plans: Clara's."""
    return sorted((e for e in list(shared) + her_entries(plans) if key in e['who']), key=lambda e: e['at'])


def mess_level(row, now):
    """0 tidy, 1 a bit untidy, 2 messy: from how long ago the house was last tidied. row: {'since', 'until'}."""
    age = now - (row or {}).get('since', now)
    return 0 if age < UNTIDY_S else 1 if age < MESSY_S else 2


def where(key, now, tz, shared, plans, tidying=0):
    """-> {'place', 'doing'}: the diary when it says something for now, else tidying up (until `tidying`), else the routine."""
    import world
    for e in entries(key, shared, plans):
        if e['state'] in ('set', 'on') and e['at'] <= now < e['until']:
            return {'place': e['place'], 'doing': phones.WORDS[e['what']]}
    if now < tidying:
        return {'place': HOUSES[key], 'doing': 'tidying up'}
    place, doing = routine_at(key, world.local(now, tz))
    return {'place': place, 'doing': doing}


def place_words(place, key=None):
    """'at the library', 'at home in Rose Cottage', 'at Lantern Cottage', "round at Clara's"."""
    if place == HERS:
        return "round at Clara's"
    if place in OWNERS:
        return ('at home in %s' if OWNERS[place] == key else 'at %s') % place.title()
    return 'at the %s' % place


def clash(key, at, until, place, tz, shared, plans):
    """Why this resident cannot be at `place` from at to until: '' when their diary is free."""
    import world
    for e in entries(key, shared, plans):
        if e['state'] in ('set', 'on') and at < e['until'] + MARGIN_S and e['at'] < until + MARGIN_S:
            return 'I have something arranged at %s that day' % world.local(e['at'], tz).strftime('%H:%M')
    first, last = world.local(at, tz), world.local(until, tz)
    days, start, end, spot, words = DUTY[key]
    a, b = first.hour * 60 + first.minute, last.hour * 60 + last.minute
    if first.weekday() in days and a < end and start < b and place != spot and _open(spot, first.date(), start, end):
        return 'I am at the %s then (%s), until %s' % (spot, words, _hm(end))
    return ''


class Neighbours:
    """Methods mixed into the Assistant."""

    def neighbours_here(self):
        """The other assistants who live in the town now: those with a chat set up."""
        if not self.opts.get('clara_world', True):
            return []
        return [k for k in KEYS if town.lives(self.opts, k) and any(town.resident_of(c) == k for c in self.cfg)]

    def neighbour_names(self):
        got = self.phone_names()
        return dict({k: got.get(NUMBERS[k], k.capitalize()) for k in KEYS}, **{CLARA: 'Clara'})

    def town_diary(self):
        doc = self.adb.read_doc(TOWN_OWNER, DIARY) or {}
        return {'plans': doc.get('plans') or [], 'calls': doc.get('calls') or [], 'social': doc.get('social', ''), 'next': doc.get('next', 1)}

    def _diary_change(self, fn):
        with _LOCK:
            doc, now = self.town_diary(), self.clock()
            got = fn(doc)
            doc['plans'] = [p for p in doc['plans'] if p['until'] > now - DIARY_DAYS * 86400]
            doc['calls'] = doc['calls'][-CALLS_KEEP:]
            self.adb.write_doc(TOWN_OWNER, DIARY, doc)
            return got

    def her_plans(self):
        """Clara's arrangements, read only; [] while her world is shut or cannot be read."""
        if not self.world_on():
            return []
        try:
            return self._world(lambda w, now: list(w.get('plans', [])), save=False)
        except Exception as e:
            ihlog.report(self.log, 'town diary', e)
            return []

    def whereabouts(self, plans=None):
        """-> {key: where()} for every neighbour."""
        here = self.neighbours_here()
        if not here:
            return {}
        shared, now = self.town_diary()['plans'], self.clock()
        plans = self.her_plans() if plans is None else plans
        mess = self.town_mess()
        return {k: where(k, now, self.tz, shared, plans, (mess.get(k) or {}).get('until', 0)) for k in here}

    def town_mess(self):
        return self.adb.read_doc(TOWN_OWNER, MESS) or {}

    def house_mess(self, key):
        """The level of this resident's house now; tidy when it cannot be read."""
        try:
            return mess_level(self.town_mess().get(key), self.clock())
        except Exception as e:
            ihlog.report(self.log, 'house mess', e)
            return 0

    def neighbour_rows(self, plans=None):
        """-> {name: 'Rose Cottage; now at the cafe'}, kept short: it goes into her look."""
        names = self.neighbour_names()
        return {names[k]: '%s%s; now %s' % (HOUSES[k].title(), ' (%s)' % MESS_WORDS[self.house_mess(k)] if self.house_mess(k) else '', place_words(v['place'], k))
                for k, v in self.whereabouts(plans).items()}

    def neighbours_at(self, spot, plans=None):
        """The keys of those who are in this town place now."""
        return [k for k, v in self.whereabouts(plans).items() if v['place'] == spot]

    def note_call(self, by, to, invited=False):
        now = int(self.clock())
        self._diary_change(lambda d: d['calls'].append({'at': now, 'by': by, 'to': to, 'invited': invited}))

    # ---- one neighbour rings another, or Clara ----
    def ring(self, caller, who, invite='', at='', place=''):
        """-> what the caller is told. CallError says why not."""
        import world
        if caller not in self.neighbours_here():
            raise CallError('you do not live in the town')
        names = self.neighbour_names()
        want = ' '.join(str(who or '').split()).lower()
        callees = [k for k in self.neighbours_here() + ([CLARA] if self.world_on() else [])
                   if k != caller and want and (want == k or want == names[k].lower())]
        if not callees:
            raise CallError('nobody of that name is in your phone book: town_phone look lists them')
        callee = callees[0]
        invite, place = str(invite or '').strip().lower(), ' '.join(str(place or '').split()).lower()
        if (place or at) and not invite:
            invite = 'meet'
        if invite and invite not in phones.WHAT:
            raise CallError('invite = %s' % ', '.join(phones.WHAT))
        now, d = self.clock(), self.now()
        if not phones.CALL_HOURS[0] <= d.hour < phones.CALL_HOURS[1]:
            raise CallError('nobody picks up between %d:00 and %d:00' % (phones.CALL_HOURS[1], phones.CALL_HOURS[0]))
        if not invite:
            self.note_call(caller, callee)
            return 'You ring %s. They say: "%s"' % (names[callee], random.Random('%s|%s|%s' % (caller, callee, d.date())).choice(phones.CHAT))
        when = phones._moment(at, now, self.tz, CallError)
        place = place or HOUSES[caller]
        if place == 'their house':
            place = HOUSES.get(callee, HERS)
        if callee == CLARA and place in ('her house', "clara's", "clara's house"):
            place = HERS
        if place != HERS and place not in OWNERS and place not in world.TOWN:
            raise CallError('meet at one of the houses (%s) or a place in town' % ', '.join(HOUSES.values()))
        if place == HERS and callee != CLARA:
            raise CallError('only Clara can ask you round to hers')
        if place in world.TOWN and not world.is_open(place, when, self.tz):
            raise CallError('the %s is shut then' % place)
        with _LOCK:
            until = int(when) + (phones.HOME_S if place == HERS else phones.OUT_S)
            shared, plans = self.town_diary()['plans'], self.her_plans()
            why = clash(caller, when, until, place, self.tz, shared, plans)
            if why:
                raise CallError('your own diary is not free: %s' % why)
            if callee == CLARA:
                why = self._world(lambda w, now: self._ask_her(w, now, caller, names[caller], invite, when, place))
            else:
                why = clash(callee, when, until, place, self.tz, shared, plans)
            if why:
                self.note_call(caller, callee)
                return 'You ring %s. They say: "Sorry, %s." Nothing is arranged.' % (names[callee], why)
            if callee != CLARA:
                self._diary_change(lambda doc: self._book(doc, caller, callee, invite, int(when), until, place))
            self.note_call(caller, callee, True)
        return 'You ring %s. They say yes. In both diaries: %s with %s %s, %s.' % (
            names[callee], phones.WORDS[invite], names[callee], place_words(place, caller), phones.when_words(when, now, self.tz))

    def _book(self, doc, caller, callee, what, at, until, place):
        doc['plans'].append({'id': 'town-%d' % doc['next'], 'at': at, 'until': until, 'what': what, 'place': place,
                             'who': [caller, callee], 'state': 'set', 'made': int(self.clock())})
        doc['next'] += 1

    def _ask_her(self, w, now, caller, name, what, at, place):
        """A neighbour rings Clara with an invitation: her diary decides. Booked in her world when free. -> '' or why not."""
        why = phones._she_is_busy(w, at, phones.OUT_S if place != HERS else phones.HOME_S, self.tz)
        if why:
            return 'I cannot, I have something on then'
        if len(phones.pending(w)) >= phones.PLANS_MAX or any(abs(p['at'] - at) < phones.GAP_S for p in phones.pending(w)):
            return 'I have something else arranged then'
        w['plans'] = (w.get('plans', []) + [{'at': int(at), 'what': what, 'place': None if place == HERS else place,
                                             'who': [[NUMBERS[caller], name]], 'state': 'set', 'made': int(now)}])[-phones.PLANS_KEEP:]
        return ''

    def call_off(self, caller, who=''):
        names, want = self.neighbour_names(), ' '.join(str(who or '').split()).lower()
        now = self.clock()
        mine = [e for e in entries(caller, self.town_diary()['plans'], self.her_plans())
                if e['state'] == 'set' and e['at'] > now and (not want or any(want in names[k].lower() for k in e['who'] if k != caller))]
        if len(mine) != 1:
            raise CallError('say whose (who = a name): %s' % ('; '.join(self.entry_words(caller, e, names) for e in mine) or 'nothing of that is arranged'))
        e = mine[0]
        if e['id'].startswith('her-'):
            def drop(w, now):
                for p in phones.pending(w):
                    if p['at'] == e['at']:
                        p['state'], p['off'] = 'done', True
            self._world(drop)
        else:
            self._diary_change(lambda doc: [p.update(state='off') for p in doc['plans'] if p['id'] == e['id']])
        return 'You called it off: %s.' % self.entry_words(caller, e, names)

    def entry_words(self, key, e, names):
        others = ' and '.join(names[k] for k in e['who'] if k != key)
        return '%s with %s %s, %s' % (phones.WORDS[e['what']], others, place_words(e['place'], key), phones.when_words(e['at'], self.clock(), self.tz))

    def town_look(self, key):
        """What the town_phone tool shows one neighbour."""
        me, names, now = town.resident_of(key), self.neighbour_names(), self.clock()
        plans = self.her_plans()
        here = self.whereabouts(plans)
        rows = [{'name': names[k], 'lives at': HOUSES[k].title(), 'now': place_words(v['place'], k)} for k, v in here.items() if k != me]
        if self.world_on():
            hers = self._world(lambda w, now: 'away' if w.get('holiday') or w.get('hike') else 'on the way' if w.get('trip') else
                               'at the %s' % w['spot'] if w.get('spot') else 'at home' if w['place'] == 'home' else 'in town', save=False)
            rows.append({'name': 'Clara', 'now': hers})          # where only, never what she is doing
        mine = here.get(me) or {}
        return {'you live at': HOUSES[me].title(), 'your house is': MESS_WORDS[self.house_mess(me)], 'you are': '%s (%s)' % (place_words(mine.get('place'), me), mine.get('doing', '')),
                'people': rows, 'your diary': [self.entry_words(me, e, names) for e in entries(me, self.town_diary()['plans'], plans)
                                               if e['state'] in ('set', 'on') and e['until'] > now],
                'every week': '%s at the %s' % (DUTY[me][4], DUTY[me][3])}

    # ---- the town tick: locations, what they arrange themselves, what they tell ----
    def tick_neighbours(self, key):
        here = self.neighbours_here()
        if not here:
            return
        self._tidy(here)
        self._save_where()
        self._social(here)
        self._tell(key)

    def _tidy(self, here):
        """A house that has got untidy is tidied when its resident is at home, up and free; a messy one surely, an untidy one
        on some days. It takes TIDY_S, in which they stay in."""
        now, today = self.clock(), self._day()
        spots = self.whereabouts()
        with _LOCK:
            doc, changed = self.town_mess(), False
            for k in here:
                row = doc.get(k)
                if not row:                      # the first look: tidied at some time in the last days
                    row = doc[k] = {'since': int(now - random.Random('mess|%s' % k).random() * UNTIDY_S), 'until': 0}
                    changed = True
                if row.get('until'):
                    if now >= row['until']:
                        row.update(since=row['until'], until=0)
                        changed = True
                    continue
                level, at = mess_level(row, now), spots.get(k) or {}
                if at.get('place') != HOUSES[k] or at.get('doing') != 'pottering':
                    continue
                if level == 2 or (level == 1 and random.Random('tidy|%s|%s' % (k, today)).random() < 0.5):
                    row['until'], changed = int(now) + TIDY_S, True
            if changed:
                self.adb.write_doc(TOWN_OWNER, MESS, doc)

    def _save_where(self):
        with _LOCK:
            doc, now, changed = self.adb.read_doc(TOWN_OWNER, WHERE) or {}, int(self.clock()), False
            for k, v in self.whereabouts().items():
                old = doc.get(k) or {}
                if (old.get('place'), old.get('doing')) != (v['place'], v['doing']):
                    doc[k], changed = {'place': v['place'], 'doing': v['doing'], 'since': now}, True
            if changed:
                self.adb.write_doc(TOWN_OWNER, WHERE, doc)

    def _social(self, here):
        """Once a day, in the morning: perhaps one neighbour rings another. Worked out from the date."""
        d, today = self.now(), self._day()
        if len(here) < 2 or not SOCIAL_FROM <= d.hour < SOCIAL_UNTIL:
            return
        with _LOCK:
            if self.town_diary()['social'] == today:
                return
            self._diary_change(lambda doc: doc.update(social=today))
        r = random.Random('town|%s' % today)
        if r.random() >= SOCIAL_CHANCE:
            return
        caller, callee = r.sample(here, 2)
        try:
            self.ring(caller, callee, r.choice(SOCIAL_WHAT), r.choice(SOCIAL_TIMES), r.choice((HOUSES[caller], HOUSES[callee], 'cafe')))
        except CallError:
            pass                                 # a shut cafe or a full diary: not today

    def _tell(self, key):
        """A short message to this chat's own person about new or called-off arrangements of their assistant. No model call;
        several go together, never in quiet hours, at most A_DAY a day. Only chats in the town_tell option."""
        me = town.resident_of(key)
        if key not in self.opts.get('town_tell', ()) or key not in self.discord or not self.is_live(key):
            return
        if me != CLARA and me not in self.neighbours_here():
            return
        now, today = self.clock(), self._day()
        if self.quiet_now(key, self.now()) or self.work.state(key).get('inflight'):
            return
        doc = (self.adb.read_doc(TOWN_OWNER, TOLD) or {}).get(key) or {}
        day = doc.get('day') if (doc.get('day') or [''])[0] == today else [today, 0]
        if day[1] >= A_DAY or now - doc.get('at', 0) < GAP_S:
            return
        seen = doc.get('ids') or {}
        mine = entries(me, self.town_diary()['plans'], self.her_plans())
        new = [e for e in mine if e['state'] in ('set', 'on') and e['until'] > now and e['id'] not in seen]
        off = [e for e in mine if e['state'] == 'off' and seen.get(e['id']) == 'set' and e['until'] > now]
        if not (new or off) or any(now - e['made'] < BATCH_S for e in new):
            return
        names = self.neighbour_names()
        parts = ['I am down for %s.' % self.entry_words(me, e, names) for e in new] + ['Called off: %s.' % self.entry_words(me, e, names) for e in off]
        text = '%s %s (All pretend, in our game town.)' % (OPENERS[int(now // 86400) % len(OPENERS)], ' '.join(parts))
        try:
            ok = self.discord[key].send(self._channel(key), text)
        except Exception as e:
            self.log('persona %s: town news not sent (%s)' % (key, type(e).__name__))
            ok = False
        with _LOCK:
            every = self.adb.read_doc(TOWN_OWNER, TOLD) or {}
            row = dict(doc, at=now)                   # a failed send waits GAP_S too, never a loop
            if ok:
                ids = {i: s for i, s in seen.items() if i in {e['id'] for e in mine}}
                ids.update({e['id']: 'set' for e in new}, **{e['id']: 'off' for e in off})
                row.update(ids=ids, day=[today, day[1] + 1], text=text, sent=now)
            every[key] = row
            self.adb.write_doc(TOWN_OWNER, TOLD, every)
        if ok:
            self.remember_sent(key, text)
            self.remember_chat(key, 'me', text)
            self.stores[key].log_outbox({'kind': 'town_news', 'chars': len(text), 'mode': 'live'})

    def neighbour_line(self, key):
        """The one line of a chat turn: what this assistant told its person about the town in the last day, else ''."""
        try:
            row = (self.adb.read_doc(TOWN_OWNER, TOLD) or {}).get(key) or {}
            if key not in self.opts.get('town_tell', ()) or not self.opts.get('clara_world', True) or self.clock() - row.get('sent', 0) >= TOLD_LINE_S:
                return ''
            return 'YOUR HOME TOWN, Bramble Bottom (a pretend game): you sent this message yourself: "%s" Speak of it only if asked.' % row['text']
        except Exception as e:
            ihlog.report(self.log, 'persona %s: town line' % key, e)
            return ''

"""Phones in Clara's world: the landline in her hallway, mobiles from the electronics shop, calling the people of the town and
arranging to meet them. All of it is the game: every answer is worked out here at once (no model call, no extra turn), and
nothing is ever sent to anyone, the other assistants included.

A plan is w['plans'] = [{'at', 'what', 'place': town place or None (round at hers), 'who': [[number, name]], 'state':
'set'|'on'|'done'|'missed', 'went': she travelled by herself for it}]. world.settle moves it on by the clock; main shows it:
in town the person stands in the picture of the place, at home they ring the doorbell as a guest does (party.py, in a folder of
the add-on's own, so an owner's party is never touched)."""
import base64, datetime, os, shutil, zlib

import activities

import customers
import houserooms
import punctual
import workrules
from ihlib import log as ihlog

# camera, party, place_picture and sky_picture are imported where used: they read world, which reads this module

LANDLINE = 'landline'
# what the electronics shop sells: name -> (price, what it does). The smart ones cost about what a holiday fare does.
PHONES = {'button phone': (12, 'calls from anywhere'),
          'flip phone': (18, 'calls from anywhere, and it snaps shut'),
          'smartphone': (240, 'calls, a camera, invitations by text at any hour, and who is free and where they are'),
          'deluxe smartphone': (290, 'all a smartphone does, and one invitation to up to three people')}
SMART = ('smartphone', 'deluxe smartphone')
GROUP, GROUP_MAX = 'deluxe smartphone', 3
PRICES = {name: price for name, (price, _) in PHONES.items()}
WHAT = ('tea', 'coffee', 'drinks', 'meal', 'meet')
CALL_HOURS = (8, 21)                       # a call is answered between these; a text (smart phones) always
PLAN_FROM, PLAN_LAST = 8 * 60, 21 * 60 + 30
AHEAD_MIN, AHEAD_DAYS = 15, 14
GAP_S = 2 * 3600                           # two plans are at least this far apart
PLANS_MAX, PLANS_KEEP = 5, 12
HOME_S, OUT_S = 90 * 60, 60 * 60           # how long a visit and a meeting last
LATE_S = 30 * 60                           # she could not be there by then: it is off
LEAVE_EARLY_MIN = 5
WAY, WAY_MIN = 'bike', 20
NEXT_GUEST_S = 3 * 60
ROOMS = {'tea': 'snug', 'coffee': 'kitchen', 'drinks': 'conservatory', 'meal': 'kitchen', 'meet': 'snug'}
SERVED = {'tea': 'tea', 'coffee': 'coffee', 'drinks': 'drinks', 'meal': 'meal', 'meet': 'tea'}     # places/visit/spread-<name>.png
WORDS = {'tea': 'tea', 'coffee': 'coffee', 'drinks': 'drinks', 'meal': 'a meal', 'meet': 'a catch-up'}
# the other assistants: number -> (persona key, the name when their profile has none). They are their own characters and need
# nobody's permission to appear in her game (owner, 1 Jan 2027); the game writes their lines and nothing ever reaches them.
ASSISTANTS = {customers.HEARTH: ('hearth', 'Hearth'), customers.CLAIRE: ('claire', None), customers.ROB: ('rob', None)}
PRETEND = ' (Only your game: at most their own person is told of what you arrange.)'
CHAT = ('Lovely to hear from you! All quiet here.', 'Oh, hello! I was just putting the kettle on.', 'Hello you! I have been meaning to ring.',
        'How nice! I am very well, thank you.', 'Hello! You would not believe the day I have had. Come round and I will tell you.')
YES = {'home': 'I would love to. I will ring your bell at %s.', 'out': 'Lovely. I will see you at the %s at %s.'}
VISIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'places', 'visit')   # her body by the door and in the room, the door open, what is on the table
SPOTS, FLOOR = [330, 398, 60], 362
FULL_H = 276                                       # <number>-full.png: the whole of a visitor, as big as she is
HER = (145, 92)                                    # where her small head goes (visit art: standing at x 200)
DOOR = (185, 92, 69)                               # her head at the door (standing at x 240) and the guest's x
DOORWAY = (22, 74, 116, 326)                       # the opening of the front door in the hallway drawing (the screen's own)
STEP = 26                                          # a guest in the doorway stands this far above the floor line of the room
DOOR_S = 60


def mobiles(w):
    return [p for p in PHONES if p in w.get('things', {})]


def smart(w):
    return any(p in SMART for p in mobiles(w))


def at_home(w):
    return w.get('place') == 'home' and not any(w.get(k) for k in ('trip', 'hike', 'holiday'))


def contacts(names):
    """Everyone she can ring -> {lower name: (number, name, the place they belong to or None)}. names: {number: assistant name}."""
    out = {p[1].lower(): (n, p[1], p[0]) for n, p in enumerate(customers.PEOPLE, 1) if p[0]}
    out.update({name.lower(): (n, name, None) for n, name in names.items()})
    return out


def _who(book, who, error):
    want = ' '.join(str(who or '').split()).lower()
    if want in book:
        return book[want]
    near = [v for k, v in book.items() if want and want in k]
    if len(near) == 1:
        return near[0]
    raise error('nobody of that name is in your phone book: clara_world phone_book lists them')


def _duty(name, minute):
    """The end of the spell of work they are in at that minute of the day, or None."""
    return next((b for a, b in customers.DUTY.get(name, ()) if a <= minute < b), None)


def _hm(minute):
    return '%02d:%02d' % divmod(minute, 60)


def when_words(at, now, tz=None):
    d, today = datetime.datetime.fromtimestamp(at, tz or datetime.timezone.utc), datetime.datetime.fromtimestamp(now, tz or datetime.timezone.utc).date()
    day = 'today' if d.date() == today else 'tomorrow' if d.date() == today + datetime.timedelta(days=1) else d.strftime('%A %d %B')
    return '%s at %s' % (day, d.strftime('%H:%M'))


def plan_words(p, now, tz=None):
    names = ' and '.join(n for _, n in p['who'])
    where = 'at the %s' % p['place'] if p['place'] else 'round at yours'
    return '%s with %s %s, %s' % (WORDS[p['what']], names, where, when_words(p['at'], now, tz))


def pending(w):
    return [p for p in w.get('plans', []) if p['state'] in ('set', 'on')]


def _numbers(own):
    import world
    return punctual.numbers(list(world.TOWN), own)


def book(w, now, names, tz=None, places=None, own=()):
    """The phone book. With a smart phone also whether each person is free just now."""
    d = datetime.datetime.fromtimestamp(now, tz or datetime.timezone.utc)
    rows = []
    for n, name, place in sorted(contacts(names).values(), key=lambda v: (v[0] < min(ASSISTANTS), v[1])):
        row = name if not place else '%s (%s)' % (name, place)
        if smart(w):
            until = _duty(name, d.hour * 60 + d.minute)
            row += ': at work until %s' % _hm(until) if until else ': free'
        if n in (places or {}):
            row += ': ' + places[n]
        rows.append(row)
    mine = mobiles(w)
    shops = ['%s%s: %s' % (p, ' (your work)' if p == w.get('job') else '', n) for p, n in _numbers(own).items()]
    return {'your phones': [LANDLINE + ' in your hallway (at home only)'] + mine, 'people': rows, 'shops and workplaces': shops,
            'plans': [plan_words(p, now, tz) for p in pending(w)]}


def _phone(w, now, tz, error):
    """-> 'landline' or the best mobile she has on her; error when she has no phone where she is."""
    mine = mobiles(w)
    if mine:
        return mine[-1]
    if at_home(w):
        return LANDLINE
    raise error('the landline is in your hallway and you are out: a mobile phone from the electronics shop works anywhere')


def _moment(text, now, tz, error):
    """'15:30', 'tomorrow 15:30' or '2027-01-03 15:30' -> the epoch."""
    zone = tz or datetime.timezone.utc
    today = datetime.datetime.fromtimestamp(now, zone)
    words = str(text or '').replace('T', ' ').split()
    try:
        if len(words) == 2 and words[0].lower() != 'tomorrow' and words[0].lower() != 'today':
            day = datetime.date.fromisoformat(words[0])
        elif len(words) == 2:
            day = today.date() + datetime.timedelta(days=words[0].lower() == 'tomorrow')
        else:
            day = today.date()
        hour, minute = words[-1].split(':')
        d = datetime.datetime(day.year, day.month, day.day, int(hour), int(minute), tzinfo=zone)
    except (ValueError, IndexError):
        raise error("say at = '15:30', 'tomorrow 15:30' or '2027-01-03 15:30'")
    at = d.timestamp()
    if at < now + AHEAD_MIN * 60:
        raise error('give them a little notice: a time at least %d minutes from now' % AHEAD_MIN)
    if at > now + AHEAD_DAYS * 86400:
        raise error('that is a long way off: arrange it within %d days' % AHEAD_DAYS)
    if not PLAN_FROM <= d.hour * 60 + d.minute <= PLAN_LAST:
        raise error('arrange it between %s and %s' % (_hm(PLAN_FROM), _hm(PLAN_LAST)))
    return at


def _she_is_busy(w, at, length, tz):
    d = datetime.datetime.fromtimestamp(at, tz or datetime.timezone.utc)
    start = d.hour * 60 + d.minute
    if w.get('nap') and at < w['nap']['until']:
        return 'you are having a nap until after that'
    away = w.get('holiday')
    if away and at < away['back']:
        return 'you are away then'
    job = w.get('job')
    if job and workrules.works_on(job, d.date()) and d.date().isoformat() not in w.get('sick', []):
        import world
        first = workrules.JOBS[job]['start'] * 60
        last = first + world.JOBS[job][0]
        if start < last and start + length // 60 > first - 30:
            return 'you work at the %s then (%s to %s)' % (job, _hm(int(first)), _hm(int(last)))
    return ''


def call(w, now, names, who, error, invite='', at='', place='', tz=None, busy=None, own=()):
    """Ring somebody, and perhaps arrange something. -> (what she is told, the phone used)."""
    phone = _phone(w, now, tz, error)
    book_ = _numbers(own)
    spot = punctual.place_called(who, w, book_)
    if spot:
        import world
        if invite or at or place:
            raise error('that is a shop or workplace: just ring it (who), without invite, at or place')
        hours = world.HOURS.get(spot)
        heard = punctual.ring_place(w, now, spot, hours, world.hours_words(spot) if hours else 'at its usual times', tz)
        return 'You ring the %s (%s) on your %s. %s' % (spot, book_[spot], phone, heard), phone
    everyone = contacts(names)
    wanted = [x for x in str(who or '').replace(' and ', ',').split(',') if x.strip()] or ['']
    people = list(dict.fromkeys(_who(everyone, x, error) for x in wanted))
    invite, place = str(invite or '').strip().lower(), ' '.join(str(place or '').split()).lower()
    if (place or at) and not invite:
        invite = 'meet'
    if invite and invite not in WHAT:
        raise error('invite = %s' % ', '.join(WHAT))
    if len(people) > 1 and (GROUP not in mobiles(w) or not invite or len(people) > GROUP_MAX):
        raise error('one person at a time: only a %s asks up to %d at once, with an invitation' % (GROUP, GROUP_MAX))
    d = datetime.datetime.fromtimestamp(now, tz or datetime.timezone.utc)
    text = smart(w) and bool(invite)
    if not text and not CALL_HOURS[0] <= d.hour < CALL_HOURS[1]:
        raise error('it rings and rings: nobody picks up between %d:00 and %d:00. Try again in the day%s'
                    % (CALL_HOURS[1], CALL_HOURS[0], '' if smart(w) else ' (a smartphone could send the invitation now)'))
    names_ = ' and '.join(p[1] for p in people)
    head = 'You %s %s on your %s.' % ('text' if text else 'ring', names_, phone)
    pretend = PRETEND if any(p[0] in ASSISTANTS for p in people) else ''
    if not invite:
        line = CHAT[zlib.crc32(('%s|%s' % (names_, d.date())).encode()) % len(CHAT)]
        return '%s %s says: "%s"%s' % (head, names_, line, pretend), phone

    import neighbours, world
    when = _moment(at, now, tz, error)
    there = datetime.datetime.fromtimestamp(when, tz or datetime.timezone.utc)
    minute = there.hour * 60 + there.minute
    if place:
        if place not in world.TOWN and place not in neighbours.OWNERS:
            raise error('meet at a place in %s: %s' % (world.TOWN_NAME, ', '.join(list(world.TOWN) + list(neighbours.OWNERS))))
        if place in world.TOWN and not world.is_open(place, when, tz):
            raise error('the %s is shut then: it is open %s' % (place, world.hours_words(place)))
    length = OUT_S if place else HOME_S
    why = _she_is_busy(w, when, length, tz)
    if why:
        return '%s You cannot: %s. Nothing is arranged.' % (head, why), phone
    if len(pending(w)) >= PLANS_MAX:
        raise error('you have %d things arranged already' % PLANS_MAX)
    clash = next((p for p in pending(w) if abs(p['at'] - when) < GAP_S), None)
    if clash:
        raise error('too close to %s (clara_world cancel to drop it)' % plan_words(clash, now, tz))
    for n, name, theirs in people:
        until = _duty(name, minute)
        if until and place != theirs:
            return '%s %s says: "I am at work then, sorry. I could do after %s, or come and see me at the %s." Nothing is arranged.' % (
                head, name, _hm(until), theirs), phone
    for n, name, _ in people:
        why = busy(n, when, when + length, place or 'clara') if busy and n in ASSISTANTS else ''
        if why:
            return '%s %s says: "Sorry, %s." Nothing is arranged.' % (head, name, why), phone
    plan = {'at': int(when), 'what': invite, 'place': place or None, 'who': [[n, name] for n, name, _ in people], 'state': 'set', 'made': int(now)}
    w['plans'] = (w.get('plans', []) + [plan])[-PLANS_KEEP:]
    clock = there.strftime('%H:%M')
    reply = YES['out'] % (place, clock) if place else YES['home'] % clock
    how = ('You will set off by bike by yourself if you are free.' if place
           else 'Be at home and up: they ring your doorbell and you see them on your screen.')
    return '%s %s says: "%s" Arranged: %s. %s%s' % (head, names_, reply, plan_words(plan, now, tz), how, pretend), phone


def cancel(w, now, who, error, tz=None):
    want = ' '.join(str(who or '').split()).lower()
    rows = [p for p in pending(w) if not want or any(want in n.lower() for _, n in p['who'])]
    if len(rows) != 1:
        raise error('say whose (who = a name): %s' % ('; '.join(plan_words(p, now, tz) for p in pending(w)) or 'nothing is arranged'))
    rows[0]['state'], rows[0]['off'] = 'done', True
    return 'You called it off: %s.' % plan_words(rows[0], now, tz)


def settle(w, now, tz=None):
    """Move every plan on to now (called from world.settle, after journeys and shifts have ended)."""
    if not pending(w):
        return
    import routine, world
    for p in pending(w):
        at, spot = p['at'], p['place']
        busy = any(w.get(k) for k in ('holiday', 'hike', 'lesson', 'shift', 'trip', 'nap', 'busy'))
        if w.get('activity') and w.get('spot') != spot:      # a session somewhere else comes first
            busy = True
        home = w['place'] == 'home' and not busy
        step = routine.step(w.get('routine'), now)[0] if home else 'up'
        over = now >= at + (OUT_S if spot else HOME_S)
        if p['state'] == 'on':
            gone = (w.get('trip') or w['place'] != 'town' or w.get('spot') != spot) if spot else (not home or step == 'bed')
            if over or gone:
                p['state'] = 'done'
                if spot and p.get('went') and over and w['place'] == 'town' and not busy and not w.get('activity') and w.get('spot') == spot:
                    world.set_off(w, now, 'home')
        elif now >= at + LATE_S:
            p['state'] = 'missed'
        elif not spot:
            if now >= at and home and step != 'bed':
                p['state'] = 'on'
        elif w['place'] == 'town' and not busy and now >= at - LEAVE_EARLY_MIN * 60:
            if spot not in world.HOURS or world.is_open(spot, now, tz):
                if w.get('spot') == spot or not world.start_walk(w, spot, now):     # there on foot first
                    p['state'] = 'on'
                w.pop('errand', None)
        elif home and step == 'up' and now >= at - (WAY_MIN + LEAVE_EARLY_MIN) * 60:
            world.set_off(w, now, 'town', WAY)
            p['went'] = True
            w.pop('errand', None)


def with_her(w):
    """The numbers of the people she is meeting at the place she is in."""
    return tuple(n for p in pending(w) if p['state'] == 'on' and p['place'] and p['place'] == w.get('spot') for n, _ in p['who'])


def line(w, now, tz=None):
    """What her prompt says about a plan that is on or within the hour, else ''."""
    p = next((p for p in sorted(pending(w), key=lambda p: p['at']) if p['state'] == 'on' or p['at'] - now <= 3600), None)
    if not p:
        return ''
    names = ' and '.join(n for _, n in p['who'])
    if p['state'] == 'on':
        return ' %s %s with you, for %s (your game).' % (names, 'are' if len(p['who']) > 1 else 'is', WORDS[p['what']])
    return ' You have arranged %s.' % plan_words(p, now, tz)


def visit_plan(w, now):
    """The visit at home that should be loaded for the screen now, or None."""
    return next((p for p in pending(w) if not p['place'] and p['at'] - 5 * 60 <= now < p['at'] + HOME_S), None)


def _b64(data):
    return base64.b64encode(data).decode()


def _art(name):
    import place_picture as pic
    return pic._read(os.path.join(VISIT, name + '.png'))


def _laid(room, name):
    """A room picture with a see-through picture of the visit art over it."""
    import place_picture as pic
    rows = pic.rows(room, pic.W, pic.H, 3)
    for target, row in zip(rows, pic.rows(_art(name), pic.W, pic.H, 4)):
        pic._blend(target, 0, row)
    return pic._png(rows)


def _sprite(n, step=0):
    """-> (their full height figure as a PNG); step: empty rows under the feet, to stand that far back."""
    import place_picture as pic
    rows = pic.rows(pic._read(os.path.join(pic.PEOPLE_FOLDER, '%d-full.png' % n)), pic.PERSON_W, FULL_H, 4)
    return pic._png(rows + [bytearray(4 * pic.PERSON_W) for _ in range(step)], 4)


def _faces(n):
    """Their blink, smile and looks, each a whole figure (<number>-full-f.png holds them under each other); none = they stay still."""
    import place_picture as pic
    try:
        data = pic._read(os.path.join(pic.PEOPLE_FOLDER, '%d-full-f.png' % n))
    except OSError:
        return []
    rows = pic.rows(data, pic.PERSON_W, FULL_H * pic.FRAMES, 4)
    return [pic._png(rows[k * FULL_H:(k + 1) * FULL_H], 4) for k in range(pic.FRAMES)]


def _doorway(room, sky):
    """The hallway with its front door open: this hour and weather outside, and the garden darker as the day goes."""
    import place_picture as pic
    rows = pic.rows(room, pic.W, pic.H, 3)
    above = pic.rows(pic._read(os.path.join(pic.FOLDER, 'sky', '%d%d.png' % sky)), pic.W, pic.H, 3)
    left, top, right, bottom = DOORWAY
    light = (1.0, .7, .4)[sky[0]]
    for y, (target, row) in enumerate(zip(rows, pic.rows(_art('door'), pic.W, pic.H, 4))):
        if top <= y < bottom:
            target[3 * left:3 * right] = above[y][3 * left:3 * right]
        if top <= y < bottom and light < 1:      # only what is outside: the drawing over the sky there
            for x in range(left, right):
                if row[4 * x + 3]:
                    row[4 * x:4 * x + 3] = bytes(int(v * light) for v in row[4 * x:4 * x + 3])
        pic._blend(target, 0, row)
    return pic._png(rows)


def visit_body(plan, sky, month, bell, made=None):
    """What party.change is given for this visit: all of it the add-on's own art. made: {room: her keepsakes seen there}."""
    import camera, party
    made = made or {}
    key = ROOMS[plan['what']]
    name = next(n for k, n, _, _ in houserooms.ROOMS if k == key)
    wear = lambda prefix: {n: _b64(_art(prefix + n)) for n in party.WEAR}
    guests = [{'name': who, 'png': _b64(_sprite(n)), 'empty': _b64(_sprite(n, STEP)), 'faces': [_b64(x) for x in _faces(n)], 'at': str(plan['at'] + i * NEXT_GUEST_S),
               'hello': '%s! Lovely to see you. Come in, come in.' % who} for i, (n, who) in enumerate(plan['who'])]
    door = {'picture': _b64(_doorway(camera.keepsakes(camera.room('hallway', sky, month), made.get('hallway')), sky)), 'front': _b64(_art('door-front')), 'wear': wear('door-'),
            'x': DOOR[0], 'y': DOOR[1], 'spot': DOOR[2], 'seconds': DOOR_S}
    return {'until': str(plan['at'] + HOME_S), 'room': name, 'rooms': {name: _b64(_laid(camera.keepsakes(camera.room(key, sky, month), made.get(key, ())), 'spread-' + SERVED[plan['what']]))},
            'fronts': {name: _b64(_art('spread-' + SERVED[plan['what']]))},
            'guests': guests, 'spots': SPOTS, 'floor': FLOOR, 'front': _b64(_art('front')), 'wear': wear(''), 'x': HER[0], 'y': HER[1],
            'arrive': [door], 'bell': bell}


class Phones:
    """Methods mixed into the Assistant. Shut when the clara_world option is off."""

    def phone_names(self):
        """The other assistants she can ring, by the names their own profiles give them. Hearth always; the others when they are
        set up. Only the profile's names are read."""
        out = {}
        for n, (key, usual) in ASSISTANTS.items():
            chats = sorted(k for k in self.cfg if k == key or (key == 'hearth' and k.startswith('hearth_')))
            profiles = []
            for k in chats:
                try:
                    profiles.append(self.stores[k].profile())
                except Exception as e:
                    ihlog.report(self.log, 'phone book', e)
            name = next((str(p['name']).strip()[:30] for p in profiles if p.get('name')), usual)
            whose = next((str(p['person_name']).strip()[:30] for p in profiles if p.get('person_name')), '')
            name = name or (whose and "%s's assistant" % whose)
            if name:
                out[n] = name
        return out

    def world_phone_book(self):
        import neighbours
        names = self.phone_names()

        def read(w, now):
            here = self.whereabouts(w.get('plans', []))
            places = {neighbours.NUMBERS[k]: '%s, now %s' % (neighbours.HOUSES[k].title(), neighbours.place_words(v['place'], k)) for k, v in here.items()}
            return book(w, now, names, self.tz, places, [p['name'] for p in self._nook()['places']])
        return self._world(read, save=False)

    def world_call(self, who, invite='', at='', place=''):
        import neighbours, world
        names = self.phone_names()
        shared = self.town_diary()['plans']
        here = self.neighbours_here()
        own = [p['name'] for p in self._nook()['places']]

        def run(w, now):
            busy = lambda n, a, b, spot: next((neighbours.clash(k, a, b, spot, self.tz, shared, w.get('plans', []))
                                               for k, m in neighbours.NUMBERS.items() if m == n and k in here), '')
            house = neighbours.OWNERS.get(' '.join(str(place or '').split()).lower())
            if house and house not in here:
                raise world.WorldError('nobody lives there just now')
            before = [p['at'] for p in w.get('plans', [])]
            said, phone = call(w, now, names, who, world.WorldError, invite, at, place, self.tz, busy, own)
            return said, phone, [p['at'] for p in w.get('plans', [])] != before
        said, phone, booked = self._world(run)
        for k, n in neighbours.NUMBERS.items():                  # the call goes in their diary too
            if k in here and str(names.get(n, '')).lower() in str(who).lower():
                self.note_call('clara', k, booked)
        if phone == LANDLINE:
            self._to_the_landline()
        return said

    def _to_the_landline(self):
        """She goes to the phone in the hall, on her screen. Silent; no screen, no matter."""
        import camera
        try:
            self.ha.call_service('select', 'select_option', {'entity_id': camera.PLACE_ENTITY, 'option': 'hallway'})
        except Exception as e:
            self.log('persona clara: walk to the phone left out (%s)' % type(e).__name__)

    def world_cancel(self, who=''):
        import world
        return self._world(lambda w, now: cancel(w, now, who, world.WorldError, self.tz))

    def visit_folder(self):
        return os.path.join(self.data_dir, 'visit')

    def guests_folder(self):
        """An owner's party comes first; else the visit she arranged."""
        import party
        return self.party_folder() if party.current(self.party_folder(), self.clock()) else self.visit_folder()

    def tick_plans(self, key):
        """Move her plans on, and load or take away the guest pictures of a visit. No model call, nothing sent."""
        import party, sky_picture
        if key != 'clara' or not self.is_live(key) or not self.world_on():
            return
        folder = self.visit_folder()
        plans = self._world(lambda w, now: bool(pending(w)), save=False)
        if not plans and not os.path.exists(folder):
            return
        plan = self._world(lambda w, now: visit_plan(w, now))            # saved: a journey she has just begun stays begun
        now = self.clock()
        if not plan:
            self._end_visit(folder)
            return
        sky = sky_picture.now(getattr(self, 'ha', None))
        made = self._world(lambda w, now: {r: activities.keepsakes(w, r) for r in ('hallway', ROOMS[plan['what']])}, save=False)
        mark = (plan['at'], sky)
        if getattr(self, 'visit_mark', None) == mark and party.current(folder, now):
            return
        with self.party_lock:      # no bell address: Home Assistant's own chime, then her greeting
            party.change(folder, now, visit_body(plan, sky, self.now().month, '', made), float, [n for _, n, _, _ in houserooms.ROOMS])
        self.visit_mark = mark

    def _end_visit(self, folder):
        import camera, party
        row = party.current(folder, float('-inf'))
        if not os.path.exists(folder):
            return
        with self.party_lock:
            shutil.rmtree(folder, ignore_errors=True)
        try:       # the room chosen for them is let go, so her screen is not left there all night
            if row and self.ha.state(camera.PLACE_ENTITY) == row['room']:
                self.ha.call_service('select', 'select_option', {'entity_id': camera.PLACE_ENTITY, 'option': 'auto'})
        except Exception as e:
            ihlog.report(self.log, 'visit over', e)

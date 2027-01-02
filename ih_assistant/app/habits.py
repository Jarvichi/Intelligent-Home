"""What she does by herself when nobody has asked for anything (owner, 2 Jan 2027): after a shift she takes a few minutes, then
goes home or does an errand; on a free day she may go out, and at home she takes up something for a while. What she picks is what
serves her most pressing need (needs.py), where it is open, the weather allows and she can afford it keeping a reserve. Rules
only: no AI, no message to anyone. The variety is seeded by the date (and job or part of the day), and everything under way is in
the saved world, so a restart keeps it.

It never overrides: what she or her person chose in the last HOLD_S ('chose', set by the clara_world tool), a conversation,
arrangements, bed and getting up, a cold (home and rest), holidays, the hike, anything she is busy with, or a shift still to come.
Holidays and new clothes are never bought: they stay wants for her to decide. Calls and visits to neighbours are left to her,
because their person may be told.

Saved keys (all optional, an older version ignores them): 'habits' (on), 'after' {ends, at, job}, 'own' {what, spot, why, at,
stage, until, walked}, 'idle', 'out_day', 'hiked', 'decided', 'potter' {room, why, mark, until}, 'chose', and needs.py's."""
import random

import activities
import meals
import needs
import phones
import routine
import towncalendar
import workrules

PAUSE_MIN = (3, 9)                  # after a shift, before she sets off
STALE_S = 2 * 3600                  # nobody looked for this long: no errand any more (the idle rule takes her home)
HOLD_S = 2 * 3600                   # what was chosen stands this long
IDLE_HOME_S = 2 * 3600              # in town with nothing to do for this long: home
KEEP_COINS = 10                     # left in her purse when she banks
PARTS = (9, 12, 15, 18)             # one decision at most in each part of the day at home
DECIDE_WINDOW = 60                  # minutes after the part's seeded moment in which it is still taken
ACT_CHANCE = 0.75                   # of doing anything at all, even with a need
SPELL_MIN = (30, 75)
OUT_FROM, OUT_TO = 10, 16           # hours in which she sets out for town by herself
HIKE_FROM, HIKE_TO = 9, 12
HIKE_EVERY_DAYS = 7
# at home: what -> (her screen's room, what she is told she is doing)
HOME = {'snug': ('snug', 'relaxing'), 'read': ('library', 'reading'), 'journal': ('study', 'sitting quietly with your journal'),
        'watch': ('window', 'watching the world go by'), 'sketch': ('study', 'sketching'), 'music': ('ballroom', 'playing some music'),
        'plants': ('conservatory', 'looking after the plants'), 'gerald': ('garden', 'pottering about with Gerald'),
        'tidy': ('kitchen', 'tidying up'), 'laundry': ('cellar', 'doing the washing'), 'bath': ('bathroom', 'having a long bath'),
        'collection': ('attic', 'sorting through your collections'), 'rest': ('snug', 'having a rest'),
        'nap': ('snug', 'having a nap'), 'draw': ('study', 'drawing for pay')}
RESTFUL = ('rest', 'read', 'nap', 'snug')           # all she does with a cold
# in town: what -> (place, what she is told, minutes there, what she buys or None)
TOWN = {'shop': (meals.SHOP, 'topping up your cupboard', 20, None), 'bank': ('bank', 'paying your purse into the bank', 8, None),
        'stroll': ('train station', 'a walk to stretch your legs', 15, None), 'ride': ('train station', 'a bike ride', 10, None),
        'trains': ('train station', 'watching the trains come in', 20, None), 'library': ('library', 'a quiet while in the library', 40, None),
        'flowers': ('flower stall', 'a look at the flowers', 10, None), 'sweets': ('sweet shop', 'a look at the sweet jars', 10, None),
        'cafe': ('cafe', 'a coffee and a sit down', 25, 'coffee'), 'pub': ('pub', 'a drink by the pub fire', 40, 'ginger beer'),
        'spa hour': ('spa', 'an hour at the spa', 60, 'spa hour'), 'haircut': ('salon', 'a new haircut', 30, 'haircut'),
        'manicure': ('salon', 'having your nails done', 30, 'manicure'), 'market day': (None, 'market day', 0, 'market day'),
        **{item: (a[0], 'your ' + item.replace(' ticket', ' trip'), 0, item) for item, a in activities.ACTIVITIES.items()}}
OUTDOORS = ('gerald', 'stroll', 'ride', 'trains', 'flowers', 'hike', 'market day')
# answers to needs that are not in needs.FEEDS
ANSWERS = {'tiredness': ('nap', 'rest', 'snug'), 'health': ('nap', 'rest', 'read'), 'hunger': ('shop',), 'money': ('bank', 'draw')}
BUSY = ('shift', 'trip', 'stroll', 'lesson', 'activity', 'busy', 'nap', 'air', 'errand')
AWAY = ('holiday', 'hike')
KEYS = ('after', 'own', 'idle', 'potter')
# her own actions (the tool) that say where she wants to be or what she is doing; looking, reading and serving do not
CHOICES = frozenset({'go', 'visit', 'work', 'buy', 'shop', 'cook', 'coffee', 'treat', 'fresh_air', 'nap', 'hike', 'lesson', 'repair', 'fuel',
                     'deposit', 'withdraw', 'transfer', 'apply', 'passport', 'ticket', 'hotel', 'train', 'daytrip', 'doctor', 'sick',
                     'call', 'cancel', 'take_photo', 'bed', 'get_up'})


def off(w):
    for key in ('habits', 'wants', *KEYS):
        w.pop(key, None)


def chosen(w, now):
    """She, or her person, has just chosen something: it stands, and what she had only taken up by herself is put down."""
    w['chose'] = now
    for key in ('nap', 'shift'):
        if (w.get(key) or {}).get('own'):
            w.pop(key)
    for key in ('potter', 'after', 'own'):
        w.pop(key, None)


def shift_over(w, shift):
    """Called by world.settle as a shop shift is paid."""
    if not w.get('habits'):
        return
    if shift['job'] not in workrules.JOBS:
        return
    needs.fed(w, 'shift', shift['ends'])
    seed = random.Random('pause|%d|%s' % (shift['ends'], shift['job']))
    w['after'] = {'ends': shift['ends'], 'at': shift['ends'] + seed.randint(*PAUSE_MIN) * 60, 'job': shift['job']}


def _soon(w, now, seconds):
    """Arrangements on now or within `seconds` -> the first, or None."""
    return next((p for p in sorted(phones.pending(w), key=lambda p: p['at']) if p['state'] == 'on' or p['at'] - now <= seconds), None)


def _shift_to_come(w, d):
    job, today = w.get('job'), d.date().isoformat()
    if not meals.works(w, d.date()) or today in w.get('worked', []) or any(a <= today <= b for a, b in w.get('leave', [])):
        return False
    return d.hour * 60 + d.minute <= workrules.JOBS[job]['start'] * 60 + workrules.LATE_MINUTES


def _go_home(w, now, why):
    import world                    # here: world reads this module
    try:
        world.set_off(w, now, 'home')
    except world.WorldError:
        return
    w['trip']['why'] = why
    w.pop('idle', None)


def cost(what, now, tz):
    import world
    item = TOWN.get(what, (None, None, 0, None))[3]
    if not item:
        return 0
    if item in towncalendar.EVENTS:
        return towncalendar.EVENTS[item][1]
    return world.MENU[TOWN[what][0]][item]


def possible(w, now, tz, what, seen, job=''):
    """Can she do this now: open, weather, money with the reserve kept, shoes, not ill."""
    import bank, cures, world
    d = world.local(now, tz)
    if seen['ill'] and what not in RESTFUL:
        return False
    if seen['wet'] and what in OUTDOORS:
        return False
    if what == 'nap':
        return w['place'] == 'home' and cures.NAP_FROM <= d.hour < cures.NAP_UNTIL
    if what == 'draw':
        return d.hour < 18
    if what == 'hike':
        return (HIKE_FROM <= d.hour < HIKE_TO and any(s in w['things'] for s in world.SHOES)
                and now - w.get('hiked', 0) >= HIKE_EVERY_DAYS * 86400)
    if what in HOME:
        return True
    spot, _, _, item = TOWN[what]
    if item == 'market day':
        return not towncalendar.refuse(w, item, d) and bank.funds(w) - cost(what, now, tz) >= needs.RESERVE
    minutes = activities.ACTIVITIES[item][2] if item in activities.ACTIVITIES else 30
    if spot == job or not world.is_open(spot, now, tz, minutes):
        return False
    if what == 'bank':
        return w['coins'] > KEEP_COINS
    if what == 'shop':
        return world._short(w, d.date())
    return not item or bank.funds(w) - cost(what, now, tz) >= needs.RESERVE


def pick(w, now, tz, seen, options, rng, job=''):
    """What serves the most pressing need, of what is possible -> (what, need) or None when nothing presses."""
    import bank, world
    date = world.local(now, tz).date()
    level = needs.levels(w, now, date, seen['ill'], seen['tired'])
    last = needs.of(w, now).get('last', {})
    can = [o for o in options if possible(w, now, tz, o, seen, job)]
    # a little jitter, so that two needs about level do not always come out in the same order
    order = sorted((k for k in level if level[k] >= needs.PRESSING and k not in needs.WANTS and k != 'sharing'),
                   key=lambda k: -(level[k] + rng.uniform(0, 12)))
    for need in order:
        answers = [o for o in ANSWERS.get(need, ()) if o != 'draw' or bank.funds(w) < needs.RESERVE]      # no earning with a full purse
        serve = [o for o in can if o in answers or needs.FEEDS.get(o, {}).get(need, 0) >= 20]
        if serve:
            fresh = [o for o in serve if now - last.get(o, 0) >= 44 * 3600] or serve
            return rng.choice(fresh), need
    return None


def _begin(w, now, what, why=None):
    spot, words, _, _ = TOWN[what]
    w['own'] = {'what': what, 'spot': spot, 'why': why or words, 'at': now, 'stage': 'go'}


def _after(w, now, tz, sense):
    import world
    after = w['after']
    if w.get('shift') or w['place'] != 'town' and not w.get('trip') or (w.get('chose') or 0) >= after['ends'] - 15 * 60 or now - after['at'] > STALE_S:
        w.pop('after')
        return
    if now < after['at'] or any(w.get(k) for k in BUSY):
        return
    seen = sense()
    if seen['talking']:
        return
    plan = _soon(w, now, 2 * 3600)
    w.pop('after')
    if plan and plan['place']:
        return                                  # she is meeting somebody: phones.py takes her there
    got = None
    if not plan and not seen['ill']:
        d = world.local(now, tz)
        rng = random.Random('after|%s|%s' % (d.date().isoformat(), after['job']))
        if possible(w, now, tz, 'shop', seen, after['job']):
            got = 'shop', 'hunger'                  # the cupboard comes first
        else:
            got = pick(w, now, tz, seen, list(TOWN) + [h for h in HOME if h != 'nap'], rng, after['job'])
    if got and got[0] in TOWN:
        _begin(w, now, got[0])
        _errand(w, now, tz, sense)
    else:
        _go_home(w, now, 'heading home after your shift')


def _do(w, now, tz, what):
    """What she does there. -> the busy action (journey.DOING), or None."""
    import world
    item = TOWN[what][3]
    try:
        if what == 'shop':
            world.groceries(w, now, tz)
            action = 'shop'
        elif what == 'bank' and w['coins'] > KEEP_COINS:
            world.save_buttons(w, now, w['coins'] - KEEP_COINS, True, tz)
            action = 'deposit'
        elif item:
            world.buy(w, now, item, tz)
            action = 'coffee' if item == 'coffee' else None if item in activities.ACTIVITIES or item in towncalendar.EVENTS else 'treat'
        else:
            action = None
    except world.WorldError:
        return None
    if item not in needs.AT_THE_END:
        needs.fed(w, what, now)
    return action


def _errand(w, now, tz, sense):
    import journey, world
    own = w['own']
    if w.get('shift') or (w.get('chose') or 0) > own['at'] or now - own['at'] > STALE_S * 3:
        w.pop('own')
        return
    if any(w.get(k) for k in BUSY):
        return
    if w['place'] != 'town':
        w.pop('own')
        return
    if own['stage'] == 'go':
        if own['spot'] and w.get('spot') != own['spot']:
            if own.get('walked'):
                w.pop('own')                    # something else took her elsewhere
                return
            if sense()['talking']:
                return
            if not world.is_open(own['spot'], now, tz):
                w.pop('own')
                _go_home(w, now, 'heading home: the %s is shut' % own['spot'])
                return
            own['walked'] = True
            if world.start_walk(w, own['spot'], now):
                return
        doing = _do(w, now, tz, own['what'])
        if doing and not journey.INSTANT:
            w['busy'] = {'what': doing, 'until': now + journey.ACTION_MIN[doing] * 60}
        own['stage'], own['until'] = 'there', now + TOWN[own['what']][2] * 60
        return
    if own['spot'] and w.get('spot') not in (own['spot'], None):
        w.pop('own')
    elif now >= own['until'] and not sense()['talking']:
        w.pop('own')
        _go_home(w, now, 'heading home after %s' % own['why'])


def _idle_in_town(w, now, tz, sense):
    """Nothing under way and nothing to wait for: after a while she comes home."""
    import world
    if w['place'] != 'town' or any(w.get(k) for k in BUSY) or _shift_to_come(w, world.local(now, tz)) or _soon(w, now, 2 * 3600):
        w.pop('idle', None)
        return
    since = w.setdefault('idle', now)
    if now - max(since, w.get('chose') or 0) >= IDLE_HOME_S and not sense()['talking']:
        _go_home(w, now, 'heading home, with nothing else to do in town')


def _free_at_home(w, now, d):
    r = w.get('routine')
    return (w['place'] == 'home' and not any(w.get(k) for k in BUSY) and routine.step(r, now)[0] == 'up' and not (r and r['to'] == 'bed')
            and now - (w.get('chose') or 0) >= HOLD_S)


def moment(date, part):
    """The minute of the day at which this part's decision falls, and the dice for it."""
    rng = random.Random('part|%s|%d' % (date.isoformat(), part))
    return part * 60 + rng.randrange(0, 105, 5), rng


def _decide(w, now, tz, sense):
    """Now and then, at home with nothing on: something for her most pressing need, there or in town."""
    import cures, world
    d = world.local(now, tz)
    minute, today = d.hour * 60 + d.minute, d.date().isoformat()
    part = next((p for p in PARTS if 0 <= minute - moment(d.date(), p)[0] < DECIDE_WINDOW), None)
    mark = '%s:%s' % (today, part)
    soon = _shift_to_come(w, d) and minute >= workrules.JOBS[w['job']]['start'] * 60 - 90
    if part is None or w.get('decided') == mark or soon or w.get('potter') or not _free_at_home(w, now, d) or _soon(w, now, 3 * 3600):
        return
    seen = sense()
    if seen['talking']:
        return                                   # asked again while the window lasts
    w['decided'] = mark
    rng = moment(d.date(), part)[1]
    if rng.random() >= ACT_CHANCE:
        return
    options = list(HOME)
    free_day = not _shift_to_come(w, d) and today not in w.get('worked', [])
    if free_day and OUT_FROM <= d.hour < OUT_TO and today not in (w.get('out_day'), w.get('errand_day')):
        options += list(TOWN)
    if free_day:
        options.append('hike')
    got = pick(w, now, tz, seen, options, rng)
    if not got:
        return
    what = got[0]
    try:
        if what == 'hike':
            world.hike(w, now)
            w['hiked'], w['out_day'] = now, today
        elif what in TOWN:
            world.set_off(w, now, 'town', 'bike')
            w['out_day'] = today
            _begin(w, now, what)
            return
        elif what == 'nap':
            cures.nap(w, now, 'sofa', tz)
            w['nap']['own'] = True
        elif what == 'draw':
            world.work(w, now, 'drawing', tz)
            w['shift']['own'] = True
        else:
            room, why = HOME[what]
            w['potter'] = {'room': room, 'why': why, 'mark': mark, 'until': now + rng.randrange(*SPELL_MIN, 5) * 60}
    except world.WorldError:
        return
    if what not in needs.AT_THE_END:
        needs.fed(w, what, now)


def _spell_over(w, now, tz):
    import world
    spell = w.get('potter')
    if spell and (now >= spell['until'] or not _free_at_home(w, now, world.local(now, tz))):
        w.pop('potter')


def run(w, now, tz, sense):
    """Called as her world is brought up to now (world.settle). sense() -> {'talking', 'ill', 'tired', 'wet'}; asked only when
    something is due."""
    import world
    if not w.get('habits'):
        return
    needs.notice(w, now)
    needs.wants(w, now, world.local(now, tz))
    r = w.get('routine')
    if any(w.get(k) for k in AWAY) or w['place'] == 'home' and r and r['to'] == 'bed':
        for key in KEYS:
            w.pop(key, None)
        return
    _spell_over(w, now, tz)
    if w.get('own'):
        _errand(w, now, tz, sense)
    elif w.get('after'):
        _after(w, now, tz, sense)
    else:
        _idle_in_town(w, now, tz, sense)
        _decide(w, now, tz, sense)


def words(w):
    """Why she is where she is, when it was her own doing: added to what she is told. '' otherwise."""
    why = (w.get('trip') or {}).get('why')
    if why:
        return ', %s' % why
    if w.get('own'):
        return ', on your own errand: %s' % w['own']['why']
    if w.get('after') and not w.get('shift'):
        return ', your shift over: a few minutes to yourself before you head off'
    if w.get('potter') and w['place'] == 'home' and not w.get('trip'):
        return ', in the %s %s (your own idea)' % (w['potter']['room'], w['potter']['why'])
    return ''

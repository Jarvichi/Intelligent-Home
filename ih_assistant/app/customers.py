"""Task 925: the customers of Bramble Bottom. Every one is invented. Who is in a place, and who was, is worked out from the date and
the clock alone (the same answer every time): nothing is saved, no AI calls, no timers.
Task 964: a customer stays VISIT minutes and moves about while there. Whoever works in a place stays for their hours.

Each town place has its regulars (a name and a small thing about them she can tell) and strangers pass through everywhere. There are
never more than ROOM people at once, as many as her screen has room for."""
import functools, random

import activities

VISIT = 5                                    # minutes a customer stays (task 964)
MOVE = 2                                     # minutes between their moves to another standing place
ARRIVE_CHANCE = 0.3                          # each minute, while there is room: about one or two in at a time
REGULAR_SHARE = 0.4                          # of arrivals that are a regular, when one could come
AWAY = 60                                    # minutes before a regular calls in again
ROOM = 3                                     # people who fit in a picture beside her
STATION_HOURS = (6 * 60, 22 * 60)            # the station never shuts, but nobody waits there at night

# town place -> its regulars (name, the small thing about them). Only ever add at the end of PEOPLE: the screen's picture names
# and the drawings in places/people/ go by a person's number.
_REGULARS = (
    ('garden shop', 'Mrs Pennywhistle', 'wears a straw hat and is growing a marrow for the show'),
    ('garden shop', 'old Barnaby Thatch', 'asks which bulbs the squirrels will not dig up'),
    ('garden shop', 'Posy Quillon', 'has lost every fern so far and is back for another'),
    ('cafe', 'Mr Umberfield', 'does the crossword and asks everyone for seven across'),
    ('cafe', 'Juniper Vale', 'writes postcards in purple ink over one long coffee'),
    ('cafe', 'Granny Bramwell', 'knits something very long and will not say what it is'),
    ('pet store', 'Ferdy Oakshott', 'buys biscuits for a greyhound called Turnip'),
    ('pet store', 'Miss Larkspur', 'talks to the fish and says they answer'),
    ('pet store', 'Hamish Puddlecombe', 'keeps a snail in a jam jar and wants it to have the best'),
    ('bar', 'Dot Marigold', 'orders the lemonade with far too many cherries'),
    ('bar', 'Ignatius Reed', 'is learning card tricks and drops the cards'),
    ('bar', 'Clementine Hoot', 'sings along a bar behind everyone else'),
    ('clothes shop', 'Vera Plumtree', 'tries on every hat and leaves with socks'),
    ('clothes shop', 'Jasper Quince', 'only ever wears yellow'),
    ('salon', 'Mrs Fennimore', 'has the same curls every week and calls it a change'),
    ('salon', 'Lottie Sparrow', 'picks a new nail colour to match the weather'),
    ('spa', 'Mr Dewhurst', 'falls asleep before the hour starts'),
    ('spa', 'Honora Finch', 'hums while the towels warm'),
    ('restaurant', 'the Admiral', 'was never in any navy and always has the soup'),
    ('restaurant', 'Mabel Thorn', 'reads the pudding list first'),
    ('decoration store', 'Percy Gildersleeve', 'cannot choose between two cushions'),
    ('decoration store', 'Nell Cobweb', 'keeps her Halloween things up all year'),
    ('bank', 'Mr Abacus Bell', 'counts his buttons twice and then once more'),
    ('bank', 'Widow Sorrel', 'saves for a hot-air balloon'),
    ('travel agent', 'Cosmo Ferrier', 'collects brochures and has never left town'),
    ('travel agent', 'Aunt Philly', 'wants a holiday with no sand in it'),
    ('train station', 'Stationary Stan', 'waves at every train and catches none'),
    ('train station', 'Ida Blossom', 'sells nothing from a very large basket'),
    ('pub', 'Big Alfie Moss', 'keeps the chair by the fire warm'),
    ('pub', 'Rosalind Peat', 'wins at draughts and pretends to be surprised'),
    ('library', 'Professor Nibb', 'returns books with leaves for bookmarks'),
    ('library', 'Wren Ashby', 'reads the last page first'),
    ('post office', 'Cuthbert Parcel', 'posts biscuits to himself'),
    ('post office', 'Sukey Lane', 'licks stamps and pulls a face'),
    ('garage', 'Gus Sprocket', 'has a van that only starts downhill'),
    ('garage', 'Marigold Vance', 'rides a tandem on her own'),
)
STRANGERS = 6                                # faces she does not know
# Task 926: the people who work at the town hall (invented). Not chance visits: they are in at their hours, below.
_OFFICIALS = (
    ('town hall', 'Mayor Jenkins', 'a grumpy old man who is against change, and says so'),
    ('town hall', 'Clerk Addams', 'takes the minutes and knows where every form is'),
)
# name -> the times they are in, minutes after midnight
DUTY = {'Mayor Jenkins': ((10 * 60, 12 * 60), (14 * 60, 16 * 60)), 'Clerk Addams': ((9 * 60, 12 * 60 + 30), (13 * 60, 16 * 60 + 30)),
        'Mrs Honeysett': ((9 * 60, 18 * 60),), 'Dr Fairweather': ((8 * 60, 18 * 60),),
        'Bilberry Fuse': ((9 * 60, 18 * 60),), 'Tilly Nettlecombe': ((8 * 60, 20 * 60),),
        'Bun Hartley': ((8 * 60, 16 * 60),), 'Miss Humbug': ((9 * 60, 18 * 60),), 'Mr Whippet': ((10 * 60, 18 * 60),), 'Daisy Thistle': ((8 * 60, 17 * 60),)}
# Task 929: the pharmacy and the surgery. After the officials, so earlier numbers do not move. The two who work there are in while it is open.
_HEALTH = (
    ('pharmacy', 'Mrs Honeysett', 'the pharmacist, who has a remedy for everything, mostly honey'),
    ('pharmacy', 'Tilly Wicks', 'has had the hiccups since Tuesday'),
    ('pharmacy', 'Bertie Cole', 'buys plasters for a very small cut'),
    ('surgery', 'Dr Fairweather', 'the doctor, relentlessly cheerful'),
    ('surgery', 'Mr Grumbold', 'is sure he has something very rare'),
    ('surgery', 'Nan Pettigrew', 'brings the doctor a jar of jam'),
)
# The electronics shop. After everybody else, so earlier numbers do not move. The shopkeeper is in while it is open.
_ELECTRONICS = (
    ('electronics shop', 'Bilberry Fuse', 'the shopkeeper, who mends things with a very small screwdriver'),
    ('electronics shop', 'Norris Crackle', 'turns the radio dial looking for a station with only birdsong'),
    ('electronics shop', 'Hettie Glimmer', 'wears out torches reading under the blankets'),
)
# The grocery shop. After everybody else, so earlier numbers do not move. The grocer is in while it is open.
_GROCERY = (
    ('grocery shop', 'Tilly Nettlecombe', 'the grocer, who knows which pears are ready today'),
    ('grocery shop', 'Dobbin Marsh', 'writes a long shopping list and then leaves it at home'),
    ('grocery shop', 'Kitty Crumb', 'buys one egg at a time, and carries it very carefully'),
)
# The treat shops (rewards.py). After everybody else, so earlier numbers do not move. Each keeper is in while it is open.
_TREATS = (
    ('bakery', 'Bun Hartley', 'the baker, floury to the elbows, who saves the end of the loaf for friends'),
    ('sweet shop', 'Miss Humbug', 'weighs sweets on brass scales and always adds one more'),
    ('ice-cream van', 'Mr Whippet', 'plays his jingle a little too loudly, whatever the weather'),
    ('flower stall', 'Daisy Thistle', 'wraps every bunch in yesterday\'s newsletter'),
    ('bakery', 'Alder Crumpet', 'buys one bun and asks for the bag to be very crinkly'),
    ('sweet shop', 'Pip Toffee', 'counts out a quarter of mixed sweets, then swaps half of them'),
    ('ice-cream van', 'Mrs Puddifoot', 'has a cone in all weathers and says it warms her up'),
    ('flower stall', 'Rufus Bellow', 'buys daffodils for somebody and will not say who'),
)
# The other assistants, who may be in town only when she has arranged to meet them (phones.py). Fixed numbers, so the lists above
# may grow; never in a place by chance, and their pictures are stand-ins.
HEARTH, CLAIRE, ROB = 90, 91, 92
ASSISTANTS = (HEARTH, CLAIRE, ROB)
MAYOR, CALL_CHANCE = 'Mayor Jenkins', 0.35
CALLS_ON = ('garden shop', 'cafe', 'pet store', 'bar')     # the shops with shifts
# a person's number is 1 + the index
PEOPLE = _REGULARS + tuple((None, 'someone you do not know', '') for _ in range(STRANGERS)) + _OFFICIALS + _HEALTH + _ELECTRONICS + _GROCERY + _TREATS
_FIRST_STRANGER = len(_REGULARS) + 1
_NUMBER = {p[1]: n for n, p in enumerate(PEOPLE, 1)}
PLACES = tuple(dict.fromkeys(p for p, _, _ in _REGULARS + _OFFICIALS + _HEALTH + _ELECTRONICS + _GROCERY + _TREATS))


def slug(spot):
    return spot.replace(' ', '-')


def drawn(n):
    """Is there a picture for this number (0 = nobody)?"""
    return 0 <= n <= len(PEOPLE) or n in ASSISTANTS


def stranger(n):
    return PEOPLE[n - 1][0] is None


def name(n):
    return PEOPLE[n - 1][1]


def regulars(spot):
    return [n for n, p in enumerate(PEOPLE, 1) if p[0] == spot]


def _hours(spot, hours):
    opens, shuts = hours[spot]
    return STATION_HOURS if (opens, shuts) == (0, 24 * 60) else (opens, shuts)


@functools.lru_cache(maxsize=64)
def _day(spot, day, opens, shuts):
    """-> for each minute from opening, the people in (those who work there first, then the earliest to arrive first)."""
    r = random.Random('%s|%s' % (day, spot))
    free = [m for m in range(opens, shuts - VISIT) if not any(a <= m < b for a, b in DUTY[MAYOR])]
    call = r.choice(free) if free and spot in CALLS_ON and r.random() < CALL_CHANCE else -1
    regulars_ = [n for n in regulars(spot) if name(n) not in DUTY]
    visits, left, out = [], {}, []                       # visits: [(number, leaves)]; left: number -> when they last went
    for minute in range(opens, shuts):
        for n, leaves in visits:
            if leaves <= minute:
                left[n] = leaves
        visits = [v for v in visits if v[1] > minute]
        here = [n for n in regulars(spot) if any(a <= minute < b for a, b in DUTY.get(name(n), ()))]
        inside = [n for n, _ in visits]
        if minute == call:                               # task 940: the Mayor looks in at the shops, when he is not at the town hall
            visits.append((_NUMBER[MAYOR], minute + VISIT))
        elif len(here) + len(inside) < ROOM and r.random() < ARRIVE_CHANCE:
            known = [n for n in regulars_ if n not in inside and minute - left.get(n, -AWAY) >= AWAY]
            new = [] if spot in activities.PLACES else [n for n in range(_FIRST_STRANGER, _FIRST_STRANGER + STRANGERS)
                                                       if n not in inside and minute - left.get(n, -AWAY) >= VISIT]
            pool = known if known and (r.random() < REGULAR_SHARE or not new) else new     # no strangers at things to do
            if pool:
                visits.append((r.choice(pool), minute + VISIT))
        out.append(tuple((here + [n for n, _ in visits])[:ROOM]))
    return tuple(out)


def standing(spot, when, here, also=()):
    """Who stands where (ROOM places, 0 = empty). Everyone moves about every MOVE minutes; those she is meeting stay nearest her."""
    first = [n for n in also][:ROOM]
    staff = [n for n in here if n in regulars(spot) and name(n) in DUTY and n not in first][:ROOM - len(first)]    # they keep their places
    rest = [n for n in here if n not in first and n not in staff][:ROOM - len(first) - len(staff)]
    free = rest + [0] * (ROOM - len(first) - len(staff) - len(rest))
    random.Random('%s|%s|%d|stand' % (when.date().isoformat(), spot, (when.hour * 60 + when.minute) // MOVE)).shuffle(free)
    return first + staff + free


def present(spot, when, hours):
    """Who is in at this local datetime. hours: world.HOURS."""
    opens, shuts = _hours(spot, hours)
    minute = when.hour * 60 + when.minute
    if not opens <= minute < shuts:
        return ()
    return _day(spot, when.date().isoformat(), opens, shuts)[minute - opens]


def between(spot, start, end, hours):
    """Everyone who was in at some point from `start` to `end` (local datetimes, the same day), in order of appearing."""
    opens, shuts = _hours(spot, hours)
    a, b = start.hour * 60 + start.minute, end.hour * 60 + end.minute
    b = max(b, a + 1)                        # a shift that began this very minute still counts who is in
    seen = []
    for i, here in enumerate(_day(spot, start.date().isoformat(), opens, shuts)):
        if a <= opens + i < b:
            seen += [n for n in here if n not in seen]
    return seen


def told(numbers, met=None):
    """-> words for her: the regulars with their small thing, then how many she does not know. met = {number: name} of the
    strangers whose names she has learned (serving.py)."""
    met = met or {}
    known = ['%s (%s)' % PEOPLE[n - 1][1:] if not stranger(n) else met[n] for n in numbers if not stranger(n) or n in met]
    others = sum(1 for n in numbers if stranger(n) and n not in met)
    if others:
        known.append(('%d other people' % others if known else '%d people' % others) + ' you do not know' if others > 1 else
                     ('one other person' if known else 'one person') + ' you do not know')
    return ', '.join(known)


def picture(spot, when, hours, also=()):
    """The picture name of a town place now: 'garden-shop', or with people in 'garden-shop-c013700' (two digits for each of the
    ROOM standing places, 00 = empty)."""
    here = present(spot, when, hours)
    if not here and not also:
        return slug(spot)
    return slug(spot) + '-c' + ''.join('%02d' % n for n in standing(spot, when, here, also))

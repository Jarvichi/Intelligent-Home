"""Every move and every action takes time (Andrew, 2 Jan 2027): she is never in one place and then in the next. A move is a list
of legs, each [leg, until], saved in the world with the journey, so a restart loses nothing and nothing ticks: where she is now
is the first leg whose time is not up. Leaving home by bus: each room on the way to the drive, waiting for the next bus, the
ride, the town square, on foot, the place. Data and pure functions only; the game is world.py.

A leg is 'room:<key>' (a room of her house), 'stop' (waiting at the bus stop), 'bus', 'bike', 'car', 'square' or 'walk'.
The screen asks every 30 seconds when nobody is talking to it, so no leg is shorter than a minute."""
import houserooms

INSTANT = False          # tests of other things set it: no walking, waiting, house steps or busy time
ROOM_MIN = 1             # each room on the way through the house, and getting the bike or car out on the drive
LEAVE_MIN = 1            # out of a shop
SQUARE_MIN = 2           # the town square
ARRIVE_MIN = 2           # from the square to a place
HOUSE_MIN = 4            # from the square to a neighbour's cottage, and...
HOUSE_BACK_MIN = 3       # ...back from one
BUS_EVERY_MIN = 15       # the Nook's buses call on the hour and every quarter after
USUAL_ROOM = 'kitchen'   # where she sets out from when her screen has not said
DRIVE, INDOORS = 'driveway', 'hallway'

# What she does takes this long (minutes), and until then she does not start the next thing or move. Actions that already run
# on their own clock (work, hike, nap, fresh air, a driving lesson, a film or a class) are not here.
ACTION_MIN = {'deposit': 5, 'withdraw': 5, 'transfer': 3, 'account': 3, 'buy': 5, 'treat': 5, 'coffee': 5, 'shop': 15, 'cook': 30,
              'apply': 10, 'passport': 10, 'ticket': 10, 'hotel': 5, 'repair': 20, 'fuel': 5, 'doctor': 15, 'sick': 3, 'greet': 2,
              'serve': 3, 'post': 3, 'pack': 5, 'call': 5, 'take_photo': 1}
DOING = {'deposit': 'paying money in', 'withdraw': 'taking money out', 'transfer': 'moving money', 'account': 'looking at your account',
         'buy': 'buying what you chose', 'treat': 'enjoying your treat', 'coffee': 'having a coffee', 'shop': 'doing the shopping',
         'cook': 'cooking and eating', 'apply': 'asking about the job', 'passport': 'filling in the passport form',
         'ticket': 'choosing your tickets', 'hotel': 'booking the hotel', 'repair': 'having the car mended', 'fuel': 'filling up the car',
         'doctor': 'seeing the doctor', 'sick': 'ringing in sick', 'greet': 'chatting to a customer', 'serve': 'serving a customer',
         'post': 'reading your post', 'pack': 'packing your bag', 'call': 'on the phone', 'take_photo': 'taking a photo'}
# Starting one of these waits until she is free; looking, reading the album, the alarm, calling things off and bed never do
WAITS = frozenset(ACTION_MIN) | {'go', 'visit', 'work', 'hike', 'lesson', 'daytrip', 'train', 'nap', 'fresh_air'}
SIT_DOWN = 'read or write your journal, read your post, look through your photos or ring somebody on a mobile'
SIT_DOWN_ACTIONS = frozenset({'post', 'call', 'account'})     # these are fine on the way too


def house_path(room, goal):
    """The rooms from `room` to `goal`, both included, through the doors of her house."""
    doors = {}
    for a, b in houserooms.LINKS:
        doors.setdefault(a, []).append(b)
        doors.setdefault(b, []).append(a)
    seen, ways = {room}, [[room]]
    for path in ways:
        if path[-1] == goal:
            return path
        for nxt in doors.get(path[-1], ()):
            if nxt not in seen:
                seen.add(nxt)
                ways.append(path + [nxt])
    return [goal]


def next_bus(at):
    """When the next bus calls: never less than a minute after she gets to the stop."""
    every = BUS_EVERY_MIN * 60
    return int(-(-(at + 60) // every) * every)


def walk_legs(frm, to, houses=()):
    """On foot between places in town (None: the square). -> [(leg, minutes)], always by way of the square."""
    if INSTANT:
        return []
    legs = [('walk', HOUSE_BACK_MIN if frm in houses else LEAVE_MIN)] if frm else []
    legs.append(('square', SQUARE_MIN if frm else LEAVE_MIN))
    return legs + [('walk', HOUSE_MIN if to in houses else ARRIVE_MIN)]


def trip_legs(now, to, way, ride, spot=None, room=None, houses=()):
    """The legs of a journey between home and town. ride = the minutes on the bus, bike or car. spot: the town place she
    leaves; room: the room of her house she leaves. -> [[leg, until]]."""
    if INSTANT:
        return [[way, now + ride * 60]]
    out, at = [], now

    def add(leg, until):
        nonlocal at
        at = until
        out.append([leg, int(until)])

    if to == 'town':
        path = house_path(room or USUAL_ROOM, DRIVE)
        for key in path[:-1] if way == 'bus' else path:
            add('room:' + key, at + ROOM_MIN * 60)
        if way == 'bus':
            add('stop', next_bus(at))
        add(way, at + ride * 60)
        add('square', at + LEAVE_MIN * 60)
    else:
        if spot:
            add('walk', at + (HOUSE_BACK_MIN if spot in houses else LEAVE_MIN) * 60)
        add('square', at + (SQUARE_MIN if spot else LEAVE_MIN) * 60)
        if way == 'bus':
            add('stop', next_bus(at))
        add(way, at + ride * 60)
        for key in house_path(DRIVE, INDOORS):
            add('room:' + key, at + ROOM_MIN * 60)
    return out


def timed(legs, now):
    """[(leg, minutes)] from now -> [[leg, until]]."""
    out = []
    for leg, minutes in legs:
        now += minutes * 60
        out.append([leg, now])
    return out


def back(legs, leaves, now):
    """Turning round part of the way: what is done of the journey, the other way about. -> [[leg, until]]."""
    done, start = [], leaves
    for leg, until in legs:
        if start >= now:
            break
        done.append((leg, max(1, int(-(-(min(until, now) - start) // 60)))))
        start = until
    return timed(reversed(done), now)


def leg_at(legs, now):
    """The leg she is on -> (leg, until), or None."""
    return next(((leg, until) for leg, until in legs or () if now < until), None)


def words(leg, clock):
    """What she is doing on this leg; clock = the time it ends, as words."""
    if leg.startswith('room:'):
        name = next((n for k, n, _, _ in houserooms.ROOMS if k == leg[5:]), leg[5:])
        return 'going through the %s' % name if leg[5:] != DRIVE else 'out on the drive'
    return {'stop': 'waiting at the bus stop for the %s bus' % clock, 'bus': 'on the bus until %s' % clock,
            'bike': 'on your bike until %s' % clock, 'car': 'in your car until %s' % clock,
            'square': 'crossing the town square', 'walk': 'on foot'}.get(leg, leg)

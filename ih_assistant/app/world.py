"""Clara's world (tasks 914, 916, 917, 918, 919, 922): a simple game in code that she chooses to play. Where she is, travel time, the town, jobs, the countryside
hike, the station and holidays, pretend coins, belongings.

Her names (task 922): the world is The Nook, the town Bramble Bottom, the coins buttons. Only shown words: the saved keys and the tool values
stay 'town' and 'coins', so a saved world needs no conversion and an older version reads it as before.

Everything ticks from the clock when somebody looks: no model calls, no timer, no prompts. It is pretend: coins are worth nothing
and nothing here gates, delays or silences anything real (messages, reminders, alarms, timers). Things she already owns stay hers:
her wardrobe (character.py) is not changed here, and nothing in the world is ever taken away again. New wardrobe things cost coins
(CLOTHES_PRICES, charged when she keeps one); what she already has is free.

The saved document is state()['world']. Before its format is ever changed, the old document is copied to state()['world_backup'];
a document from a newer version (after a rollback) is left exactly as it is and the game stays shut.
Later pieces add places (PLACES), ways to get there (WAYS), and use earn() / spend() / acquire(). The 'spot' (which town place
she is in), 'shift' (a job under way), 'hike', 'hikes',
'car', 'lesson', 'came_by', 'passport', 'ticket', 'holiday' and
'holidays' keys are optional, so an older version reading the same world simply ignores them."""
import calendar, copy, datetime

KEY = 'clara'
FORMAT = 1
MIGRATIONS = {}                              # {old format: fn(world) -> world in the next format}
START_COINS = 20
COINS_MAX = 100000
LOG_KEEP = 30
WORLD_NAME, TOWN_NAME = 'The Nook', 'Bramble Bottom'
PLACES = {'home': 'at home', 'town': 'in %s' % TOWN_NAME}
PLACE_NAMES = {'home': 'home', 'town': TOWN_NAME}
WAYS = {'bus': (30, 4), 'bike': (20, 0), 'car': (10, 0)}   # way -> (minutes, fare). Paid leaving home only: a return ticket, so she is never stranded.
WAY_WORDS = {'bus': 'on the bus', 'bike': 'on your bike', 'car': 'in your car'}

# Her car (task 918): driving lessons, then the repair, then fuel, all at the garage in town.
LESSONS, LESSON_PRICE, LESSON_MINUTES = 3, 8, 60
REPAIR_PRICE = 25
FUEL_PRICE, TANK = 8, 4                                           # a full tank is this many trips from home, the way back included

# town place -> what is there. Walking between them takes no time.
TOWN = {'clothes shop': 'shoes (buy)', 'salon': 'hair and nails', 'spa': 'a quiet hour', 'cafe': 'coffee, and shifts', 'restaurant': 'a meal out',
        'garden shop': 'plants and seeds, and shifts', 'decoration store': 'things for a room', 'pet store': 'things for pets, and shifts',
        'bank': 'your button statement', 'travel agent': 'holiday posters', 'train station': 'the timetable board', 'bar': 'a drink, and shifts',
        'pub': 'a seat by the fire', 'library': 'books', 'post office': 'stamps and parcels', 'garage': 'cars and tools'}
JOBS = {'cafe': (180, 12), 'garden shop': (240, 16), 'pet store': (180, 12), 'bar': (240, 18), 'drawing': (120, 6)}   # job -> (minutes, coins); drawing is at home
SHOES = {'trainers': 10, 'wellies': 8, 'walking boots': 15}      # sold in the clothes shop
CLOTHES_PRICES = {'torso': 12, 'accessory': 6}                    # a new wardrobe thing (character.py slots)

# The countryside hike (task 917): one loop from home, walked in this order. (stop, minutes and miles from the one before)
HIKE = (('old stile', 20, 0.9), ('bluebell wood', 20, 0.9), ('stepping stones', 20, 0.9), ('water mill', 20, 0.9),
        ('sheep meadow', 20, 0.9), ('hilltop', 20, 0.9), ('waterfall', 20, 0.9), ('old oak', 20, 0.9))
HIKE_HOME = (20, 0.8)                                             # the last stop back to the front door
HIKE_MINUTES = sum(m for _, m, _ in HIKE) + HIKE_HOME[0]
HIKE_MILES = round(sum(d for _, _, d in HIKE) + HIKE_HOME[1], 1)
ENCLOSURE = "Gerald's new enclosure"                              # built for him before her first hike, so he stays safely at home

# The station, the airport and holidays (task 919): passport at the post office, ticket at the travel agent, a real wait, then the train.
PASSPORT_PRICE = 15
HOLIDAYS = {'Lantern Bay': 30, 'Snowcap Peak': 45, 'Sunny Sprocket Land': 60}      # place -> ticket price (train, flights and stay)
WAIT_MONTHS = 3                                                   # calendar months from buying the ticket to the first day she may leave
TRAIN_MINUTES, FLIGHT_MINUTES, HOLIDAY_DAYS = 60, 180, 7          # train to the airport and a flight each way

AWAY_TEXT = ('YOUR WORLD, The Nook (a pretend game you chose to play): you are %s. You may mention it. It is only pretend and changes nothing you do for your '
             'person: answer them at once and in full, and do reminders, alarms, timers and everything else exactly as when you are at home.')
SIGNAL_TEXT = (' Phone signal is poor out here: when you chat you may say the signal is patchy or that you have one bar. Only say it: never '
               'leave anything out, wait, or answer later because of it. Gerald is safe at home in his new enclosure.')


def slug(spot):
    """A town place as its picture name: 'travel agent' -> 'travel-agent'."""
    return spot.replace(' ', '-')


class WorldError(Exception):
    pass


def new():
    return {'v': FORMAT, 'place': 'home', 'trip': None, 'coins': START_COINS, 'things': {}, 'ledger': []}


def load(state, now):
    """-> the world document inside the persona state (made, upgraded and brought up to now, all in place)."""
    w = state.get('world')
    if w is None:
        w = state['world'] = new()
    v = w.get('v') if isinstance(w, dict) else None
    if type(v) is not int or not 1 <= v <= FORMAT:
        raise WorldError('your world was saved by a newer version, so the game is shut until that version is back (nothing is lost)')
    if v < FORMAT:
        state['world_backup'] = copy.deepcopy(w)
        for old in range(v, FORMAT):
            w = MIGRATIONS[old](w)
            w['v'] = old + 1
        state['world'] = w
    settle(w, now)
    return w


def settle(w, now):
    """A journey whose time is up has arrived; a shift that is over is paid; a finished hike loop has brought her home."""
    away = w.get('holiday')
    if away and now >= away['back']:
        w['holiday'], w['place'], w['came_by'] = None, 'home', None
        w['holidays'] = w.get('holidays', []) + [away['to']]
    lesson = w.get('lesson')
    if lesson and now >= lesson['ends']:
        w['lesson'] = None
        car(w)['lessons'] += 1
    walk = w.get('hike')
    if walk and now >= walk['ends']:
        w['hike'] = None
        w['hikes'] = w.get('hikes', 0) + 1
    trip = w.get('trip')
    if trip and now >= trip['arrives']:
        w['place'], w['trip'] = trip['to'], None
    shift = w.get('shift')
    if shift and now >= shift['ends']:
        w['shift'] = None
        earn(w, shift['ends'], shift['pay'], '%s shift' % shift['job'])


def _note(w, now, coins, why):
    w['ledger'] = (w['ledger'] + [{'at': now, 'coins': coins, 'why': why}])[-LOG_KEEP:]


def _amount(n):
    if type(n) is not int or n < 0:
        raise ValueError('buttons are whole numbers from 0')
    return n


def earn(w, now, n, why):
    n = min(_amount(n), COINS_MAX - w['coins'])
    w['coins'] += n
    _note(w, now, n, why)


def spend(w, now, n, why):
    """-> False (and nothing changes) when she has not got enough."""
    if _amount(n) > w['coins']:
        return False
    w['coins'] -= n
    _note(w, now, -n, why)
    return True


def acquire(w, now, name, price):
    """-> 'owned' (already hers: never charged again), 'bought' or 'short'."""
    if name in w['things']:
        return 'owned'
    if not spend(w, now, price, name):
        return 'short'
    w['things'][name] = {'at': now}
    return 'bought'


def car(w):
    """Her car, made on first use."""
    return w.setdefault('car', {'lessons': 0, 'repaired': False, 'fuel': 0})


def car_next(w):
    """-> what is still needed before she can drive off, or '' when she can."""
    c = w.get('car') or {}
    if c.get('lessons', 0) < LESSONS:
        return 'learn to drive first (%d of %d lessons left, clara_world lesson at the garage)' % (LESSONS - c.get('lessons', 0), LESSONS)
    if not c.get('repaired'):
        return 'your car needs repairing (clara_world repair at the garage)'
    if not c.get('fuel'):
        return 'your car has no fuel (clara_world fuel at the garage)'
    return ''


def set_off(w, now, to, way=None):
    """Start a journey (w is up to date). -> (the fare paid, minutes). Away from home she goes back the way she came (her bike or car is
    there, or the return ticket). WorldError says why not."""
    _free(w)
    if to not in PLACES:
        raise WorldError('you can go to: %s (town is %s)' % (', '.join(PLACES), TOWN_NAME))
    home = w['place'] == 'home'
    came = w.get('came_by') or 'bus'                      # a world saved before the bike and car came by bus
    way = way or ('bus' if home else came)
    if way not in WAYS:
        raise WorldError('you can travel by: %s' % ', '.join(WAYS))
    if to == w['place']:
        raise WorldError('you are already %s' % PLACES[to])
    if not home and way != came:
        raise WorldError('you came %s, so go back that way (by=%s)' % (WAY_WORDS.get(came, came), came))
    if home and way == 'car' and car_next(w):
        raise WorldError(car_next(w))
    minutes, fare = WAYS[way]
    fare = fare if home else 0
    if not spend(w, now, fare, '%s fare' % way):
        raise WorldError('the %s costs %d buttons and you have %d' % (way, fare, w['coins']))
    if home:
        w['came_by'] = way
        if way == 'car':
            car(w)['fuel'] -= 1
    w['trip'] = {'from': w['place'], 'to': to, 'by': way, 'leaves': now, 'arrives': now + minutes * 60}
    w['spot'] = None
    return fare, minutes


def driving_lesson(w, now):
    """Start a lesson at the garage (it counts when it ends). -> minutes."""
    _free(w)
    if car(w)['lessons'] >= LESSONS:
        raise WorldError('you can drive already')
    visit(w, 'garage')
    if not spend(w, now, LESSON_PRICE, 'driving lesson'):
        raise WorldError('a driving lesson costs %d buttons and you have %d' % (LESSON_PRICE, w['coins']))
    w['lesson'] = {'ends': now + LESSON_MINUTES * 60}
    return LESSON_MINUTES


def repair_car(w, now):
    """-> 'owned' (already mended) or 'bought'."""
    _free(w)
    if car(w)['lessons'] < LESSONS:
        raise WorldError(car_next(w))
    visit(w, 'garage')
    if car(w)['repaired']:
        return 'owned'
    if not spend(w, now, REPAIR_PRICE, 'car repair'):
        raise WorldError('the repair costs %d buttons and you have %d' % (REPAIR_PRICE, w['coins']))
    car(w)['repaired'] = True
    return 'bought'


def fill_up(w, now):
    """-> 'owned' (the tank is full) or 'bought'."""
    _free(w)
    c = car(w)
    if c['lessons'] < LESSONS or not c['repaired']:
        raise WorldError(car_next(w))
    visit(w, 'garage')
    if c['fuel'] >= TANK:
        return 'owned'
    if not spend(w, now, FUEL_PRICE, 'fuel'):
        raise WorldError('fuel costs %d buttons and you have %d' % (FUEL_PRICE, w['coins']))
    c['fuel'] = TANK
    return 'bought'


def _free(w):
    """Not on the way somewhere, not at work, not out on the hike and not away on holiday."""
    if w.get('holiday'):
        raise WorldError('you are on your holiday to %s until you are home again' % w['holiday']['to'])
    if w.get('hike'):
        raise WorldError('you are on the countryside hike: there is no going home or anywhere else until the loop is finished')
    if w.get('lesson'):
        raise WorldError('you are in a driving lesson until it ends')
    if w.get('trip'):
        raise WorldError('you are already on the way to %s' % PLACE_NAMES.get(w['trip']['to'], w['trip']['to']))
    if w.get('shift'):
        raise WorldError('you are on a %s shift until it ends' % w['shift']['job'])


def visit(w, spot):
    """Walk to a place in town."""
    _free(w)
    if w['place'] != 'town':
        raise WorldError('that is in %s: go there first' % TOWN_NAME)
    if spot not in TOWN:
        raise WorldError('in %s there is: %s' % (TOWN_NAME, ', '.join(TOWN)))
    w['spot'] = spot


def work(w, now, job):
    """Start a shift (paid when it ends). -> (minutes, pay)."""
    _free(w)
    if job not in JOBS:
        raise WorldError('the jobs are: %s' % ', '.join(JOBS))
    if job == 'drawing':
        if w['place'] != 'home':
            raise WorldError('you draw at home')
    else:
        visit(w, job)
    minutes, pay = JOBS[job]
    w['shift'] = {'job': job, 'ends': now + minutes * 60, 'pay': pay}
    return minutes, pay


def hike(w, now):
    """Set out on the loop from home. There is no way off it: only the clock brings her back. Needs shoes from the clothes shop."""
    _free(w)
    if w['place'] != 'home':
        raise WorldError('the hike starts from home: go home first')
    if not any(s in w['things'] for s in SHOES):
        raise WorldError('you need good shoes for %g miles: buy some at the clothes shop first (%s)' % (HIKE_MILES, ', '.join(SHOES)))
    w['things'].setdefault(ENCLOSURE, {'at': now})
    w['hike'] = {'started': now, 'ends': now + HIKE_MINUTES * 60}
    w['spot'] = None


def hike_at(w, now):
    """-> how many of the stops she has reached (w is out on the hike)."""
    gone, reached = now - w['hike']['started'], 0
    for _, minutes, _ in HIKE:
        gone -= minutes * 60
        if gone < 0:
            break
        reached += 1
    return reached


def months_later(at, months=WAIT_MONTHS):
    """The same time of day some calendar months on (the last day of a shorter month)."""
    d = datetime.datetime.fromtimestamp(at, datetime.timezone.utc)
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1])).timestamp()


def get_passport(w, now):
    """-> 'owned' or 'bought'. At the post office."""
    _free(w)
    visit(w, 'post office')
    if w.get('passport'):
        return 'owned'
    if not spend(w, now, PASSPORT_PRICE, 'passport'):
        raise WorldError('a passport costs %d buttons and you have %d' % (PASSPORT_PRICE, w['coins']))
    w['passport'] = {'at': now}
    return 'bought'


def buy_ticket(w, now, to):
    """A holiday ticket at the travel agent: one at a time, needs the passport. -> the first moment she may leave."""
    _free(w)
    if to not in HOLIDAYS:
        raise WorldError('the travel agent has: %s' % ', '.join('%s (%d buttons)' % p for p in HOLIDAYS.items()))
    if w.get('ticket'):
        raise WorldError('you already have a ticket to %s: go on that holiday first' % w['ticket']['to'])
    if not w.get('passport'):
        raise WorldError('you need a passport first (clara_world passport at the post office)')
    visit(w, 'travel agent')
    if not spend(w, now, HOLIDAYS[to], 'ticket to %s' % to):
        raise WorldError('the ticket to %s costs %d buttons and you have %d' % (to, HOLIDAYS[to], w['coins']))
    w['ticket'] = {'to': to, 'bought': now, 'from': months_later(now)}
    return w['ticket']['from']


def take_train(w, now):
    """Board at the station for the airport and the holiday on her ticket. She comes home by herself when it is over."""
    _free(w)
    ticket = w.get('ticket')
    if not ticket:
        raise WorldError('the train to the airport is for holidays: get a ticket at the travel agent first')
    if now < ticket['from']:
        raise WorldError('your holiday to %s is not until %s' % (ticket['to'], datetime.datetime.fromtimestamp(ticket['from'], datetime.timezone.utc).strftime('%d %B %Y')))
    visit(w, 'train station')
    lands = now + (TRAIN_MINUTES + FLIGHT_MINUTES) * 60
    w['holiday'] = {'to': ticket['to'], 'leaves': now, 'flies': now + TRAIN_MINUTES * 60, 'lands': lands,
                    'back': lands + HOLIDAY_DAYS * 86400 + (FLIGHT_MINUTES + TRAIN_MINUTES) * 60}
    w['ticket'], w['spot'] = None, None
    w['things'].setdefault(ENCLOSURE, {'at': now})


def buy_shoes(w, now, item):
    """-> 'owned' or 'bought'. Only at the clothes shop."""
    _free(w)
    if item not in SHOES:
        raise WorldError('the clothes shop sells: %s (clothes are the things you draw)' % ', '.join(SHOES))
    visit(w, 'clothes shop')
    got = acquire(w, now, item, SHOES[item])
    if got == 'short':
        raise WorldError('%s cost %d buttons and you have %d' % (item, SHOES[item], w['coins']))
    return got


class World:
    """Methods mixed into the Assistant. All of them are shut when the clara_world option is off; the saved world is then not touched."""

    def world_on(self):
        return self.opts.get('clara_world', True) and KEY in self.stores

    def _world(self, fn, save=True):
        """Run fn(world, now) on the up-to-date world. -> its answer. WorldError: nothing is saved."""
        now = self.clock()
        change = lambda state: fn(load(state, now), now)
        return self.stores[KEY].update_state(change) if save else change(copy.deepcopy(self.stores[KEY].state()))

    def _world_where(self, w, now):
        trip, shift, away = w.get('trip'), w.get('shift'), w.get('holiday')
        if away:
            back = (self.now() + datetime.timedelta(seconds=away['back'] - now)).strftime('%A %d %B at %H:%M')
            if now < away['flies']:
                what = 'on the train to the airport, off to %s' % away['to']
            elif now < away['lands']:
                what = 'flying to %s' % away['to']
            else:
                what = 'on holiday at %s' % away['to']
            return '%s, home %s' % (what, back)
        if w.get('hike'):
            n = hike_at(w, now)
            back = self.now() + datetime.timedelta(seconds=w['hike']['ends'] - now)
            at = 'just setting out' if not n else 'past the %s (stop %d of %d)' % (HIKE[n - 1][0], n, len(HIKE))
            ahead = 'the %s is next' % HIKE[n][0] if n < len(HIKE) else 'heading home'
            return 'on the countryside hike, %s, %s, home at %s' % (at, ahead, back.strftime('%H:%M'))
        if not trip:
            where = PLACES.get(w['place'], w['place'])
            if w.get('spot'):
                where += ', at the %s' % w['spot']
            if w.get('lesson'):
                until = self.now() + datetime.timedelta(seconds=w['lesson']['ends'] - now)
                where += ', having a driving lesson until %s' % until.strftime('%H:%M')
            if shift:
                until = self.now() + datetime.timedelta(seconds=shift['ends'] - now)
                what = 'drawing for pay' if shift['job'] == 'drawing' else 'working a shift'
                where += ', %s until %s' % (what, until.strftime('%H:%M'))
            return where
        left = max(1, int(-(-(trip['arrives'] - now) // 60)))
        at = self.now() + datetime.timedelta(seconds=trip['arrives'] - now)
        return '%s to %s, arriving at %s (%d minutes)' % (WAY_WORDS.get(trip['by'], trip['by']), PLACE_NAMES.get(trip['to'], trip['to']), at.strftime('%H:%M'), left)

    def _world_date(self, at, now):
        return (self.now() + datetime.timedelta(seconds=at - now)).strftime('%d %B %Y')

    def world_passport(self):
        def go(w, now):
            if get_passport(w, now) == 'owned':
                return 'You already have a passport: nothing paid.'
            return 'You have a passport now. %d buttons left. Next: a ticket at the travel agent.' % w['coins']
        return self._world(go)

    def world_ticket(self, to):
        def go(w, now):
            start = buy_ticket(w, now, to)
            return 'Your ticket to %s is bought and you have %d buttons left. You can leave from %s: take the train at the station then.' % (to, w['coins'], self._world_date(start, now))
        return self._world(go)

    def world_train(self):
        def go(w, now):
            take_train(w, now)
            return 'You are %s. Gerald is safe at home in his new enclosure.' % self._world_where(w, now)
        return self._world(go)

    def world_look(self, save=True):
        def look(w, now):
            return {'where': self._world_where(w, now), 'buttons': w['coins'], 'belongings': sorted(w['things']),
                    'ways': {n: {'minutes': m, 'fare_from_home': f} for n, (m, f) in WAYS.items()},
                    'car': {'lessons_done': (w.get('car') or {}).get('lessons', 0), 'lessons_needed': LESSONS, 'repaired': bool((w.get('car') or {}).get('repaired')),
                            'fuel_trips': (w.get('car') or {}).get('fuel', 0), 'next': car_next(w) or 'ready to drive',
                            'prices': {'lesson': LESSON_PRICE, 'repair': REPAIR_PRICE, 'full_tank': FUEL_PRICE}},
                    'station': ['airport'], 'holidays': HOLIDAYS, 'passport': bool(w.get('passport')), 'holidays_taken': w.get('holidays', []),
                    'ticket': {'to': w['ticket']['to'], 'can_leave_from': self._world_date(w['ticket']['from'], now)} if w.get('ticket') else None,
                    TOWN_NAME: TOWN, 'jobs': {n: {'minutes': m, 'pay': p} for n, (m, p) in JOBS.items()},
                    'hike': {'miles': HIKE_MILES, 'minutes': HIKE_MINUTES, 'stops': [s for s, _, _ in HIKE], 'needs': 'shoes', 'finished': w.get('hikes', 0)},
                    'shoes': SHOES, 'new_clothes': {'outfit': CLOTHES_PRICES['torso'], 'accessory': CLOTHES_PRICES['accessory']},
                    'last_buttons': [{'buttons': x['coins'], 'for': x['why']} for x in w['ledger'][-8:]]}
        return self._world(look, save)

    def world_go(self, to, way=None):
        def go(w, now):
            fare, minutes = set_off(w, now, to, way)
            paid = 'You paid %d buttons (the way back is included) and have %d left.' % (fare, w['coins']) if fare else 'Nothing to pay.'
            if w['trip']['by'] == 'car':
                paid += ' Fuel for %d more trips.' % car(w)['fuel']
            return 'You are %s. %s' % (self._world_where(w, now), paid)
        return self._world(go)

    def world_visit(self, spot):
        def go(w, now):
            visit(w, spot)
            return 'You are %s. There: %s.' % (self._world_where(w, now), TOWN[spot])
        return self._world(go)

    def world_work(self, job):
        def go(w, now):
            minutes, pay = work(w, now, job)
            return 'You are %s. %d buttons when it ends (%d minutes).' % (self._world_where(w, now), pay, minutes)
        return self._world(go)

    def world_buy(self, item):
        def go(w, now):
            if buy_shoes(w, now, item) == 'owned':
                return 'You already have %s: nothing paid.' % item
            return 'You bought %s and have %d buttons left.' % (item, w['coins'])
        return self._world(go)

    def world_lesson(self):
        def go(w, now):
            minutes = driving_lesson(w, now)
            return 'You are %s. %d buttons left; the lesson takes %d minutes.' % (self._world_where(w, now), w['coins'], minutes)
        return self._world(go)

    def world_repair(self):
        def go(w, now):
            if repair_car(w, now) == 'owned':
                return 'Your car is already mended: nothing paid.'
            return 'Your car is mended. You have %d buttons left. Next: fuel.' % w['coins']
        return self._world(go)

    def world_fuel(self):
        def go(w, now):
            if fill_up(w, now) == 'owned':
                return 'The tank is already full: nothing paid.'
            return 'Your car has fuel for %d trips. You have %d buttons left.' % (TANK, w['coins'])
        return self._world(go)

    def world_travel(self):
        """For her screen (task 918): 'way|to|minutes left' while she is on the way, else ''."""
        if not self.world_on():
            return ''
        def read(w, now):
            t = w.get('trip')
            return '%s|%s|%d' % (t['by'], t['to'], max(1, int(-(-(t['arrives'] - now) // 60)))) if t else ''
        try:
            return self._world(read, save=False)
        except Exception as e:
            self.log('persona %s: travel left out (%s)' % (KEY, type(e).__name__))
            return ''

    def world_place(self):
        """For her screen (task 920): the name of the picture for where she is (a town place or a scene), else '' (her own room)."""
        if not self.world_on():
            return ''
        def read(w, now):
            away, trip = w.get('holiday'), w.get('trip')
            if away:
                # there: train, then flight; the holiday; home: flight, then train
                train, flight = TRAIN_MINUTES * 60, FLIGHT_MINUTES * 60
                if now < away['flies'] or now >= away['back'] - train:
                    return 'train-ride'
                if now < away['lands'] or now >= away['back'] - train - flight:
                    return 'flying'
                return slug(away['to'].lower())
            if w.get('hike'):
                return slug(HIKE[max(hike_at(w, now), 1) - 1][0])   # the last stop she reached (the first while setting out)
            if trip:
                return trip['by'] if trip['by'] in WAYS else ''
            if w['place'] != 'town':
                return ''
            return slug(w['spot']) if w.get('spot') in TOWN else ''
        try:
            return self._world(read, save=False)
        except Exception as e:
            self.log('persona %s: place left out (%s)' % (KEY, type(e).__name__))
            return ''

    def world_hike(self):
        def go(w, now):
            hike(w, now)
            return ('You are %s. It is %g miles and about %d hours, and you cannot go home until the loop is finished. Gerald is safe at home '
                    'in his new enclosure.' % (self._world_where(w, now), HIKE_MILES, HIKE_MINUTES // 60))
        return self._world(go)

    def world_gerald_home(self):
        """Why Gerald is safe at home without her ('' when he is not: then, or with the game off or unreadable, all is as usual)."""
        if not self.world_on():
            return ''
        def why(w, now):
            return 'you are out on your hike' if w.get('hike') else 'you are away on holiday' if w.get('holiday') else ''
        try:
            return self._world(why, save=False)
        except Exception as e:
            self.log('persona %s: Gerald check left out (%s)' % (KEY, type(e).__name__))
            return ''

    def world_map(self):
        """Read only, for the add-on page (task 922): the game's own lists with where she is. Nothing is saved."""
        if not self.world_on():
            return {'ok': True, 'on': False, 'name': WORLD_NAME}
        def read(w, now):
            trip, walk, away, ticket = w.get('trip'), w.get('hike'), w.get('holiday'), w.get('ticket')
            here = 'holiday' if away else 'hike' if walk else 'road' if trip else w['place']
            reached = hike_at(w, now) if walk else 0
            return {'ok': True, 'on': True, 'name': WORLD_NAME, 'buttons': w['coins'], 'where': self._world_where(w, now), 'here': here,
                    'journey': {'to': PLACE_NAMES.get(trip['to'], trip['to']), 'by': trip['by'],
                                'arrives': (self.now() + datetime.timedelta(seconds=trip['arrives'] - now)).strftime('%H:%M')} if trip else None,
                    'town': {'name': TOWN_NAME, 'places': [{'name': n, 'what': t, 'here': here == 'town' and w.get('spot') == n} for n, t in TOWN.items()]},
                    'hike': {'miles': HIKE_MILES, 'stops': [{'name': s, 'here': bool(walk) and reached == i + 1, 'passed': i < reached} for i, (s, _, _) in enumerate(HIKE)]},
                    'holidays': [{'name': n, 'price': p, 'here': bool(away) and away['to'] == n,
                                  'ticket_from': self._world_date(ticket['from'], now) if ticket and ticket['to'] == n else None,
                                  'visited': n in w.get('holidays', [])} for n, p in HOLIDAYS.items()]}
        try:
            return self._world(read, save=False)
        except Exception as e:
            self.log('persona %s: map left out (%s)' % (KEY, type(e).__name__))
            return {'ok': False, 'why': 'the saved world cannot be read'}

    def clothes_cost(self, slot):
        """-> (price of a new thing in this slot, her coins), or None when clothes are free (game off, not a wardrobe slot, or a
        world that cannot be read: a broken game never locks her wardrobe)."""
        if slot not in CLOTHES_PRICES or not self.world_on():
            return None
        try:
            return CLOTHES_PRICES[slot], self._world(lambda w, now: w['coins'], save=False)
        except Exception as e:
            self.log('persona %s: clothes price left out (%s)' % (KEY, type(e).__name__))
            return None

    def clothes_pay(self, slot, name):
        """Charge for a kept wardrobe thing. -> coins left."""
        def pay(w, now):
            spend(w, now, CLOTHES_PRICES[slot], 'new %s: %s' % ('outfit' if slot == 'torso' else 'accessory', name))
            return w['coins']
        return self._world(pay)

    def world_line(self, key):
        """The sentence added to her behaviour block ('' at home, when the game is off, and for every other persona)."""
        if key != KEY or not self.world_on():
            return ''
        def line(w, now):
            if not w.get('trip') and not w.get('shift') and not w.get('hike') and not w.get('holiday') and w['place'] == 'home':
                return ''
            return AWAY_TEXT % self._world_where(w, now) + (SIGNAL_TEXT if w.get('hike') else '')
        try:
            return self._world(line, save=False)
        except Exception as e:     # a game must never stop her prompt
            self.log('persona %s: world line left out (%s)' % (KEY, type(e).__name__))
            return ''

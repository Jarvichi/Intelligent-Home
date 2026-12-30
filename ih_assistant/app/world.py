"""Clara's world (tasks 914, 916): a simple game in code that she chooses to play. Where she is, travel time, the town, jobs, pretend coins, belongings.

Everything ticks from the clock when somebody looks: no model calls, no timer, no prompts. It is pretend: coins are worth nothing
and nothing here gates, delays or silences anything real (messages, reminders, alarms, timers). Things she already owns stay hers:
her wardrobe (character.py) is not changed here, and nothing in the world is ever taken away again. New wardrobe things cost coins
(CLOTHES_PRICES, charged when she keeps one); what she already has is free.

The saved document is state()['world']. Before its format is ever changed, the old document is copied to state()['world_backup'];
a document from a newer version (after a rollback) is left exactly as it is and the game stays shut.
Later pieces add places (PLACES), ways to get there (WAYS), and use earn() / spend() / acquire(). The 'spot' (which town place
she is in) and 'shift' (a job under way) keys are optional, so an older version reading the same world simply ignores them."""
import copy, datetime

KEY = 'clara'
FORMAT = 1
MIGRATIONS = {}                              # {old format: fn(world) -> world in the next format}
START_COINS = 20
COINS_MAX = 100000
LOG_KEEP = 30
PLACES = {'home': 'at home', 'town': 'in town'}
WAYS = {'bus': (30, 4)}                      # way -> (minutes, fare). Paid leaving home only: a return ticket, so she is never stranded.
WAY_WORDS = {'bus': 'on the bus'}

# town place -> what is there. Walking between them takes no time.
TOWN = {'clothes shop': 'shoes (buy)', 'salon': 'hair and nails', 'spa': 'a quiet hour', 'cafe': 'coffee, and shifts', 'restaurant': 'a meal out',
        'garden shop': 'plants and seeds, and shifts', 'decoration store': 'things for a room', 'pet store': 'things for pets, and shifts',
        'bank': 'your coin statement', 'travel agent': 'holiday posters', 'train station': 'the timetable board', 'bar': 'a drink, and shifts',
        'pub': 'a seat by the fire', 'library': 'books', 'post office': 'stamps and parcels', 'garage': 'cars and tools'}
JOBS = {'cafe': (180, 12), 'garden shop': (240, 16), 'pet store': (180, 12), 'bar': (240, 18), 'drawing': (120, 6)}   # job -> (minutes, coins); drawing is at home
SHOES = {'trainers': 10, 'wellies': 8, 'walking boots': 15}      # sold in the clothes shop
CLOTHES_PRICES = {'torso': 12, 'accessory': 6}                    # a new wardrobe thing (character.py slots)

AWAY_TEXT = ('YOUR WORLD (a pretend game you chose to play): you are %s. You may mention it. It is only pretend and changes nothing you do for your '
             'person: answer them at once and in full, and do reminders, alarms, timers and everything else exactly as when you are at home.')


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
    """A journey whose time is up has arrived; a shift that is over is paid."""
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
        raise ValueError('coins are whole numbers from 0')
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


def set_off(w, now, to, way):
    """Start a journey (w is up to date). -> (the fare paid, minutes). WorldError says why not."""
    _free(w)
    if to not in PLACES:
        raise WorldError('you can go to: %s' % ', '.join(PLACES))
    if way not in WAYS:
        raise WorldError('you can travel by: %s' % ', '.join(WAYS))
    if to == w['place']:
        raise WorldError('you are already %s' % PLACES[to])
    minutes, fare = WAYS[way]
    fare = fare if w['place'] == 'home' else 0
    if not spend(w, now, fare, '%s fare' % way):
        raise WorldError('the %s costs %d coins and you have %d' % (way, fare, w['coins']))
    w['trip'] = {'from': w['place'], 'to': to, 'by': way, 'leaves': now, 'arrives': now + minutes * 60}
    w['spot'] = None
    return fare, minutes


def _free(w):
    """Not on the way somewhere and not at work."""
    if w.get('trip'):
        raise WorldError('you are already on the way to %s' % w['trip']['to'])
    if w.get('shift'):
        raise WorldError('you are on a %s shift until it ends' % w['shift']['job'])


def visit(w, spot):
    """Walk to a place in town."""
    _free(w)
    if w['place'] != 'town':
        raise WorldError('that is in town: go there first')
    if spot not in TOWN:
        raise WorldError('in town there is: %s' % ', '.join(TOWN))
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


def buy_shoes(w, now, item):
    """-> 'owned' or 'bought'. Only at the clothes shop."""
    _free(w)
    if item not in SHOES:
        raise WorldError('the clothes shop sells: %s (clothes are the things you draw)' % ', '.join(SHOES))
    visit(w, 'clothes shop')
    got = acquire(w, now, item, SHOES[item])
    if got == 'short':
        raise WorldError('%s cost %d coins and you have %d' % (item, SHOES[item], w['coins']))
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
        trip, shift = w.get('trip'), w.get('shift')
        if not trip:
            where = PLACES.get(w['place'], w['place'])
            if w.get('spot'):
                where += ', at the %s' % w['spot']
            if shift:
                until = self.now() + datetime.timedelta(seconds=shift['ends'] - now)
                what = 'drawing for pay' if shift['job'] == 'drawing' else 'working a shift'
                where += ', %s until %s' % (what, until.strftime('%H:%M'))
            return where
        left = max(1, int(-(-(trip['arrives'] - now) // 60)))
        at = self.now() + datetime.timedelta(seconds=trip['arrives'] - now)
        return '%s to %s, arriving at %s (%d minutes)' % (WAY_WORDS.get(trip['by'], trip['by']), trip['to'], at.strftime('%H:%M'), left)

    def world_look(self, save=True):
        def look(w, now):
            return {'where': self._world_where(w, now), 'coins': w['coins'], 'belongings': sorted(w['things']),
                    'ways': {n: {'minutes': m, 'fare_from_home': f} for n, (m, f) in WAYS.items()},
                    'town': TOWN, 'jobs': {n: {'minutes': m, 'pay': p} for n, (m, p) in JOBS.items()},
                    'shoes': SHOES, 'new_clothes': {'outfit': CLOTHES_PRICES['torso'], 'accessory': CLOTHES_PRICES['accessory']},
                    'last_coins': [{'coins': x['coins'], 'for': x['why']} for x in w['ledger'][-8:]]}
        return self._world(look, save)

    def world_go(self, to, way):
        def go(w, now):
            fare, minutes = set_off(w, now, to, way)
            paid = 'You paid %d coins (the way back is included) and have %d left.' % (fare, w['coins']) if fare else 'Nothing to pay.'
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
            return 'You are %s. %d coins when it ends (%d minutes).' % (self._world_where(w, now), pay, minutes)
        return self._world(go)

    def world_buy(self, item):
        def go(w, now):
            if buy_shoes(w, now, item) == 'owned':
                return 'You already have %s: nothing paid.' % item
            return 'You bought %s and have %d coins left.' % (item, w['coins'])
        return self._world(go)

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
            return '' if not w.get('trip') and not w.get('shift') and w['place'] == 'home' else AWAY_TEXT % self._world_where(w, now)
        try:
            return self._world(line, save=False)
        except Exception as e:     # a game must never stop her prompt
            self.log('persona %s: world line left out (%s)' % (KEY, type(e).__name__))
            return ''

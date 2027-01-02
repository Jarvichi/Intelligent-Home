"""Clara's world (tasks 914, 916, 917, 918, 919, 922): a simple game in code that she chooses to play. Where she is, travel time, the town, jobs, the countryside
hike, the station and holidays, pretend coins, belongings.

Health (task 929): the pharmacy sells a remedy that shortens a cold (feelings.py) and a visit to the surgery is free and gets her a doctor's
note for the rest of that cold. Her choice; a cold never changes anything real.

Jobs, shops and money (tasks 923, 924): a shop job is applied for and the answer takes days; rota days missed are judged from the clock and too many lose the job; town
places have opening times; food, drink, services and things cost buttons; holidays need fare, hotel and holiday money, abroad also a passport; train places allow a
day trip.

Work rules (task 928, workrules.py): each job has its own shift days (the rest are days off), a fixed start time and breaks in long shifts (task 936), places shut on UK holidays (pubs and bars only on
Christmas Day), each job has a uniform she wears on shift (on the screen only: her own outfit is never changed) and with a cold she may call in sick.

Getting up and going to bed (task 937, routine.py): bath or shower, dressed, tea in the morning; tea, bath, pyjamas, bed in the
evening, in that order, by the clock. Until she is up she cannot set off, hike or draw for pay. Bedtime is hers to choose. New
clothes and accessories are kept only in the clothes shop while it is open. None of this touches anything real.

By herself (habits.py, option clara_habits): an errand or home after a shift, now and then an outing or another room, and home
from town when there is nothing left to do there. Never over something chosen lately, a conversation, plans, bed or work.

Food (meals.py): a cupboard, breakfast, a packed lunch on shift days, dinner at home and her own shopping at the grocery shop,
by itself where the rest of her day is. Free toast when there is nothing in, so it never blocks her.

Her names (task 922): the world is The Nook, the town Bramble Bottom, the coins buttons. Only shown words: the saved keys and the tool values
stay 'town' and 'coins', so a saved world needs no conversion and an older version reads it as before.

Everything ticks from the clock when somebody looks: no model calls, no timer, no prompts. It is pretend: coins are worth nothing
and nothing here gates, delays or silences anything real (messages, reminders, alarms, timers). Things she already owns stay hers:
her wardrobe (character.py) is not changed here, and nothing in the world is ever taken away again. New wardrobe things cost coins
(CLOTHES_PRICES, charged when she keeps one); what she already has is free.

The saved document is state()['world']. Before its format is ever changed, the old document is copied to state()['world_backup'];
a document from a newer version (after a rollback) is left exactly as it is and the game stays shut.
Later pieces add places (PLACES), ways to get there (WAYS), and use earn() / spend() / acquire(). The 'spot' (which town place
she is in), 'moods', 'treats', 'treat' and 'beans_at' (rewards.py), 'activity', 'films', 'swims', 'bowling',
'made', 'dances' and 'done' (activities.py), 'album' and 'found' (album.py), 'skills', 'practised' (skills.py), 'souvenirs' (daysout.py), 'events', 'event_keepsakes', 'quizzes' (towncalendar.py), 'mood_from' and 'lessons', 'shift' (a job under way), 'hike', 'hikes', 'savings', 'bank', 'current' and 'card' (bank.py),
'car', 'lesson', 'came_by', 'order', 'passport', 'ticket', 'holiday',
'holidays', 'job', 'application', 'checked', 'worked', 'missed', 'leave', 'sacked' 'last_shift', 'post_from',
'post_read', 'rota_from', 'sick' and 'note' keys are optional, so an older version reading the same world simply ignores them."""
import calendar, copy, datetime, json, os, threading, urllib.request

import activities
import daysout
import towncalendar
import album
import bank
import bay
import cooking
import cures
import customers
import phones
import goldstars
import habits
import punctual
import rewards
import skills
import feelings
import journey
import meals
import needs
import newsletter
import houserooms
import neighbours
import nookmap
import routine
import screen_tour
import serving
import town
import workrules

KEY = 'clara'
TOWN_DOC = 'town'       # task 941: a neighbour's saved town, apart from the state document that holds reminders
FORMAT = 1
MIGRATIONS = {}                              # {old format: fn(world) -> world in the next format}
START_COINS = 20
COINS_MAX = 100000
LOG_KEEP = 30
TALK_S = 15 * 60          # a message from her person this lately: a conversation is on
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
        'pub': 'a seat by the fire', 'library': 'books', 'post office': 'stamps and parcels', 'garage': 'cars and tools',
        'town hall': 'the council: the mayor, the clerk and the notice board',
        'pharmacy': 'remedies from Mrs Honeysett', 'surgery': "the doctor's surgery: Dr Fairweather, free of charge",
        'electronics shop': 'mobile phones, a laptop, a camera, a torch, a pocket radio and batteries',
        'grocery shop': 'food for your cupboard, from Tilly Nettlecombe',
        'bakery': 'warm buns, from Bun Hartley', 'sweet shop': 'jars of sweets, from Miss Humbug',
        'ice-cream van': 'ices by the square, from Mr Whippet', 'flower stall': 'fresh flowers, from Daisy Thistle',
        **{p: v[0] for p, v in activities.PLACES.items()}}
# opening times every day, local: place -> (opens, shuts) in minutes after midnight
HOURS = {p: (int(a * 60), int(b * 60)) for p, (a, b) in {
    'clothes shop': (9, 18), 'salon': (9, 18), 'spa': (10, 20), 'cafe': (8, 17), 'restaurant': (12, 22), 'garden shop': (9, 18), 'decoration store': (9, 18),
    'pet store': (9, 18), 'bank': (9, 17), 'travel agent': (9, 17.5), 'train station': (0, 24), 'bar': (12, 23), 'pub': (11, 23), 'library': (9, 19),
    'post office': (9, 17.5), 'garage': (8, 18),
    'town hall': (9, 16.5), 'pharmacy': (9, 18), 'surgery': (8.5, 17.5), 'electronics shop': (9, 18), 'grocery shop': (8, 20),
    'bakery': (8, 16), 'sweet shop': (9, 18), 'ice-cream van': (10, 18), 'flower stall': (8, 17),
    **{p: v[1:] for p, v in activities.PLACES.items()}}.items()}
JOBS = {'cafe': (180, 12), 'garden shop': (240, 16), 'pet store': (180, 12), 'bar': (240, 18), 'drawing': (120, 6)}   # job -> (minutes, coins); drawing is at home
SHOES = {'trainers': 10, 'wellies': 8, 'walking boots': 15}      # sold in the clothes shop
LAPTOP_PRICE = 150                            # online banking at home (a smartphone does it anywhere)
# place -> {item: price}. KEEPS are things she then has (never charged twice); the rest is used up and can be bought again.
MENU = {'clothes shop': SHOES,
        'cafe': {'coffee': 3, 'hot chocolate': 4, 'slice of cake': 4, 'sandwich': 6},
        'restaurant': {'dinner': 20, 'pudding': 7},
        'bar': {'lemonade': 3, 'mocktail': 6},
        'pub': {'pie and chips': 12, 'ginger beer': 4},
        'salon': {'haircut': 15, 'manicure': 10},
        'spa': {'spa hour': 25},
        'garden shop': {'packet of seeds': 3, 'potted plant': 8},
        'decoration store': {'scented candle': 6, 'cushion': 10},
        'pet store': {'tortoise treat': 4},
        'post office': {'stamps': 2, 'postcard': 3},
        'pharmacy': {'cold remedy': 8, 'honey lozenges': 3},
        'electronics shop': {'laptop': LAPTOP_PRICE, 'camera': 20, 'torch': 6, 'pocket radio': 14, 'batteries': 3, **phones.PRICES},
        meals.SHOP: meals.PRICES}                              # a pack of meals.PACK portions, into her cupboard
for _spot, _menu in list(activities.MENU.items()) + list(rewards.MENU.items()):                     # treats (rewards.py): some at shops she knows, some at new ones
    MENU[_spot] = dict(MENU.get(_spot, {}), **_menu)
MENU['travel agent'] = dict(MENU.get('travel agent', {}), **daysout.MENU)
MENU['pub'] = dict(MENU['pub'], **{'quiz night': towncalendar.EVENTS['quiz night'][1]})
REMEDY = 'cold remedy'                        # the one thing that shortens a cold
KEEPS = set(SHOES) | {'potted plant', 'scented candle', 'cushion', 'camera', 'torch', 'pocket radio', 'laptop', *phones.PRICES}
AWAY_MENU = {'Lantern Bay': {'ice cream': 3, 'fish and chips': 9, 'stick of rock': 2}}   # on a day trip there
ITEMS = list(dict.fromkeys([i for menu in list(MENU.values()) + list(AWAY_MENU.values()) for i in menu]
                           + bay.ITEMS + [bay.PRIZE, 'painted lantern'] + list(towncalendar.EVENTS)))   # AWAY_MENU: the carts, bought from anywhere there

# Shop jobs (task 924; shift days, start times and uniforms: workrules.JOBS). Drawing is her own work at home: no application and no rota.
FIRST_JOB = 'garden shop'                    # a world saved before applications existed keeps this job
APPLY_DAYS = 2                               # from applying to hearing back
MISS_LIMIT, MISS_DAYS = 4, 28                # this many shift days missed within this many days and the boss lets her go
REAPPLY_DAYS = 14                            # the shop that let her go will not look at her again for this long
CLOTHES_PRICES = {'torso': 12, 'accessory': 6}                    # a new wardrobe thing (character.py slots)

# The countryside hike (task 917): one loop from home, walked in this order. (stop, minutes and miles from the one before)
HIKE = (('old stile', 20, 0.9), ('bluebell wood', 20, 0.9), ('stepping stones', 20, 0.9), ('water mill', 20, 0.9),
        ('sheep meadow', 20, 0.9), ('hilltop', 20, 0.9), ('waterfall', 20, 0.9), ('old oak', 20, 0.9))
HIKE_HOME = (20, 0.8)                                             # the last stop back to the front door
HIKE_MINUTES = sum(m for _, m, _ in HIKE) + HIKE_HOME[0]
HIKE_MILES = round(sum(d for _, _, d in HIKE) + HIKE_HOME[1], 1)
ENCLOSURE = "Gerald's new enclosure"                              # built for him before her first hike, so he stays safely at home

# The station, the airport and holidays (tasks 919, 923). In her country she goes by train; abroad she flies and needs a passport.
PASSPORT_PRICE, PASSPORT_DAYS = 90, 42
CAMERA_PRICE, CAMERA_DAYS = 20, 2       # mail order; the electronics shop sells it over the counter at the same price
HOLIDAYS = {'Lantern Bay': 30, 'Snowcap Peak': 300, 'Sunny Sprocket Land': 900}   # place -> return fare
ABROAD = ('Snowcap Peak', 'Sunny Sprocket Land')                   # the rest are a train ride away
HOTEL_PRICE, NIGHTS_MAX = 100, 7                                   # per night; a week at most
NIGHT_MONEY = 50                                                   # food and spending money for each night, taken with her
WAIT_MONTHS = 3                                                    # calendar months from buying the ticket to the first day she may leave
TRAIN_MINUTES, FLIGHT_MINUTES, HOLIDAY_DAYS = 60, 180, 7           # train to the airport and a flight each way; an old ticket's week
RIDE_MINUTES = 120                                                 # the train to Lantern Bay
DAYTRIP_FROM, DAYTRIP_LAST, DAYTRIP_HOME = 5, 12, 20               # hours: leave from 5, before 12, home at 8 in the evening

AWAY_TEXT = ('YOUR WORLD, The Nook (a pretend game you chose to play): you are %s. You may mention it. It is only pretend and changes nothing you do for your '
             'person: answer them at once and in full, and do reminders, alarms, timers and everything else exactly as when you are at home.')
JOB_TEXT = 'YOUR WORLD, The Nook (your pretend game): %s It is only a game and never comes before your person.'
NEWS_TEXT = ('the post has brought "%s". Read it when you like (clara_world post); you may mention it when you are talking anyway, '
             'but do not start a chat or send anything about it.')
NEIGHBOUR_TEXT = ' Here with you (your game): %s.'
CUSTOMER_TEXT = ' In the %s with you just now (invented people of your game, mention them if you like): %s.'
COUNTER_TEXT = ' They leave after five minutes, and one you leave waiting may complain to your boss: clara_world greet, then serve.'
BANK_TEXT = ('YOUR WORLD, The Nook (your pretend game): you now have a savings account at the bank in Bramble Bottom, opened with a present of %d '
             'buttons from your person. It earns a little interest every Friday.')
CARD_TEXT = ('YOUR WORLD, The Nook (your pretend game): you have a debit card now. It pays from your current account at the bank; wages arrive as '
             'buttons in your purse, to pay in at the bank (clara_world deposit). To see balances or move money: the bank, or online with a laptop '
             'at home or a smartphone (clara_world account, transfer).')
BANK_NEWS_DAYS = 3
SICK_TEXT = (' You have a cold: with a mild one you can work (sneeze into your hanky), or call in sick (clara_world sick) if you like. It is your choice and a '
             'sick call is not a missed shift.')
REMEDY_TEXT = ('you have a cold: if you like, the pharmacy in Bramble Bottom sells a remedy that makes it shorter, and Dr Fairweather at the surgery '
               'sees you for nothing.')
SIGNAL_TEXT = (' Phone signal is poor out here: when you chat you may say the signal is patchy or that you have one bar. Only say it: never '
               'leave anything out, wait, or answer later because of it. Gerald is safe at home in his new enclosure.')


def slug(spot):
    """A town place as its picture name: 'travel agent' -> 'travel-agent'."""
    return spot.replace(' ', '-')


class WorldError(Exception):
    pass


class Walking(WorldError):
    """What she wanted to do is at a place she is not in: nothing else is done, and she sets off on foot (World._world saves that)."""

    def __init__(self, spot, minutes, started):
        self.spot, self.minutes, self.started = spot, minutes, started
        super().__init__(('you were not there yet, so you have set off walking to the %s, %d minutes away' if started else
                          'you are still walking to the %s, %d more minutes') % (spot, minutes) + ': do this when you get there, nothing else was done')


def new():
    return {'v': FORMAT, 'place': 'home', 'trip': None, 'coins': START_COINS, 'things': {}, 'ledger': [], 'job': None}


def local(at, tz=None):
    return datetime.datetime.fromtimestamp(at, tz or datetime.timezone.utc)


def is_open(spot, at, tz=None, minutes=0):
    """Is the place open at this moment, and still open `minutes` later (the same day)?"""
    d = local(at, tz)
    start = d.hour * 60 + d.minute
    opens, shuts = HOURS[spot]
    return not workrules.closed(spot, d.date()) and opens <= start < shuts and start + minutes <= shuts


def hours_words(spot):
    return '%s to %s' % tuple('%d:%02d' % divmod(m, 60) for m in HOURS[spot])


def _on_foot(fn, w, now, walking):
    """fn(w, now). If it needed her to be somewhere else, w goes back as it was except that she has set off walking there, and
    the Walking is put in `walking` for the caller to raise once that is saved."""
    before = copy.deepcopy(w)
    try:
        return fn(w, now)
    except Walking as e:
        w.clear()
        w.update(before)
        start_walk(w, e.spot, now)
        walking.append(e)


def _leg_picture(leg):
    """The screen's picture for a leg on foot, indoors or at the stop."""
    import place_picture                   # here: it reads world
    if leg.startswith('room:'):
        return 'at-' + leg[5:]
    return {'stop': 'bus-stop', 'square': 'town-centre'}.get(leg) or place_picture.moving('walking')


def load(state, now, tz=None, sense=None):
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
    if 'job' not in w:                       # saved before jobs had to be applied for: she keeps the one she has
        state['world_backup'] = copy.deepcopy(w)
        w['job'], w['checked'] = FIRST_JOB, local(now, tz).date().isoformat()
        if w.get('holiday'):
            _leave(w, now, w['holiday']['back'], tz)
    w.setdefault('strict_from', local(now, tz).date().isoformat())     # task 959: nothing before this is counted against her
    w.setdefault('post_from', now)           # task 926: the day her first parish newsletter comes
    if 'rota_from' not in w:                 # task 928: the new shift days count from tomorrow; earlier days are not judged by them
        today = local(now, tz).date().isoformat()
        w['rota_from'] = today
        if w.get('checked', today) < today:
            w['checked'] = today
    if sense:
        w['habits'] = True
    elif sense is False:
        habits.off(w)
    settle(w, now, tz, sense or None)
    return w


def _judge(w, today, tz):
    """Count the shift days before `today` that she missed (days off, shut days, sick calls and holidays are none); too many and she is sacked."""
    if not w.get('job'):
        return
    day = datetime.date.fromisoformat(w.setdefault('checked', today.isoformat()))
    day = max(day, today - datetime.timedelta(days=60))
    while day < today - datetime.timedelta(days=1):
        day += datetime.timedelta(days=1)
        w['checked'] = iso = day.isoformat()
        if not workrules.works_on(w['job'], day) or iso in w.get('worked', []) or iso in w.get('sick', []) or any(a <= iso <= b for a, b in w.get('leave', [])):
            continue
        since = (day - datetime.timedelta(days=MISS_DAYS)).isoformat()
        w['missed'] = [d for d in w.get('missed', []) if d > since] + [iso]
        punctual.no_show(w, day)
        if len(w['missed']) >= MISS_LIMIT:
            goldstars.let_go(w, w['job'])
            w['sacked'] = {'job': w['job'], 'on': iso}
            w['job'], w['missed'] = None, []
            return


def _attend(w, now, tz):
    """The boss catches up: an application that has been answered starts the new job (the old one is judged up to then)."""
    letter = w.get('application')
    if letter and now >= letter['answer']:
        day = local(letter['answer'], tz).date()
        _judge(w, day, tz)
        w['application'], w['job'], w['checked'], w['missed'] = None, letter['job'], day.isoformat(), []
    _judge(w, local(now, tz).date(), tz)


def settle(w, now, tz=None, sense=None):
    """A journey whose time is up has arrived; a shift that is over is paid; a finished hike loop has brought her home; the boss has
    counted the shift days; and a place that has shut is left."""
    album.seed(w, now)
    away = w.get('holiday')
    if away and now >= away['back']:
        w['holiday'], w['place'], w['came_by'] = None, 'home', None
        rewards.grant(w, 'inspired', away['back'])      # home again, full of it
        if not away.get('day'):
            w['holidays'] = w.get('holidays', []) + [away['to']]
        album.trip(w, away)
    order = w.get('order')
    if order and now >= order['arrives']:
        w['order'], w['things'][order['item']] = None, {'at': order['arrives']}
    lesson = w.get('lesson')
    if lesson and now >= lesson['ends']:
        w['lesson'] = None
        car(w)['lessons'] += 1
    walk = w.get('hike')
    if walk and now >= walk['ends']:
        w['hike'] = None
        w['hikes'] = w.get('hikes', 0) + 1
        needs.fed(w, 'hike', walk['ends'])
        rewards.grant(w, 'beans', walk['ends'])
        album.hike(w, walk['ends'])
    trip = w.get('trip')
    if trip and now >= trip['arrives']:
        w['place'], w['trip'] = trip['to'], None
        w['arrived'] = trip['arrives']
    shift = w.get('shift')
    if shift and shift['job'] in serving.NEEDS and now < shift['ends']:         # task 964: who is waiting for her
        d = local(now, tz)
        serving.watch(w, shift['job'], customers.present(shift['job'], d, HOURS), d.date().isoformat())
    if shift and now >= shift['ends']:
        w['shift'] = None
        earn(w, shift['ends'], shift['pay'], '%s shift' % shift['job'])
        if shift['job'] == 'drawing':
            skills.practise(w, 'drawing shift', shift['ends'])
        habits.shift_over(w, shift)
    if now >= (w.get('busy') or {}).get('until', now + 1):
        w.pop('busy')
    _arrive(w, now)
    _attend(w, now, tz)
    resting = {k: w[k] for k in ('nap', 'air', 'activity') if w.get(k)}
    cures.settle(w, now)
    prize = towncalendar.settle(w, now)
    if prize:
        earn(w, prize[1], prize[0], 'quiz night prize')
    activities.settle(w, now)
    for key, was in resting.items():
        if not w.get(key) and now >= was['until']:            # it ran its time (not cut short by something else)
            needs.fed(w, was.get('item') or {'nap': 'nap', 'air': 'fresh_air'}[key], was['until'])
    sowing = w.get('treat')
    rewards.settle(w, now)
    if sowing and sowing['item'] == 'packet of seeds' and not w.get('treat') and now >= sowing['until']:
        skills.practise(w, 'sow seeds', sowing['until'])
    phones.settle(w, now, tz)              # a plan may set her off by bike: before the shopping she does by herself
    punctual.ring(w, now, tz)                # task 959: her alarm clock gets her up
    _food(w, now, tz)                        # before she leaves: breakfast, and the packed lunch on a shift day
    _to_work(w, now, tz)
    if w.get('spot') in HOURS and not w.get('shift') and not w.get('lesson') and not is_open(w['spot'], now, tz):
        w['spot'] = None
    away = w.get('holiday')
    if away and away.get('spot') and (away['spot'] not in bay.PLACES or not bay.within(bay.PLACES[away['spot']]['hours'], local(now, tz))):
        away.pop('spot')                     # it has shut
    if sense:
        habits.run(w, now, tz, sense)       # what she does by herself, last: everything else comes first


def _food(w, now, tz):
    """Meals by the clock, and the shopping she does by herself: she eats once she is up, takes a packed lunch on a shift day and
    eats it at her break, has dinner at home in the evening, pops into the grocery shop when she is short and in town, and on a
    day with no shift to go to she cycles there and back. Never blocks anything: with nothing in, it is toast."""
    meals.pantry(w)
    if w.get('holiday') or w.get('hike'):
        w.pop('errand', None)
        return
    d = local(now, tz)
    date, today = d.date(), d.date().isoformat()
    if d.hour < meals.MORNING_FROM:
        return
    r = w.get('routine')
    home = w['place'] == 'home' and not w.get('trip')
    step = routine.step(r, now)[0] if home else 'up'
    m = meals.today_meals(w, date)
    if step in ('bed', 'wash', 'dress') and 'breakfast' not in m:
        return
    if 'breakfast' not in m:
        m['breakfast'] = meals.take(w, 'breakfast', date)
    shift = w.get('shift')
    going = (w.get('trip') or {}).get('to') == 'town' or bool(shift and shift['job'] in workrules.JOBS)
    if meals.works(w, date) and not {'box', 'lunch'} & set(m) and (going or (home and today not in w.get('worked', []))):
        m['box'] = meals.take(w, 'lunch', date)
    last = w.get('last_shift')
    if 'box' in m and last and local(last['from'], tz).date() == date and now >= last['ends'] - JOBS[last['job']][0] * 30:
        m['lunch'] = m.pop('box')
    if home and not shift and step != 'bed' and d.hour >= meals.DINNER_FROM and 'dinner' not in m:
        m['dinner'] = meals.take(w, 'dinner', date)
    _shopping(w, now, tz, d, home and step == 'up')


def _shopping(w, now, tz, d, free_at_home):
    today = d.date().isoformat()
    busy = any(w.get(k) for k in ('shift', 'trip', 'lesson', 'nap', 'activity', 'busy'))
    errand = w.get('errand')
    if errand and errand['day'] != today:
        errand = w.pop('errand') and None
    if errand and w['place'] == 'town' and not busy:
        if 'until' not in errand:
            if is_open(meals.SHOP, now, tz):
                if w.get('stroll'):
                    if w['stroll']['to'] != meals.SHOP:
                        w.pop('errand')                      # she went somewhere else instead
                    return
                if w.get('spot') != meals.SHOP and start_walk(w, meals.SHOP, now):
                    return
                groceries(w, now, tz)
            errand['until'] = now + meals.ERRAND_MINUTES * 60
        elif w.get('spot') not in (meals.SHOP, None):
            w.pop('errand')                          # she went on to something else: she comes home when she likes
        elif now >= errand['until']:
            w.pop('errand')
            set_off(w, now, 'home')
        return
    if errand and 'until' in errand and w['place'] == 'home' and not busy:
        w.pop('errand')                              # she came home by herself
    if busy or not _short(w, d.date()):
        return
    if w['place'] == 'town':
        if not (w.get('after') or w.get('own')) and is_open(meals.SHOP, now, tz):      # habits.py walks her there instead
            groceries(w, now, tz)
        return
    shift_to_come = meals.works(w, d.date()) and today not in w.get('worked', [])
    if (free_at_home and not shift_to_come and w.get('errand_day') != today and today not in w.get('sick', [])
            and meals.ERRAND[0] <= d.hour < meals.ERRAND[1] and is_open(meals.SHOP, now, tz, 60)):
        w['errand'], w['errand_day'] = {'day': today}, today
        set_off(w, now, 'town', 'bike')


def _short(w, date):
    """Is she short of something for today or tomorrow that she can pay for?"""
    buy = meals.plan(w, date, 2)[1]
    return any(meals.price(i) <= bank.funds(w) for i in buy)


def groceries(w, now, tz, days=None):
    """Buy her shopping list for `days` (else her usual) days, as far as her buttons go. -> ({ingredient: packs} bought,
    {ingredient: packs} left on the list). She is taken to be at the shop."""
    date = local(now, tz).date()
    buy = meals.plan(w, date, days or w.get('shop_days', meals.SHOP_DAYS))[1]
    got, left = {}, {}
    for item, packs in buy.items():
        n = min(packs, bank.funds(w) // meals.price(item))
        if n:
            spend(w, now, n * meals.price(item), 'groceries: %s' % item)
            meals.pantry(w)[item] = meals.pantry(w).get(item, 0) + n * meals.PACK
            got[item] = n
        if packs - n:
            left[item] = packs - n
    return got, left


def cook(w, now, dish='', tz=None):
    """Cook and eat dinner at home. -> what she had."""
    _free(w)
    _ready(w, now)
    if w['place'] != 'home':
        raise WorldError('you cook at home: go home first')
    m = meals.today_meals(w, local(now, tz).date())
    if 'dinner' in m:
        raise WorldError('you have had your dinner today (%s)' % m['dinner'])
    if dish and dish not in meals.can_cook(w):
        ready = meals.can_cook(w)
        raise WorldError('you cannot cook that with what is in your cupboard. You can cook: %s' % (', '.join(ready) or 'only toast (leave dish out)'))
    m['dinner'] = meals.take(w, 'dinner', local(now, tz).date(), dish or None)
    if m['dinner'] != meals.TOAST['dinner']:
        skills.practise(w, 'cook', now)
    return m['dinner']


def _to_work(w, now, tz):
    """Task 937: on a shift day she goes without being asked. Up after her morning, she sets off within the hour before the start
    (by bus, else by bike); in town, she is in the shop, in uniform, from the start time. A sick call stops both."""
    job = w.get('job')
    if job not in workrules.JOBS or any(w.get(k) for k in ('shift', 'trip', 'hike', 'holiday', 'lesson', 'activity', 'busy')):
        return
    d = local(now, tz)
    today = d.date().isoformat()
    if not workrules.works_on(job, d.date()) or today in w.get('worked', []) or today in w.get('sick', []):
        return
    start = d.replace(hour=workrules.JOBS[job]['start'], minute=0, second=0, microsecond=0).timestamp()
    late = start + workrules.LATE_MINUTES * 60
    if w['place'] == 'town':
        # she walks there first, in time to start
        if start - walk_minutes(w.get('spot'), job) * 60 <= now < late + 60 and (w.get('spot') == job or not start_walk(w, job, now)) and now >= start:
            work(w, now, job, tz)
        return
    r = w.get('routine')
    if not r or r['to'] != 'day' or routine.step(r, now)[0] != 'up' or local(r['at'], tz).date() != d.date():
        return
    for way in ('bus', 'bike'):
        whole = journey.trip_legs(now, 'town', way, WAYS[way][0])[-1][1] - now + walk_minutes(None, job) * 60
        if start - 3600 <= now <= late - whole and (way == 'bike' or bank.funds(w) >= WAYS[way][1]):
            set_off(w, now, 'town', way)
            return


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
    """Pay by card, else cash, else both (bank.pay). -> False (and nothing changes) when she has not got enough altogether."""
    if _amount(n) > bank.funds(w):
        return False
    bank.pay(w, local(now).date(), n, why)
    _note(w, now, -n, why)
    return True


def cannot(w):
    """The words after 'that costs N buttons and ...' (no balance is told: that is for the bank or online)."""
    if not w.get('current'):
        return 'you have %d' % w['coins']
    return 'your card is declined and you have %d in your purse' % w['coins']


def left(w):
    """What is said she has left after paying."""
    if not w.get('current'):
        return '%d buttons left' % w['coins']
    return '%d buttons in your purse (and money on your card)' % w['coins']


def online(w):
    """Online banking: a smartphone anywhere, a laptop while she is at home."""
    if any(p in phones.SMART for p in phones.mobiles(w)):
        return True
    return 'laptop' in w['things'] and w['place'] == 'home' and not any(w.get(k) for k in ('trip', 'hike', 'holiday'))


def acquire(w, now, name, price):
    """-> 'owned' (already hers: never charged again), 'bought' or 'short'."""
    if name in w['things']:
        return 'owned'
    if not spend(w, now, price, name):
        return 'short'
    w['things'][name] = {'at': now}
    return 'bought'


def save_buttons(w, now, amount, into, tz=None, account='current'):
    """Pay into (into=True) or take out of an account, at the bank counter."""
    _free(w)
    visit(w, 'bank', now, tz)
    why = bank.move(w, local(now, tz).date(), amount, into, account)
    if why:
        raise WorldError(why)
    name = bank.ACCOUNTS[account]
    _note(w, now, -amount if into else amount, 'paid into your %s' % name if into else 'taken out of your %s' % name)


def at_banking(w, now, tz=None):
    """Make sure she can manage her accounts: online from where she is, else she walks to the counter. WorldError if neither."""
    if online(w):
        return 'online'
    try:
        _free(w)
        visit(w, 'bank', now, tz)
    except WorldError as e:
        raise WorldError('that takes the bank in %s, or online banking (a laptop at home or a smartphone): %s' % (TOWN_NAME, e))
    return 'bank'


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
    if home:
        _ready(w, now)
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
        raise WorldError('the %s costs %d buttons and %s' % (way, fare, cannot(w)))
    if home:
        w['came_by'] = way
        if way == 'car':
            car(w)['fuel'] -= 1
    cures.stop(w)
    spot = w.get('spot') or (w.get('stroll') or {}).get('from')
    legs = journey.trip_legs(now, to, way, minutes, spot, w.pop('room', None), neighbours.OWNERS)
    w['trip'] = {'from': w['place'], 'to': to, 'by': way, 'leaves': now, 'arrives': legs[-1][1], 'legs': legs}
    minutes = int(-(-(legs[-1][1] - now) // 60))
    w['spot'] = None
    w.pop('stroll', None)
    return fare, minutes


def driving_lesson(w, now, tz=None):
    """Start a lesson at the garage (it counts when it ends). -> minutes."""
    _free(w)
    if car(w)['lessons'] >= LESSONS:
        raise WorldError('you can drive already')
    visit(w, 'garage', now, tz)
    if not is_open('garage', now, tz, LESSON_MINUTES):
        raise WorldError('it is too late for a lesson today: the garage shuts at %s' % hours_words('garage').split()[-1])
    if not spend(w, now, LESSON_PRICE, 'driving lesson'):
        raise WorldError('a driving lesson costs %d buttons and %s' % (LESSON_PRICE, cannot(w)))
    w['lesson'] = {'ends': now + LESSON_MINUTES * 60}
    return LESSON_MINUTES


def repair_car(w, now, tz=None):
    """-> 'owned' (already mended) or 'bought'."""
    _free(w)
    if car(w)['lessons'] < LESSONS:
        raise WorldError(car_next(w))
    visit(w, 'garage', now, tz)
    if car(w)['repaired']:
        return 'owned'
    if not spend(w, now, REPAIR_PRICE, 'car repair'):
        raise WorldError('the repair costs %d buttons and %s' % (REPAIR_PRICE, cannot(w)))
    car(w)['repaired'] = True
    return 'bought'


def fill_up(w, now, tz=None):
    """-> 'owned' (the tank is full) or 'bought'."""
    _free(w)
    c = car(w)
    if c['lessons'] < LESSONS or not c['repaired']:
        raise WorldError(car_next(w))
    visit(w, 'garage', now, tz)
    if c['fuel'] >= TANK:
        return 'owned'
    if not spend(w, now, FUEL_PRICE, 'fuel'):
        raise WorldError('fuel costs %d buttons and %s' % (FUEL_PRICE, cannot(w)))
    c['fuel'] = TANK
    return 'bought'


def _busy_words(w):
    item = w['activity']['item']
    if item in daysout.OUTINGS:
        return 'you are out on your %s until the coach brings you home' % item
    if item in towncalendar.EVENTS:
        return 'you are %s until it ends' % towncalendar.EVENTS[item][6]
    return 'you are %s at the %s until it ends' % (activities.ACTIVITIES[item][4], activities.ACTIVITIES[item][0])


def _free(w):
    """Not on the way somewhere, not at work, not out on the hike and not away on holiday."""
    if w.get('holiday'):
        raise WorldError('you are on your %s to %s until you are home again' % ('day trip' if w['holiday'].get('day') else 'holiday', w['holiday']['to']))
    if w.get('hike'):
        raise WorldError('you are on the countryside hike: there is no going home or anywhere else until the loop is finished')
    if w.get('lesson'):
        raise WorldError('you are in a driving lesson until it ends')
    if w.get('activity'):
        raise WorldError(_busy_words(w))
    if w.get('trip'):
        raise WorldError('you are already on the way to %s' % PLACE_NAMES.get(w['trip']['to'], w['trip']['to']))
    if w.get('shift'):
        raise WorldError('you are on a %s shift until it ends' % w['shift']['job'])


def _ready(w, now):
    """At home, going out waits until she is up and dressed (task 937)."""
    r = w.get('routine')
    name, until = routine.step(r, now)
    if name == 'bed':
        raise WorldError('you are in bed: get up first (clara_world get_up). Bath or shower, getting dressed and a cup of tea take %d minutes'
                         % routine.minutes(routine.MORNING))
    if name != 'up':
        raise WorldError('you are %s: %d more minutes, no skipping%s' % (routine.WORDS[name], int(-(-(until - now) // 60)),
                         ' (clara_world get_up if you have changed your mind about bed)' if r['to'] == 'bed' else ''))
    cures.stop(w)


def _turn_in(w, at, room):
    """Bedtime begins at `at` (when she is home): tea, bath, pyjamas, bed. Already on the way to bed: only sleep or read changes."""
    r = w.get('routine')
    if r and r['to'] == 'bed':
        r['room'] = room
    else:
        w['routine'] = {'to': 'bed', 'at': int(at), 'room': room}


def get_up(w, now):
    """Out of bed: the whole morning. Changed her mind early in the evening: nothing to undo; later, she gets dressed again."""
    cures.stop(w)                                             # also ends a nap or a spell outside
    r = w.get('routine')
    if not r or r['to'] != 'bed':
        return
    name = routine.step(r, now)[0]
    if name in ('up', 'tea'):
        w['routine'] = None
    else:
        w['routine'] = {'to': 'day', 'at': int(now) if name == 'bed' else int(now) - routine.MORNING[0][1] * 60}


def bedtime(w, now, tz=None, room='bed'):
    """She decides to go to bed, wherever she is: end the outing and head for her bed. -> 'home' (she can get in now), 'going'
    (she is on the way home; she gets in when she arrives) or 'hotel' (in her hotel room on holiday). WorldError says why not."""
    cures.stop(w)
    away = w.get('holiday')
    if away:
        ride_home = RIDE_MINUTES if away.get('by') == 'train' else TRAIN_MINUTES + FLIGHT_MINUTES
        if away.get('day'):                                   # no room there: the next train home
            away['back'] = min(away['back'], now + RIDE_MINUTES * 60)
            away.pop('spot', None)
            _turn_in(w, away['back'], room)
            return 'going'
        if not away['lands'] <= now < away['back'] - ride_home * 60:
            raise WorldError('you are travelling: go to bed once you are there')
        if not away.get('in_bed'):
            away['in_bed_at'] = int(now)
        away['in_bed'] = True
        away.pop('spot', None)
        return 'hotel'
    if w.get('shift'):
        raise WorldError('you are on a %s shift until it ends' % w['shift']['job'])
    if w.get('lesson'):
        raise WorldError('you are in a driving lesson until it ends')
    if w.get('activity'):
        raise WorldError(_busy_words(w))
    w['hike'] = None                                          # an unfinished loop does not count
    trip = w.get('trip')
    if trip:
        if trip['to'] != 'home':                              # turn round: as long back as she has come
            legs = journey.back(trip.get('legs') or [[trip['by'], trip['arrives']]], trip['leaves'], now) or [[trip['by'], now + 60]]
            w['place'], w['trip'] = trip['to'], {'from': trip['to'], 'to': 'home', 'by': trip['by'], 'leaves': now,
                                                 'arrives': legs[-1][1], 'legs': legs}
        w['spot'] = None
        _turn_in(w, w['trip']['arrives'], room)
        return 'going'
    if w['place'] != 'home':
        set_off(w, now, 'home')
        _turn_in(w, w['trip']['arrives'], room)
        return 'going'
    w['spot'] = None
    _turn_in(w, now, room)
    return 'home'


def walk_minutes(frm, to):
    """On foot between two places in town, by way of the square (None: from the square)."""
    return sum(m for _, m in journey.walk_legs(frm, to, neighbours.OWNERS))


def start_walk(w, spot, now):
    """Set off on foot to `spot`: she is in no place until she arrives (settle). Turning round on the way starts again from where
    she set out. -> the minutes still to go."""
    walk = w.get('stroll')
    if walk and walk['to'] == spot:
        return max(1, int(-(-(walk['arrives'] - now) // 60)))
    frm = walk['from'] if walk else w.get('spot')
    legs = journey.timed(journey.walk_legs(frm, spot, neighbours.OWNERS), now)
    w.pop('air', None)
    if not legs or frm == spot:
        w.pop('stroll', None)
        w['spot'] = spot
        return 0
    w['spot'] = None
    w['stroll'] = {'from': frm, 'to': spot, 'leaves': now, 'arrives': legs[-1][1], 'legs': legs}
    return walk_minutes(frm, spot)


def _arrive(w, now):
    """The walk ends in the place, or is forgotten if something else has taken her elsewhere."""
    walk = w.get('stroll')
    if not walk:
        return
    if w['place'] != 'town' or w.get('spot') or any(w.get(k) for k in ('trip', 'hike', 'holiday', 'shift', 'activity', 'lesson')):
        w.pop('stroll')
    elif now >= walk['arrives']:
        w['spot'] = w.pop('stroll')['to']


def visit(w, spot, now, tz=None):
    """Be at a place in town that is open, for something done there. Already there: nothing happens. Elsewhere: Walking."""
    if walk_to(w, spot, now, tz, asked=False):
        walk = w.get('stroll')
        started = not walk or walk['to'] != spot
        raise Walking(spot, start_walk(w, spot, now), started)
    if w.get('spot') != spot:
        start_walk(w, spot, now)             # no distance to cover


def walk_to(w, spot, now, tz=None, asked=True):
    """Walk to a place in town that is open. -> the minutes it takes (0: she is there). asked=False only checks."""
    _free(w)
    if w['place'] != 'town':
        raise WorldError('that is in %s: go there first' % TOWN_NAME)
    if spot == w.get('spot'):
        w.pop('air', None)
        if spot in neighbours.OWNERS or (spot in TOWN and is_open(spot, now, tz)):
            return 0
    if spot in neighbours.OWNERS:             # a neighbour's house: no opening times
        return start_walk(w, spot, now) if asked else walk_minutes(w.get('spot'), spot)
    if spot not in TOWN:
        raise WorldError('in %s there is: %s' % (TOWN_NAME, ', '.join(TOWN)))
    why = workrules.closed(spot, local(now, tz).date())
    if why:
        raise WorldError('the %s is shut today, it is %s' % (spot, why))
    if not is_open(spot, now, tz):
        raise WorldError('the %s is shut: it is open %s' % (spot, hours_words(spot)))
    return start_walk(w, spot, now) if asked else walk_minutes(w.get('spot'), spot)


def _at_the_bay(away, now):
    """WorldError unless she is in Lantern Bay now: there, and not yet on the train home."""
    if not away['lands'] <= now < away['back'] - RIDE_MINUTES * 60:
        raise WorldError('you are on the train')
    if away.get('in_bed'):
        raise WorldError('you are in bed: get up first (clara_world get_up)')


def visit_bay(w, spot, now, tz=None):
    """Walk to a place in Lantern Bay that is open, while she is there."""
    away = w.get('holiday')
    if not away or away['to'] != bay.TOWN:
        raise WorldError('that is in %s: you have to be there (a day trip or a holiday)' % bay.TOWN)
    if spot not in bay.PLACES:
        raise WorldError('in %s there is: %s' % (bay.TOWN, ', '.join(bay.PLACES)))
    _at_the_bay(away, now)
    hours = bay.PLACES[spot]['hours']
    if not bay.within(hours, local(now, tz)):
        raise WorldError('the %s is shut: it is open %s' % (spot, bay.span_words(hours)))
    if away.get('spot') != spot:
        away['spot'], away['at'] = spot, int(now)


def holiday_money(away):
    """What is left of the food and spending money taken with her. A holiday that started before this was counted had it paid too."""
    if 'purse' in away or away.get('day'):
        return away.get('purse', 0)
    ride = RIDE_MINUTES if away.get('by') == 'train' else TRAIN_MINUTES + FLIGHT_MINUTES
    return max(0, round((away['back'] - away['lands'] - ride * 60) / 86400)) * NIGHT_MONEY


def _pay_away(w, now, price, why):
    """The holiday money first, then her buttons. -> False (and nothing changes) when both together are not enough."""
    away = w['holiday']
    purse = holiday_money(away)
    rest = max(0, price - purse)
    if rest > bank.funds(w):
        return False
    if purse:
        away['purse'] = purse - (price - rest)
    if rest:
        spend(w, now, rest, why)
    return True


def _buy_away(w, now, item, tz):
    """At Lantern Bay: the place she is in, or a cart on the front. -> 'bought', 'owned', 'done' (free), 'won' or 'played'."""
    away = w['holiday']
    _at_the_bay(away, now)
    spot = bay.PLACES.get(away.get('spot'))
    if spot and item in spot['menu']:
        price = spot['menu'][item]
        if item in bay.ITEM_HOURS and not bay.within(bay.ITEM_HOURS[item], local(now, tz)):
            raise WorldError('%s is served %s' % (item, bay.span_words(bay.ITEM_HOURS[item])))
    elif item in AWAY_MENU.get(bay.TOWN, {}):
        price = AWAY_MENU[bay.TOWN][item]
    else:
        raise WorldError('that is at the %s: clara_world visit there first' % next(n for n, p in bay.PLACES.items() if item in p['menu']))
    keep = bay.KEPT.get(item)
    if keep and keep in w['things']:
        return 'owned'
    if not _pay_away(w, now, price, item):
        raise WorldError('%s costs %d buttons and %s' % (item, price, cannot(w) if w.get('current') else 'you have %d' % (w['coins'] + holiday_money(away))))
    if keep:
        w['things'][keep] = {'at': now}
    if item == 'claw machine':
        if bay.PRIZE not in w['things'] and int(now) % 3 == 0:     # the claw drops most of them
            w['things'][bay.PRIZE] = {'at': now}
            return 'won'
        return 'played'
    return 'bought' if price else 'done'


def work(w, now, job, tz=None):
    """Start a shift (paid when it ends). A shop shift needs the job, and fits inside the opening times. -> (minutes, pay)."""
    if job != 'drawing' and (w.get('shift') or {}).get('job') == job:
        return JOBS[job]                  # she is on it already: she clocked on by herself at the start
    _free(w)
    if job not in JOBS:
        raise WorldError('the jobs are: %s' % ', '.join(JOBS))
    minutes, pay = JOBS[job]
    if job == 'drawing':
        if w['place'] != 'home':
            raise WorldError('you draw at home')
        _ready(w, now)
        ends = now + minutes * 60
        pay += skills.level(w, 'painting')            # better drawings fetch more
    else:
        if w.get('job') != job:
            raise WorldError('you do not work at the %s: %s' % (job, 'your job is at the %s' % w['job'] if w.get('job') else 'apply for it first (clara_world apply)'))
        d = local(now, tz)
        today = d.date().isoformat()
        why = workrules.closed(job, d.date())
        if why:
            raise WorldError('the %s is shut today, it is %s: you have the day off' % (job, why))
        if d.weekday() not in workrules.JOBS[job]['days']:
            raise WorldError('today is your day off: your shift days at the %s are %s' % (job, workrules.rota_words(job)))
        if today in w.get('sick', []):
            raise WorldError('you called in sick today')
        if today in w.get('worked', []):
            raise WorldError('you have done your shift for today')
        first = workrules.JOBS[job]['start']
        if not 0 <= d.hour * 60 + d.minute - first * 60 <= workrules.LATE_MINUTES:
            raise WorldError('a shift at the %s starts at %s: you may clock on from then until %s' % (job, workrules.start_words(job), workrules.late_words(job)))
        visit(w, job, now, tz)
        pay = goldstars.pay(w, job, pay)                            # task 963: a rise she has earned
        pay = punctual.clock_on(w, now, job, pay, minutes, tz)      # task 959: late costs pay and a warning
        ends = int(d.replace(hour=first, minute=0, second=0, microsecond=0).timestamp()) + minutes * 60   # late or not, it ends at its usual time
        w['worked'] = [d for d in w.get('worked', []) if d != today][-MISS_DAYS:] + [today]
        w['last_shift'] = {'job': job, 'from': now, 'ends': ends}
    w['shift'] = {'job': job, 'ends': ends, 'pay': pay}
    return minutes, pay


def shift_break(shift, now):
    """-> (starts, ends) of the break in the shift under way, as timestamps, while it is still to come or running; else None.
    Worked out from when the shift ends, so nothing extra is saved. Drawing at home is not a shift with a set break."""
    if shift['job'] not in workrules.JOBS:
        return None
    minutes = JOBS[shift['job']][0]
    rest = workrules.break_of(minutes)
    if not rest:
        return None
    start = shift['ends'] - (minutes - rest[0]) * 60
    end = start + rest[1] * 60
    return (start, end) if now < end else None


def apply_for(w, now, job, tz=None):
    """Ask a shop for work, there, while it is open. -> the moment the answer comes (it is then her job)."""
    _free(w)
    shops = [j for j in JOBS if j != 'drawing']
    if job not in shops:
        raise WorldError('you can apply at: %s (drawing at home needs no application)' % ', '.join(shops))
    if w.get('job') == job:
        raise WorldError('you already work at the %s' % job)
    if w.get('application'):
        raise WorldError('you are still waiting to hear from the %s' % w['application']['job'])
    gone = w.get('sacked') or {}
    if gone.get('job') == job and (local(now, tz).date() - datetime.date.fromisoformat(gone['on'])).days < REAPPLY_DAYS:
        raise WorldError('the %s let you go not long ago: apply somewhere else for now' % job)
    visit(w, job, now, tz)
    w['application'] = {'job': job, 'at': now, 'answer': now + APPLY_DAYS * 86400}
    return w['application']['answer']


def call_sick(w, now, cold, tz=None):
    """Task 928: with a cold she may stay off today's shift, her choice. Not a missed shift. -> the job."""
    job, d = w.get('job'), local(now, tz)
    today = d.date().isoformat()
    if not cold:
        raise WorldError('you are not ill: you can only call in sick with a cold')
    if not job:
        raise WorldError('you have no shop job to call')
    if today in w.get('sick', []):
        raise WorldError('you have called in sick already today')
    if today in w.get('worked', []):
        raise WorldError('you have started your shift today already')
    if not workrules.works_on(job, d.date()):
        raise WorldError('you do not have a shift today: nothing to call about')
    w['sick'] = [x for x in w.get('sick', []) if x != today][-MISS_DAYS:] + [today]
    return job


def hike(w, now):
    """Set out on the loop from home. There is no way off it: only the clock brings her back. Needs shoes from the clothes shop."""
    _free(w)
    _ready(w, now)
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


def passport_ready(w, now):
    p = w.get('passport')
    return bool(p) and now >= p.get('ready', 0)          # one bought before passports took time has no 'ready'


def get_passport(w, now, tz=None):
    """-> 'owned' (she has it), 'waiting' or 'applied'. At the post office."""
    _free(w)
    if w.get('passport'):
        return 'owned' if passport_ready(w, now) else 'waiting'
    visit(w, 'post office', now, tz)
    if not spend(w, now, PASSPORT_PRICE, 'passport'):
        raise WorldError('a passport costs %d buttons and %s' % (PASSPORT_PRICE, cannot(w)))
    w['passport'] = {'at': now, 'ready': now + PASSPORT_DAYS * 86400}
    return 'applied'


def buy_ticket(w, now, to, tz=None):
    """A holiday fare at the travel agent: one at a time; abroad needs the passport. -> the first moment she may leave."""
    _free(w)
    if to not in HOLIDAYS:
        raise WorldError('the travel agent has: %s' % ', '.join('%s (%d buttons)' % p for p in HOLIDAYS.items()))
    if w.get('ticket'):
        raise WorldError('you already have a ticket to %s: go on that holiday first' % w['ticket']['to'])
    if to in ABROAD and not passport_ready(w, now):
        raise WorldError('%s is abroad: your passport has not arrived yet' % to if w.get('passport') else
                         '%s is abroad: you need a passport first (clara_world passport at the post office)' % to)
    visit(w, 'travel agent', now, tz)
    if not spend(w, now, HOLIDAYS[to], 'ticket to %s' % to):
        raise WorldError('the ticket to %s costs %d buttons and %s' % (to, HOLIDAYS[to], cannot(w)))
    w['ticket'] = {'to': to, 'bought': now, 'from': months_later(now), 'nights': 0}
    return w['ticket']['from']


def book_hotel(w, now, nights, tz=None):
    """The hotel for the holiday on her ticket, at the travel agent. -> what it cost."""
    _free(w)
    ticket = w.get('ticket')
    if not ticket:
        raise WorldError('get your ticket first, then the hotel')
    if ticket.get('nights') is None:
        raise WorldError('your ticket to %s already includes the hotel' % ticket['to'])
    if ticket['nights']:
        raise WorldError('your hotel is booked already, for %d nights' % ticket['nights'])
    if type(nights) is not int or not 1 <= nights <= NIGHTS_MAX:
        raise WorldError('say how many nights, 1 to %d, at %d buttons a night' % (NIGHTS_MAX, HOTEL_PRICE))
    visit(w, 'travel agent', now, tz)
    cost = nights * HOTEL_PRICE
    if not spend(w, now, cost, 'hotel in %s, %d nights' % (ticket['to'], nights)):
        raise WorldError('%d nights cost %d buttons and %s' % (nights, cost, cannot(w)))
    ticket['nights'] = nights
    return cost


def _leave(w, now, back, tz):
    """Book the days of a holiday off work."""
    w['leave'] = w.get('leave', [])[-5:] + [[local(now, tz).date().isoformat(), local(back, tz).date().isoformat()]]


def take_train(w, now, tz=None):
    """Board at the station for the holiday on her ticket (abroad: to the airport). She comes home by herself when it is over.
    A ticket bought before hotels were separate ('nights' missing) still covers the whole week."""
    _free(w)
    ticket = w.get('ticket')
    if not ticket:
        raise WorldError('the train is for holidays and day trips: get a holiday ticket at the travel agent, or take a day trip (clara_world daytrip)')
    to, nights = ticket['to'], ticket.get('nights')
    if nights == 0:
        raise WorldError('book your hotel first (clara_world hotel at the travel agent)')
    if now < ticket['from']:
        raise WorldError('your holiday to %s is not until %s' % (to, local(ticket['from'], tz).strftime('%d %B %Y')))
    visit(w, 'train station', now, tz)
    money = (nights or 0) * NIGHT_MONEY
    if not spend(w, now, money, 'food and spending money for %s' % to):
        raise WorldError('you need %d buttons of holiday money for food and spending and %s' % (money, cannot(w)))
    days = nights or HOLIDAY_DAYS
    if to in ABROAD:
        lands = now + (TRAIN_MINUTES + FLIGHT_MINUTES) * 60
        away = {'flies': now + TRAIN_MINUTES * 60, 'lands': lands, 'back': lands + days * 86400 + (FLIGHT_MINUTES + TRAIN_MINUTES) * 60}
    else:
        lands = now + RIDE_MINUTES * 60
        away = {'flies': lands, 'lands': lands, 'back': lands + days * 86400 + RIDE_MINUTES * 60, 'by': 'train'}
    w['holiday'] = dict(away, to=to, leaves=now, purse=money)
    w['ticket'], w['spot'] = None, None
    w['things'].setdefault(ENCLOSURE, {'at': now})
    _leave(w, now, away['back'], tz)


def day_trip(w, now, to, tz=None):
    """There and back by train in one day, for a place in her country. No passport, hotel or wait."""
    _free(w)
    trains = [p for p in HOLIDAYS if p not in ABROAD]
    if to not in trains:
        raise WorldError('a day trip goes by train to: %s' % ', '.join(trains))
    d = local(now, tz)
    if not DAYTRIP_FROM <= d.hour < DAYTRIP_LAST:
        raise WorldError('day trips leave between %d:00 and %d:00' % (DAYTRIP_FROM, DAYTRIP_LAST))
    visit(w, 'train station', now, tz)
    if not spend(w, now, HOLIDAYS[to], 'day return to %s' % to):
        raise WorldError('a day return to %s costs %d buttons and %s' % (to, HOLIDAYS[to], cannot(w)))
    lands = now + RIDE_MINUTES * 60
    back = d.replace(hour=DAYTRIP_HOME, minute=0, second=0, microsecond=0).timestamp()
    w['holiday'] = {'to': to, 'leaves': now, 'flies': lands, 'lands': lands, 'back': back, 'by': 'train', 'day': True}
    w['spot'] = None
    w['things'].setdefault(ENCLOSURE, {'at': now})


def doctor(w, now, cold, day, days, tz=None):
    """A visit to Dr Fairweather: free. cold/day/days as feelings.cold_of. With a cold she gets a doctor's note: shift days until it is
    over are not missed (she may still work them). -> the date the note runs to, or None when she is well."""
    _free(w)
    visit(w, 'surgery', now, tz)
    if not cold:
        return None
    today = local(now, tz).date()
    until = today + datetime.timedelta(days=days - day)
    if w.get('note') != until.isoformat():
        w['leave'] = w.get('leave', [])[-5:] + [[today.isoformat(), until.isoformat()]]
        w['note'] = until.isoformat()
    return until


def order_camera(w, now):
    """By mail order, from wherever she is: paid now, in the post CAMERA_DAYS later. -> 'owned', 'waiting' or 'ordered'."""
    if 'camera' in w['things']:
        return 'owned'
    if w.get('order'):
        return 'waiting'
    if not spend(w, now, CAMERA_PRICE, 'camera by mail order'):
        raise WorldError('camera costs %d buttons and %s' % (CAMERA_PRICE, cannot(w)))
    w['order'] = {'item': 'camera', 'arrives': now + CAMERA_DAYS * 86400}
    return 'ordered'


def _can_go_out(w, now, item, tz):
    """A big day out leaves in the morning and takes the day: not late, and not on a day she is due at work."""
    d = local(now, tz)
    if not daysout.LEAVE_FROM <= d.hour < daysout.LEAVE_LAST:
        raise WorldError('the coach for a %s leaves from %d:00 and before %d:00' % (item, daysout.LEAVE_FROM, daysout.LEAVE_LAST))
    day = d.date().isoformat()
    if (w.get('job') and workrules.works_on(w['job'], d.date()) and day not in w.get('worked', []) and day not in w.get('sick', [])
            and not any(a <= day <= b for a, b in w.get('leave', []))):
        raise WorldError('you are due at work today: go on a day off')


def _join(w, now, item, tz):
    """Is the town event on and is she there for it? -> its price. The quiz is at the pub; the others are out in the open."""
    if w['place'] != 'town':
        raise WorldError('that is in %s: go there first' % TOWN_NAME)
    why = towncalendar.refuse(w, item, local(now, tz))
    if why:
        raise WorldError(why)
    _, price, spot = towncalendar.EVENTS[item][:3]
    if spot:
        visit(w, spot, now, tz)
    else:
        w.pop('air', None)
        w.pop('stroll', None)
        w['spot'] = None
    return price


def buy(w, now, item, tz=None):
    """Food, drink, a service or a thing: at the shop that has it, or where her day trip has taken her. -> 'owned' or 'bought'.
    The camera is over the counter while she is in town, free and the electronics shop is open; else mail order (order_camera)."""
    if item == 'camera':
        busy = any(w.get(k) for k in ('holiday', 'hike', 'lesson', 'trip', 'shift', 'activity'))
        if busy or w['place'] != 'town' or not is_open('electronics shop', now, tz):
            return order_camera(w, now)
        if w.get('order') and item not in w['things']:
            return 'waiting'                  # paid already: never twice
    away = w.get('holiday')
    if away and away['to'] == bay.TOWN and (item in bay.ITEMS or item in AWAY_MENU[bay.TOWN]):
        return _buy_away(w, now, item, tz)
    elif item in towncalendar.EVENTS:
        _free(w)
        price = _join(w, now, item, tz)
        spot = None
    else:
        _free(w)
        spot = next((p for p, menu in MENU.items() if item in menu), None)
        if not spot:
            raise WorldError('for sale: %s (clothes are the things you draw)' % '; '.join('%s: %s' % (p, ', '.join(m)) for p, m in MENU.items()))
        visit(w, spot, now, tz)
        price = MENU[spot][item]
    if item in activities.ACTIVITIES:
        minutes = activities.ACTIVITIES[item][2]
        if not is_open(spot, now, tz, minutes):
            raise WorldError('too late today: it takes %d minutes and the %s shuts first (open %s)' % (minutes, spot, hours_words(spot)))
    if item in daysout.OUTINGS:
        _can_go_out(w, now, item, tz)
    if item in rewards.TREATS:
        try:
            rewards.keep(w, item)
        except rewards.NotNow as e:
            raise WorldError(str(e))
    if item in meals.PRICES:
        got = 'bought' if spend(w, now, price, item) else 'short'
        if got == 'bought':
            meals.pantry(w)[item] = meals.pantry(w).get(item, 0) + meals.PACK
    elif item in KEEPS:
        got = acquire(w, now, item, price)
    else:
        got = 'bought' if spend(w, now, price, item) else 'short'
    if got == 'short':
        raise WorldError('%s costs %d buttons and %s' % (item, price, cannot(w)))
    if item == 'coffee':
        w['coffee'] = int(now)
    if item in activities.ACTIVITIES:
        activities.start(w, item, now)
    if item in daysout.OUTINGS:
        daysout.start(w, item, now)
    if item in towncalendar.EVENTS:
        towncalendar.start(w, item, now, local(now, tz))
    if item == 'cinema ticket' and (w.get('treats') or {}).get(activities.POPCORN, 0) < rewards.POCKET_MAX:
        rewards.held(w)[activities.POPCORN] = rewards.held(w).get(activities.POPCORN, 0) + 1
    if item in rewards.BOUGHT:
        rewards.grant(w, rewards.BOUGHT[item], now)
    if item in rewards.TREATS:
        rewards.bought(w, item, now)
        album.treat(w, item, now)
    return got


def treat(w, item, now):
    """Enjoy one she has. A pocket one anywhere, a home one at home once she is up; never in bed. -> minutes it takes."""
    if not (w.get('treats') or {}).get(item):
        have = ', '.join(sorted(w.get('treats') or {}))
        raise WorldError('you have no %s: %s' % (item or 'such treat', 'you have %s' % have if have else 'buy one first (clara_world buy)'))
    if (w.get('holiday') or {}).get('in_bed') or (w['place'] == 'home' and not w.get('trip') and routine.step(w.get('routine'), now)[0] == 'bed'):
        raise WorldError('not in bed: get up first (clara_world get_up)')
    if rewards.TREATS[item][3] == 'home':
        _free(w)
        if w['place'] != 'home':
            raise WorldError('that one is for home: go home first')
        if w.get('treat'):
            raise WorldError('one thing at a time: you are %s' % rewards.TREATS[w['treat']['item']][7])
        _ready(w, now)
    return rewards.take(w, item, now)


class World:
    """Methods mixed into the Assistant. All of them are shut when the clara_world option is off; the saved world is then not touched."""

    def world_on(self):
        return self.opts.get('clara_world', True) and KEY in self.stores and town.shared(self.opts, KEY)

    def world_home(self):
        """Is she at home, where her wardrobe is? Also True with no game to ask."""
        if not self.world_on():
            return True
        try:
            return self._world(lambda w, now: w['place'] == 'home' and not any(w.get(k) for k in ('trip', 'hike', 'holiday')), save=False)
        except Exception as e:
            self.log('persona %s: where her wardrobe is was left out (%s)' % (KEY, type(e).__name__))
            return True

    def _world(self, fn, save=True, who=KEY):
        """Run fn(world, now) on the up-to-date world. -> its answer. WorldError: nothing is saved."""
        if who != KEY:
            return self._neighbour(who, fn, save)
        now, store = self.clock(), self.stores[KEY]

        def current(state):
            w = load(state, now, self.tz, self._world_sense if self.opts.get('clara_habits', True) else False)
            bank.settle(w, local(now, self.tz).date(), COINS_MAX)       # hers only: neighbours have no account
            return w

        walking = []

        def change(state):
            w = current(state)
            self._world_own_tidy(w, now)
            return _on_foot(fn, w, now, walking)
        if save:
            got = store.update_state(change)
            if walking:
                raise walking[0]
            return got
        old = store.state().get('world')
        if isinstance(old, dict) and old.get('v') == FORMAT and not {'job', 'post_from', 'rota_from', 'bank', 'card'} <= old.keys():      # keep the job, first post day, rota day and savings account from the first look on
            store.update_state(lambda state: current(state) and None)
        seen = copy.deepcopy(store.state())
        keys = ('trip', 'stroll', 'after', 'own', 'idle', 'decided', 'potter', 'hike')
        moves = lambda world: [(world or {}).get(k) for k in keys] if isinstance(world, (dict, type(None))) else [None] * len(keys)
        if any(new not in (None, old) for new, old in zip(moves(current(copy.deepcopy(seen))), moves(seen.get('world')))):     # she set off by herself: kept, or she would never arrive
            store.update_state(lambda state: current(state) and None)
            seen = copy.deepcopy(store.state())
        got = change(seen)
        if walking:
            raise walking[0]
        return got

    def _world_talking(self):
        """Is a conversation on: a message from her person lately, something spoken still open, or her screen listening or speaking."""
        try:
            last = self.last_message_ts(KEY)
            if last and self.clock() - last < TALK_S:
                return True
            voice, work, tour = (getattr(self, n, None) for n in ('voice', 'work', 'tour'))
            # read without voice.lock: it is held while writing to the store, whose lock we may be holding
            asked = voice and any(s['key'] == KEY and s['reply'] is None for s in list(voice.slots.values()))
            if asked or (work and work.screen_turn(KEY)) or (tour and tour.pending):
                return True
            ha = getattr(self, 'ha', None)
            return bool(ha) and ha.state(screen_tour.SATELLITE) in ('listening', 'processing', 'responding')
        except Exception as e:     # cannot tell: leave her where she is
            self.log('persona %s: conversation check left out (%s)' % (KEY, type(e).__name__))
            return True

    def _world_body(self):
        """-> (has a cold, is tired today). What cannot be read counts as no."""
        try:
            ill = bool(self.world_cold())
            tired = feelings.tired(self.stores[KEY].state().get('tired'), self.now())
        except Exception:
            return False, False
        return ill, bool(tired)

    def _world_sense(self):
        ill, tired = self._world_body()
        try:
            wet = bool(self.weather_now()[0])
        except Exception:
            wet = False
        return {'talking': self._world_talking(), 'ill': ill, 'tired': tired, 'wet': wet}

    def world_did(self, action, thing=''):
        """Something she did through the tool: the needs it answers come down."""
        if not self.opts.get('clara_habits', True):
            return
        what = thing if action == 'buy' else action
        if what in needs.FEEDS and what not in needs.AT_THE_END:
            self._world(lambda w, now: needs.fed(w, what, now))

    def world_chose(self):
        """She (or her person, through her) has just chosen something: habits.py leaves it alone for a while. Written straight
        to the saved world, so that nothing moves by itself first."""
        now = self.clock()

        def mark(state):
            if isinstance(state.get('world'), dict):
                habits.chosen(state['world'], now)
        self.stores[KEY].update_state(mark)

    def _habit_room(self):
        """Her screen's room follows a spell she has taken up by herself, and goes back to auto after it. A room anybody else
        chose is never changed: it only starts from auto and only undoes its own."""
        def taken_up(w, now):
            nap = w.get('nap') or {}
            return w.get('potter') or ({'room': 'snug', 'mark': 'nap:%d' % nap['until']} if nap.get('own') else None)
        spot = self._world(taken_up, save=False)
        seen = self.stores[KEY].state().get('habit_room') or {}
        if (spot or {}).get('mark') == seen.get('mark') or (not spot and not seen.get('room')):
            return
        if self._world_talking():
            return
        entity = 'select.clara_screen_clara_place'
        shown = self.ha.state(entity)
        room = None
        if spot and shown in ('auto', seen.get('room')):
            room = spot['room']
            self.ha.call_service('select', 'select_option', {'entity_id': entity, 'option': room})
        elif seen.get('room') and shown == seen['room']:
            self.ha.call_service('select', 'select_option', {'entity_id': entity, 'option': 'auto'})
        self.stores[KEY].update_state(lambda s: s.__setitem__('habit_room', {'mark': (spot or seen).get('mark'), 'room': room}))

    def _nook(self):
        """The owner's own places and links (nookmap.py)."""
        try:
            return nookmap.saved(self.adb)
        except Exception as e:     # a broken map never stops the game
            self.log('persona %s: own places left out (%s)' % (KEY, type(e).__name__))
            return {'places': [], 'links': [], 'whats': {}, 'hidden': [], 'pictures': {}, 'asked': {}}

    def _world_own_tidy(self, w, now):
        """She leaves one of the owner's places when it shuts, or when it has been removed."""
        walk = w.get('stroll')
        spot = w.get('spot') or (walk and walk['to'])
        if spot and spot not in TOWN and spot not in neighbours.OWNERS:
            p = nookmap.place(self._nook(), spot)
            if not p or (not w.get('shift') and nookmap.why_shut(p, now, self.tz)):
                w['spot'] = None
                w.pop('stroll', None)

    def _neighbour(self, who, fn, save):
        """A neighbour's world: its own document, never Clara's state."""
        if not (self.opts.get('clara_world', True) and town.lives(self.opts, who)):
            raise WorldError('nobody of that name lives in the town')
        with self.__dict__.setdefault('_town_lock', threading.Lock()):
            doc, now, walking = self.adb.read_doc(who, TOWN_DOC) or {}, self.clock(), []
            got = _on_foot(fn, load(doc, now, self.tz), now, walking)
            if save:
                self.adb.write_doc(who, TOWN_DOC, doc)
            if walking:
                raise walking[0]
            return got

    def _world_where(self, w, now):
        return self._world_spot(w, now) + habits.words(w)

    def _world_spot(self, w, now):
        trip, shift, away = w.get('trip'), w.get('shift'), w.get('holiday')
        out = (w.get('activity') or {}).get('item')
        if out in daysout.OUTINGS:
            return 'on your %s, %s at %s, home at %s' % (out, daysout.OUTINGS[out][5], daysout.OUTINGS[out][0],
                                                         self._world_clock(w['activity']['until'], now))
        if out in towncalendar.EVENTS:
            return '%s at %s, until %s' % (towncalendar.EVENTS[out][6], towncalendar.words(out), self._world_clock(w['activity']['until'], now))
        if away:
            back = local(away['back'], self.tz).strftime('%A %d %B at %H:%M')
            if away.get('by') == 'train':
                trip_word = 'for the day' if away.get('day') else 'on holiday'
                if now < away['lands']:
                    what = 'on the train to %s' % away['to']
                elif now >= away['back'] - RIDE_MINUTES * 60:
                    what = 'on the train home from %s' % away['to']
                else:
                    what = '%s at %s' % ('out for the day' if away.get('day') else trip_word, away['to'])
            elif now < away['flies']:
                what = 'on the train to the airport, off to %s' % away['to']
            elif now < away['lands']:
                what = 'flying to %s' % away['to']
            else:
                what = 'on holiday at %s' % away['to']
            if away.get('spot') and not away.get('in_bed') and not what.startswith(('on the train', 'flying')):
                what += ', at the %s' % away['spot']
            if away.get('in_bed') and not what.startswith(('on the train', 'flying')):
                what += ', in bed in your hotel room'
            return '%s, home %s' % (what, back)
        if w.get('hike'):
            n = hike_at(w, now)
            back = self.now() + datetime.timedelta(seconds=w['hike']['ends'] - now)
            at = 'just setting out' if not n else 'past the %s (stop %d of %d)' % (HIKE[n - 1][0], n, len(HIKE))
            ahead = 'the %s is next' % HIKE[n][0] if n < len(HIKE) else 'heading home'
            return 'on the countryside hike, %s, %s, home at %s' % (at, ahead, back.strftime('%H:%M'))
        if not trip:
            where = PLACES.get(w['place'], w['place'])
            r = w.get('routine') if w['place'] == 'home' else None
            name, until = routine.step(r, now)
            if name == 'bed':
                where += ', in bed'
            elif name != 'up':
                after = [routine.WORDS[n] for n, _ in routine.steps(r)]
                after = after[after.index(routine.WORDS[name]) + 1:] + (['in bed'] if r['to'] == 'bed' else [])
                doing = routine.WORDS[name]
                had = (w.get('meals') or {}).get('breakfast')
                if r['to'] == 'day' and name == 'tea' and had:
                    doing = 'having breakfast (%s) and a cup of tea' % had
                where += ', %s until %s%s' % (doing, self._world_clock(until, now), ', then ' + ', then '.join(after) if after else '')
            elif r and r['to'] == 'day' and not shift and local(r['at'], self.tz).date() == local(now, self.tz).date():
                where += ', up and dressed: jobs around the house and looking after Gerald'
            if w.get('nap'):
                where += ', having a nap on %s until %s' % ('your bed' if w['nap']['where'] == 'bed' else 'the sofa',
                                                            self._world_clock(w['nap']['until'], now))
            if w.get('air'):
                where += ', %s for some fresh air until %s' % ('out in your garden' if w['air']['where'] == 'garden' else 'strolling about',
                                                               self._world_clock(w['air']['until'], now))
            if w.get('treat'):
                where += ', %s until %s' % (rewards.TREATS[w['treat']['item']][7], self._world_clock(w['treat']['until'], now))
            if w.get('spot'):
                where += ', at the %s' % w['spot']
            if w.get('stroll'):
                where += ', walking to the %s%s, there at %s' % (w['stroll']['to'], self._leg_words(w['stroll'], now), self._world_clock(w['stroll']['arrives'], now))
            if w.get('busy'):
                where += ', busy %s until %s' % (journey.DOING.get(w['busy']['what'], 'with something'), self._world_clock(w['busy']['until'], now))
            if w.get('activity'):
                where += ', %s until %s' % (activities.ACTIVITIES[w['activity']['item']][4], self._world_clock(w['activity']['until'], now))
            if w.get('lesson'):
                until = self.now() + datetime.timedelta(seconds=w['lesson']['ends'] - now)
                where += ', having a driving lesson until %s' % until.strftime('%H:%M')
            if shift:
                until = self.now() + datetime.timedelta(seconds=shift['ends'] - now)
                what = 'drawing for pay' if shift['job'] == 'drawing' else 'working a shift'
                where += ', %s until %s' % (what, until.strftime('%H:%M'))
                rest = shift_break(shift, now)
                if rest:
                    start, end = (self.now() + datetime.timedelta(seconds=t - now) for t in rest)
                    if now < rest[0]:
                        where += ' (your %d minute break is at %s)' % ((rest[1] - rest[0]) // 60, start.strftime('%H:%M'))
                    else:
                        had = (w.get('meals') or {}).get('lunch')
                        where += ' (on your break until %s%s)' % (end.strftime('%H:%M'), ', eating your packed lunch: %s' % had if had else '')
            return where
        left = max(1, int(-(-(trip['arrives'] - now) // 60)))
        at = self.now() + datetime.timedelta(seconds=trip['arrives'] - now)
        return '%s to %s, arriving at %s (%d minutes)%s' % (WAY_WORDS.get(trip['by'], trip['by']), PLACE_NAMES.get(trip['to'], trip['to']), at.strftime('%H:%M'), left,
                                                           self._leg_words(trip, now))

    def _leg_words(self, move, now):
        """', now <what she is doing>' for the leg of a trip or walk she is on."""
        leg = journey.leg_at(move.get('legs'), now)
        if not leg or len(move['legs']) < 2:
            return ''
        said = ' (now %s)' % journey.words(leg[0], self._world_clock(leg[1], now))
        return said + ('; sit-down things are fine there: you can %s' % journey.SIT_DOWN if leg[0] == 'bus' else '')

    def world_busy(self, action):
        """Why this cannot be started yet ('' when it can): she is on foot somewhere or still at the last thing."""
        if journey.INSTANT or action not in journey.WAITS or not self.world_on():
            return ''
        def read(w, now):
            busy, walk = w.get('busy'), w.get('stroll')
            if walk and action not in journey.SIT_DOWN_ACTIONS:
                return 'you are walking to the %s until %s' % (walk['to'], self._world_clock(walk['arrives'], now))
            if busy:
                return 'you are busy %s until %s' % (journey.DOING.get(busy['what'], 'with something'), self._world_clock(busy['until'], now))
            return ''
        try:
            return self._world(read, save=False)
        except WorldError:
            return ''

    def world_occupy(self, action):
        """She has just done this: busy for its minutes. -> words for that ('' when it takes none)."""
        minutes = 0 if journey.INSTANT else journey.ACTION_MIN.get(action, 0)
        if not minutes or not self.world_on():
            return ''
        def go(w, now):
            if any(w.get(k) for k in ('activity', 'holiday', 'hike')) and action == 'buy':
                return ''                   # a class, a film or a day out runs on its own clock
            w['busy'] = {'what': action, 'until': now + minutes * 60}
            return 'This takes %d minutes: you are busy %s until %s.' % (minutes, journey.DOING[action], self._world_clock(w['busy']['until'], now))
        return self._world(go)

    def _world_clock(self, at, now):
        return (self.now() + datetime.timedelta(seconds=at - now)).strftime('%H:%M')

    def _world_presents(self, w):
        """What came by parcel (parcels.py): the note and what it does, so she can speak of it and use it."""
        state = self.stores[KEY].state()
        rows = {p['id']: p for p in state.get('parcels') or []}
        out = []
        for n, v in sorted(w['things'].items()):
            if not isinstance(v, dict) or v.get('parcel') not in rows:
                continue
            p = rows[v['parcel']]
            books = [{'title': b['title'], 'days_read': b['parts'], 'finished': b['finished'], 'you_last_told_them': b['thought']}
                     for b in state.get('books') or [] if b['parcel'] == p['id']]
            out.append(dict({'name': n, 'note': p['note'], 'does': p['does']},
                            **({'picture': 'parcel_picture n=%d' % p['id']} if p.get('picture') else {}), **({'books': books} if books else {})))
        return out

    def _world_customers(self, w, now):
        """Task 925: who is and was in, at the place she is at (else at the shop she works for). None when there is no such place."""
        spot = w.get('spot') if w.get('spot') in HOURS else w.get('job')
        if spot not in HOURS:
            return None
        d = local(now, self.tz)
        shut = workrules.closed(spot, d.date())
        inside = () if shut else customers.present(spot, d, HOURS)
        earlier = [] if shut else [n for n in customers.between(spot, d.replace(hour=0, minute=0), d, HOURS) if n not in inside]
        met = {n: serving.name_of(n) for n in serving.met(w)}
        out = {'place': spot, 'you_are_there': w.get('spot') == spot, 'in_now': customers.told(inside, met) or 'nobody',
               'in_earlier_today': customers.told(earlier, met) or 'nobody',
               'regulars': ['%s (%s)' % customers.PEOPLE[n - 1][1:] for n in customers.regulars(spot)]}
        last = w.get('last_shift')
        if last and last['job'] == spot and local(last['from'], self.tz).date() == d.date():
            seen = customers.between(spot, local(last['from'], self.tz), local(min(now, last['ends']), self.tz), HOURS)
            out['in_during_your_shift_today'] = customers.told(seen, met) or 'nobody'
        return out

    def _world_counter(self, w, now):
        """Task 940: the shop she is on shift in and who is in it now."""
        spot = (w.get('shift') or {}).get('job')
        if spot not in serving.NEEDS:
            raise WorldError('you can serve customers only while you are on a shift in a shop')
        d = local(now, self.tz)
        return spot, customers.present(spot, d, HOURS), d.date().isoformat()

    def world_greet(self, who=''):
        def go(w, now):
            try:
                return serving.greet(w, *self._world_counter(w, now), who)
            except serving.NotNow as e:
                raise WorldError(str(e))
        return self._world(go)

    def world_serve(self, suggestion):
        def go(w, now):
            try:
                counter = self._world_counter(w, now)
                served_now = (w.get('serving') or {}).get('who')
                said, how = serving.serve(w, *counter, suggestion)
                said += goldstars.served(w, serving.name_of(served_now), how, counter[2])   # task 963
                if how == 'delighted':
                    rewards.grant(w, 'proud', now)
                    said += ' That leaves you proud.'
                return said
            except serving.NotNow as e:
                raise WorldError(str(e))
        return self._world(go)

    def _world_date(self, at, now):
        return (self.now() + datetime.timedelta(seconds=at - now)).strftime('%d %B %Y')

    def world_post(self):
        """Task 926: read the oldest unread parish newsletter, else the latest one again. Nothing is sent anywhere."""
        def go(w, now):
            got = newsletter.arrived(w['post_from'], now, self.tz)
            if not got:
                return 'There is no post yet.'
            read = min(w.get('post_read', 0), got)
            n = min(read + 1, got)
            w['post_read'] = max(read, n)
            title, body = newsletter.ISSUES[n - 1]
            left = got - w['post_read']
            return '%s\n\n%s%s' % (title, body, '\n\n(%d more unread.)' % left if left else '')
        return self._world(go)

    def _world_post(self, w, now):
        got = newsletter.arrived(w['post_from'], now, self.tz)
        return {'newsletters': got, 'unread': max(0, got - w.get('post_read', 0)), 'latest': newsletter.ISSUES[got - 1][0] if got else None}

    def world_bank(self, action, amount=None, account=''):
        def go(w, now):
            today = local(now, self.tz).date()
            if action == 'account':
                at_banking(w, now, self.tz)
                return json.dumps(self._world_accounts(w, now), separators=(',', ':'))
            if action == 'transfer':
                how = at_banking(w, now, self.tz)
                why = bank.transfer(w, today, amount, account)
                if why:
                    raise WorldError(why)
                return '%s you moved %d buttons: %d in your current account, %d in your savings.' % (
                    'Online' if how == 'online' else 'At the bank', amount, w['current'], w['savings'])
            name = account or 'current'
            save_buttons(w, now, amount, action == 'deposit', self.tz, name)
            return 'You are at the bank. You %s %d buttons: %d in your %s, %d in your purse.' % (
                'paid in' if action == 'deposit' else 'took out', amount, w[name], bank.ACCOUNTS[name], w['coins'])
        return self._world(go)

    def _world_accounts(self, w, now):
        today = local(now, self.tz).date()
        return {'current_account': {'balance': w['current'], 'statement': w['card']['statement'][-8:]},
                'savings': {'balance': w['savings'], 'interest': '%d%% a week, paid on Fridays, at most %d buttons' % (bank.RATE, bank.INTEREST_MAX),
                            'next_interest_on': bank.next_payday(today).strftime('%A %d %B'), 'statement': w['bank']['statement'][-8:]}}

    def _world_banking(self, w, now):
        """What look shows of her money: balances only at the bank or online."""
        card = 'you pay by debit card, else with the buttons in your purse (wages arrive there)'
        if online(w) or (w['place'] == 'town' and w.get('spot') == 'bank'):
            return {'current_account': {'balance': w['current']}, 'savings': {'balance': w['savings']}, 'card': card,      # statements: account
                    **({'online_banking': 'yes: transfer between your accounts from here'} if online(w) else {})}
        return {'card': card, 'balances_and_statements': 'at the bank in %s (clara_world account), or online with a laptop at home or a smartphone' % TOWN_NAME}

    def world_passport(self):
        def go(w, now):
            got = get_passport(w, now, self.tz)
            if got == 'owned':
                return 'You already have a passport: nothing paid.'
            when = self._world_date(w['passport']['ready'], now)
            if got == 'waiting':
                return 'Your passport is on its way: it arrives on %s. Nothing paid.' % when
            return 'You have sent off for a passport: it arrives on %s. %s.' % (when, left(w))
        return self._world(go)

    def world_ticket(self, to):
        def go(w, now):
            start = buy_ticket(w, now, to, self.tz)
            return ('Your ticket to %s is bought and you have %s. Next: the hotel (%d buttons a night). You can leave from %s with %d buttons of '
                    'food and spending money for each night.' % (to, left(w), HOTEL_PRICE, self._world_date(start, now), NIGHT_MONEY))
        return self._world(go)

    def world_hotel(self, nights):
        def go(w, now):
            cost = book_hotel(w, now, nights, self.tz)
            return 'Your hotel is booked for %d nights (%d buttons) and you have %s. Take %d buttons of holiday money with you.' % (
                nights, cost, left(w), nights * NIGHT_MONEY)
        return self._world(go)

    def world_train(self):
        def go(w, now):
            take_train(w, now, self.tz)
            return 'You are %s. Gerald is safe at home in his new enclosure.' % self._world_where(w, now)
        return self._world(go)

    def world_daytrip(self, to):
        def go(w, now):
            day_trip(w, now, to, self.tz)
            return 'You are %s. %s. Gerald is safe at home in his new enclosure.' % (self._world_where(w, now), left(w))
        return self._world(go)

    def world_apply(self, job):
        def go(w, now):
            answer = apply_for(w, now, job, self.tz)
            return 'You have applied at the %s. You will hear on %s. Shifts there: %s, starting at %s (break: %s). You must wear %s.' % (
                job, self._world_date(answer, now), workrules.rota_words(job), workrules.start_words(job), workrules.break_words(job, JOBS[job][0]),
                workrules.JOBS[job]['uniform'])
        return self._world(go)

    def world_cold(self):
        """0 well, 1 getting better, 2 a bad cold (task 909)."""
        try:
            return feelings.cold_of(self.stores[KEY].state().get('feelings') or {}, self.now().date())[0]
        except Exception:
            return 0

    def _world_remedy(self):
        """Buy and take the remedy: the buttons and the shorter cold are saved together, or neither."""
        now, day = self.clock(), self.now().date()

        def change(state):
            w, f = load(state, now, self.tz), state.get('feelings') or {}
            cold, n, of = feelings.cold_of(f, day)
            if not cold:
                raise WorldError('you have not got a cold, so there is nothing for it to do')
            if f.get('remedy') == f['since']:
                raise WorldError('you have had a remedy for this cold already: now rest does the rest')
            if not feelings.remedy(f, day):
                raise WorldError('you are nearly better already: save your buttons')
            buy(w, now, REMEDY, self.tz)
            state['feelings'] = f
            left = f['days'] - n
            return 'You took Mrs Honeysett\'s remedy (mostly honey) and have %d buttons left. Your cold will be a day shorter: %s.' % (
                w['coins'], 'you are already getting better' if not left else 'it is gone after %d more days' % left)
        return self.stores[KEY].update_state(change)

    def world_doctor(self):
        day = self.now().date()
        cold, n, of = feelings.cold_of(self.stores[KEY].state().get('feelings') or {}, day)

        def go(w, now):
            until = doctor(w, now, cold, n, of, self.tz)
            if until is None:
                return 'Dr Fairweather beams: you are splendidly well. "Fresh air, a warm coat, and come back when something is wrong!" No charge.'
            return ('Dr Fairweather beams: a cold, day %d of %d. "Warm clothes, stay dry, and rest is the thing!" No charge. You have a doctor\'s note until %s: '
                    'shift days until then are not missed if you stay off (you may still work). A cold remedy from the pharmacy would take a day off it, if '
                    'you like.' % (n, of, until.strftime('%A %d %B')))
        return self._world(go)

    def world_sick(self):
        cold = self.world_cold()

        def go(w, now):
            job = call_sick(w, now, cold, self.tz)
            return 'You have called in sick at the %s for today. It does not count as a missed shift. Get well soon.' % job
        return self._world(go)

    def world_on_shift(self):
        """The shop she is on shift in now ('' when not): her uniform and job animations on the screen."""
        if not self.world_on():
            return ''
        def read(w, now):
            job = (w.get('shift') or {}).get('job')
            return job if job in workrules.JOBS else ''
        try:
            return self._world(read, save=False)
        except Exception as e:
            self.log('persona %s: shift left out (%s)' % (KEY, type(e).__name__))
            return ''

    def screen_uniform(self):
        return workrules.UNIFORMS.get(self.world_on_shift())

    def _world_job(self, w, now):
        gone, letter, job = w.get('sacked'), w.get('application'), w.get('job')
        d = local(now, self.tz).date()
        rules = workrules.JOBS.get(job)
        return {'works_at': job, 'shift_days': workrules.rota_words(job) if job else None, 'shift_starts_at': workrules.start_words(job) if job else None,
                'clock_on_until': workrules.late_words(job) if job else None, 'break': workrules.break_words(job, JOBS[job][0]) if job else None,
                'uniform': rules['uniform'] if rules else None, 'today': (workrules.closed(job, d) or ('shift day' if d.weekday() in rules['days'] else 'day off')) if job else None,
                'called_in_sick_today': d.isoformat() in w.get('sick', []), 'you_have_a_cold': bool(self.world_cold()),
                'all_jobs': {n: {'shift_days': workrules.rota_words(n), 'starts_at': workrules.start_words(n), 'break': workrules.break_words(n, JOBS[n][0]), 'uniform': r['uniform']} for n, r in workrules.JOBS.items()},
                'alarm': (w.get('alarm') or {}).get('at') or 'not set',
                **({'lateness_points': '%d (%d = let go)' % (n, punctual.SACK)} if (n := punctual.points(w, d)) else {}),
                **({'late_today': punctual.late_words(w['late'])} if (w.get('late') or {}).get('day') == d.isoformat() else {}),
                'missed_lately': len(w.get('missed', [])), 'sacked_at_missed': MISS_LIMIT, **goldstars.words(w),
                'within_days': MISS_DAYS, 'applied_at': letter['job'] if letter else None,
                'answer_on': self._world_date(letter['answer'], now) if letter else None, 'last_sacked_by': gone['job'] if gone else None}

    def world_look(self, save=True):
        own = self._nook()

        def look(w, now):
            return {'where': self._world_where(w, now), 'customers': self._world_customers(w, now), 'people_you_have_served': serving.told_met(w), 'buttons_in_purse': w['coins'], **self._world_banking(w, now), 'belongings': sorted(w['things']),
                    'presents': self._world_presents(w), 'food': self._world_food(w, now),
                    'good_moods': {rewards.MOODS[m][0]: 'until %s' % self._world_clock(u, now) for m, u in rewards.active(w, now).items()},
                    **({'how_you_are': needs.view(w, now, local(now, self.tz), *self._world_body())} if w.get('habits') else {}),
                    **({'things_you_did': done} if (done := activities.record(w)) else {}),
                    'collections': album.words(w),
                    'skills': skills.words(w),
                    'days_out': daysout.look(w),
                    'town_calendar': towncalendar.look(w, local(now, self.tz)),
                    'activities': {i: '%s: %d buttons, %s' % (a[0], a[1], activities.words(i)) for i, a in activities.ACTIVITIES.items()},
                    'treats_you_have': {i: '%d, %s' % (n, rewards.effect(i)) for i, n in (w.get('treats') or {}).items()},
                    'ways': {n: {'minutes': m, 'fare_from_home': f} for n, (m, f) in WAYS.items()},
                    'car': {'lessons_done': (w.get('car') or {}).get('lessons', 0), 'lessons_needed': LESSONS, 'repaired': bool((w.get('car') or {}).get('repaired')),
                            'fuel_trips': (w.get('car') or {}).get('fuel', 0), 'next': car_next(w) or 'ready to drive',
                            'prices': {'lesson': LESSON_PRICE, 'repair': REPAIR_PRICE, 'full_tank': FUEL_PRICE}},
                    'station': ['airport'] + [p for p in HOLIDAYS if p not in ABROAD],
                    'holidays': {p: {'by': 'plane' if p in ABROAD else 'train', 'return_fare': f} for p, f in HOLIDAYS.items()},
                    'holiday_costs': {'hotel_a_night': HOTEL_PRICE, 'food_and_spending_a_night': NIGHT_MONEY, 'passport': PASSPORT_PRICE,
                                      'passport_days': PASSPORT_DAYS, 'months_wait': WAIT_MONTHS},
                    'passport': passport_ready(w, now), 'holidays_taken': w.get('holidays', []),
                    'passport_arrives': self._world_date(w['passport']['ready'], now) if w.get('passport') and not passport_ready(w, now) else None,
                    'ticket': {'to': w['ticket']['to'], 'can_leave_from': self._world_date(w['ticket']['from'], now),
                               'hotel_nights': w['ticket'].get('nights', HOLIDAY_DAYS)} if w.get('ticket') else None,
                    'post': self._world_post(w, now), 'job': self._world_job(w, now), 'open': dict({p: hours_words(p) for p in HOURS}, **{p['name']: nookmap.hours_words(p) for p in own['places']}),
                    'shut_today': {p: why for p, why in ((p, workrules.closed(p, local(now, self.tz).date())) for p in HOURS) if why},
                    'for_sale': {p: m for p, m in MENU.items() if p != 'clothes shop'}, 'for_sale_on_day_trips': AWAY_MENU,
                    **({'at_lantern_bay': {'places (clara_world visit)': {n: {'what': p['what'], 'open': bay.span_words(p['hours']), 'buy': p['menu']}
                                                                          for n, p in bay.PLACES.items()},
                                           'carts_on_the_front': AWAY_MENU[bay.TOWN], 'holiday_money_left': holiday_money(w['holiday'])}}
                       if (w.get('holiday') or {}).get('to') == bay.TOWN else {}),
                    'mail_order': {'camera': CAMERA_PRICE, 'days': CAMERA_DAYS},
                    'phones': {'yours': phones.mobiles(w), 'in_the_electronics_shop': {n: '%d buttons: %s' % v for n, v in phones.PHONES.items()}},
                    'plans': [phones.plan_words(p, now, self.tz) for p in phones.pending(w)],
                    **({'neighbours': rows} if (rows := self._neighbour_rows(w)) else {}),
                    'on_order_arrives': self._world_date(w['order']['arrives'], now) if w.get('order') else None,
                    **({'given_to_you_by_your_person': [{'name': n, 'their_description': v.get('note', '')} for n, v in sorted(w['given'].items())]} if w.get('given') else {}),
                    TOWN_NAME: dict({p: own['whats'].get(p, t) for p, t in TOWN.items()}, **{p['name']: '%s (next to: %s)' % (p['what'], ', '.join(nookmap.next_to(own, p['name'])) or 'nothing')
                                             for p in own['places']}),
                    'links_on_the_map': ['%s - %s' % tuple(x) for x in own['links']], 'jobs': {n: {'minutes': m, 'pay': p} for n, (m, p) in JOBS.items()},
                    'hike': {'miles': HIKE_MILES, 'minutes': HIKE_MINUTES, 'stops': [s for s, _, _ in HIKE], 'needs': 'shoes', 'finished': w.get('hikes', 0)},
                    'shoes': SHOES, 'new_clothes': {'outfit': CLOTHES_PRICES['torso'], 'accessory': CLOTHES_PRICES['accessory']},
                    'last_buttons': [{'buttons': x['coins'], 'for': x['why']} for x in w['ledger'][-8:]]}
        return self._world(look, save)

    def _world_food(self, w, now):
        date, days = local(now, self.tz).date(), w.get('shop_days', meals.SHOP_DAYS)
        buy = meals.plan(w, date, days)[1]
        had = dict((w.get('meals') or {}) if (w.get('meals') or {}).get('date') == date.isoformat() else {})
        had.pop('date', None)
        if 'box' in had:
            had['packed_lunch_with_you'] = had.pop('box')
        return {'today': had, 'cupboard_portions': dict(w.get('pantry', meals.STARTER)), 'dinners_you_can_cook': meals.can_cook(w),
                'you_shop_for_days': days, 'shopping_list': meals.list_words(buy) or 'nothing needed', 'shopping_cost': meals.cost(buy),
                'recipes': 'built in and %d from IH Cooking' % meals.extra_count() if meals.extra_count() else 'built in'}

    def world_shopping_list(self, days=None):
        def go(w, now):
            if days is not None:
                if type(days) is not int or not 1 <= days <= 7:
                    raise WorldError('say how many days to shop for, 1 to 7')
                w['shop_days'] = days
            n = w.get('shop_days', meals.SHOP_DAYS)
            planned, buy = meals.plan(w, local(now, self.tz).date(), n)
            menu = '; '.join('%s %s: %s' % (d.strftime('%a'), slot, dish) for d, slot, dish in planned)
            return 'Your shopping list for %d day(s) (portions and buttons): %s. Total %d, you have %d in your purse. The meals: %s.' % (
                n, meals.list_words(buy) or 'nothing, your cupboard has it all', meals.cost(buy), w['coins'], menu or 'you have eaten')
        return self._world(go)

    def world_shop(self, days=None):
        if days is not None:
            self.world_shopping_list(days)
        def go(w, now):
            visit(w, meals.SHOP, now, self.tz)
            got, left = groceries(w, now, self.tz)
            if not got and not left:
                return 'You are at the grocery shop: your cupboard has all you need, nothing bought.'
            short = ' Not enough buttons for: %s (there is always toast).' % meals.list_words(left) if left else ''
            return 'At the grocery shop you bought: %s. %s.%s' % (meals.list_words(got) or 'nothing', left(w), short)
        return self._world(go)

    def world_cook(self, dish=''):
        def go(w, now):
            said = 'You had %s for dinner at home.' % cook(w, now, dish, self.tz)
            new = w.get('found') or {}
            return '%s %s' % (said, new['text']) if new.get('at') == int(now) else said
        return self._world(go)

    def world_practise(self, kind):
        """Something she did outside the game counts for a skill (skills.py). -> words for a new level, else ''. Never breaks
        what she was doing."""
        if not self.world_on():
            return ''
        try:
            return self._world(lambda w, now: skills.practise(w, kind, now))
        except Exception as e:
            self.log('persona %s: practice not counted (%s)' % (KEY, type(e).__name__))
            return ''

    def world_locked(self, move):
        """What a screen movement still needs: a skill, a day out or a town event ('' = she may use it; when the game is off or cannot be read,
        such a movement is not hers)."""
        if move not in skills.MOVES.values() and move not in daysout.MOVES.values() and move not in towncalendar.MOVES.values():
            return ''
        if not self.world_on():
            return 'that'
        try:
            return self._world(lambda w, now: skills.locked(w, move) or daysout.locked(w, move) or towncalendar.locked(w, move),
                               save=False)
        except Exception as e:
            self.log('persona %s: skills left out (%s)' % (KEY, type(e).__name__))
            return 'that'

    def world_recipes_refresh(self, wait=False):
        """With the cooking_recipes option: read IH Cooking's recipes (read only) in the background, at most every 6 hours. It never
        delays anything; when it cannot be read the built-in recipes are used."""
        opts = self.opts
        if not (opts.get('cooking_recipes') and opts.get('cooking_url') and opts.get('cooking_token')):
            return
        now = self.clock()
        if now < getattr(self, '_recipes_next', 0):
            return
        self._recipes_next = now + 6 * 3600

        def read():
            try:
                meals.add_recipes(cooking.dinners(opts['cooking_url'], opts['cooking_token']))
            except Exception as e:
                self.log('persona %s: IH Cooking recipes not read (%s)' % (KEY, type(e).__name__))
        thread = threading.Thread(target=read, daemon=True)
        thread.start()
        if wait:
            thread.join()

    def world_go(self, to, way=None):
        def go(w, now):
            seen = self.stores[KEY].state().get('feelings') or {}
            keys = {n: k for k, n, _, _ in houserooms.ROOMS}
            keys.update({k: k for k, _, _, _ in houserooms.ROOMS}, **{'bed': 'bedroom', 'bed reading': 'bedroom'})
            if seen.get('place') in keys and now - (seen.get('at') or 0) < houserooms.FRESH_S:
                w['room'] = keys[seen['place']]
            fare, minutes = set_off(w, now, to, way)
            paid = 'You paid %d buttons (the way back is included) and have %s.' % (fare, left(w)) if fare else 'Nothing to pay.'
            if w['trip']['by'] == 'car':
                paid += ' Fuel for %d more trips.' % car(w)['fuel']
            return 'You are %s. %s' % (self._world_where(w, now), paid)
        return self._world(go)

    def world_bedtime(self, room='bed'):
        """-> (how it went: 'home', 'going' or 'hotel', what she is told)."""
        def go(w, now):
            how = bedtime(w, now, self.tz, room)
            if how == 'hotel':
                return how, 'You get into bed in your hotel room.'
            r = w['routine']
            done = self._world_clock(routine.ends(r), now)
            alarm = punctual.no_alarm_words(w, now, self.tz)
            alarm = ' ' + alarm if alarm else ''
            if how == 'going':
                return how, 'You are %s. When you are home: tea, bath or shower, pyjamas, and in bed at about %s.%s' % (self._world_where(w, now), done, alarm)
            if routine.step(r, now)[0] == 'bed':
                return how, 'You are in your own bed.' + alarm
            return how, 'You are %s. You are in bed at %s; it happens by itself.%s' % (self._world_where(w, now), done, alarm)
        return self._world(go)

    def world_alarm(self, at=''):
        def go(w, now):
            try:
                return punctual.set_alarm(w, now, at, self.tz)
            except ValueError as e:
                raise WorldError(str(e))
        return self._world(go)

    def world_get_up(self):
        def go(w, now):
            (w.get('holiday') or {}).pop('in_bed', None)
            get_up(w, now)
        return self._world(go)

    def world_routine(self):
        """-> (routine, step name, mark) while bedtime or getting up is on, or done; None before it begins, or with none."""
        def read(w, now):
            r = w.get('routine')
            if not r or now < r['at']:
                return None
            name = routine.step(r, now)[0]
            return dict(r), name, '%d:%s' % (r['at'], name)
        return self._world(read, save=False)

    def _world_shown(self, mark):
        self.stores[KEY].update_state(lambda s: s.__setitem__('routine_screen', mark))

    def world_screen(self, place):
        """She asks for a room on her screen. -> (the room to show now, what she is told). Never refused for getting up: the room
        she asked for follows by itself once she is dressed."""
        if place in ('bed', 'bed reading'):
            how, text = self.world_bedtime(place)
            if how == 'hotel':
                return place, text
            got = self.world_routine()
            if not got:
                return 'auto', text                       # still on the way home: the tick starts the evening when she is in
            if got[1] not in ('tea', 'wash'):             # left to the tick, which also has her make tea or run the shower
                self._world_shown(got[2])
            return routine.ROOMS.get(got[1], place), text
        self.world_get_up()
        got = self.world_routine()
        if not got or got[0]['to'] != 'day':
            return place, ''
        if got[1] != 'wash':                              # the tick marks it, and runs the shower
            self._world_shown(got[2])
        if got[1] not in routine.ROOMS:
            return place, ''

        def later(w, now):
            w['routine']['then'] = place
            return 'You are %s. No skipping: you are in the %s from %s, by itself.' % (
                self._world_where(w, now), 'room of the hour' if place == 'auto' else place, self._world_clock(routine.ends(w['routine']), now))
        return routine.ROOMS[got[1]], self._world(later)

    def tick_routine(self, key):
        """Move her screen's room along with the step; at the tea step have her make it, at the bath or shower step run the shower
        (task 939). No model call, nothing wakes a dark screen, and the only sound is the shower's, when her screen is awake."""
        ha = getattr(self, 'ha', None)
        if not town.has_screen(town.resident_of(key)) or key != KEY or ha is None or not self.is_live(key) or not self.world_on():
            return
        # the game is worked out when looked at: save it when she has just set off or clocked on by herself, so it stays so
        self.world_recipes_refresh()
        doing = lambda w: ((w.get('trip') or {}).get('leaves'), (w.get('shift') or {}).get('ends'))
        food = lambda w: (w.get('meals'), w.get('errand'))
        own = lambda w: [w.get(k) for k in ('after', 'own', 'idle', 'stroll', 'decided', 'potter', 'hike', 'nap', 'air', 'wants')]
        new, ate, rose, did = self._world(lambda w, now: (doing(w), food(w), (w.get('routine') or {}).get('to'), own(w)), save=False)
        old = self.stores[KEY].state().get('world') or {}
        woke = rose == 'day' and (old.get('routine') or {}).get('to') == 'bed'      # her alarm got her up
        if (any(new) and new != doing(old)) or ate != food(old) or woke or did != own(old):
            self._world(lambda w, now: None)
        try:
            self._habit_room()
        except Exception as e:
            self.log('persona %s: own room left out (%s)' % (KEY, type(e).__name__))
        got = self.world_routine()
        if not got or self.stores[KEY].state().get('routine_screen') == got[2]:
            return
        r, name, mark = got
        room = routine.ROOMS.get(name) or (r.get('room', 'bed') if name == 'bed' else r.get('then', 'auto'))
        ha.call_service('select', 'select_option', {'entity_id': 'select.clara_screen_clara_place', 'option': room})
        self._world_shown(mark)
        if name == 'tea':       # task 888's movement, as screen_face plays it; the screen walks her into the kitchen first
            ha.call_service('esphome', 'clara_screen_gesture', {'name': 'make_tea'})
        elif name == 'wash':
            self.screen_shower()

    def shower_sound_ok(self):
        """May the shower be heard? Only while her screen is awake (lit; asleep = nobody there to hear it, owner 31 Dec), not
        muted and outside its night hours. Anything unknown, unreadable or missing means silent."""
        ha = self.ha
        try:
            if ha.state('light.clara_screen_screen_brightness') != 'on' or ha.state('binary_sensor.clara_screen_muted') != 'off':
                return False
            first, last = (int(float(ha.state('number.clara_screen_night_%s' % n))) for n in ('starts', 'ends'))
        except Exception:
            return False
        hour = self.now().hour
        night = first <= hour < last if first <= last else hour >= first or hour < last
        return not night

    def screen_shower(self):
        """Run the steam and song on her screen. Older firmware has no such action: then nothing happens."""
        try:
            self.ha.call_service('esphome', 'clara_screen_shower', {'sound': self.shower_sound_ok()})
        except Exception as e:
            self.log('persona %s: screen shower left out (%s)' % (KEY, type(e).__name__))

    def world_screen_report(self, place, asleep):
        """The screen's own night puts her to bed (asleep in the bedroom) and gets her out (awake elsewhere in the morning): the
        game follows it, so the morning is not skipped."""
        if not self.world_on():
            return
        hour = self.now().hour

        def go(w, now):
            if w['place'] != 'home' or w.get('trip') or w.get('shift') or w.get('holiday') or w.get('hike'):
                return None
            r = w.get('routine')
            name = routine.step(r, now)[0]
            if asleep and place == 'bedroom' and (hour >= 20 or hour < 5) and name != 'bed':
                w['routine'] = {'to': 'bed', 'at': int(now) - routine.minutes(routine.EVENING) * 60, 'room': 'bed'}
                return '%d:bed' % w['routine']['at']      # the screen already shows it: nothing to move
            night_over = self.now().replace(hour=5, minute=0, second=0, microsecond=0).timestamp()
            if not asleep and place != 'bedroom' and 5 <= hour < 12 and name == 'bed' and routine.ends(r) < night_over:   # not a lie down today
                get_up(w, now)
            return None
        try:
            mark = self._world(go)
            if mark:
                self._world_shown(mark)
        except Exception as e:     # a game must never stop her screen's health answer
            self.log('persona %s: bed report left out (%s)' % (KEY, type(e).__name__))

    def world_pyjamas(self, doc, combo):
        """What her screen dresses her in while she is in pyjamas, else None (also with no pyjamas drawn, or no readable game)."""
        if not self.world_on():
            return None
        try:
            on = self._world(lambda w, now: bool((w.get('holiday') or {}).get('in_bed')) or routine.pyjamas(w.get('routine'), now), save=False)
        except Exception as e:
            self.log('persona %s: pyjamas left out (%s)' % (KEY, type(e).__name__))
            return None
        name = next((n for n in sorted(doc['slots']['torso']) if {'pyjamas', 'pyjama', 'nightie', 'nightdress'} & set(n.split())), None)
        return dict(combo, torso=name, accessories=[]) if on and name else None

    def clothes_blocked(self, slot):
        """Why a new wardrobe thing cannot be kept just now ('' = it can: in the open clothes shop, or no game to ask)."""
        if slot not in CLOTHES_PRICES or not self.world_on():
            return ''
        try:
            if self._world(lambda w, now: w.get('spot') == 'clothes shop', save=False):
                return ''
        except Exception as e:
            self.log('persona %s: clothes shop rule left out (%s)' % (KEY, type(e).__name__))
            return ''
        return ('new clothes and accessories are only kept while you are in the clothes shop (open %s): clara_world go to=town, then visit '
                'place=clothes shop, then character_keep. It stays a preview until then or until your next one' % hours_words('clothes shop'))

    def world_visit(self, spot):
        own = self._nook()
        house = str(spot).strip().lower()
        house = house if house in neighbours.OWNERS and neighbours.OWNERS[house] in self.neighbours_here() else None
        spot = house or spot
        p = None if spot in TOWN or house else nookmap.place(own, spot)

        def go(w, now):
            if w.get('holiday') and (w['holiday']['to'] == bay.TOWN or spot in bay.PLACES):
                visit_bay(w, spot, now, self.tz)
                return 'You are %s. There: %s. You can: %s.' % (self._world_where(w, now), bay.PLACES[spot]['what'].rstrip('.'),
                                                               ', '.join('%s (%s)' % (i, c or 'free') for i, c in bay.PLACES[spot]['menu'].items()))
            if not p:
                if spot in neighbours.OWNERS and not house:
                    raise WorldError('in %s there is: %s' % (TOWN_NAME, ', '.join(TOWN)))
                if spot not in TOWN and not house and w['place'] == 'town' and own['places']:
                    _free(w)
                    raise WorldError('in %s there is: %s' % (TOWN_NAME, ', '.join(list(TOWN) + [x['name'] for x in own['places']])))
                minutes = walk_to(w, spot, now, self.tz)
                if minutes:
                    return ('You are walking to %s in %s: you arrive by yourself in %d minutes, and can look or do things there then.'
                            % (spot + "'s house" if house else 'the ' + spot, TOWN_NAME, minutes))
                if house:
                    names = self.neighbour_names()
                    in_it = self._neighbours_in(house, w)
                    who = '%s %s in.' % (' and '.join(names[k] for k in in_it), 'is' if len(in_it) == 1 else 'are') if in_it else 'Nobody is in just now.'
                    level = self.house_mess(neighbours.OWNERS[house])
                    mess = ' It is %s in there.' % neighbours.MESS_WORDS[level] if level else ''
                    return 'You are %s. %s lives here, %s. %s%s' % (self._world_where(w, now), names[neighbours.OWNERS[house]], neighbours.ABOUT[house], who, mess)
                return 'You are %s. There: %s.' % (self._world_where(w, now), own['whats'].get(spot, TOWN[spot]).rstrip('.'))
            _free(w)
            if w['place'] != 'town':
                raise WorldError('that is in %s: go there first' % TOWN_NAME)
            why = nookmap.why_shut(p, now, self.tz)
            if why:
                raise WorldError(why)
            minutes = w.get('spot') != p['name'] and start_walk(w, p['name'], now)
            if minutes:
                return ('You are walking to the %s in %s: you arrive by yourself in %d minutes, and can look or do things there then.'
                        % (p['name'], TOWN_NAME, minutes))
            beside = ', '.join(nookmap.next_to(own, p['name']))
            return 'You are %s. There: %s.%s' % (self._world_where(w, now), p['what'].rstrip('.'), ' Next to it: %s.' % beside if beside else '')
        return self._world(go)

    def _own_pictures(self):
        return os.path.join(self.data_dir, 'nook_places')

    def nook_inbox(self):
        """Why a picture cannot be asked for now, '' when it can."""
        if not (self.opts.get('inbox_url') and self.opts.get('inbox_token')):
            return "Claude's inbox is not set up (option inbox_token)."
        if not self.is_live(KEY):
            return 'Test mode: nothing is sent to Claude.'
        return ''

    def _ask_claude(self, ref, text):
        req = urllib.request.Request(self.opts['inbox_url'] + '/events', json.dumps({'kind': 'owner_request', 'source': 'nook_map', 'ref': ref, 'text': text}).encode(),
                                     {'Authorization': 'Bearer ' + self.opts['inbox_token'], 'Content-Type': 'application/json'})
        try:
            with (self.inbox_opener or urllib.request.urlopen)(req, timeout=8) as r:
                r.read()
        except Exception as e:
            self.log('persona %s: picture request not sent (%s)' % (KEY, type(e).__name__))
            raise nookmap.MapError("Claude's inbox did not answer: try again later")
        self.log('persona %s: picture request sent (%d chars)' % (KEY, len(text)))

    def world_map_change(self, body):
        """The add-on page (and Claude, to import a picture) changes the map or a resident's belongings. -> (http status, answer)."""
        if not self.world_on():
            return 409, {'ok': False, 'why': 'the game is switched off'}
        op = body.get('op') if isinstance(body, dict) else None
        try:
            if op in ('give', 'take'):
                self._nook_things(op, body)
            elif op == 'ask_picture':
                why = self.nook_inbox()
                if why:
                    return 503, {'ok': False, 'why': why}
                return 200, {'ok': True, 'already': not nookmap.ask(self.adb, body.get('name'), int(self.clock()), self._ask_claude)}
            else:
                got = nookmap.change(self.adb, body, self._own_pictures())
                if got['renamed']:
                    old, new = got['renamed']

                    def move(state):
                        if (state.get('world') or {}).get('spot') == old:
                            state['world']['spot'] = new
                    self.stores[KEY].update_state(move)
                if got['gone'] or got['renamed'] or op == 'edit_place':
                    try:
                        self._world(lambda w, now: None)      # sends her out of it, should she be there and it is gone or shut
                    except WorldError:
                        pass
        except (nookmap.MapError, WorldError) as e:
            return 400, {'ok': False, 'why': str(e)}
        return 200, {'ok': True}

    def _nook_things(self, op, body):
        who = body.get('resident')
        if who not in town.RESIDENTS or not town.lives(self.opts, who):
            raise nookmap.MapError('nobody of that name lives in the town')
        if op == 'give':
            name, note = nookmap.item(body)
            self._world(lambda w, now: nookmap.give(w, now, name, note), who=who)
        else:
            self._world(lambda w, now: nookmap.take(w, body.get('name')), who=who)

    def _world_residents(self, known):
        """Where everybody who lives in the town is, each from their own saved world."""
        def read(w, now):
            trip, away = w.get('trip'), w.get('holiday')
            if away:
                node = away.get('spot') if away.get('spot') in bay.PLACES else away['to']
            elif w.get('hike'):
                node = HIKE[max(hike_at(w, now), 1) - 1][0]
            else:
                at = trip['from'] if trip else w['place']
                node = w.get('spot') if not trip and at == 'town' and w.get('spot') in known else TOWN_NAME if at == 'town' else at
            text = self._world_where(w, now)
            if who in spots and not (away or w.get('hike') or trip):      # a neighbour is where their diary says
                spot = spots[who]['place']
                node = 'home' if spot == neighbours.HERS else spot if spot in known else TOWN_NAME
                text = '%s (%s)' % (neighbours.place_words(spot, who), spots[who]['doing'])
            return node, text, nookmap.belongings(w)
        out = []
        try:
            spots = self.whereabouts()
        except Exception as e:
            ihlog.report(self.log, 'map: neighbours', e)
            spots = {}
        for who in town.RESIDENTS:
            if not town.lives(self.opts, who) or (who in neighbours.KEYS and who not in self.opts.get('town_residents', ()) and who not in self.neighbours_here()):
                continue
            try:
                node, where, things = self._world(read, save=False, who=who)
            except Exception as e:
                self.log('persona %s: map marker left out (%s)' % (who, type(e).__name__))
                node, where, things = None, 'somewhere (their saved world cannot be read)', None
            out.append({'key': who, 'name': who.capitalize(), 'node': node, 'where': where, 'belongings': things})
        return out

    def world_work(self, job):
        def go(w, now):
            minutes, pay = work(w, now, job, self.tz)
            return 'You are %s. %d buttons when it ends (%d minutes).' % (self._world_where(w, now), pay, minutes)
        return self._world(go)

    def world_buy(self, item):
        if item == REMEDY:
            return self._world_remedy()
        def go(w, now):
            on_card, in_purse = w.get('current', 0), w['coins']
            got = buy(w, now, item, self.tz)
            if w.get('current', 0) < on_card:
                paid = ' Paid by card.' if w['coins'] == in_purse else ' Your card took what it had and you paid the rest in cash.'
            else:
                paid = ' Your card was declined (not enough in the account), so you paid cash.' if on_card and w['coins'] < in_purse else ''
            if got == 'owned':
                return 'You already have %s: nothing paid.' % item
            away = w.get('holiday')
            if away and away['to'] == bay.TOWN and got in ('bought', 'done', 'won', 'played'):
                done = {'bought': 'You paid for %s.' % item, 'done': 'You did that: %s. It is free.' % item,
                        'won': 'The claw held on: you won a %s.' % bay.PRIZE, 'played': 'The claw let go this time.'}[got]
                return '%s %d buttons of holiday money left, and %d buttons in your purse.' % (done, holiday_money(away), w['coins'])
            if got in ('ordered', 'waiting'):
                return 'Your camera is coming by mail order: it arrives on %s. %s %s.' % (
                    self._world_date(w['order']['arrives'], now), 'You have paid.' if got == 'ordered' else 'Nothing more paid.', left(w))
            said = 'You bought %s and have %s.%s' % (item, left(w), paid)
            if (w.get('found') or {}).get('at') == int(now):
                said += ' ' + w['found']['text']
            if item in daysout.OUTINGS:
                return '%s You are off: %s. The coach brings you home by itself.' % (said, daysout.words(item))
            if item in towncalendar.EVENTS:
                return '%s You are %s: %s. It ends by itself.' % (said, towncalendar.EVENTS[item][6], towncalendar.words(item))
            if item in activities.ACTIVITIES:
                if item == 'cinema ticket':
                    said += ' This week it is "%s". A tub of popcorn comes with it (clara_world treat).' % activities.film(now)
                return '%s You are %s: %s. It ends by itself.' % (said, activities.ACTIVITIES[item][4], activities.words(item))
            if item in rewards.TREATS:
                mood = rewards.TREATS[item][2]
                if rewards.TREATS[item][3] == 'now':
                    return '%s You are %s.' % (said, rewards.effect(item))
                return '%s Enjoy it %s with clara_world treat: %s (you have %d).' % (
                    said, 'anywhere' if rewards.TREATS[item][3] == 'pocket' else 'at home', rewards.effect(item), w['treats'][item])
            if item in rewards.BOUGHT:
                mood = rewards.BOUGHT[item]
                return '%s You are %s for %d hours.' % (said, rewards.MOODS[mood][0], rewards.MOODS[mood][1])
            return said
        return self._world(go)

    def world_dances(self):
        """The dance movements she has learned (none when the game is off or cannot be read)."""
        if not self.world_on():
            return ()
        try:
            return tuple(self._world(lambda w, now: w.get('dances') or [], save=False))
        except Exception as e:
            self.log('persona %s: dances left out (%s)' % (KEY, type(e).__name__))
            return ()

    def world_treat(self, item):
        def go(w, now):
            minutes = treat(w, item, now)
            if not minutes:
                return 0, 'You enjoy one of your %s: you are %s.' % (item, rewards.effect(item))
            return w['treat']['until'], 'You are %s. In %d minutes you are %s; it happens by itself.' % (
                rewards.TREATS[item][7], minutes, rewards.effect(item))
        until, said = self._world(go)
        if until:
            kettle = rewards.TREATS[item][6] == 'kitchen'
            self._cure_screen('treat', rewards.TREATS[item][6], until=until, gesture='make_tea' if kettle else None)
        return said

    def world_lesson(self):
        def go(w, now):
            minutes = driving_lesson(w, now, self.tz)
            return 'You are %s. %s; the lesson takes %d minutes.' % (self._world_where(w, now), left(w), minutes)
        return self._world(go)

    def world_repair(self):
        def go(w, now):
            if repair_car(w, now, self.tz) == 'owned':
                return 'Your car is already mended: nothing paid.'
            return 'Your car is mended. You have %s. Next: fuel.' % left(w)
        return self._world(go)

    def world_fuel(self):
        def go(w, now):
            if fill_up(w, now, self.tz) == 'owned':
                return 'The tank is already full: nothing paid.'
            return 'Your car has fuel for %d trips. You have %s.' % (TANK, left(w))
        return self._world(go)

    def world_travel(self):
        """For her screen (task 918): 'way|to|minutes left' while she is on the way, else ''."""
        if not self.world_on():
            return ''
        def read(w, now):
            t = w.get('trip')
            leg = t and journey.leg_at(t.get('legs'), now)
            if not t or (leg and leg[0] != t['by']):             # indoors, at the stop or crossing the square: not under way
                return ''
            return '%s|%s|%d' % (t['by'], t['to'], max(1, int(-(-(t['arrives'] - now) // 60))))
        try:
            return self._world(read, save=False)
        except Exception as e:
            self.log('persona %s: travel left out (%s)' % (KEY, type(e).__name__))
            return ''

    def screen_wear(self, picture):
        """The clothes for one small-body scene picture ('bike-v2-front.png'), None for every other picture."""
        if '-v2' not in picture or not self.world_on():
            return None
        owned = self._world(lambda w, now: list(w.get('things', {})), False)
        walking = picture.split('-v2')[0] in [slug(s) for s, _, _ in HIKE]
        return self.screen_outfit.wear(owned, walking)

    def _neighbours_in(self, spot, w):
        """The other residents in this place now; none when that cannot be worked out."""
        try:
            return self.neighbours_at(spot, w.get('plans', []))
        except Exception as e:
            ihlog.report(self.log, 'persona %s: neighbours left out' % KEY, e)
            return []

    def _neighbour_rows(self, w):
        try:
            return self.neighbour_rows(w.get('plans', []))
        except Exception as e:
            ihlog.report(self.log, 'persona %s: neighbours left out' % KEY, e)
            return {}

    def world_place(self):
        """For her screen (task 920): the name of the picture for where she is (a town place or a scene), else '' (her own room)."""
        if not self.world_on():
            return ''
        import place_picture                   # here: it reads world
        def read(w, now):
            away, trip = w.get('holiday'), w.get('trip')
            if away and away.get('by') == 'train':
                if now < away['lands'] or now >= away['back'] - RIDE_MINUTES * 60:
                    return 'train-ride'
                if away.get('in_bed'):
                    return 'hotel-room'
                if away.get('spot') in bay.PLACES:
                    return place_picture.moving(bay.slug(away['spot'], now - away['at']))
                return slug(away['to'].lower())
            if away:
                # there: train, then flight; the holiday; home: flight, then train
                train, flight = TRAIN_MINUTES * 60, FLIGHT_MINUTES * 60
                if now < away['flies'] or now >= away['back'] - train:
                    return 'train-ride'
                if now < away['lands'] or now >= away['back'] - train - flight:
                    return 'flying'
                return 'hotel-room' if away.get('in_bed') else slug(away['to'].lower())
            out = (w.get('activity') or {}).get('item')
            if out in daysout.OUTINGS:
                return place_picture.moving(daysout.SLUGS[out])
            if out in towncalendar.EVENTS:
                return place_picture.moving(towncalendar.SLUGS[out])
            if w.get('hike'):
                return slug(HIKE[max(hike_at(w, now), 1) - 1][0])   # the last stop she reached (the first while setting out)
            if trip:
                leg = journey.leg_at(trip.get('legs'), now)
                leg = leg[0] if leg else trip['by']
                return _leg_picture(leg) if leg not in WAYS else leg
            if w['place'] != 'town':
                return ''
            if w.get('stroll'):
                leg = journey.leg_at(w['stroll'].get('legs'), now)
                return _leg_picture(leg[0] if leg else 'walk')
            spot = w.get('spot')
            if spot in TOWN or spot in neighbours.OWNERS:
                by_her = tuple(phones.with_her(w))
                by_her += tuple(n for n in (neighbours.NUMBERS[k] for k in self._neighbours_in(spot, w)) if n not in by_her)
            if spot in neighbours.OWNERS:
                place_picture.NEAR = frozenset(by_her)
                return place_picture.house(spot, by_her, neighbours.MESS_ENDS[self.house_mess(neighbours.OWNERS[spot])])
            if spot in TOWN:
                place_picture.NEAR = frozenset(by_her)      # those she is meeting are drawn by her, taller
                shown = customers.picture(spot, local(now, self.tz), HOURS, by_her)      # task 925: with who is in
                return place_picture.moving(shown) if spot in activities.PLACES else shown
            own = self._nook()['pictures'].get(w.get('spot')) if w.get('spot') else None      # an imported picture of the owner's place
            return own if own and os.path.exists(os.path.join(self._own_pictures(), own + '.png')) else 'town-centre'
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
            away = w.get('holiday')
            if w.get('hike'):
                return 'you are out on your hike'
            return ('you are out for the day' if away.get('day') else 'you are away on holiday') if away else ''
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
            own = self._nook()
            graph = nookmap.graph(own)
            seen = self.stores[KEY].state().get('feelings') or {}
            return {'ok': True, 'on': True, 'name': WORLD_NAME, 'house': houserooms.view(seen, now, here == 'home'), 'graph': graph, 'no_inbox': self.nook_inbox(),
                    'residents': self._world_residents({n['id'] for n in graph['nodes']}), 'buttons': bank.funds(w), 'where': self._world_where(w, now), 'here': here,
                    'journey': {'to': PLACE_NAMES.get(trip['to'], trip['to']), 'by': trip['by'],
                                'arrives': (self.now() + datetime.timedelta(seconds=trip['arrives'] - now)).strftime('%H:%M')} if trip else None,
                    'town': {'name': TOWN_NAME, 'places': [{'name': n, 'what': own['whats'].get(n, t), 'here': here == 'town' and w.get('spot') == n} for n, t in TOWN.items()]},
                    'hike': {'miles': HIKE_MILES, 'stops': [{'name': s, 'here': bool(walk) and reached == i + 1, 'passed': i < reached} for i, (s, _, _) in enumerate(HIKE)]},
                    'job': w.get('job'),
                    'holidays': [{'name': n, 'price': p, 'by': 'plane' if n in ABROAD else 'train', 'here': bool(away) and away['to'] == n,
                                  'ticket_from': self._world_date(ticket['from'], now) if ticket and ticket['to'] == n else None,
                                  'visited': n in w.get('holidays', [])} for n, p in HOLIDAYS.items()]}
        try:
            return self._world(read, save=False)
        except Exception as e:
            self.log('persona %s: map left out (%s)' % (KEY, type(e).__name__))
            return {'ok': False, 'why': 'the saved world cannot be read'}

    def _world_nudge(self, w, now, cold=0):
        """At home: a shift day she has not worked yet, or news that the boss let her go (for three days)."""
        d, job, gone = local(now, self.tz), w.get('job'), w.get('sacked')
        today = d.date().isoformat()
        if job and workrules.works_on(job, d.date()) and today not in w.get('worked', []) and today not in w.get('sick', []) and w.get('note', '') < today:
            if d.hour * 60 + d.minute <= workrules.JOBS[job]['start'] * 60 + workrules.LATE_MINUTES:
                return JOB_TEXT % ('today is one of your shift days at the %s. To keep the job, start your shift there at %s (later than that is LATE: your boss is cross and docks your pay, and after %s the shift is missed); you will be in your uniform (%s). From town, or after your morning, you go and clock on by yourself.%s'
                                   % (job, workrules.start_words(job), workrules.late_words(job), workrules.JOBS[job]['uniform'], SICK_TEXT if cold else ''))
        if not job and gone and not w.get('application') and (d.date() - datetime.date.fromisoformat(gone['on'])).days <= 3:
            return JOB_TEXT % ('the %s has let you go because you missed too many shifts. You can apply for another job (clara_world apply).' % gone['job'])
        return ''

    def clothes_cost(self, slot):
        """-> (price of a new thing in this slot, her coins), or None when clothes are free (game off, not a wardrobe slot, or a
        world that cannot be read: a broken game never locks her wardrobe)."""
        if slot not in CLOTHES_PRICES or not self.world_on():
            return None
        try:
            return CLOTHES_PRICES[slot], self._world(lambda w, now: bank.funds(w), save=False)
        except Exception as e:
            self.log('persona %s: clothes price left out (%s)' % (KEY, type(e).__name__))
            return None

    def clothes_pay(self, slot, name):
        """Charge for a kept wardrobe thing. -> words for what is left."""
        def pay(w, now):
            spend(w, now, CLOTHES_PRICES[slot], 'new %s: %s' % ('outfit' if slot == 'torso' else 'accessory', name))
            return left(w)
        return self._world(pay)

    def world_line(self, key):
        """The sentence added to her behaviour block ('' at home and when the game is off); for another persona, the town news
        it sent itself (neighbours.py)."""
        if key != KEY:
            return self.neighbour_line(key)
        if not self.world_on():
            return ''
        try:
            cold = self.world_cold()
            state_of = self.stores[KEY].state().get('feelings') or {}
        except Exception as e:
            self.log('persona %s: world line left out (%s)' % (KEY, type(e).__name__))
            return ''

        def line(w, now):
            if w['place'] == 'home' and not w.get('trip') and not w.get('holiday') and (routine.step(w.get('routine'), now)[0] != 'up' or w.get('busy')):
                nudge = self._world_nudge(w, now, cold)
                if nudge and routine.step(w.get('routine'), now)[0] == 'bed':
                    nudge += ' Getting ready takes %d minutes: clara_world get_up in time.' % routine.minutes(routine.MORNING)
                return ' '.join(x for x in (AWAY_TEXT % self._world_where(w, now), nudge) if x)
            if not w.get('trip') and not w.get('shift') and not w.get('hike') and not w.get('holiday') and w['place'] == 'home':
                news = newsletter.fresh(w['post_from'], w.get('post_read', 0), now, self.tz)
                nudge = self._world_nudge(w, now, cold)
                ill = JOB_TEXT % REMEDY_TEXT if cold == 2 and state_of.get('remedy') != state_of.get('since') else ''
                return ' '.join(x for x in (nudge, JOB_TEXT % (NEWS_TEXT % news) if news else '', ill) if x)
            spot = w.get('spot')
            inside = customers.told(customers.present(spot, local(now, self.tz), HOURS), {n: serving.name_of(n) for n in serving.met(w)}) if spot in HOURS else ''
            by = [self.neighbour_names()[k] for k in self._neighbours_in(spot, w)] if spot and not w.get('trip') else []
            return (AWAY_TEXT % self._world_where(w, now) + (NEIGHBOUR_TEXT % ' and '.join(by) if by else '')
                    + (CUSTOMER_TEXT % (spot, inside) if inside else '')
                    + (COUNTER_TEXT if inside and spot in serving.NEEDS and (w.get('shift') or {}).get('job') == spot else '')
                    + (SIGNAL_TEXT if w.get('hike') else ''))
        def with_news(w, now):
            new = lambda what: (local(now, self.tz).date() - datetime.date.fromisoformat(w[what]['opened'])).days < BANK_NEWS_DAYS
            return ' '.join(x for x in (line(w, now), BANK_TEXT % bank.OPENING if new('bank') else '', CARD_TEXT if new('card') else '') if x)
        try:
            return self._world(lambda w, now: ' '.join(x for x in (punctual.line(w, now, self.tz), (with_news(w, now) + phones.line(w, now, self.tz)
                                                                    + needs.want_line(w, local(now, self.tz))).strip()) if x), save=False)
        except Exception as e:     # a game must never stop her prompt
            self.log('persona %s: world line left out (%s)' % (KEY, type(e).__name__))
            return ''

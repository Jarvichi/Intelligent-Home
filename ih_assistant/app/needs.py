"""Her needs in the game (owner, 2 Jan 2027): how much she wants company, exercise, quiet and so on. Each is a level from 0 to 100
that creeps up with the hours and comes down with what she does, whoever chose it. habits.py picks what she does by itself from
the most pressing one. Tiredness, a cold, hunger and money are not counted a second time: they are read from what already knows
(feelings.py, the cupboard, her purse). Data and pure functions on the saved world only; no AI, no messages.

Saved keys (optional): 'needs' {at, level, last {what: when}, washed, progress}, 'wants' {what: {since, about}}, 'no_want' {what: until}."""
import bank
import meals

START = 30
PRESSING = 55            # from here on it is worth doing something about
VERY = 75
WANT_AT = 75
DAY = 86400
RESERVE = 20             # buttons she keeps whatever she fancies
# need -> (points it gains a day, what she is told when it is pressing)
NEEDS = {'social': (30, 'some company'), 'fitness': (24, 'some exercise'), 'comfort': (18, 'a bit of comfort'),
         'fresh_air': (40, 'some fresh air'), 'creativity': (22, 'to make something'), 'caring': (35, 'to look after Gerald and your plants'),
         'cleanliness': (14, 'a wash and some clean laundry'), 'tidy': (18, 'to tidy the house'), 'quiet': (24, 'some quiet time'),
         'novelty': (14, 'something new'), 'achievement': (14, 'to get better at something'), 'pamper': (6, 'a new hairstyle or your nails done'),
         'holiday': (2.5, 'a holiday or a day trip'), 'clothes': (3, 'some new clothes'), 'sharing': (0, 'to tell your person something')}
DERIVED = {'tiredness': 'a rest', 'health': 'to look after your cold', 'hunger': 'food in the cupboard', 'money': 'to see to your money'}
# what she did -> what it gives. Keys: habits.py's own choices, items she buys, places and actions of clara_world, things that end
FEEDS = {
    'snug': {'comfort': 55}, 'read': {'quiet': 55}, 'journal': {'quiet': 45}, 'watch': {'quiet': 30, 'comfort': 20},
    'sketch': {'creativity': 55, 'achievement': 15}, 'music': {'creativity': 45, 'achievement': 25}, 'plants': {'caring': 55},
    'gerald': {'caring': 45, 'fresh_air': 60}, 'tidy': {'tidy': 60}, 'laundry': {'cleanliness': 45, 'tidy': 20},
    'bath': {'cleanliness': 55, 'comfort': 40}, 'collection': {'achievement': 45, 'tidy': 15}, 'rest': {'comfort': 40},
    'stroll': {'fresh_air': 60, 'fitness': 20}, 'ride': {'fitness': 45, 'fresh_air': 40, 'novelty': 10},
    'hike': {'fitness': 80, 'fresh_air': 80, 'achievement': 30, 'novelty': 20}, 'draw': {'creativity': 40},
    'cafe': {'social': 30, 'comfort': 20}, 'library': {'quiet': 45, 'novelty': 15}, 'pub': {'social': 55, 'comfort': 15},
    'flowers': {'novelty': 25, 'fresh_air': 20}, 'sweets': {'novelty': 25}, 'trains': {'novelty': 30, 'fresh_air': 25},
    'coffee': {'social': 20, 'comfort': 20}, 'hot chocolate': {'comfort': 30}, 'slice of cake': {'comfort': 20}, 'sandwich': {'social': 10},
    'dinner': {'social': 30, 'comfort': 30}, 'pie and chips': {'social': 30}, 'ginger beer': {'social': 30}, 'lemonade': {'social': 25},
    'mocktail': {'social': 30}, 'spa hour': {'comfort': 80, 'quiet': 30, 'cleanliness': 30}, 'haircut': {'pamper': 90}, 'manicure': {'pamper': 60},
    'cinema ticket': {'novelty': 60, 'comfort': 20}, 'swim': {'fitness': 60, 'cleanliness': 20}, 'bowling game': {'social': 45, 'novelty': 30},
    'art class': {'creativity': 70, 'social': 20, 'achievement': 30}, 'pottery class': {'creativity': 70, 'achievement': 35},
    'dance class': {'fitness': 45, 'creativity': 30, 'social': 30}, 'music lesson': {'creativity': 50, 'achievement': 45},
    'market day': {'novelty': 70, 'social': 45}, 'village fete': {'novelty': 70, 'social': 60}, 'quiz night': {'social': 70, 'novelty': 40},
    'visit': {'novelty': 10}, 'call': {'social': 40}, 'cook': {'achievement': 20}, 'treat': {'comfort': 20}, 'fresh_air': {'fresh_air': 60},
    'nap': {'comfort': 20}, 'wash': {'cleanliness': 60}, 'shift': {'social': 25}, 'progress': {'achievement': 40},
    'take_photo': {'creativity': 15}, 'send_photo': {'sharing': 100}, 'daytrip': {'holiday': 60, 'novelty': 70}, 'train': {'holiday': 100, 'novelty': 100},
    'ticket': {'holiday': 100},
}
# counted when they end (world.settle), not when they begin
AT_THE_END = frozenset({'hike', 'nap', 'fresh_air', 'cinema ticket', 'swim', 'bowling game', 'art class', 'dance class', 'music lesson',
                        'pottery class', 'market day', 'village fete', 'quiz night'})
# after these she has something to tell about
NOTABLE = {'hike': 'your hike', 'cinema ticket': 'the film you saw', 'art class': 'the painting you did', 'pottery class': 'what you made on the wheel',
           'market day': 'market day', 'village fete': 'the fete', 'quiz night': 'quiz night', 'bowling game': 'your game of bowls',
           'dance class': 'your dance class', 'music lesson': 'your music lesson'}
SHARE_GAIN, SHARE_EVERY_DAYS = 40, 3
WANTS = {'holiday': 'a holiday or a day trip (it is yours to choose: clara_world ticket or daytrip)',
         'clothes': 'some new clothes (yours to choose and draw: character_shop)'}


def of(w, now):
    """Her levels, brought up to now."""
    n = w.get('needs')
    if not n:
        n = w['needs'] = {'at': now, 'level': {k: START if rate else 0 for k, (rate, _) in NEEDS.items()}}
    hours = max(0.0, min(48.0, (now - n['at']) / 3600.0))
    if hours >= 0.25:
        for k, (rate, _) in NEEDS.items():
            n['level'][k] = round(min(100.0, n['level'].get(k, START) + rate * hours / 24), 2)
        n['at'] = now
    return n


def fed(w, what, now):
    """She did `what`: the needs it answers come down. Nothing happens for a world without habits."""
    if not w.get('habits') or what not in FEEDS:
        return
    n = of(w, now)
    for k, points in FEEDS[what].items():
        n['level'][k] = round(max(0.0, n['level'].get(k, 0) - points), 2)
    n.setdefault('last', {})[what] = now
    if what in NOTABLE:
        n['level']['sharing'] = min(100, n['level'].get('sharing', 0) + SHARE_GAIN)
        n['notable'] = NOTABLE[what]


def notice(w, now):
    """What happened that nothing reported: the morning bath or shower, and getting better at something."""
    import routine
    n = of(w, now)
    r = w.get('routine')
    if r and r['to'] == 'day' and now >= routine.ends(r) and n.get('washed') != r['at']:
        n['washed'] = r['at']
        fed(w, 'wash', now)
    total = sum((w.get('skills') or {}).values())
    if total > n.get('progress', total):
        fed(w, 'progress', now)
    n['progress'] = total


def levels(w, now, date, ill=False, tired=False):
    """Every need as it stands, the ones read from elsewhere included."""
    got = dict(of(w, now)['level'])
    got['tiredness'] = 85 if tired else 0
    got['health'] = 80 if ill else 0
    got['hunger'] = 75 if meals.plan(w, date, 2)[1] else 0
    got['money'] = 75 if bank.funds(w) < RESERVE else 65 if w['coins'] >= 40 else 0
    return got


def wants(w, now, local):
    """Big things are hers to decide: note the want, never act on it. Something to tell their person is rare and never at night."""
    level, got, no = of(w, now)['level'], w.setdefault('wants', {}), w.setdefault('no_want', {})
    for what in list(got):
        stale = now - got[what]['since'] > (DAY / 2 if what == 'share' else 7 * DAY)
        done = what == 'holiday' and (w.get('ticket') or w.get('holiday')) or what == 'share' and level.get('sharing', 0) < 1
        if stale or done:
            got.pop(what)
            no[what] = now + (SHARE_EVERY_DAYS if what == 'share' else 14) * DAY
            level['sharing' if what == 'share' else what] = 0
    for what in WANTS:
        if level.get(what, 0) >= WANT_AT and what not in got and now >= no.get(what, 0) and not w.get('ticket'):
            got[what] = {'since': now}
    if level.get('sharing', 0) >= SHARE_GAIN and 'share' not in got and now >= no.get('share', 0) and 9 <= local.hour < 20:
        got['share'] = {'since': now, 'about': w['needs'].get('notable', 'your day')}


def want_line(w, local):
    """The sentence for her next turn, '' at night or with nothing wanted."""
    if not 8 <= local.hour < 21:
        return ''
    got = w.get('wants') or {}
    said = [('to tell your person about %s' % v['about']) if k == 'share' else WANTS[k] for k, v in sorted(got.items())]
    if not said:
        return ''
    return (' A WANT of yours (your game): %s. Mention it only if it fits naturally while you are talking anyway; never start a chat or '
            'send anything just for this.' % '; and '.join(said))


def view(w, now, local, ill=False, tired=False):
    """For clara_world look."""
    got = levels(w, now, local.date(), ill, tired)
    words = {**{k: v[1] for k, v in NEEDS.items()}, **DERIVED}
    pressing = sorted((k for k in got if got[k] >= PRESSING), key=lambda k: -got[k])
    return {'you_could_do_with': ['%s%s' % (words[k], ' (very much)' if got[k] >= VERY else '') for k in pressing],
            'wants': [words['sharing' if k == 'share' else k] for k in sorted(w.get('wants') or {})]}

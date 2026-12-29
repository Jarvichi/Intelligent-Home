"""Clara's garden on her screen (task #899): reading what the screen says is growing, and the silent daily nudge.

The screen keeps and grows the garden. Its sensor reads like
"1 sunflower (leaves, day 5 of 12, droopy, weeds); 2 empty; 3 tulip (dead); 4 pumpkin (shoot, day 6 of 34, nibbled); food: yes".
Old age (task #905): "(flower, day 12 of 12, fading)" and then "(dead, died of old age)"."""
import re

ENTITY = 'sensor.clara_screen_clara_garden'
NUDGE_AT, NUDGE_LATEST = 10 * 60, 12 * 60          # minutes of the day
NEEDS = {'droopy': 'is drooping (water it)', 'weeds': 'has weeds (weed it)', 'nibbled': 'has Gerald nibbling it (shoo him)',
         'dead': 'is dead (plant something new, or clear it)'}
OLD_AGE = 'died of old age'                         # comes with 'dead'
OLD = 'has died of old age (plant something new, or clear it)'
BED_RE = re.compile(r'^([1-4]) (?:empty|([a-z]+) \(([^)]*)\))$')


def beds(text):
    """-> {spot: (plant or None, set of words)}; {} when the text is not a garden."""
    out = {}
    for part in str(text or '').split('; '):
        m = BED_RE.match(part)
        if m:
            out[int(m.group(1))] = (m.group(2), set(w.strip() for w in (m.group(3) or '').split(',')))
    return out


def food(text):
    """-> True / False: a bag of plant food is left this week; None = the screen does not say (older firmware)."""
    t = str(text or '')
    return True if t.endswith('; food: yes') else False if t.endswith('; food: no') else None


# ---- task #906: harvesting and what she makes of it. The screen keeps it; its sensor reads "soup:2;lantern:off" (days left,
# off = spoilt, wilted or rotten) or "empty".
PANTRY_ENTITY = 'sensor.clara_screen_clara_pantry'
THINGS = {   # name -> (where it is kept, words for it)
    'pumpkin': ('shelf', 'a pumpkin on your kitchen shelf'), 'strawberries': ('shelf', 'strawberries on your kitchen shelf'),
    'soup': ('shelf', 'pumpkin soup on your kitchen shelf'), 'jam': ('shelf', 'strawberry jam on your kitchen shelf'),
    'lantern': ('porch', 'a carved lantern on your porch'), 'lavender': ('hooks', 'lavender drying in your kitchen'),
    'sunflower': ('sill', 'sunflowers in a vase on your window sill'), 'tulip': ('sill', 'tulips in a vase on your window sill'),
    'daffodil': ('sill', 'daffodils in a vase on your window sill')}
ROOM = {'shelf': 3, 'hooks': 2, 'sill': 3, 'porch': 2}
FULL = {'shelf': 'your kitchen shelf is full (eat or cook something first)', 'hooks': 'your drying rail is full',
        'sill': 'your window sill is full of vases', 'porch': 'your porch already has two lanterns'}
GIVES = {'strawberry': 'strawberries'}   # a plant gives the thing of the same name, but for this
MAKE_FROM = {'soup': 'pumpkin', 'lantern': 'pumpkin', 'jam': 'strawberries'}
EAT = ('soup', 'jam', 'strawberries')


def pantry(text):
    """-> [(thing, days left or None when it is off)]; None = the screen does not say (older firmware, or off)."""
    t = str(text or '')
    if t == 'empty':
        return []
    out = []
    for part in t.split(';'):
        name, _, left = part.partition(':')
        if name not in THINGS or not (left == 'off' or left.isdigit()):
            return None
        out.append((name, None if left == 'off' else int(left)))
    return out


def pantry_words(items):
    if not items:
        return 'you have nothing put by'
    return 'you have ' + '; '.join('%s (%s)' % (THINGS[n][1], 'gone off' if left is None else '%d more day%s' % (left, '' if left == 1 else 's'))
                                   for n, left in items)


def has_room(items, thing):
    where = THINGS[thing][0]
    return sum(1 for n, _ in items if THINGS[n][0] == where) < ROOM[where]


def has_good(items, thing):
    return any(n == thing and left is not None for n, left in items)


def needs(text):
    """-> what needs doing, one phrase each. The plant food is her own choice and never counts."""
    return ['spot %d (%s) %s' % (spot, plant, OLD if word == 'dead' and OLD_AGE in words else NEEDS[word])
            for spot, (plant, words) in sorted(beds(text).items()) for word in NEEDS if plant and word in words]

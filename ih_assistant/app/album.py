"""Collections (owner, 1 Jan 2027: the world roadmap, stage 4): two sticker pages, a shelf of shells and fossils and stamps from
trips. Rewards are code, not prompt: the same every time, with no AI calls.

Nothing new to buy or do: they come by themselves from what she does already. A sticker for the first time at each thing to do and
for the first treat from each shop, a fossil from a hike, a shell from Lantern Bay and a stamp for each place she has been. A full
set leaves her proud, with a rosette for her hallway and a box of truffles, once. Nothing is lost, and nothing runs out.

Saved in the world as the optional keys 'album' {set: [things, in order]} and 'found' {at, move, text} (what came last)."""
import datetime

import rewards

# set -> (what it is called, the things in it)
SETS = {
    'town': ('town stickers', ('swim', 'bowling game', 'cinema ticket', 'art class', 'dance class', 'pottery class')),
    'treats': ('treat stickers', ('bakery', 'ice-cream van', 'sweet shop', 'flower stall', 'pharmacy', 'cafe')),
    'shells': ('shell shelf', ('scallop', 'cockle', 'whelk', 'limpet', 'starfish')),
    'fossils': ('fossil shelf', ('ammonite', 'shark tooth', 'fern fossil', 'trilobite', 'belemnite')),
    'stamps': ('travel stamps', ('Bramble Hill', 'Lantern Bay', 'Snowcap Peak', 'Sunny Sprocket Land')),
}
HOW = {'town': 'a sticker the first time at each thing to do in town', 'treats': 'a sticker for the first treat from each shop',
       'shells': 'one comes home with you from Lantern Bay', 'fossils': 'one turns up on each hike',
       'stamps': 'one for each place you walk or travel to'}
# set -> the movement on her screen that shows it off (pictures and movements come from the screen's card)
MOVES = {'town': 'sticker_book', 'treats': 'sticker_book', 'shells': 'hold_shell', 'fossils': 'hold_fossil', 'stamps': 'stamp_album'}
ROSETTE_MOVE = 'rosette'
PRIZE = 'chocolate truffles'                       # a box of them (rewards.TREATS) with each full set
SHELF = ('shells', 'fossils')                      # what is seen in her snug
HIKE_STAMP = 'Bramble Hill'
SHELLS_A_HOLIDAY = 3


def has(w, page):
    return (w.get('album') or {}).get(page) or []


def full(w, page):
    return len(has(w, page)) >= len(SETS[page][1])


def add(w, page, thing, at):
    """It is hers: once each. A set this completes gives the reward."""
    things = SETS[page][1]
    mine = w.setdefault('album', {}).setdefault(page, [])
    if thing not in things or thing in mine:
        return
    mine.append(thing)
    name = SETS[page][0]
    said = 'New for your %s: %s (%d of %d)' % (name, thing, len(mine), len(things))
    move = MOVES[page]
    if len(mine) == len(things):
        rewards.grant(w, 'proud', at)
        n = rewards.TREATS[PRIZE][4]
        rewards.held(w)[PRIZE] = min(rewards.POCKET_MAX, rewards.held(w).get(PRIZE, 0) + n)
        said = 'Your %s is complete: a rosette for your hallway and a box of %s, and you are proud.' % (name, PRIZE)
        move = ROSETTE_MOVE
    else:
        said += '.'
    show(w, at, move, said)


def show(w, at, move, said):
    """The newest thing, for her screen and her look (skills.py uses it for a new level too)."""
    old = w.get('found')
    if old and old['at'] == int(at):                  # two at once (a stamp and a fossil): say both, show the better one
        said = old['text'] + ' ' + said
        move = old['move'] if old['move'] == ROSETTE_MOVE else move
    w['found'] = {'at': int(at), 'move': move, 'text': said}


def another(w, page, at):
    """The next one of the set she has not got (shells and fossils turn up one after the other)."""
    thing = next((t for t in SETS[page][1] if t not in has(w, page)), None)
    if thing:
        add(w, page, thing, at)


def activity(w, item, at):
    add(w, 'town', item, at)


def treat(w, item, at):
    """A treat bought: a sticker from its shop."""
    add(w, 'treats', rewards.TREATS[item][0], at)


def hike(w, at):
    add(w, 'stamps', HIKE_STAMP, at)
    another(w, 'fossils', at)


def trip(w, away):
    """Home from a day trip or a holiday (away: the world's 'holiday' as it was)."""
    at = away['back']
    add(w, 'stamps', away['to'], at)
    if away['to'] == 'Lantern Bay':
        nights = 1 if away.get('day') else int((away['back'] - away.get('lands', away['back'])) // 86400)
        for _ in range(max(1, min(nights, SHELLS_A_HOLIDAY))):
            another(w, 'shells', at)


def seed(w, now):
    """The first time: what she did before there was an album counts (what her world still remembers of it)."""
    if 'album' in w:
        return
    w['album'] = {}
    done = [i for i, did in (('swim', w.get('swims')), ('bowling game', w.get('bowling')), ('cinema ticket', w.get('films')),
                             ('dance class', w.get('dances'))) if did]
    made = w.get('made') or []
    done += ['art class'] if any(m.startswith('a painting') for m in made) else []
    done += ['pottery class'] if any(not m.startswith('a painting') for m in made) else []
    for item in done:
        add(w, 'town', item, now)
    if w.get('hikes'):
        add(w, 'stamps', HIKE_STAMP, now)
        for _ in range(min(w['hikes'], len(SETS['fossils'][1]))):
            another(w, 'fossils', now)
    for place in w.get('holidays') or []:
        add(w, 'stamps', place, now)
    w.pop('found', None)          # old news: nothing to show off (and the time of it would move until the world is saved)


def words(w):
    """For her look: how far each set is, and what is still to find."""
    out = {}
    for page, (name, things) in SETS.items():
        mine = has(w, page)
        left = ', '.join(t for t in things if t not in mine)
        out[name] = 'complete (%s)' % ', '.join(mine) if full(w, page) else '%d of %d%s; still to find: %s (%s)' % (
            len(mine), len(things), ' (%s)' % ', '.join(mine) if mine else '', left, HOW[page])
    if (w.get('found') or {}).get('move') in (*MOVES.values(), ROSETTE_MOVE):
        f = w['found']
        out['newest'] = '%s (%s) Show it off: screen_face gesture %s.' % (f['text'], datetime.date.fromtimestamp(f['at']).strftime('%d %B'), f['move'])
    return out


def keepsakes(w, room):
    """-> the see-through pictures (places/keepsakes) of her collections seen in this room."""
    if room == 'snug':
        out = [('shell' if page == 'shells' else 'fossil') + '-%d' % SETS[page][1].index(t) for page in SHELF for t in has(w, page)]
        return ['shelves'] + out if out else []
    if room == 'hallway':
        return ['rosette-%d' % i for i, page in enumerate(SETS) if full(w, page)]
    return []

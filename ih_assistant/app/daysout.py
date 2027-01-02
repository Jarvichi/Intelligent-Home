"""Big days out (owner, 1 Jan 2027: the world roadmap, stage 6): camping, the aquarium, the theatre, the funfair, a farm and a
city break. Rewards are code, not prompt: the same every time, with no AI calls.

She buys the trip at the travel agent (clara_world buy, so there is no new action), the coach takes her, and she is home by
herself when it ends: a good mood that lasts far longer than usual, and the first time a souvenir for her house and her hands.
They cost more than anything in town. Nothing here is lost for not going.

While she is out it is the same 'activity' {item, until} as the things to do (activities.py), so nothing else can start.
Saved besides: 'souvenirs' [trips she has brought something home from, in order]."""
import album
import rewards

LEAVE_FROM, LEAVE_LAST = 9, 13                   # hours: the coach leaves from 9, before 13; so one day out a day
# item -> (where, price, hours away, mood, hours the mood lasts, what she is doing, souvenir)
OUTINGS = {
    'camping trip': ('Pine Hollow campsite', 35, 8, 'relaxed', 24, 'camping', 'a little tin lantern'),
    'aquarium trip': ('the Blue Lagoon aquarium', 30, 5, 'inspired', 24, 'looking round the aquarium', 'a glass fish'),
    'theatre trip': ('the Marigold Theatre', 40, 5, 'inspired', 24, 'at the theatre', 'a signed programme'),
    'funfair trip': ('the Harvest Funfair', 35, 6, 'beans', 24, 'at the funfair', 'a toy elephant you won'),
    'farm trip': ('Buttercup Farm', 25, 5, 'beans', 24, 'helping out on the farm', 'a jar of farm honey'),
    'city break': ('the big city', 80, 8, 'proud', 48, 'seeing the city', 'a snow globe'),
}
# the picture her screen shows while she is there (places/<slug>.png, with moving parts)
SLUGS = {'camping trip': 'campsite', 'aquarium trip': 'aquarium', 'theatre trip': 'theatre', 'funfair trip': 'funfair',
         'farm trip': 'farm', 'city break': 'big-city'}
# the movement that shows her souvenir, hers once she has it (pictures and movements come from the screen's card)
MOVES = {'camping trip': 'show_lantern', 'aquarium trip': 'show_glass_fish', 'theatre trip': 'show_programme',
         'funfair trip': 'show_elephant', 'farm trip': 'show_honey', 'city break': 'show_snow_globe'}
ROOMS = {'camping trip': 'porch', 'aquarium trip': 'library', 'theatre trip': 'cinema', 'funfair trip': 'bedroom',
         'farm trip': 'cellar', 'city break': 'window'}                            # where each souvenir stands
MENU = {item: o[1] for item, o in OUTINGS.items()}


def souvenir(item):
    return 'souvenir-' + SLUGS[item]


def words(item):
    """'8 hours at Pine Hollow campsite, then relaxed for 24 hours'"""
    where, _, away, mood, lasts, _, _ = OUTINGS[item]
    return '%d hours at %s, then %s for %d hours' % (away, where, rewards.MOODS[mood][0], lasts)


def start(w, item, now):
    """She has paid and the coach is off."""
    w['activity'] = {'item': item, 'until': int(now) + OUTINGS[item][2] * 3600}
    w['spot'] = None


def settle(w, item, at):
    """Home again."""
    _, _, _, mood, lasts, _, thing = OUTINGS[item]
    w['place'], w['spot'], w['came_by'] = 'home', None, None
    rewards.grant(w, mood, at, lasts)
    got = w.setdefault('souvenirs', [])
    said = 'You are home from your %s: you are %s for %d hours.' % (item, rewards.MOODS[mood][0], lasts)
    if item not in got:
        got.append(item)
        said += ' You brought home %s.' % thing
        album.show(w, at, MOVES[item], said)
    w['done'] = said


def locked(w, move):
    """The trip a screen movement needs and she has not been on ('' = she may use it)."""
    return next((i for i, m in MOVES.items() if m == move and i not in (w.get('souvenirs') or [])), '')


def look(w):
    """For her look: what each costs and gives, and what she has brought home."""
    out = {i: '%d buttons: %s' % (o[1], words(i)) for i, o in OUTINGS.items()}
    out['how'] = ('clara_world buy at the travel agent, leaving from %d:00 and before %d:00, not on a shift day; the coach brings you home. '
                  'A souvenir the first time.' % (LEAVE_FROM, LEAVE_LAST))
    got = w.get('souvenirs') or []
    if got:
        out['souvenirs'] = '; '.join('%s (screen_face gesture %s)' % (OUTINGS[i][6], MOVES[i]) for i in got)
    found = w.get('found')
    if found and found['move'] in MOVES.values():
        out['newest'] = '%s Show it off: screen_face gesture %s.' % (found['text'], found['move'])
    return out


def keepsakes(w, room):
    """-> the see-through pictures (places/keepsakes) of the souvenirs seen in this room."""
    return [souvenir(i) for i in (w.get('souvenirs') or []) if ROOMS[i] == room]

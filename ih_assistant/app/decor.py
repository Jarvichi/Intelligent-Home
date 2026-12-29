"""Clara's own decorations on her screen (task #907): what the screen says is up, and the silent daily nudge.

The screen keeps them and knows the seasons. Its sensor reads "none" (no season on, nothing up) or
"season;up;not up;status;last day", for example "christmas;tree;lights,stockings;on;2027-01-06".
status: new (the season is on and she has not decorated), on (she has), over (the season has ended, things are still up)."""

ENTITY = 'sensor.clara_screen_clara_decorations'
SERVICE = 'clara_screen_decorate'                  # esphome action
NUDGE_AT, NUDGE_LATEST = 10 * 60, 19 * 60          # minutes of the day
SEASONS = {'christmas': ('tree', 'lights', 'stockings'), 'valentine': ('roses', 'hearts', 'wreath'),
           'easter': ('basket', 'bunting', 'eggs'), 'summer': ('flowers', 'flags', 'kite'),
           'halloween': ('pumpkins', 'cobwebs', 'bats')}      # as esphome clara_decor.h
ITEMS = tuple(n for names in SEASONS.values() for n in names) + ('all',)


def read(text):
    """-> {'season', 'up', 'down', 'status', 'until'}; season None when there is nothing on; None = not a decorations sensor."""
    t = str(text or '')
    if t == 'none':
        return {'season': None, 'up': [], 'down': [], 'status': 'none', 'until': ''}
    parts = t.split(';')
    if len(parts) != 5 or parts[0] not in SEASONS or parts[3] not in ('new', 'on', 'over'):
        return None
    names = SEASONS[parts[0]]
    up, down = ([n for n in p.split(',') if n in names] for p in parts[1:3])
    return {'season': parts[0], 'up': up, 'down': down, 'status': parts[3], 'until': parts[4]}


def words(d):
    if d['season'] is None:
        return 'no season to decorate for right now, and nothing is up'
    if d['status'] == 'over':
        return '%s is over and these are still up: %s. Take them down' % (d['season'], ', '.join(d['up']))
    return '%s (until %s). Up: %s. Not up: %s' % (d['season'], d['until'], ', '.join(d['up']) or 'nothing',
                                                  ', '.join(d['down']) or 'nothing')


def nudge(d):
    """-> what to tell her, or '' when nothing is due."""
    if d['status'] == 'new':
        return 'It is %s time and you have not decorated yet. You can put up: %s.' % (d['season'], ', '.join(d['down']))
    if d['status'] == 'over' and d['up']:
        return '%s is over and your decorations are still up: %s. Time to take them down.' % (d['season'].capitalize(), ', '.join(d['up']))
    return ''

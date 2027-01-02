"""The town calendar (owner, 1 Jan 2027: the world roadmap, stage 7): market day, the village fete and quiz night, each with
residents in it. Rewards are code, not prompt: the same every time, with no AI calls.

They come round by the calendar. She joins one with clara_world buy while she is in town and it is on (so there is no new
action), once a day each; when it ends it is done by itself: a good mood, the first time something to keep, and at the quiz
sometimes a prize. Missing one costs nothing: there is always the next.

While she is there it is the same 'activity' {item, until} as the things to do (activities.py), so nothing else can start.
Saved besides: 'events' {event: the last date she joined}, 'event_keepsakes' [events she has brought something home from] and
'quizzes' {played, won}."""
import datetime
import random

import album
import rewards

# item -> (where in words, price, town place (None = out in the open), when in words, mood, hours it lasts, what she is doing,
#          what she brings home the first time, who is there with her (invented residents, customers.py))
EVENTS = {
    'market day': ('the market in the square', 5, None, 'every Saturday, 9:00 to 14:00', 'beans', 6, 'browsing the market stalls',
                   'a woven market basket', ('Daisy Thistle', 'Bun Hartley')),
    'village fete': ('the fete on the green', 8, None, 'the first Sunday of each month, 11:00 to 17:00', 'proud', 12, 'at the village fete',
                     'a coconut from the coconut shy', ('Mrs Pennywhistle', 'Mayor Jenkins')),
    'quiz night': ('the quiz at the pub', 4, 'pub', 'Thursdays, join from 18:30 and before 20:00, over at 21:00', 'relaxed', 4,
                   'at quiz night', 'a quiz night mug', ('Professor Nibb', 'Wren Ashby')),
}
# event -> (is it on this date, joining from, last joining) in minutes after midnight
TIMES = {
    'market day': (lambda d: d.weekday() == 5, 9 * 60, 13 * 60),
    'village fete': (lambda d: d.weekday() == 6 and d.day <= 7, 11 * 60, 15 * 60),
    'quiz night': (lambda d: d.weekday() == 3, 18 * 60 + 30, 20 * 60),
}
MINUTES = {'market day': 60, 'village fete': 120}   # how long she stays; the quiz ends at QUIZ_ENDS
QUIZ_ENDS = 21 * 60
QUIZ_ROUNDS, QUIZ_WIN, QUIZ_PRIZE = 30, 22, 12      # questions, right answers that win, buttons
FINDS = ('a paper bag of plums', 'a striped ribbon', 'a wedge of crumbly cheese', 'a bunch of late radishes', 'a second-hand book of maps')
# the picture her screen shows while she is there (places/<slug>.png, with moving parts)
SLUGS = {'market day': 'market-day', 'village fete': 'village-fete', 'quiz night': 'quiz-night'}
# the movement that shows what she brought home, hers once she has it (pictures and movements come from the screen's card)
MOVES = {'market day': 'show_basket', 'village fete': 'show_coconut', 'quiz night': 'show_quiz_mug'}
ROOMS = {'market day': 'kitchen', 'village fete': 'conservatory', 'quiz night': 'snug'}


def keepsake(item):
    return 'souvenir-' + SLUGS[item]


def company(item):
    return ' and '.join(EVENTS[item][8])


def next_day(item, local):
    """The next date it can still be joined, today included (local: a datetime)."""
    on, _, last = TIMES[item]
    d = local.date()
    if local.hour * 60 + local.minute >= last:
        d += datetime.timedelta(days=1)
    while not on(d):
        d += datetime.timedelta(days=1)
    return d


def refuse(w, item, local):
    """Why she cannot join now ('' = she can)."""
    on, first, last = TIMES[item]
    minute = local.hour * 60 + local.minute
    if not on(local.date()) or not first <= minute < last:
        return 'the %s is not on now: it is %s' % (item, EVENTS[item][3])
    if (w.get('events') or {}).get(item) == local.date().isoformat():
        return 'you have been to the %s today already' % item
    return ''


def start(w, item, now, local):
    """She has paid and is there."""
    minute = local.hour * 60 + local.minute
    minutes = MINUTES.get(item) or QUIZ_ENDS - minute
    w['activity'] = {'item': item, 'until': int(now) + minutes * 60}
    w.setdefault('events', {})[item] = local.date().isoformat()


def settle(w, now):
    """Called as the world is brought up to now, before activities.settle. -> (buttons won, when), or None."""
    doing = w.get('activity')
    if not doing or doing['item'] not in EVENTS or now < doing['until']:
        return None
    w.pop('activity')
    item, at = doing['item'], doing['until']
    mood, lasts, thing = EVENTS[item][4], EVENTS[item][5], EVENTS[item][7]
    day = w['events'][item]
    prize = None
    if item == 'market day':
        said = 'You did the market with %s and came away with %s.' % (company(item), random.Random('market|' + day).choice(FINDS))
    elif item == 'village fete':
        said = 'You spent the fete with %s.' % company(item)
    else:
        score = random.Random('quiz|' + day).randint(14, QUIZ_ROUNDS)
        tally = w.setdefault('quizzes', {'played': 0, 'won': 0})
        tally['played'] += 1
        said = 'Your team, you with %s, got %d of %d' % (company(item), score, QUIZ_ROUNDS)
        if score >= QUIZ_WIN:
            tally['won'] += 1
            mood, prize = 'proud', (QUIZ_PRIZE, at)
            said += ' and won: %d buttons.' % QUIZ_PRIZE
        else:
            said += '. Not the winners this time.'
    rewards.grant(w, mood, at, lasts)
    said += ' You are %s for %d hours.' % (rewards.MOODS[mood][0], lasts)
    got = w.setdefault('event_keepsakes', [])
    if item not in got:
        got.append(item)
        said += ' You brought home %s.' % thing
        album.show(w, at, MOVES[item], said)
    w['done'] = said
    return prize


def locked(w, move):
    """The event a screen movement needs and she has not been to ('' = she may use it)."""
    return next((i for i, m in MOVES.items() if m == move and i not in (w.get('event_keepsakes') or [])), '')


def words(item):
    """'the market in the square with Daisy Thistle and Bun Hartley'"""
    return '%s with %s' % (EVENTS[item][0], company(item))


def look(w, local):
    """For her look: when each is next, what it costs and gives, and what she has brought home."""
    out = {}
    for item, e in EVENTS.items():
        d = next_day(item, local)
        when = 'today' if d == local.date() and not (w.get('events') or {}).get(item) == d.isoformat() else d.strftime('%A %d %B')
        out[item] = '%d buttons, %s, with %s; %s (next: %s)' % (e[1], e[0], company(item), e[3], when)
    out['how'] = 'clara_world buy while you are in town and it is on; it ends by itself. Something to keep the first time.'
    if w.get('quizzes'):
        out['quizzes'] = '%(won)d won of %(played)d' % w['quizzes']
    got = w.get('event_keepsakes') or []
    if got:
        out['keepsakes'] = '; '.join('%s (screen_face gesture %s)' % (EVENTS[i][7], MOVES[i]) for i in got)
    found = w.get('found')
    if found and found['move'] in MOVES.values():
        out['newest'] = '%s Show it off: screen_face gesture %s.' % (found['text'], found['move'])
    return out


def keepsakes(w, room):
    """-> the see-through pictures (places/keepsakes) of what she brought home that is seen in this room."""
    return [keepsake(i) for i in (w.get('event_keepsakes') or []) if ROOMS[i] == room]

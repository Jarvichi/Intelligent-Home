"""Things to do (owner, 1 Jan 2027: the world roadmap, stage 3): cinema, swimming, bowling, art, dance and pottery. Rewards are
code, not prompt: the same every time, with no AI calls.

She buys a ticket (clara_world buy), which takes her to the place and takes a while; when the time is up it is done by itself:
a good mood (rewards.py) and something to show for it, popcorn to eat or a keepsake, so there is a reason to go again. Like a
driving lesson she stays until it ends. It is only the game: nothing real waits for it, and she loses nothing by never going.

Saved in the world as the optional keys 'activity' {item, until}, 'films' [titles seen], 'swims', 'bowling' {games, best},
'made' [things she painted or threw, in order], 'dances' [movements learned], 'lessons' (music lessons taken) and 'done' (what happened last, in words)."""
import datetime
import random

import album
import daysout
import rewards
import skills
import towncalendar

# ticket -> (place, price, minutes, mood, what she is doing)
ACTIVITIES = {
    'cinema ticket': ('cinema', 8, 100, 'relaxed', 'watching a film'),
    'swim': ('swimming pool', 5, 60, 'beans', 'swimming'),
    'bowling game': ('bowling alley', 6, 45, 'beans', 'bowling'),
    'art class': ('art studio', 9, 90, 'inspired', 'in an art class'),
    'dance class': ('dance studio', 9, 60, 'beans', 'in a dance class'),
    'music lesson': ('dance studio', 9, 45, 'inspired', 'in a music lesson'),
    'pottery class': ('pottery studio', 10, 90, 'proud', 'at the potter\'s wheel'),
}
# place -> (what is there, opens, shuts) in hours
PLACES = {
    'cinema': ('a film on the big screen, popcorn included', 12, 23),
    'swimming pool': ('a swim, badges for swimming often', 7, 20),
    'bowling alley': ('ten pins to knock down', 11, 23),
    'art studio': ('painting classes', 10, 19),
    'dance studio': ('dance classes and music lessons', 10, 21),
    'pottery studio': ('make something on the wheel', 10, 18),
}
MENU = {spot: {item: price for item, (s, price, _, _, _) in ACTIVITIES.items() if s == spot} for spot in PLACES}
# a new film every week, so there is a reason to go back
FILMS = ('The Lighthouse Keeper\'s Cat', 'Moonlight on Bramble Hill', 'The Great Marrow Mystery', 'A Tortoise Goes to Sea',
         'Umbrellas in April', 'The Clockmaker\'s Holiday', 'Seven Buttons', 'The Last Train to Lantern Bay', 'Snowed In',
         'The Baker Who Could Not Whistle', 'Kites over the Mill', 'A Very Small Dragon')
# kept, one after the other and then round again; the number is its picture (places/keepsakes)
PAINTINGS = ('a painting of Gerald asleep', 'a painting of the old oak', 'a painting of Lantern Bay at sunset',
             'a painting of a jug of tulips', 'a painting of the town roofs')
POTS = ('a speckled blue mug', 'a green bowl', 'a yellow vase', 'a red jug', 'a little clay tortoise')
MADE = {'art class': PAINTINGS, 'pottery class': POTS}
# dance movements (screen_moves.SHIPPED), one learned in each class until she has them all
DANCES = ('dance_sway', 'dance_hop', 'dance_twirl')
BADGES = ((3, 'tadpole badge'), (10, 'frog badge'), (25, 'dolphin badge'))
POPCORN = 'popcorn'          # a treat for her pocket (rewards.TREATS); one comes with each film


def film(at):
    """This week's film."""
    year, week, _ = datetime.date.fromtimestamp(at).isocalendar()
    return FILMS[(year * 53 + week) % len(FILMS)]


def words(item):
    """'about 100 minutes, then relaxed for 3 hours'"""
    _, _, minutes, mood, _ = ACTIVITIES[item]
    return '%d minutes, then %s for %d hours' % (minutes, rewards.MOODS[mood][0], rewards.MOODS[mood][1])


def start(w, item, now):
    """She has paid and is there."""
    w['activity'] = {'item': item, 'until': int(now) + ACTIVITIES[item][2] * 60}


def settle(w, now):
    """Called as the world is brought up to now: a session whose time is up gives what it gives."""
    doing = w.get('activity')
    if not doing or now < doing['until']:
        return
    w.pop('activity')
    item, at = doing['item'], doing['until']
    if item in daysout.OUTINGS:
        return daysout.settle(w, item, at)
    mood = ACTIVITIES[item][3]
    if item == 'cinema ticket':
        title = film(at - ACTIVITIES[item][2] * 60)
        seen = w.setdefault('films', [])
        if title not in seen:
            seen.append(title)
        said = 'You watched "%s"' % title
    elif item == 'swim':
        w['swims'] = n = w.get('swims', 0) + 1
        badge = next((b for at_n, b in BADGES if at_n == n), '')
        said = 'That was swim number %d' % n + (': you earned your %s' % badge if badge else '')
        if badge:
            mood = 'proud'
    elif item == 'bowling game':
        game = w.setdefault('bowling', {'games': 0, 'best': 0})
        score = random.Random('bowl|%d' % at).randint(55, 140) + 3 * min(game['games'], 20)     # practice shows
        best = score > game['best']
        game.update(games=game['games'] + 1, best=max(score, game['best']))
        said = 'You bowled %d' % score + (', your best yet' if best else ' (your best is %d)' % game['best'])
        if best:
            mood = 'proud'
    elif item == 'dance class':
        known = w.setdefault('dances', [])
        new = next((d for d in DANCES if d not in known), '')
        if new:
            known.append(new)
            said = 'You learned a new dance: screen_face gesture %s' % new
        else:
            said = 'A good practice: you know every dance they teach'
            mood = 'proud'
    elif item == 'music lesson':
        w['lessons'] = n = w.get('lessons', 0) + 1
        said = 'That was music lesson number %d' % n
    else:
        made = w.setdefault('made', [])
        things = MADE[item]
        thing = things[sum(m in things for m in made) % len(things)]
        made.append(thing)
        del made[:-40]
        said = 'You made %s, to keep' % thing
    rewards.grant(w, mood, at)
    album.activity(w, item, at)
    up = skills.practise(w, item, at) if item in skills.PRACTICE else ''
    w['done'] = '%s: you are %s.%s' % (said, rewards.MOODS[mood][0], ' ' + up if up else '')


def badges(w):
    return [b for n, b in BADGES if w.get('swims', 0) >= n]


def record(w):
    """What she has to show for it, for her look."""
    out = {'last': w.get('done'), 'films_seen': (w.get('films') or [])[-5:], 'swims': w.get('swims'), 'swimming_badges': badges(w),
           'best_bowling_score': (w.get('bowling') or {}).get('best'), 'dances_you_know': w.get('dances'), 'music_lessons': w.get('lessons'),
           'made_by_you': list(dict.fromkeys(w.get('made') or []))}
    return {k: v for k, v in out.items() if v}


def keepsakes(w, room):
    """-> the see-through pictures (places/keepsakes) of what she made that are seen in this room of her house: her newest
    painting in the hallway, the newest thing from the wheel on a shelf where visitors sit."""
    return _made(w, room) + album.keepsakes(w, room) + skills.keepsakes(w, room) + daysout.keepsakes(w, room) + towncalendar.keepsakes(w, room)


def _made(w, room):
    def newest(things):
        return next((things.index(m) for m in reversed(w.get('made') or []) if m in things), None)
    if room == 'hallway':
        i = newest(PAINTINGS)
        return [] if i is None else ['painting-%d' % i]
    if room in ('snug', 'kitchen', 'conservatory'):
        i = newest(POTS)
        return [] if i is None else ['pot-%d' % i]
    return []

"""Skills (owner, 1 Jan 2027: the world roadmap, stage 5): cooking, gardening, music and painting. Rewards are code, not prompt:
the same every time, with no AI calls.

Nothing new to do but the music lesson: practice comes from what she does already, each kind of practice once a day (so there is
no grinding). Points only go up: a level is never lost and nothing fades. A new level leaves her proud, unlocks something and puts a
thing in her house, and her screen shows it off when it has the movement.

Saved in the world as the optional keys 'skills' {skill: points} and 'practised' {date, kinds: [done today]}."""
import datetime

import album
import rewards

LEVELS = ('beginner', 'learner', 'keen', 'accomplished', 'a master')
NEEDS = (0, 4, 12, 25, 45)                          # points for each level
TOP = len(LEVELS) - 1
# kind of practice -> (skill, points)
PRACTICE = {
    'cook': ('cooking', 2), 'make soup': ('cooking', 2), 'make jam': ('cooking', 2),
    'plant': ('gardening', 1), 'water': ('gardening', 1), 'weed': ('gardening', 1), 'shoo': ('gardening', 1),
    'harvest': ('gardening', 2), 'sow seeds': ('gardening', 2),
    'music lesson': ('music', 3), 'dance class': ('music', 1), 'ukulele': ('music', 1),
    'art class': ('painting', 3), 'drawing shift': ('painting', 2),
}
HOW = {
    'cooking': 'cook dinner yourself, make soup or jam from your garden',
    'gardening': 'look after your garden (plant, water, weed, shoo, harvest), sow a packet of seeds',
    'music': 'a music lesson at the dance studio, a dance class, and from learner on playing your ukulele (screen_face gesture play_ukulele)',
    'painting': 'an art class, a drawing shift',
}
# skill -> the movement on her screen, hers from level 1 (pictures and movements come from the screen's card)
MOVES = {'cooking': 'toss_pancake', 'gardening': 'watering_can', 'music': 'play_ukulele', 'painting': 'paint_easel'}
ROOMS = {'cooking': 'kitchen', 'gardening': 'conservatory', 'music': 'ballroom', 'painting': 'study'}   # where its things stand
# cooking: a new dish each level, only cooked when she asks for it (never by itself)
DISHES = (('pancakes', ('eggs', 'milk', 'bananas')), ('a shepherdess pie', ('potatoes', 'carrots', 'peas')),
          ('a cheese souffle', ('eggs', 'milk', 'cheese')), ('an apple crumble supper', ('apples', 'oats', 'yoghurt')))
SONGS = ('Buttons in the Rain', 'The Bramble Hill Waltz', "Gerald's Slow March", 'Lantern Bay Lullaby')


def points(w, skill):
    return (w.get('skills') or {}).get(skill, 0)


def level(w, skill):
    return max(i for i, need in enumerate(NEEDS) if points(w, skill) >= need)


def dishes(w):
    """-> {dish: ingredients} she has learned to cook."""
    return dict(DISHES[:level(w, 'cooking')])


def locked(w, move):
    """The skill a screen movement needs and she has not started on ('' = she may use it)."""
    return next((s for s, m in MOVES.items() if m == move and not level(w, s)), '')


def unlocked(w, skill):
    """In words, what her level has given her ('' at the start)."""
    n = level(w, skill)
    if not n:
        return ''
    out = []
    if skill == 'cooking':
        out.append('dishes (clara_world cook, dish): ' + ', '.join('%s (%s)' % (d, ', '.join(need)) for d, need in DISHES[:n]))
    elif skill == 'gardening':
        out.append('a packet of seeds with each level')
    elif skill == 'music':
        out.append('your ukulele and your songs: ' + ', '.join(SONGS[:n]))
    else:
        out.append('%d button%s more for each drawing shift' % (n, '' if n == 1 else 's'))
    out.append('screen_face gesture ' + MOVES[skill])
    return '; '.join(out)


def _new(w, skill):
    """What the level she has just reached brings, in words."""
    n = level(w, skill)
    if skill == 'cooking':
        dish, need = DISHES[n - 1]
        return 'you can now cook %s (%s)' % (dish, ', '.join(need))
    if skill == 'gardening':
        held = rewards.held(w)
        held['packet of seeds'] = min(rewards.POCKET_MAX, held.get('packet of seeds', 0) + 1)
        return 'a packet of seeds is waiting for you'
    if skill == 'music':
        return 'you have a new song, "%s"%s' % (SONGS[n - 1], ', and a ukulele of your own' if n == 1 else '')
    return 'your drawing shifts pay %d button%s more' % (n, '' if n == 1 else 's')


def practise(w, kind, at):
    """She did this. It counts once a day. -> words when it took her up a level, else ''."""
    skill, n = PRACTICE[kind]
    date = datetime.date.fromtimestamp(at).isoformat()
    today = w.get('practised')
    if not today or today['date'] < date:
        today = w['practised'] = {'date': date, 'kinds': []}
    if kind in today['kinds']:
        return ''
    today['kinds'].append(kind)
    before = level(w, skill)
    w.setdefault('skills', {})[skill] = points(w, skill) + n
    now = level(w, skill)
    if now == before:
        return ''
    rewards.grant(w, 'proud', at)
    said = 'You are now %s at %s: %s.' % (LEVELS[now], skill, _new(w, skill))
    album.show(w, at, MOVES[skill], said)
    return said


def words(w):
    """For her look: her level in each, what is next and what she has unlocked."""
    out = {}
    for skill, how in HOW.items():
        n = level(w, skill)
        said = '%s (level %d of %d, %d points' % (LEVELS[n], n, TOP, points(w, skill))
        said += ', %s at %d)' % (LEVELS[n + 1], NEEDS[n + 1]) if n < TOP else ')'
        got = unlocked(w, skill)
        out[skill] = '%s. Practise (each counts once a day): %s%s' % (said, how, '. Unlocked: %s' % got if got else '')
    found = w.get('found')
    if found and found['move'] in MOVES.values():
        out['newest'] = '%s Show it off: screen_face gesture %s.' % (found['text'], found['move'])
    return out


def keepsakes(w, room):
    """-> the see-through pictures (places/keepsakes) her skills have put in this room: her thing from level 1, a trophy at the top."""
    out = []
    for skill, where in ROOMS.items():
        if where == room and level(w, skill):
            out.append('skill-' + skill)
            if level(w, skill) == TOP:
                out.append('skill-%s-best' % skill)
    return out

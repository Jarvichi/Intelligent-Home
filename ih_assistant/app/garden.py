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


def needs(text):
    """-> what needs doing, one phrase each. The plant food is her own choice and never counts."""
    return ['spot %d (%s) %s' % (spot, plant, OLD if word == 'dead' and OLD_AGE in words else NEEDS[word])
            for spot, (plant, words) in sorted(beds(text).items()) for word in NEEDS if plant and word in words]

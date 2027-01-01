"""Movements for Clara's screen (task 877). A movement is a named list of timed steps that the screen's own player draws.
The screen has a built-in set; the ones saved here are fetched over Wi-Fi, and a saved one with the same name replaces it.
Only these parts and values exist in the player, so everything else is refused. A prop, steam or extra may also be the name
of a picture on the screen's card (screen_card), so a new picture can be used without changing this add-on."""
import hashlib
import json
import os
import re

import screen_card

KEY = 'clara'
BUILTIN = ('glance', 'sly_wink', 'book', 'book_nod', 'tea', 'make_tea', 'headphones', 'yawn')   # compiled into the screen
GESTURES = ('nod', 'shake', 'tilt', 'laugh', 'wink', 'wink_left', 'bounce', 'eyebrow', 'surprise')   # code, not replaceable

MAX_MOVES, MAX_STEPS, MAX_REPEAT, MAX_WEIGHT = 24, 40, 20, 9
MIN_STEP_MS, MAX_STEP_MS, MAX_MOVE_MS = 400, 10000, 60000
MAX_BYTES = 8000   # the whole answer to the screen

_NAME = re.compile(r'[a-z][a-z0-9_]{0,23}')
EYES = ('open', 'closed', 'happy', 'squeeze', 'side', 'left', 'down', 'up', 'wide', 'sleepy', 'spiral')
PARTS = {
    'eyes': EYES, 'eye_l': EYES, 'eye_r': EYES,
    'brows': ('flat', 'raised', 'sarcastic', 'sleepy', 'think', 'surprised', 'worried'),
    'mouth': ('smirk', 'smile', 'small', 'big', 'round', 'hmm', 'sad', 'yawn', 'closed', 'talk_small', 'talk_wide'),
    'prop': ('none', 'book', 'book_turn', 'cup', 'cup_mid', 'cup_up', 'notes_a', 'notes_b', 'kettle', 'pour_a', 'pour_b'),
    'steam': ('none', 'a', 'b', 'kettle_a', 'kettle_b'),
    'extra': ('none', 'zzz', 'dots'),
}
NUMBERS = {'angle': (-15, 15), 'x': (-12, 12), 'y': (-12, 12), 'face_x': (-8, 8), 'face_y': (-8, 8), 'prop_y': (0, 40)}
FLAGS = ('headphones',)
IDLE = ('', 'day', 'night')

# Movements that come with the add-on: served to the screen like saved ones, so a new one needs no firmware. A saved one of the same
# name replaces it. Only parts the installed player knows.
_STILL = {'eyes': 'open', 'prop': 'none', 'extra': 'none'}
SHIPPED = (
    # task 894, "the look": stern, one eyebrow raised, held, then released. Only when asked for by name.
    {'name': 'the_look', 'steps': [
        dict(_STILL, ms=800, brows='flat', mouth='hmm'),
        dict(_STILL, ms=3200, brows='sarcastic', mouth='hmm', angle=-3, face_y=1),
        dict(_STILL, ms=800, brows='flat', mouth='smirk')]},
    # the day after a late night (feelings.py): heavy lids, one yawn, her head drooping a little. No Zzz: she is awake.
    {'name': 'tired_yawn', 'steps': [
        dict(_STILL, ms=2400, eyes='sleepy', brows='sleepy', mouth='smirk', angle=3, y=2),
        dict(_STILL, ms=2800, eyes='closed', brows='raised', mouth='yawn', angle=-4, y=-3),
        dict(_STILL, ms=2400, eyes='sleepy', brows='sleepy', mouth='small', angle=2, y=2),
        dict(_STILL, ms=1200, eyes='closed', brows='sleepy', mouth='small', angle=6, y=5),
        dict(_STILL, ms=4000, eyes='sleepy', brows='sleepy', mouth='smirk', angle=4, y=3),
        dict(_STILL, ms=800, eyes='closed', brows='flat', mouth='smirk', angle=3, y=2),
        dict(_STILL, ms=6000, eyes='sleepy', brows='flat', mouth='smirk', angle=2, y=2)]},
    # good moods (rewards.py): shown now and then while one lasts.
    {'name': 'mood_beans', 'repeat': 3, 'steps': [
        dict(_STILL, ms=400, eyes='wide', brows='raised', mouth='big', y=-10),
        dict(_STILL, ms=400, eyes='happy', brows='raised', mouth='big', y=4),
        dict(_STILL, ms=400, eyes='happy', brows='flat', mouth='smile', angle=5, y=-6)]},
    {'name': 'mood_inspired', 'steps': [
        dict(_STILL, ms=2000, eyes='up', brows='think', mouth='hmm', angle=-6),
        dict(_STILL, ms=800, eyes='wide', brows='raised', mouth='round', y=-6),
        dict(_STILL, ms=1200, eyes='happy', brows='raised', mouth='smile', prop='notes_a', angle=5),
        dict(_STILL, ms=1200, eyes='happy', brows='raised', mouth='smile', prop='notes_b', angle=-5)]},
    {'name': 'mood_relaxed', 'steps': [
        dict(_STILL, ms=2400, eyes='closed', brows='flat', mouth='smile', angle=5, y=2),
        dict(_STILL, ms=2800, eyes='closed', brows='flat', mouth='smile', angle=-5, y=2),
        dict(_STILL, ms=1600, eyes='happy', brows='flat', mouth='smirk')]},
    {'name': 'mood_proud', 'steps': [
        dict(_STILL, ms=800, brows='raised', mouth='smile', y=-4, face_y=-3),
        dict(_STILL, ms=2800, eyes='closed', brows='raised', mouth='big', angle=-4, y=-7, face_y=-4),
        dict(_STILL, ms=1200, eyes='happy', brows='flat', mouth='smirk', y=-2)]},
    # dances (activities.py): learned one at a time at the dance studio.
    {'name': 'dance_sway', 'repeat': 4, 'steps': [
        dict(_STILL, ms=600, eyes='happy', mouth='smile', prop='notes_a', angle=12, x=8),
        dict(_STILL, ms=600, eyes='happy', mouth='smile', prop='notes_b', angle=-12, x=-8)]},
    {'name': 'dance_hop', 'repeat': 4, 'steps': [
        dict(_STILL, ms=400, eyes='wide', brows='raised', mouth='big', prop='notes_a', x=-10, y=-12),
        dict(_STILL, ms=400, eyes='happy', mouth='smile', y=5),
        dict(_STILL, ms=400, eyes='wide', brows='raised', mouth='big', prop='notes_b', x=10, y=-12),
        dict(_STILL, ms=400, eyes='happy', mouth='smile', y=5)]},
    {'name': 'dance_twirl', 'repeat': 3, 'steps': [
        dict(_STILL, ms=400, eyes='happy', mouth='smile', prop='notes_a', face_x=8, angle=6),
        dict(_STILL, ms=400, eyes='closed', mouth='big', face_x=0, y=-8),
        dict(_STILL, ms=400, eyes='happy', mouth='smile', prop='notes_b', face_x=-8, angle=-6),
        dict(_STILL, ms=600, eyes='happy', brows='raised', mouth='big', y=-4)]},
)


class Bad(ValueError):
    pass


def _whole(value, lo, hi, what):
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise Bad('%s must be a whole number from %d to %d' % (what, lo, hi))
    return value


def _card(app):
    """the folder of the card pictures, or None"""
    data = getattr(app, 'data_dir', None)
    return os.path.join(data, 'screen_card') if data else None


def _pictures(app):
    root = _card(app)
    return screen_card.layer_names(root) if root else set()


def clean(move, pictures=()):
    """-> a tidy copy of one movement, or Bad with the reason."""
    if not isinstance(move, dict):
        raise Bad('a movement is an object')
    extra = set(move) - {'name', 'idle', 'weight', 'repeat', 'steps'}
    if extra:
        raise Bad('unknown field: %s' % ', '.join(sorted(map(str, extra))))
    name = move.get('name')
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise Bad('name must be 1-24 characters: a-z, 0-9 or _, starting with a letter')
    if name in GESTURES:
        raise Bad('%s is a built-in gesture and cannot be replaced' % name)
    out = {'name': name}
    idle = move.get('idle', '')
    if idle not in IDLE:
        raise Bad('idle must be day, night or empty')
    if idle:
        out['idle'] = idle
        out['weight'] = _whole(move.get('weight', 1), 1, MAX_WEIGHT, 'weight')
    repeat = _whole(move.get('repeat', 1), 1, MAX_REPEAT, 'repeat')
    if repeat > 1:
        out['repeat'] = repeat
    steps = move.get('steps')
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise Bad('steps must be a list of 1 to %d' % MAX_STEPS)
    out['steps'] = []
    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            raise Bad('step %d is not an object' % i)
        ms = _whole(step.get('ms'), MIN_STEP_MS, MAX_STEP_MS, 'step %d ms' % i)
        tidy = {'ms': ms}
        for field, value in step.items():
            if field == 'ms':
                continue
            if field in PARTS:
                if value not in PARTS[field] and not (field in ('prop', 'steam', 'extra') and isinstance(value, str) and value in pictures):
                    raise Bad('step %d: unknown %s' % (i, field))
            elif field in NUMBERS:
                _whole(value, *NUMBERS[field], 'step %d %s' % (i, field))
            elif field in FLAGS:
                if not isinstance(value, bool):
                    raise Bad('step %d: %s is true or false' % (i, field))
            else:
                raise Bad('step %d: unknown part %s' % (i, str(field)[:30]))
            tidy[field] = value
        out['steps'].append(tidy)
    if sum(s['ms'] for s in out['steps']) * repeat > MAX_MOVE_MS:
        raise Bad('a movement lasts at most %d seconds' % (MAX_MOVE_MS // 1000))
    return out


def saved(app):
    """-> the saved movements. One that no longer passes the checks is left out."""
    if KEY not in getattr(app, 'stores', {}):
        return []
    out, pictures = [], _pictures(app)
    for move in app.stores[KEY].state().get('screen_moves') or []:
        try:
            out.append(clean(move, pictures))
        except Bad:
            continue
    return out[:MAX_MOVES]


def _encode(moves):
    text = json.dumps(moves, separators=(',', ':'), sort_keys=True)
    return {'version': hashlib.sha256(text.encode()).hexdigest()[:12], 'moves': moves}


def _served(moves):
    """the shipped movements nobody replaced, then the saved ones"""
    mine = {m['name'] for m in moves}
    return [m for m in SHIPPED if m['name'] not in mine] + moves


def answer(app):
    """What the screen fetches."""
    return _encode(_served(saved(app)))


def names(app):
    root = _card(app)
    own = screen_card.move_names(root) if root else []   # the movements the owner's script put on the card
    return sorted(set(BUILTIN) | set(own) | {m['name'] for m in _served(saved(app))})


def save(app, move):
    """Add or replace one movement -> (status, answer)."""
    if KEY not in getattr(app, 'stores', {}):
        return 404, {'ok': False, 'why': 'no screen persona'}
    try:
        move = clean(move, _pictures(app))
    except Bad as e:
        return 400, {'ok': False, 'why': str(e)}
    moves = [m for m in saved(app) if m['name'] != move['name']] + [move]
    if len(_served(moves)) > MAX_MOVES:
        return 400, {'ok': False, 'why': 'at most %d saved movements' % MAX_MOVES}
    if len(json.dumps(_encode(_served(moves)), separators=(',', ':'))) > MAX_BYTES:
        return 400, {'ok': False, 'why': 'the saved movements would be too large for the screen'}
    app.stores[KEY].update_state(lambda s: s.__setitem__('screen_moves', moves))
    return 200, {'ok': True, 'name': move['name'], 'saved': len(moves)}


def delete(app, name):
    """Remove a saved movement (a built-in or shipped one of the same name comes back) -> (status, answer)."""
    moves = saved(app)
    left = [m for m in moves if m['name'] != name]
    if len(left) == len(moves):
        return 404, {'ok': False, 'why': 'no saved movement of that name'}
    app.stores[KEY].update_state(lambda s: s.__setitem__('screen_moves', left))
    return 200, {'ok': True, 'saved': len(left)}

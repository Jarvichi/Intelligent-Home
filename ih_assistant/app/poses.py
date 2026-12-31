"""Poses for her selfies (camera.py): a face from her own drawing and arms drawn here in the same simple shapes and colours.

Arms follow the character drawing rules: a whole arm (shoulder, elbow at her side, forearm, cuff), sleeve in the colour of
what she has on, hands with thumbs as one outline. All numbers are art units (her drawing's viewBox). The other arm of a
selfie holds the camera and runs out of the bottom corner. In a small scene only the face of a pose shows."""
import math

SKIN, SKIN_D = '#ffdcc4', '#f2bfa4'
LEFT, RIGHT = (146, 408), (374, 408)          # shoulders
FEATURES = ('eye_left', 'eye_right', 'brows', 'mouth')

# name: (words for her, face in her drawing or None for the one she has on, (elbow, wrist, hand, turn of the hand) or None)
POSES = {
    'smile': ('a smile', None, None),
    'wink': ('a wink', 'wink', None),
    'peace': ('a peace sign', None, ((448, 505), (432, 405), 'peace', 6)),
    'thumbs up': ('a thumbs up', None, ((452, 505), (420, 420), 'thumb', 0)),
    'wave': ('a wave', None, ((478, 470), (466, 330), 'open', 14)),
    'blow a kiss': ('blowing a kiss', 'blowing a kiss', ((440, 510), (376, 412), 'open', -48)),
    'silly face': ('a silly face', 'cheeky', ((490, 420), (428, 258), 'open', -24)),
    'laughing': ('laughing', 'laughing', None),
    'cosy': ('hand on heart', 'content', ((430, 515), (356, 472), 'open', -76)),
}
UNHAPPY = ('sad', 'crying', 'worried', 'grumpy', 'cross', 'shocked', 'yawning', 'sleepy', 'side-eye')
FACE_ONLY = ('smile', 'wink', 'blow a kiss', 'silly face', 'laughing')

# occasion -> the poses that suit it
SUITS = {
    'poorly': ('cosy', 'smile'),
    'bedtime': ('blow a kiss', 'wink', 'cosy', 'smile'),
    'work': ('thumbs up', 'smile', 'wink'),
    'party': ('laughing', 'peace', 'silly face', 'thumbs up', 'wink', 'blow a kiss'),
    'out': ('wave', 'peace', 'thumbs up', 'smile', 'laughing'),
    'home': ('smile', 'wink', 'peace', 'wave', 'silly face'),
}


def occasion(cold, on_shift, step, hour, out, room, spot):
    if cold:
        return 'poorly'
    if on_shift:
        return 'work'
    if step in ('pjs', 'bed') or hour >= 22 or hour < 7:
        return 'bedtime'
    if room in ('ballroom', 'cinema') or spot in ('pub', 'bar', 'restaurant') or hour >= 19:
        return 'party'
    return 'out' if out else 'home'


def pick(when, face, scene, last, rng):
    """The pose for this occasion, never the last one again. Looking unhappy, she keeps that face and just smiles for it."""
    if face in UNHAPPY:
        return 'smile'
    fits = [p for p in SUITS[when] if not scene or p in FACE_ONLY]
    return rng.choice([p for p in fits if p != last] or fits)


def with_face(doc, combo, name):
    """The combination with the face of this pose, if her drawing has it."""
    face = POSES[name][1]
    if not face or face not in doc['slots'].get('face', {}):
        return combo
    return dict({k: v for k, v in combo.items() if k not in FEATURES}, face=face)


def _shade(colour, by):
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(colour[i:i + 2], 16) + by)) for i in (1, 3, 5))


def _n(v):
    return '%g' % round(v, 1)


def _path(points, fill):
    return '<path d="M%sZ" fill="%s"/>' % (' L'.join('%s %s' % (_n(x), _n(y)) for x, y in points), fill)


def _line(a, b, width, colour):
    return '<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s" stroke-linecap="round"/>' % (
        _n(a[0]), _n(a[1]), _n(b[0]), _n(b[1]), colour, _n(width))


def _across(a, b, wa, wb):
    """The four corners of a tapering piece from a to b."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(ux, uy) or 1
    px, py = -uy / n, ux / n
    return [(a[0] + px * wa / 2, a[1] + py * wa / 2), (b[0] + px * wb / 2, b[1] + py * wb / 2),
            (b[0] - px * wb / 2, b[1] - py * wb / 2), (a[0] - px * wa / 2, a[1] - py * wa / 2)]


def arm(shoulder, elbow, wrist, sleeve, bare=False, w=(74, 62, 44)):
    """Upper arm and forearm with one outline, round at shoulder and elbow, and a cuff (none with bare arms)."""
    fill, edge = (SKIN, SKIN_D) if bare else (sleeve, _shade(sleeve, 42))
    parts = [_across(shoulder, elbow, w[0], w[1]), _across(elbow, wrist, w[1], w[2])]
    joints = ((shoulder, w[0]), (elbow, w[1]), (wrist, w[2]))
    out = ''.join('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (_n(x), _n(y), _n(d / 2 + 4), edge) for (x, y), d in joints[1:])
    out += ''.join(_line(p[i], p[j], 8, edge) for p in parts for i, j in ((0, 1), (3, 2)))
    out += ''.join(_path(p, fill) for p in parts)
    out += ''.join('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (_n(x), _n(y), _n(d / 2), fill) for (x, y), d in joints)
    if not bare:
        ux, uy = wrist[0] - elbow[0], wrist[1] - elbow[1]
        n = math.hypot(ux, uy) or 1
        back = (wrist[0] - ux / n * 22, wrist[1] - uy / n * 22)
        out += _path(_across(back, wrist, w[2] + 14, w[2] + 12), _shade(sleeve, -22))
    return out


# a hand as strokes from the wrist (0, 0), fingers upwards, thumb towards her face (left): (x1, y1, x2, y2, width)
PALM = (0, -12, 0, -38, 50)
HANDS = {
    'open': [PALM, (-18, -42, -27, -82, 15), (-5, -46, -8, -96, 15), (9, -46, 12, -94, 15), (21, -40, 30, -76, 14), (-18, -18, -46, -44, 17)],
    'peace': [PALM, (-10, -44, -26, -100, 16), (5, -44, 18, -100, 16), (16, -40, 18, -52, 15), (24, -34, 25, -43, 14), (-20, -22, 4, -36, 17)],
    'thumb': [(0, -10, 0, -30, 52), (-20, -44, 22, -44, 17), (-20, -29, 26, -29, 17), (-18, -14, 24, -14, 17), (-16, 0, 18, 0, 16),
              (-20, -42, -26, -90, 20)],
}


def hand(x, y, shape, turn=0):
    """One silhouette: every outline first, then every fill; then the lines between curled fingers."""
    strokes = HANDS[shape]
    out = ''.join(_line((a, b), (c, d), w + 8, SKIN_D) for a, b, c, d, w in strokes)
    out += ''.join(_line((a, b), (c, d), w, SKIN) for a, b, c, d, w in strokes)
    if shape == 'thumb':
        out += ''.join(_line((-14, v), (22, v), 3, SKIN_D) for v in (-36.5, -21.5, -7))
        out += _line((-20, -44), (-26, -90), 20, SKIN)
    if shape == 'peace':
        out += _line((-20, -22), (4, -36), 20, SKIN_D) + _line((-20, -22), (4, -36), 14, SKIN)
    return '<g transform="translate(%s %s) rotate(%s)">%s</g>' % (_n(x), _n(y), _n(turn), out)


def arms(name, sleeve, bare=False):
    """The arms of the selfie in this pose: the one holding the camera, and the gesture if the pose has one."""
    out = arm(LEFT, (34, 486), (-150, 590), sleeve, bare, (78, 70, 56))
    gesture = POSES[name][2]
    if gesture:
        elbow, wrist, shape, turn = gesture
        out += arm(RIGHT, elbow, wrist, sleeve, bare) + hand(wrist[0], wrist[1], shape, turn)
    return out

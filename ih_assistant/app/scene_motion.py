"""Task 935: the scenery moves past her on the bus, bike, car, train and plane. Newer screen firmware asks for
'<scene>-v2[-w..]-motion.png' beside the picture it shows: one atlas with the picture without scenery, where scenery may show,
the looping scenery strips and the turning wheels. Older firmware never asks, so its pictures are as before.
The pieces in places/v2/motion are made by build_scene_motion.py outside this add-on; here they get the hour, the weather
and, on the bike, her pedalling legs in what she has on."""
import functools, json, os, re

import place_picture as P
import sky_picture

_NAME = re.compile(r'([a-z-]+)-v2(?:-w([0-2])([0-6]))?-motion\.png')


def _folder():
    return os.path.join(P.FOLDER, 'v2', 'motion')


def png(filename, wear=None):
    """'bike-v2-w23-motion.png' -> its bytes, or None."""
    m = _NAME.fullmatch(filename)
    if not m or m.group(1) not in P.SCENES or not os.path.exists(os.path.join(_folder(), m.group(1) + '.json')):
        return None
    sky = m.group(2) and (int(m.group(2)), int(m.group(3)))
    return _atlas(m.group(1), sky, wear or None)


@functools.lru_cache(maxsize=6)
def _atlas(place, sky, wear):
    path = lambda end: os.path.join(_folder(), place + end)
    with open(path('.json')) as f:
        layout = json.load(f)
    width, height = P.W, layout['height']
    atlas = P.rows(P._read(path('-layers.png')), width, height, 4)
    under = '-under' if wear and os.path.exists(path('-under-clean.png')) else ''
    clean = P._under(place, '', sky, _folder(), path(under + '-clean.png'), path(under + '-clean.mask.png'))
    for band in layout['scroll']:
        for y in range(band['h']):
            atlas[band['clean'] + y][0::4] = clean[band['y'] + y][0::3]
            atlas[band['clean'] + y][1::4] = clean[band['y'] + y][1::3]
            atlas[band['clean'] + y][2::4] = clean[band['y'] + y][2::3]
    for r in layout['rest']:
        for y in range(r['h']):
            for c in range(3):
                atlas[r['ay'] + y][4 * r['ax'] + c:4 * (r['ax'] + r['w']):4] = clean[r['y'] + y][3 * r['x'] + c:3 * (r['x'] + r['w']):3]
    if sky:   # the moving things are outdoors: the light of this hour on their colours (no sky of their own)
        lit = [(at, band['h']) for band in layout['scroll'] for at, _ in band['strips']] + [(s['ay'], s['h']) for s in layout['spin'] if not s.get('legs')]
        for at, high in lit:
            atlas[at:at + high] = sky_picture.compose(atlas[at:at + high], [bytes(3 * width)] * high, [None] * high, sky[0], sky[1], 4)
    for spin in layout['spin']:
        if spin.get('legs'):
            _legs(atlas, spin, layout['fix'], place, sky, wear)
    return P._png(atlas, 4)


def _legs(atlas, spin, fix, place, sky, wear):
    """Her pedalling legs in what she has on, and the front picture without the still ones."""
    name = '-legs-%s-%s.png' % (wear[1], wear[2]) if wear else '-legs.png'
    high = spin['h'] * -(-spin['frames'] // (P.W // spin['w']))
    frames = P.rows(P._read(os.path.join(_folder(), place + name)), P.W, high, 4)
    if wear:
        P._paint_garment(frames, wear[4], wear[5])
    front = P._upper(place, sky, wear) if wear else P._under(place, '-front', sky, os.path.join(P.FOLDER, 'v2'))
    used = 4 * spin['w'] * (spin['frames'] % (P.W // spin['w']) or P.W // spin['w'])   # the rest of the last row holds the front
    for y, row in enumerate(frames):
        end = 4 * P.W if y < high - spin['h'] else used
        atlas[spin['ay'] + y][:end] = row[:end]
    for y in range(fix['h']):
        atlas[fix['ay'] + y][4 * fix['ax']:4 * (fix['ax'] + fix['w'])] = front[fix['y'] + y][4 * fix['x']:4 * (fix['x'] + fix['w'])]

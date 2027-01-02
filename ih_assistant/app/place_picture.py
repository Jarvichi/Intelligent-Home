"""Tasks 915, 920, 925: pictures of places that Clara's screen downloads instead of keeping them in its flash. When people are in a
town place the picture's name says who ('cafe-c040000') and they are drawn into it here: the screen needs nothing new for that.
Task 927: '<that name>-anim.png' holds their faces in a few frames, which newer screen firmware copies over the picture."""
import datetime, functools, hashlib, os, re, struct, zlib

import activities
import bay
import customers
import daysout
import houserooms
import neighbours
import sky_picture
import towncalendar
import world

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'places')
# Scenes where she is small inside the picture: name -> (x, y) of the screen's half-size box for her own head and shoulders
# (her neck is 75, 92 inside it). Two files each: <name>.png behind her and <name>-front.png (see-through) in front of her.
# Sweater parts are pure magenta: the screen paints them in the colour of her outfit.
SCENES = {
    'old-stile': (137, 106), 'bluebell-wood': (161, 106), 'stepping-stones': (163, 106), 'water-mill': (95, 106),
    'sheep-meadow': (139, 106), 'hilltop': (147, 94), 'waterfall': (111, 106), 'old-oak': (225, 124),
    'bus': (149, 112), 'bike': (133, 66), 'car': (135, 94), 'train-ride': (149, 112), 'flying': (149, 112),
    'lantern-bay': (141, 106), 'snowcap-peak': (145, 100), 'sunny-sprocket-land': (129, 106),
}
# 'town' is the task 915 test picture; 'town-centre' is where she is in town but in no particular place; then one per place in town (without her: the screen draws her large on top), then the scenes
# The same scenes with her whole small body (places/v2), for screen firmware that asks with ?v=2: it draws her head and
# shoulders smaller, in a 110 px box whose top left is here. The picture's name has '-v2' in it, which is how it knows.
SMALL = {
    'old-stile': (157, 74), 'bluebell-wood': (181, 74), 'stepping-stones': (183, 82), 'water-mill': (115, 74),
    'sheep-meadow': (159, 74), 'hilltop': (167, 62), 'waterfall': (131, 74), 'old-oak': (245, 142),
    'bus': (169, 130), 'bike': (166, 90), 'car': (151, 95), 'train-ride': (169, 130), 'flying': (169, 130),
    'lantern-bay': (161, 74), 'snowcap-peak': (165, 70), 'sunny-sprocket-land': (149, 74),
}
SIDE = ('bike', 'car')   # her body is turned: the name ends '|s' and the screen draws her head and hair, not her shoulders
# What she has on in the small-body pictures (outfit.Screen.wear). The shipped ones are jumper, jeans and boots; anything else
# is put together from places/v2/wear: her shoes over her legs, the rest of the picture over both. K (0, 230, 230) there is
# where the garment's own colour goes. Magenta is still the sleeve, painted by the screen.
WEAR = os.path.join(FOLDER, 'v2', 'wear')
SKIN = (249, 219, 196)
OWN_FOLDER = '/data/nook_places'   # imported pictures of the owner's places (nookmap.py); main.py sets it
# -w<time><kind>: under another sky (under_sky); -loop: its moving parts (nookmap.loop_of)
_OWN = re.compile(r'(own-[0-9a-f]{12})(?:-w([0-2])([0-6]))?(-loop)?\.png')
_LOOP = re.compile(r'(own-[0-9a-f]{12})(?:-w[0-2][0-6])?-loop\.txt')
PEOPLE_FOLDER = os.path.join(FOLDER, 'people')   # <number>.png, see-through, 84 x 200; <number>-f.png its face box in FRAMES frames
W, H, PERSON_W, PERSON_H = 448, 368, 84, 200
STAND = ((294, 164), (0, 164), (358, 164))        # top left of each standing place: beside her, below the clock
FACE = (14, 32, 56, 48)                           # left, top, width, height in a person: all that a frame changes (clara_crowd.h)
FRAMES = 4                                        # besides as they stand: blink, smile, look left, look right
# Somebody she is meeting is by her, not at the back: a bigger picture of them (<number>-near.png), their face in the same
# place and their feet below the screen. Every person is drawn as she is (her head, bust and body), never stretched.
NEAR_H = 236
NEAR = frozenset()                                # their numbers, set by world.world_place
_NAMED = re.compile(r'([a-z-]+?)(-v2)?(?:-w([0-2])([0-6]))?(-front)?(?:-c(\d\d)(\d\d)(\d\d)(-anim)?)?\.png')
_SKY = re.compile(r'-w[0-2][0-6]')
HOUSE_NAMES = tuple(customers.slug(h) + end for h in neighbours.OWNERS for end in neighbours.MESS_ENDS)
NAMES = (('town', 'town-centre', 'hotel-room', 'bus-stop') + HOUSE_NAMES + tuple(world.slug(n) for n in world.TOWN) + tuple(SCENES) + tuple(n + '-front' for n in SCENES)
         + tuple(s for p in bay.PLACES.values() for s in (p['outside'], p['inside']) if s and s != 'train-station') + tuple(daysout.SLUGS.values()) + tuple(towncalendar.SLUGS.values()))   # the still ones


def lit(name, elevation):
    """The name of the picture for this height of the sun ('garden-shop-c040000' -> 'garden-shop-night-c040000'), with the
    same limits as her own window on the screen (clara_room.h). Places without a window and an unknown sun: unchanged."""
    place = name.split('|')[0]
    people = re.search(r'-c\d{6}$', place)
    place, people = (place[:people.start()], people.group()) if people else (place, '')
    if place not in WINDOWS or elevation is None or elevation >= 6:
        return name
    return place + ('-night' if elevation < -4 else '-dusk') + people


_ROOM = re.compile(r'at-([a-z]+)(?:-w([0-2])([0-6]))?\.png')     # a room of her house, on her way through it (journey.py)


def under_sky(name, time, kind):
    """The name of the picture for this sky ('bike|133|66' -> 'bike-w23|133|66'), see sky_picture.py. A picture without a sky,
    and day with a fair sky, stay as they are."""
    place = name.split('|')[0]
    people = re.search(r'-c\d{6}$', place)
    place = place[:people.start()] if people else place
    if place.startswith('at-'):
        return '%s-w%d%d' % (place, time, kind)
    if not (_own_sky_ok(place) if place.startswith('own-') else sky_picture.has_sky(FOLDER, place)):
        return name
    if place in sky_picture.ABOVE_THE_WEATHER:
        kind = 1 if time == 0 else 0
    return name if (time, kind) == sky_picture.FAIR else '%s-w%d%d%s' % (place, time, kind, name[len(place):])


def house(spot, people, end=''):
    """The picture name of a neighbour's house (end: how messy, neighbours.MESS_ENDS) with these people (numbers) by the door."""
    name = customers.slug(spot) + end
    here = tuple(people)[:customers.ROOM]
    return name + '-c' + ''.join('%02d' % n for n in here + (0,) * (customers.ROOM - len(here))) if here else name


def answer(name, small=False):
    """What the screen is told: the picture name, and for a scene where her head goes ('bike|133|66'). small: the screen can
    draw her small, so a scene's name gets '-v2' ('bike-v2-w23|163|93')."""
    place = _SKY.sub('', name)
    if place not in SCENES:
        return name
    if small and place in SMALL:
        return '%s-v2%s|%d|%d' % ((place, name[len(place):]) + SMALL[place]) + ('|s' if place in SIDE else '')
    return '%s|%d|%d' % ((name,) + SCENES[place])


@functools.lru_cache(maxsize=1)
def _shipped_moving():
    """{'own-<hash>': slug} for the shipped pictures with moving parts. A changed picture gets a new name, so the screen fetches it."""
    out = {}
    for slug in [s for p in bay.PLACES.values() for s in (p['outside'], p['inside']) if s] + [world.slug(p) for p in activities.PLACES] + list(daysout.SLUGS.values()) + list(towncalendar.SLUGS.values()) + ['walking']:
        try:
            data = b''.join(_read(os.path.join(FOLDER, slug + end)) for end in ('-loop.txt', '-loop.png', '.png'))
        except OSError:
            continue
        for end in ('.mask.png', '.loop-mask.png'):     # a new mask gives a new name, so no stale sky is kept
            path = os.path.join(FOLDER, 'sky', slug + end)
            data += _read(path) if os.path.exists(path) else b''
        out['own-' + hashlib.sha256(data).hexdigest()[:12]] = slug
    return out


def moving(slug):
    """The name the screen is told for this shipped picture: the 'own-' one when it has moving parts, else the slug."""
    return next((name for name, s in _shipped_moving().items() if s == slug), slug)


def slug_of(name):
    """moving() backwards."""
    return _shipped_moving().get(name, name)


def _own_path(filename):
    name, end = filename[:16], filename[16:]          # 'own-' and 12 hex digits
    slug = _shipped_moving().get(name)
    return os.path.join(FOLDER, slug + end) if slug else os.path.join(OWN_FOLDER, filename)


def _mask_path(name, loop=False):
    """The sky mask of an 'own-' picture, or the mask of its moving parts (laid out as the -loop.png)."""
    slug = _shipped_moving().get(name)
    if slug:
        return os.path.join(FOLDER, 'sky', slug + ('.loop-mask.png' if loop else '.mask.png'))
    return os.path.join(OWN_FOLDER, name + ('-loop-mask.png' if loop else '-mask.png'))


def _own_sky_ok(name):
    """Whether an 'own-' picture can be put under another sky: it has a mask, and if it moves, one for the moving parts too
    (without it a step would paste a patch of the day sky into the night)."""
    if not os.path.exists(_mask_path(name)):
        return False
    return not os.path.exists(_own_path(name + '-loop.txt')) or os.path.exists(_mask_path(name, True))


@functools.lru_cache(maxsize=8)
def _own_still(picture, mask, sky):
    above = rows(_read(os.path.join(FOLDER, 'sky', '%d%d.png' % sky)), W, H, 3)
    return _png(sky_picture.compose(rows(picture, W, H, 3), rows(mask, W, H, 3), above, *sky))


@functools.lru_cache(maxsize=8)
def _own_loop(text, atlas, mask, sky):
    """The moving parts under this sky: every frame's boxes get the piece of the sky that lies where they are."""
    _, frames, _, *n = [int(v) for v in text.split()]
    boxes = [n[i:i + 4] for i in range(0, len(n), 4)]
    width, height = max(b[2] for b in boxes), sum(b[3] for b in boxes) * frames
    above = rows(_read(os.path.join(FOLDER, 'sky', '%d%d.png' % sky)), W, H, 3)
    pieces = [above[y][3 * x:3 * (x + w)] + bytes(3 * (width - w)) for x, top, w, h in boxes for y in range(top, top + h)]
    return _png(sky_picture.compose(rows(atlas, width, height, 3), rows(mask, width, height, 3), pieces * frames, *sky))


def png(filename, wear=None):
    """'town.png', 'bike-v2-w23-front.png' or 'cafe-c040000-anim.png' -> its bytes, or None. Only the listed names are read, so
    a path cannot be asked for."""
    room = _ROOM.fullmatch(filename)
    if room:
        import camera                   # here: it reads this module
        key, time, kind = room.groups()
        if key not in [r[0] for r in houserooms.ROOMS]:
            return None
        sky = (int(time), int(kind)) if time else sky_picture.FAIR
        try:
            return camera.room(key, sky, datetime.date.today().month)
        except OSError:
            return None
    own = _OWN.fullmatch(filename)
    if own:
        name, time, kind, loop = own.groups()
        try:
            data = _read(_own_path(name + (loop or '') + '.png'))
            if time is None:
                return data
            if not _own_sky_ok(name):
                return None
            sky = int(time), int(kind)
            if not loop:
                return _own_still(data, _read(_mask_path(name)), sky)
            return _own_loop(_read(_own_path(name + '-loop.txt')), data, _read(_mask_path(name, True)), sky)
        except OSError:
            return None
    m = _NAMED.fullmatch(filename)
    if not m:
        return None
    place, small, front, sky = m.group(1), m.group(2), m.group(5) or '', m.group(3) and (int(m.group(3)), int(m.group(4)))
    people = m.group(6) is not None
    if place + front not in NAMES or (small and (place not in SMALL or people)):
        return None
    folder = os.path.join(FOLDER, 'v2') if small else FOLDER
    if sky and not sky_picture.has_sky(folder, place + front):
        return None
    if small and wear:
        return _worn(place, front, sky, wear)
    if not people:
        return _sky_png(folder, place, front, sky) if sky else _read(os.path.join(folder, place + front + '.png'))
    if front or place not in [world.slug(n) for n in world.TOWN] + list(HOUSE_NAMES):
        return None
    who = tuple(int(n) for n in m.group(6, 7, 8))
    if not all(customers.drawn(n) for n in who):
        return None
    return (_anim if m.group(9) else _with)(place, sky, who, NEAR)


def _paint_garment(picture, colour, pattern):
    """Put the garment's colour where the layer says (RGBA rows), with its sequins or pyjama spots."""
    for y, row in enumerate(picture):
        if row[3::4].count(0) == W:
            continue
        for x in range(W):
            i = 4 * x
            r, g, b, a = row[i:i + 4]
            if not a:
                continue
            if g - r > 60 and b - r > 60:
                v = (g + b) // 2
                new = [min(255, c * v // 230) for c in colour]
                if pattern == 'sequins' and v > 200 and (x * 7 + y * 13 + x * y % 5) % 23 < 2:
                    new = [255, 240, 190] if (x + y) % 3 else [255, 255, 255]
                elif pattern == 'spots' and v > 200 and (x + 5 * (y // 9 % 2)) % 10 < 3 and y % 9 < 3:
                    new = [255, 255, 255]
            elif r > 20 and g > 20 and b > 120 and abs(b - r - g) < 30:   # the soft edge between garment and sleeve
                new = [min(255, c * g // 230 + s * r // 230) for c, s in zip(colour, SKIN)]
            else:
                continue
            row[i:i + 3] = bytes(new)


def _over(under, layer):
    """Alpha-composite one RGBA picture onto another, in place."""
    for bottom, row in zip(under, layer):
        if row[3::4].count(0) == W:
            continue
        for i in range(0, 4 * W, 4):
            a = row[i + 3]
            if a == 255:
                bottom[i:i + 4] = row[i:i + 4]
            elif a:
                below = bottom[i + 3] * (255 - a) // 255
                total = a + below
                bottom[i:i + 4] = bytes([(row[i + k] * a + bottom[i + k] * below) // total for k in range(3)] + [total])


@functools.lru_cache(maxsize=12)
def _worn(place, front, sky, wear):
    """One picture of a small-body scene with these clothes: wear = (top, bottom, shoes, top colour, bottom colour, pattern)."""
    top, bottom, shoes, top_colour, colour, pattern = wear
    path = lambda name: os.path.join(WEAR, '%s-%s.png' % (place, name))
    folder = os.path.join(FOLDER, 'v2')
    if not front:   # only a scene whose background held her legs (the bike) has one of its own
        under = path('under')
        if not os.path.exists(under):
            return _sky_png(folder, place, front, sky) if sky else _read(os.path.join(folder, place + '.png'))
        return _png(_under(place, '', sky, folder, under, os.path.join(WEAR, place + '-under.mask.png'))) if sky else _read(under)
    legs = rows(_read(path('legs-' + bottom)), W, H, 4)
    _paint_garment(legs, colour, pattern)
    _over(legs, rows(_read(path('shoes-' + shoes)), W, H, 4))
    _over(legs, _upper(place, sky, wear))
    return _png(legs, 4)


def _upper(place, sky, wear):
    """The rows of the front picture without her legs and shoes, in these clothes."""
    top, _, _, top_colour, colour, pattern = wear
    upper = _under(place, '-front', sky, os.path.join(FOLDER, 'v2'), os.path.join(WEAR, '%s-upper-%s.png' % (place, top)))
    if top != 'sleeved':   # under the sky; her own pixels keep their colours
        _paint_garment(upper, top_colour if top == 'bare' else colour, pattern)
    return upper


def loop_text(filename):
    """'own-...-loop.txt' -> b'ms frames boxes x y w h ...' for a picture with moving parts, or None."""
    m = _LOOP.fullmatch(filename)
    if not m:
        return None
    try:
        return _read(_own_path(m.group(1) + '-loop.txt'))
    except OSError:
        return None


def face_at(slot):
    """Where the face box of a standing place is in the picture."""
    return STAND[slot][0] + FACE[0], STAND[slot][1] + FACE[1]


def _read(path):
    with open(path, 'rb') as f:
        return f.read()


def rows(data, width, height, channels):
    """The pixel rows of one of our own pictures (8 bit, unfiltered rows, as customer_sprites.py and town_scenes.py write them)."""
    head, idat, at = None, b'', 8
    while at < len(data):
        size = struct.unpack('>I', data[at:at + 4])[0]
        kind, body = data[at + 4:at + 8], data[at + 8:at + 8 + size]
        head = struct.unpack('>IIBB', body[:10]) if kind == b'IHDR' else head
        idat += body if kind == b'IDAT' else b''
        at += size + 12
    if head != (width, height, 8, {3: 2, 4: 6}[channels]):
        raise ValueError('not a picture of the expected kind')
    raw, step = zlib.decompress(idat), width * channels + 1
    if len(raw) != step * height or any(raw[::step]):
        raise ValueError('not an unfiltered picture')
    return [bytearray(raw[y * step + 1:(y + 1) * step]) for y in range(height)]


def _png(picture, channels=3):
    """Rows of RGB or RGBA bytes -> a PNG."""
    raw = b''.join(b'\0' + bytes(row) for row in picture)
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', len(picture[0]) // channels, len(picture), 8, {3: 2, 4: 6}[channels], 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def _blend(target, at, row):
    """One see-through row over an RGB row, from column `at` of it (only what falls inside)."""
    for x in range(max(0, -at), min(len(row) // 4, len(target) // 3 - at)):
        r, g, b, a = row[4 * x:4 * x + 4]
        if a:
            i = 3 * (at + x)
            target[i:i + 3] = bytes((v * a + u * (255 - a)) // 255 for v, u in zip((r, g, b), target[i:i + 3]))


def _person(n, frame=0, size=''):
    """The rows of a person ('' = at the back, '-near' = by her), with the face of this frame (0 = as they stand)."""
    person = rows(_read(os.path.join(PEOPLE_FOLDER, '%d%s.png' % (n, size))), PERSON_W, NEAR_H if size else PERSON_H, 4)
    if frame:
        left, top, w, h = FACE
        faces = rows(_read(os.path.join(PEOPLE_FOLDER, '%d%s-f.png' % (n, size))), w, h * FRAMES, 4)
        for y in range(h):
            person[top + y][4 * left:4 * (left + w)] = faces[(frame - 1) * h + y]
    return person


def _standing(n, frame, near):
    return _person(n, frame, '-near' if n in near else '')


# The layers of a picture with people, back to front: the place, the people, its foreground (what stands on the floor nearer
# than they do), then Clara (drawn by the screen). places/front/<picture>.png says which pixels are foreground
# (claude_scripts front_layers.py). Somebody she is meeting is by her, so they go over the foreground.
FRONT_FOLDER = os.path.join(FOLDER, 'front')


@functools.lru_cache(maxsize=8)
def front_mask(name):
    """The foreground rows of this picture, or None. The night and dusk pictures of a place share its mask."""
    try:
        return rows(_read(os.path.join(FRONT_FOLDER, re.sub(r'-(night|dusk)$', '', name) + '.png')), W, H, 3)
    except OSError:
        return None


def cover(picture, bare, mask, left=0, top=0):
    """Put the foreground back over whoever was just painted: `bare` is the piece before them, whose top left is (left, top)."""
    if mask is None:
        return
    for dy, (target, under) in enumerate(zip(picture, bare)):
        row = mask[top + dy]
        for x in range(len(target) // 3):
            a = row[3 * (left + x)]
            if a:
                i = 3 * x
                target[i:i + 3] = bytes((u * a + v * (255 - a)) // 255 for u, v in zip(under[i:i + 3], target[i:i + 3]))


def _stand(under, left, top, people, sprites, near, place):
    """Stand everyone in `under` in their layer."""
    bare = [bytearray(row) for row in under]
    _paint(under, left, top, [0 if n in near else n for n in people], sprites)
    cover(under, bare, front_mask(place), left, top)
    _paint(under, left, top, [n if n in near else 0 for n in people], sprites)


def _paint(under, left, top, people, sprites):
    """Stand the people in `under`, a piece of the picture whose top left is (left, top)."""
    for n, sprite, (x, y) in zip(people, sprites, STAND):
        if n:
            for dy, target in enumerate(under):
                if 0 <= top + dy - y < len(sprite):
                    _blend(target, x - left, sprite[top + dy - y])


def _under(place, front, sky, folder=FOLDER, picture=None, mask=None):
    """The rows of one picture before anybody stands in it, under this sky ((time, kind), or None for as shipped)."""
    channels = 4 if front else 3
    base = rows(_read(picture or os.path.join(folder, place + front + '.png')), W, H, channels)
    if not sky:
        return base
    time, kind = sky
    mask = rows(_read(mask or os.path.join(folder, 'sky', place + front + '.mask.png')), W, H, 3)
    above = rows(_read(os.path.join(FOLDER, 'sky', '%s%d%d.png' % (sky_picture.PREFIX.get(place, ''), time, kind))), W, H, 3)
    return sky_picture.compose(base, mask, above, time, kind, channels)


@functools.lru_cache(maxsize=8)
def _sky_png(folder, place, front, sky):
    return _png(_under(place, front, sky, folder), 4 if front else 3)


@functools.lru_cache(maxsize=8)
def _with(place, sky, people, near=frozenset()):
    """The place with these people (their numbers, 0 = nobody) standing in it."""
    under = _under(place, '', sky)
    _stand(under, 0, 0, people, [n and _standing(n, 0, near) for n in people], near, place)
    return _png(under)


@functools.lru_cache(maxsize=8)
def _anim(place, sky, people, near=frozenset()):
    """The face boxes of that picture: a column for each standing place, a row for as they stand and then one for each frame."""
    under = _under(place, '', sky)
    still = [n and _standing(n, 0, near) for n in people]
    w, h = FACE[2:]
    out = []
    for frame in range(FRAMES + 1):
        boxes = []
        for slot, n in enumerate(people):
            left, top = face_at(slot)
            box = [under[top + y][3 * left:3 * (left + w)] for y in range(h)]
            sprites = list(still)
            if n and frame:
                sprites[slot] = _standing(n, frame, near)
            _stand(box, left, top, people, sprites, near, place)
            boxes.append(box)
        out += [b''.join(box[y] for box in boxes) for y in range(h)]
    return _png(out)

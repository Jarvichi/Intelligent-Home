"""Tasks 915, 920, 925: pictures of places that Clara's screen downloads instead of keeping them in its flash. When people are in a
town place the picture's name says who ('cafe-c040000') and they are drawn into it here: the screen needs nothing new for that.
Task 927: '<that name>-anim.png' holds their faces in a few frames, which newer screen firmware copies over the picture."""
import functools, os, re, struct, zlib

import customers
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
# 'town' is the task 915 test picture; then one per place in town (without her: the screen draws her large on top), then the scenes
PEOPLE_FOLDER = os.path.join(FOLDER, 'people')   # <number>.png, see-through, 84 x 200; <number>-f.png its face box in FRAMES frames
W, H, PERSON_W, PERSON_H = 448, 368, 84, 200
STAND = ((294, 164), (0, 164), (358, 164))        # top left of each standing place: beside her, below the clock
FACE = (14, 32, 56, 48)                           # left, top, width, height in a person: all that a frame changes (clara_crowd.h)
FRAMES = 4                                        # besides as they stand: blink, smile, look left, look right
_WITH = re.compile(r'([a-z-]+?)-c(\d\d)(\d\d)(\d\d)(-anim)?\.png')
WINDOWS = ('garden-shop',)                      # places with a window: <name>-dusk.png and <name>-night.png too
NAMES = (tuple(w + t for w in WINDOWS for t in ('-dusk', '-night')) + ('town',) + tuple(world.slug(n) for n in world.TOWN) + tuple(SCENES) + tuple(n + '-front' for n in SCENES))


def lit(name, elevation):
    """The name of the picture for this height of the sun ('garden-shop-c040000' -> 'garden-shop-night-c040000'), with the
    same limits as her own window on the screen (clara_room.h). Places without a window and an unknown sun: unchanged."""
    place = name.split('|')[0]
    people = re.search(r'-c\d{6}$', place)
    place, people = (place[:people.start()], people.group()) if people else (place, '')
    if place not in WINDOWS or elevation is None or elevation >= 6:
        return name
    return place + ('-night' if elevation < -4 else '-dusk') + people


def elevation(ha):
    """How high the sun is now, or None if Home Assistant does not say."""
    try:
        return float(ha.get('states/sun.sun')['attributes']['elevation'])
    except Exception:
        return None


def answer(name):
    """What the screen is told: the picture name, and for a scene where her head goes ('bike|133|66')."""
    return '%s|%d|%d' % ((name,) + SCENES[name]) if name in SCENES else name


def png(filename):
    """'town.png' or 'cafe-c040000-anim.png' -> its bytes, or None. Only the listed names are read, so a path cannot be asked for."""
    if filename in [n + '.png' for n in NAMES]:
        return _read(os.path.join(FOLDER, filename))
    m = _WITH.fullmatch(filename)
    if not m or m.group(1) not in NAMES or m.group(1).removesuffix('-night').removesuffix('-dusk') not in [world.slug(n) for n in world.TOWN]:
        return None
    people = tuple(int(n) for n in m.groups()[1:4])
    if any(n > len(customers.PEOPLE) for n in people):
        return None
    return (_anim if m.group(5) else _with)(m.group(1), people)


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


def _png(picture):
    """Rows of RGB bytes -> a PNG."""
    raw = b''.join(b'\0' + bytes(row) for row in picture)
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', len(picture[0]) // 3, len(picture), 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def _blend(target, at, row):
    """One see-through row over an RGB row, from column `at` of it (only what falls inside)."""
    for x in range(max(0, -at), min(len(row) // 4, len(target) // 3 - at)):
        r, g, b, a = row[4 * x:4 * x + 4]
        if a:
            i = 3 * (at + x)
            target[i:i + 3] = bytes((v * a + u * (255 - a)) // 255 for v, u in zip((r, g, b), target[i:i + 3]))


def _person(n, frame=0):
    """The 200 rows of a person, with the face of this frame (0 = as they stand)."""
    person = rows(_read(os.path.join(PEOPLE_FOLDER, '%d.png' % n)), PERSON_W, PERSON_H, 4)
    if frame:
        left, top, w, h = FACE
        faces = rows(_read(os.path.join(PEOPLE_FOLDER, '%d-f.png' % n)), w, h * FRAMES, 4)
        for y in range(h):
            person[top + y][4 * left:4 * (left + w)] = faces[(frame - 1) * h + y]
    return person


def _paint(under, left, top, people, sprites):
    """Stand the people in `under`, a piece of the picture whose top left is (left, top)."""
    for n, sprite, (x, y) in zip(people, sprites, STAND):
        if n:
            for dy, target in enumerate(under):
                if 0 <= top + dy - y < PERSON_H:
                    _blend(target, x - left, sprite[top + dy - y])


@functools.lru_cache(maxsize=8)
def _with(place, people):
    """The place with these people (their numbers, 0 = nobody) standing in it."""
    under = rows(_read(os.path.join(FOLDER, place + '.png')), W, H, 3)
    _paint(under, 0, 0, people, [n and _person(n) for n in people])
    return _png(under)


@functools.lru_cache(maxsize=8)
def _anim(place, people):
    """The face boxes of that picture: a column for each standing place, a row for as they stand and then one for each frame."""
    under = rows(_read(os.path.join(FOLDER, place + '.png')), W, H, 3)
    still = [n and _person(n) for n in people]
    w, h = FACE[2:]
    out = []
    for frame in range(FRAMES + 1):
        boxes = []
        for slot, n in enumerate(people):
            left, top = face_at(slot)
            box = [under[top + y][3 * left:3 * (left + w)] for y in range(h)]
            sprites = list(still)
            if n and frame:
                sprites[slot] = _person(n, frame)
            _paint(box, left, top, people, sprites)
            boxes.append(box)
        out += [b''.join(box[y] for box in boxes) for y in range(h)]
    return _png(out)

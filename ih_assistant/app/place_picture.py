"""Tasks 915, 920, 925: pictures of places that Clara's screen downloads instead of keeping them in its flash. When people are in a
town place the picture's name says who ('cafe-c040000') and they are drawn into it here: the screen needs nothing new for that."""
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
PEOPLE_FOLDER = os.path.join(FOLDER, 'people')   # <number>.png, see-through, 84 x 200
W, H, PERSON_W, PERSON_H = 448, 368, 84, 200
STAND = ((294, 164), (0, 164), (358, 164))        # top left of each standing place: beside her, below the clock
_WITH = re.compile(r'([a-z-]+?)-c(\d\d)(\d\d)(\d\d)\.png')
NAMES = (('town',) + tuple(world.slug(n) for n in world.TOWN) + tuple(SCENES) + tuple(n + '-front' for n in SCENES))


def answer(name):
    """What the screen is told: the picture name, and for a scene where her head goes ('bike|133|66')."""
    return '%s|%d|%d' % ((name,) + SCENES[name]) if name in SCENES else name


def png(filename):
    """'town.png' -> its bytes, or None. Only the listed names are read, so a path cannot be asked for."""
    if filename in [n + '.png' for n in NAMES]:
        return _read(os.path.join(FOLDER, filename))
    m = _WITH.fullmatch(filename)
    if not m or m.group(1) not in [world.slug(n) for n in world.TOWN]:
        return None
    people = tuple(int(n) for n in m.groups()[1:])
    if any(n > len(customers.PEOPLE) for n in people):
        return None
    return _with(m.group(1), people)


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


@functools.lru_cache(maxsize=8)
def _with(place, people):
    """The place with these people (their numbers, 0 = nobody) standing in it."""
    under = rows(_read(os.path.join(FOLDER, place + '.png')), W, H, 3)
    for n, (left, top) in zip(people, STAND):
        if not n:
            continue
        for y, row in enumerate(rows(_read(os.path.join(PEOPLE_FOLDER, '%d.png' % n)), PERSON_W, PERSON_H, 4)):
            target = under[top + y]
            for x in range(PERSON_W):
                r, g, b, a = row[4 * x:4 * x + 4]
                if a:
                    i = 3 * (left + x)
                    target[i:i + 3] = bytes((v * a + u * (255 - a)) // 255 for v, u in zip((r, g, b), target[i:i + 3]))
    raw = b''.join(b'\0' + bytes(row) for row in under)
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

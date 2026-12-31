"""Task 941: guests at Clara's. While a party is on and she is at home, the screen is told to show the room it is in with whoever is
visiting that room, and her small in it, exactly as for a walk or a journey, so it needs no new screen firmware. Guests are invited
people only: whoever the owner loads. They wander between the party's rooms by the clock (no model call, nothing saved as they go).
The pictures are add-on data (no art is in this repository). Nothing of hers is changed: her room, her game and her clothes stay as
they are, and any trouble here leaves the usual picture.

Set: POST /persona/clara/party; end: {"off": true}.
  until   house time, at most 36 hours ahead            room    where the party is (one of rooms)
  rooms   {room name: 448x368 PNG of it, without anyone} guests  [{"name", "png": see-through figure, any size up to 448x368}]
  spots   the x of each place a guest can stand          floor   the y their feet (the bottom of the figure) are on
  front   448x368 RGBA: her body                         x, y    where her 110 px head box goes
  wear    optional: all the clothes layers of places/v2/wear for this body, so she has on what she has on"""
import base64, binascii, hashlib, json, os, random, re, shutil, struct, zlib

import nookmap
import place_picture as pic

ROOM_FRESH_S = 5 * 60          # the screen says which room it shows about once a minute
LONGEST_S = 36 * 3600
STAY_S = 15 * 60               # a guest thinks about moving this often, each at a time of their own
MAIN_CHANCE = 0.6              # of being in the party room rather than one of the others
GUESTS_MAX, SPOTS_MAX = 16, 8
WEAR = tuple(['upper-' + k for k in ('sleeved', 'bare', 'bib')] + ['legs-' + k for k in ('trousers', 'skirt', 'shorts')]
             + ['shoes-' + k for k in ('boots', 'trainers', 'wellies', 'heels', 'slippers')])
FILE_RE = re.compile(r'party-([0-9a-f]{8})-(\d\d?)-([0-9a-f]{1,4})-v2(-front)?\.png')


class PartyError(ValueError):
    """The text is safe to show to the owner."""


def current(folder, now):
    """The party that is on -> its row, or None."""
    try:
        with open(os.path.join(folder, 'party.json')) as f:
            row = json.load(f)
        return row if now < row['until'] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def where(row, now):
    """-> the room of each guest, in their order. All start in the party room."""
    out, span = [], len(row['rooms'])
    others = [r for r in row['rooms'] if r != row['room']]
    for i in range(len(row['guests'])):
        turn = int((now + i * STAY_S / len(row['guests'])) // STAY_S)
        r = random.Random('%s|%d|%d' % (row['id'], i, turn))
        stay = not others or span == 1 or now - row['since'] < STAY_S or r.random() < MAIN_CHANCE
        out.append(row['room'] if stay else others[int(r.random() * len(others))])
    return out


def answer(folder, now, seen):
    """What the screen is told ('party-<id>-<room>-<who>-v2|x|y'), or '' when nobody is visiting the room it shows.
    seen: {'place', 'at'} from the screen's own reports."""
    row = current(folder, now)
    place = seen.get('place')
    if not row or place not in row['rooms'] or now - (seen.get('at') or 0) >= ROOM_FRESH_S:
        return ''
    here = [i for i, room in enumerate(where(row, now)) if room == place][:len(row['spots'])]
    if not here:
        return ''
    return 'party-%s-%d-%x-v2|%d|%d' % (row['id'], row['rooms'].index(place), sum(1 << i for i in here), row['x'], row['y'])


def _room(folder, row, room, mask):
    """The room with these guests standing in it."""
    path = lambda name: os.path.join(folder, row['id'], name + '.png')
    picture = pic.rows(pic._read(path('room-%d' % room)), pic.W, pic.H, 3)
    here = [i for i in range(len(row['guests'])) if mask & (1 << i)]
    for i, spot in zip(here, row['spots']):
        g = row['guests'][i]
        sprite = pic.rows(pic._read(path('guest-%d' % i)), g['w'], g['h'], 4)
        for dy, line in enumerate(sprite):
            y = row['floor'] - g['h'] + dy
            if 0 <= y < pic.H:
                pic._blend(picture[y], spot - g['w'] // 2, line)
    return pic._png(picture)


def png(folder, now, filename, wear=None):
    """-> the bytes of a party picture or of its front (her body) in these clothes (outfit.Screen.wear), or None."""
    m, row = FILE_RE.fullmatch(filename), current(folder, now)
    if not m or not row or m.group(1) != row['id'] or int(m.group(2)) >= len(row['rooms']):
        return None
    path = lambda name: os.path.join(folder, row['id'], name + '.png')
    try:
        if not m.group(4):
            return _room(folder, row, int(m.group(2)), int(m.group(3), 16))
        if not wear or not row['wear']:
            return pic._read(path('front'))
        top, bottom, shoes, top_colour, colour, pattern = wear
        layer = lambda name: pic.rows(pic._read(path(name)), pic.W, pic.H, 4)
        legs, upper = layer('legs-' + bottom), layer('upper-' + top)
        pic._paint_garment(legs, colour, pattern)
        pic._over(legs, layer('shoes-' + shoes))
        if top != 'sleeved':
            pic._paint_garment(upper, top_colour if top == 'bare' else colour, pattern)
        pic._over(legs, upper)
        return pic._png(legs, 4)
    except (OSError, ValueError, KeyError):
        return None


def _bytes(value, what):
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, TypeError, ValueError):
        raise PartyError('%s: base64 PNG data is needed' % what)


def _rgba(value, what, size=(pic.W, pic.H)):
    """-> (data, width, height) of a see-through picture we can read back: unfiltered RGBA, at most `size`."""
    data = _bytes(value, what)
    try:
        w, h = struct.unpack('>II', data[16:24])
        if not (0 < w <= size[0] and 0 < h <= size[1]):
            raise ValueError
        pic.rows(data, w, h, 4)
    except (ValueError, KeyError, TypeError, struct.error, zlib.error):
        raise PartyError('%s: an RGBA PNG with unfiltered rows, at most %dx%d, is needed' % ((what,) + size))
    return data, w, h


def _whole(value, what):
    data, w, h = _rgba(value, what)
    if (w, h) != (pic.W, pic.H):
        raise PartyError('%s: it has to be 448x368' % what)
    return data


def change(folder, now, body, until_of, known):
    """Start or end the party. until_of: 'YYYY-MM-DDTHH:MM' house time -> epoch; known: her rooms. -> a dict for the answer."""
    if not isinstance(body, dict):
        raise PartyError('a JSON object is needed')
    if body.get('off') is True:
        shutil.rmtree(folder, ignore_errors=True)
        return {'on': False}
    try:
        until = until_of(str(body.get('until') or ''))
    except ValueError:
        raise PartyError('until is a time such as 2027-01-01T01:00')
    if not now < until <= now + LONGEST_S:
        raise PartyError('until has to be within the next %d hours' % (LONGEST_S // 3600))
    rooms, main, guests, wear = body.get('rooms'), body.get('room'), body.get('guests'), body.get('wear') or {}
    x, y, spots, floor = body.get('x'), body.get('y'), body.get('spots'), body.get('floor')
    if not isinstance(rooms, dict) or not rooms or any(r not in known for r in rooms) or main not in rooms:
        raise PartyError('rooms is {one of her rooms: picture} and room is one of them')
    if not (type(x) is int and type(y) is int and 0 <= x <= 298 and 0 <= y <= 218):     # the limits the screen checks
        raise PartyError('x is 0..298 and y is 0..218')
    if not (isinstance(spots, list) and 0 < len(spots) <= SPOTS_MAX and all(type(n) is int and 0 <= n <= pic.W for n in spots)
            and type(floor) is int and 0 < floor <= pic.H):
        raise PartyError('spots is up to %d x positions and floor a y' % SPOTS_MAX)
    if not (isinstance(guests, list) and 0 < len(guests) <= GUESTS_MAX and all(isinstance(g, dict) for g in guests)):
        raise PartyError('guests is a list of 1 to %d' % GUESTS_MAX)
    if not isinstance(wear, dict) or (wear and set(wear) != set(WEAR)):
        raise PartyError('wear is left out, or has all of: %s' % ', '.join(WEAR))
    files, people, names = {}, [], sorted(rooms)
    for i, name in enumerate(names):
        try:
            files['room-%d' % i] = nookmap.clean_png(_bytes(rooms[name], name))
        except nookmap.MapError as e:
            raise PartyError('%s: %s' % (name, e))
    for i, g in enumerate(guests):
        who = str(g.get('name') or '')[:40]
        files['guest-%d' % i], w, h = _rgba(g.get('png'), who or 'guest %d' % i)
        people.append({'name': who, 'w': w, 'h': h})
    files['front'] = _whole(body.get('front'), 'front')
    files.update({n: _whole(wear[n], n) for n in wear})
    row = {'until': until, 'since': now, 'room': main, 'rooms': names, 'guests': people, 'spots': spots, 'floor': floor, 'x': x, 'y': y,
           'wear': bool(wear)}
    digest = hashlib.sha256(json.dumps([names, people, spots, floor]).encode())
    for n in sorted(files):
        digest.update(files[n])
    row['id'] = digest.hexdigest()[:8]                 # a new picture has a new name, so the screen fetches it
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, row['id']))
    for name, data in files.items():
        with open(os.path.join(folder, row['id'], name + '.png'), 'wb') as f:
            f.write(data)
    with open(os.path.join(folder, 'party.json.tmp'), 'w') as f:       # written last: a half saved party is no party
        json.dump(row, f)
    os.replace(os.path.join(folder, 'party.json.tmp'), os.path.join(folder, 'party.json'))
    return {'on': True, 'id': row['id'], 'rooms': names, 'guests': [p['name'] for p in people]}

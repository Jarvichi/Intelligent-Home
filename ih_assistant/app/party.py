"""Task 941: guests at Clara's. While a party is on and she is at home, the screen is told to show the room it is in with whoever is
visiting that room, and her small in it, exactly as for a walk or a journey, so it needs no new screen firmware. Guests are invited
people only: whoever the owner loads. They wander between the party's rooms by the clock (no model call, nothing saved as they go).
The pictures are add-on data (no art is in this repository). Nothing of hers is changed: her room, her game and her clothes stay as
they are, and any trouble here leaves the usual picture.
When it runs out she gets one silent turn of her own (tick_party in main.py) and decides what she does next.

Set: POST /persona/clara/party; end: {"off": true}.
  until   house time, at most 36 hours ahead            room    where the party is (one of rooms)
  rooms   {room name: 448x368 PNG of it, without anyone} guests  [{"name", "png": see-through figure, any size up to 448x368}]
  spots   the x of each place a guest can stand          floor   the y their feet (the bottom of the figure) are on
  front   448x368 RGBA: her body                         x, y    where her 110 px head box goes
  wear    optional: all the clothes layers of places/v2/wear for this body, so she has on what she has on
Arrivals (all optional). A guest with "at" ('YYYY-MM-DDTHH:MM') is not there until then; "hello" is what she says at the door and
"empty" the figure without a drink. "faces" (optional) is up to 4 more figures the size of "png", only the face different (blink,
smile, look left, look right): with them the guest moves while standing (loop() below). "arrive" is up to 3 scenes shown one after another when a guest comes, each:
  picture 448x368 without anyone    seconds 30..180 (the screen asks every 30)    spot  the x of the guest
  drink   whether the guest holds a drink yet    front, x, y, wear   her body in this scene, as above
"bell" is the address the screen can play the doorbell from (/screen/doorbell.wav on this add-on).
The screen is already asking for its picture, so the first scene starts when she is free for it (party_name in main.py); a guest
who is more than LATE_S overdue by then has simply arrived."""
import base64, binascii, hashlib, json, os, random, re, shutil, struct, zlib

import nookmap
import place_picture as pic

ROOM_FRESH_S = 5 * 60          # the screen says which room it shows about once a minute
LONGEST_S = 36 * 3600
STAY_S = 15 * 60               # a guest thinks about moving this often, each at a time of their own
MAIN_CHANCE = 0.6              # of being in the party room rather than one of the others
GUESTS_MAX, SPOTS_MAX = 16, 8
FACES_MAX = 4                  # face pictures of a guest
MOVERS = 4                     # guests of one picture that move: the screen takes 4 boxes
LOOP_MS = 1200
# what changes in each frame after the still one: (which of the moving guests, which face) or None = everybody as they stand
TURNS = ((0, 0), None, (1, 1), (1, 1), None, (2, 0), (3, 2))
LOOP_RE = re.compile(r'(party-[0-9a-f]{8}-\d\d?-[0-9a-f]{1,4}-v2)-loop\.(txt|png)')
LATE_S = 10 * 60               # an arrival she could not see to by then happens without her
TELL_S = 12 * 3600             # a party that ended while the add-on was off is still hers to hear about for this long
SCENES_MAX = 3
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


def _save(folder, row):
    with open(os.path.join(folder, 'party.json.tmp'), 'w') as f:
        json.dump(row, f)
    os.replace(os.path.join(folder, 'party.json.tmp'), os.path.join(folder, 'party.json'))


def ended(folder, now):
    """A party that has just run out -> its row, once only, else None. One switched off by its owner is removed, so never."""
    try:
        with open(os.path.join(folder, 'party.json')) as f:
            row = json.load(f)
        if row.get('told') or not row['until'] <= now < row['until'] + TELL_S:
            return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    row['told'] = True
    _save(folder, row)                                 # marked first: never twice
    return row


def ran_past(folder, when):
    """Was a party (over or not) on at this moment. False once its owner has switched it off."""
    try:
        with open(os.path.join(folder, 'party.json')) as f:
            row = json.load(f)
        return bool(row['since'] < when < row['until'])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _length(row):
    return sum(s['seconds'] for s in row.get('arrive') or [])


def arrived(row, i, now):
    """-> since when guest i is among the others, or None while not there yet."""
    g = row['guests'][i]
    at, begun = g.get('at'), g.get('begun')
    if at is None:
        return row['since']
    if begun is not None:
        return begun + _length(row) if now >= begun + _length(row) else None
    late = LATE_S if row.get('arrive') else 0
    return at + late if now >= at + late else None


def arriving(row, now):
    """-> (guest, scene number) of the arrival being shown, or None."""
    for i, g in enumerate(row['guests']):
        t = None if g.get('begun') is None else now - g['begun']
        if t is None or t < 0:
            continue
        for s, scene in enumerate(row.get('arrive') or []):
            if t < scene['seconds']:
                return i, s
            t -= scene['seconds']
    return None


def arrive(folder, now, free):
    """Start the next arrival that is due, when free() says she can see to it. -> that guest's row, or None."""
    row = current(folder, now)
    if not row or not row.get('arrive') or arriving(row, now):
        return None
    for g in sorted((g for g in row['guests'] if g.get('at') is not None and g.get('begun') is None), key=lambda g: g['at']):
        if g['at'] <= now < g['at'] + LATE_S:
            if not free():
                return None
            g['begun'] = now
            _save(folder, row)
            return g
    return None


def where(row, now):
    """-> the room of each guest, in their order (None: not here yet). All start in the party room."""
    out, span = [], len(row['rooms'])
    others = [r for r in row['rooms'] if r != row['room']]
    for i in range(len(row['guests'])):
        since = arrived(row, i, now)
        turn = int((now + i * STAY_S / len(row['guests'])) // STAY_S)
        r = random.Random('%s|%d|%d' % (row['id'], i, turn))
        stay = not others or span == 1 or (since is not None and now - since < STAY_S) or r.random() < MAIN_CHANCE
        out.append(None if since is None else row['room'] if stay else others[int(r.random() * len(others))])
    return out


def answer(folder, now, seen):
    """What the screen is told ('party-<id>-<room>-<who>-v2|x|y'), or '' for her own room. An arrival is shown wherever she is;
    the party room is shown even before anybody has come. seen: {'place', 'at'} from the screen's own reports."""
    row = current(folder, now)
    place = seen.get('place')
    if not row or now - (seen.get('at') or 0) >= ROOM_FRESH_S:
        return ''
    coming = arriving(row, now)
    if coming:
        i, s = coming
        scene = row['arrive'][s]
        return 'party-%s-%d-%x-v2|%d|%d' % (row['id'], len(row['rooms']) + s, 1 << i, scene['x'], scene['y'])
    if place not in row['rooms']:
        return ''
    here = [i for i, room in enumerate(where(row, now)) if room == place][:len(row['spots'])]
    if not here and place != row['room']:
        return ''
    return 'party-%s-%d-%x-v2|%d|%d' % (row['id'], row['rooms'].index(place), sum(1 << i for i in here), row['x'], row['y'])


def _room(folder, row, index, mask, face=None):
    """A room, or an arrival scene, with these guests standing in it."""
    return pic._png(_room_rows(folder, row, index, mask, face))


def _room_rows(folder, row, index, mask, face=None):
    """face = (guest, number): that guest is drawn with that face."""
    path = lambda name: os.path.join(folder, row['id'], name + '.png')
    scene = None if index < len(row['rooms']) else row['arrive'][index - len(row['rooms'])]
    name = 'room-%d' % index if scene is None else 'arrive-%d-picture' % (index - len(row['rooms']))
    picture = pic.rows(pic._read(path(name)), pic.W, pic.H, 3)
    here = [i for i in range(len(row['guests'])) if mask & (1 << i)]
    for i, spot in zip(here, row['spots'] if scene is None else [scene['spot']]):
        g, figure = row['guests'][i], 'guest'
        if scene and not scene['drink'] and g.get('ew'):
            g, figure = {'w': g['ew'], 'h': g['eh']}, 'empty'
        part = '%s-%d' % (figure, i) if not face or face[0] != i else 'face-%d-%d' % (i, face[1])
        sprite = pic.rows(pic._read(path(part)), g['w'], g['h'], 4)
        for dy, line in enumerate(sprite):
            y = row['floor'] - g['h'] + dy
            if 0 <= y < pic.H:
                pic._blend(picture[y], spot - g['w'] // 2, line)
    over = os.path.join(folder, row['id'], 'over-%d.png' % index)   # the room's foreground layer: guests stand behind it
    if scene is None and os.path.exists(over):
        for target, line in zip(picture, pic.rows(pic._read(over), pic.W, pic.H, 4)):
            pic._blend(target, 0, line)
    return picture


def loop(folder, now, filename):
    """The moving parts of a party room, in the form the screen reads for any moving place picture:
    'party-..-v2-loop.txt' -> b'ms frames boxes x y w h ...' and '-loop.png' -> every frame's boxes under each other, the still
    picture first. None = it stays still (no guest with faces there, or an arrival scene)."""
    m = LOOP_RE.fullmatch(filename)
    if not m:
        return None
    name = FILE_RE.fullmatch(m.group(1) + '.png')
    row = current(folder, now)
    if not name or not row or name.group(1) != row['id'] or int(name.group(2)) >= len(row['rooms']):
        return None
    try:
        return _loop(folder, row, int(name.group(2)), int(name.group(3), 16), m.group(2))
    except (OSError, ValueError, KeyError, IndexError):
        return None


def _loop(folder, row, index, mask, kind):
    here = [i for i in range(len(row['guests'])) if mask & (1 << i)]
    movers = [i for i, _ in zip(here, row['spots']) if row['guests'][i].get('faces')][:MOVERS]
    if not movers:
        return None
    still = _room_rows(folder, row, index, mask)
    turns = [None if t is None else (movers[t[0] % len(movers)], t[1] % row['guests'][movers[t[0] % len(movers)]]['faces']) for t in TURNS]
    shown = {t: _room_rows(folder, row, index, mask, t) for t in set(turns) if t}
    boxes = []
    for i in movers:                                   # one box each: all that any of their faces changes
        left = top = 10 ** 6
        right = bottom = -1
        for (who, _), picture in shown.items():
            if who != i:
                continue
            for y, (a, b) in enumerate(zip(still, picture)):
                if a != b:
                    first = next(x for x in range(pic.W) if a[3 * x:3 * x + 3] != b[3 * x:3 * x + 3])
                    last = next(x for x in range(pic.W - 1, -1, -1) if a[3 * x:3 * x + 3] != b[3 * x:3 * x + 3])
                    left, top = min(left, first), min(top, y)
                    right, bottom = max(right, last), max(bottom, y)
        if right >= 0:
            boxes.append((left, top, right - left + 1, bottom - top + 1))
    if not boxes:
        return None
    if kind == 'txt':
        return ('%d %d %d %s' % (LOOP_MS, 1 + len(turns), len(boxes), ' '.join('%d %d %d %d' % b for b in boxes))).encode()
    wide = max(b[2] for b in boxes)
    atlas = []
    for picture in [still] + [shown[t] if t else still for t in turns]:
        for x, y, w, h in boxes:
            atlas += [bytearray(picture[y + d][3 * x:3 * (x + w)]) + bytearray(3 * (wide - w)) for d in range(h)]
    return pic._png(atlas)


def photo(folder, now, room):
    """For a photo taken at home in this room while a party is on -> (the room with the guests who are in it, its front name for
    png(), x, y of her head), or None when no guest is there."""
    row = current(folder, now)
    if not row or room not in row['rooms']:
        return None
    here = [i for i, where_ in enumerate(where(row, now)) if where_ == room][:len(row['spots'])]
    if not here:
        return None
    index, mask = row['rooms'].index(room), sum(1 << i for i in here)
    try:
        return (_room(folder, row, index, mask), 'party-%s-%d-%x-v2-front.png' % (row['id'], index, mask), row['x'], row['y'],
                [row['guests'][i]['name'] for i in here])
    except (OSError, ValueError, KeyError):
        return None


def png(folder, now, filename, wear=None):
    """-> the bytes of a party picture or of its front (her body) in these clothes (outfit.Screen.wear), or None."""
    m, row = FILE_RE.fullmatch(filename), current(folder, now)
    if not m or not row or m.group(1) != row['id'] or int(m.group(2)) >= len(row['rooms']) + len(row.get('arrive') or []):
        return None
    s = int(m.group(2)) - len(row['rooms'])                          # an arrival scene has her body of its own
    prefix = '' if s < 0 else 'arrive-%d-' % s
    path = lambda name: os.path.join(folder, row['id'], prefix + name + '.png')
    try:
        if not m.group(4):
            return _room(folder, row, int(m.group(2)), int(m.group(3), 16))
        if not wear or not (row['wear'] if s < 0 else row['arrive'][s]['wear']):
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


def _head(x, y):
    if not (type(x) is int and type(y) is int and 0 <= x <= 298 and 0 <= y <= 218):     # the limits the screen checks
        raise PartyError('x is 0..298 and y is 0..218')


def _wear(wear):
    if not isinstance(wear, dict) or (wear and set(wear) != set(WEAR)):
        raise PartyError('wear is left out, or has all of: %s' % ', '.join(WEAR))
    return wear


def _picture(value, what):
    try:
        return nookmap.clean_png(_bytes(value, what))
    except nookmap.MapError as e:
        raise PartyError('%s: %s' % (what, e))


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
    rooms, main, guests, wear = body.get('rooms'), body.get('room'), body.get('guests'), _wear(body.get('wear') or {})
    x, y, spots, floor = body.get('x'), body.get('y'), body.get('spots'), body.get('floor')
    if not isinstance(rooms, dict) or not rooms or any(r not in known for r in rooms) or main not in rooms:
        raise PartyError('rooms is {one of her rooms: picture} and room is one of them')
    _head(x, y)
    if not (isinstance(spots, list) and 0 < len(spots) <= SPOTS_MAX and all(type(n) is int and 0 <= n <= pic.W for n in spots)
            and type(floor) is int and 0 < floor <= pic.H):
        raise PartyError('spots is up to %d x positions and floor a y' % SPOTS_MAX)
    if not (isinstance(guests, list) and 0 < len(guests) <= GUESTS_MAX and all(isinstance(g, dict) for g in guests)):
        raise PartyError('guests is a list of 1 to %d' % GUESTS_MAX)
    scenes = body.get('arrive') or []
    if not (isinstance(scenes, list) and len(scenes) <= SCENES_MAX and all(isinstance(s, dict) for s in scenes)):
        raise PartyError('arrive is a list of at most %d scenes' % SCENES_MAX)
    fronts = body.get('fronts') or {}              # {room: see-through picture of what is nearer than the guests}
    if not isinstance(fronts, dict):
        raise PartyError('fronts is {room: see-through picture}')
    files, people, names = {}, [], sorted(rooms)
    for i, name in enumerate(names):
        files['room-%d' % i] = _picture(rooms[name], name)
        if fronts.get(name):
            files['over-%d' % i] = _whole(fronts[name], name + ' front layer')
    for i, g in enumerate(guests):
        who = str(g.get('name') or '')[:40]
        files['guest-%d' % i], w, h = _rgba(g.get('png'), who or 'guest %d' % i)
        person = {'name': who, 'w': w, 'h': h}
        if g.get('empty'):
            files['empty-%d' % i], person['ew'], person['eh'] = _rgba(g['empty'], who + ' without a drink')
        faces = g.get('faces') or []
        if not isinstance(faces, list) or len(faces) > FACES_MAX:
            raise PartyError('%s: faces is a list of at most %d pictures' % (who, FACES_MAX))
        for k, face in enumerate(faces):
            files['face-%d-%d' % (i, k)], fw, fh = _rgba(face, who + ' face')
            if (fw, fh) != (w, h):
                raise PartyError('%s: every face is the size of png' % who)
        if faces:
            person['faces'] = len(faces)
        if g.get('at'):
            try:
                person['at'] = until_of(str(g['at']))
            except ValueError:
                raise PartyError('at is a time such as 2026-12-31T19:00')
            person['hello'] = ' '.join(str(g.get('hello') or '').split())[:200]
        people.append(person)
    files['front'] = _whole(body.get('front'), 'front')
    files.update({n: _whole(wear[n], n) for n in wear})
    arrival = []
    for s, scene in enumerate(scenes):
        what, prefix = 'arrive %d' % s, 'arrive-%d-' % s
        seconds, spot, layers = scene.get('seconds'), scene.get('spot'), _wear(scene.get('wear') or {})
        _head(scene.get('x'), scene.get('y'))
        if not (type(seconds) is int and 30 <= seconds <= 180 and type(spot) is int and 0 <= spot <= pic.W):
            raise PartyError('%s: seconds is 30..180 and spot an x' % what)
        files[prefix + 'picture'] = _picture(scene.get('picture'), what)
        files[prefix + 'front'] = _whole(scene.get('front'), what + ' front')
        files.update({prefix + n: _whole(layers[n], n) for n in layers})
        arrival.append({'seconds': seconds, 'spot': spot, 'x': scene['x'], 'y': scene['y'], 'drink': scene.get('drink') is True,
                        'wear': bool(layers)})
    bell = body.get('bell') or ''
    if not (isinstance(bell, str) and len(bell) <= 200 and (not bell or bell.startswith('http://'))):
        raise PartyError('bell is an http address')
    old = current(folder, now) or {}                   # loading again (new pictures, new times) rings for nobody twice
    begun = {(g.get('name'), g.get('at')): g.get('begun') for g in old.get('guests', [])}
    digest = hashlib.sha256(json.dumps([names, people, spots, floor, arrival]).encode())
    for p in people:
        if begun.get((p['name'], p.get('at'))) is not None:
            p['begun'] = begun[(p['name'], p.get('at'))]
    row = {'until': until, 'arrive': arrival, 'bell': bell, 'since': now, 'room': main, 'rooms': names, 'guests': people, 'spots': spots, 'floor': floor, 'x': x, 'y': y,
           'wear': bool(wear)}
    for n in sorted(files):
        digest.update(files[n])
    row['id'] = digest.hexdigest()[:8]                 # a new picture has a new name, so the screen fetches it
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, row['id']))
    for name, data in files.items():
        with open(os.path.join(folder, row['id'], name + '.png'), 'wb') as f:
            f.write(data)
    _save(folder, row)                                 # written last: a half saved party is no party
    return {'on': True, 'id': row['id'], 'rooms': names, 'guests': [p['name'] for p in people]}

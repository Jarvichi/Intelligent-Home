"""Pictures for the TF card in Clara's screen (task 954). The art is not in this repo: the owner's build script sends each
pack file here (api token); the screen lists and fetches them (screen token). Kept in <data>/screen_card.

The script also sends a layout (where each picture goes and which arms belong to it), served as extra fields on the manifest's
lines, and its movements (moves.json). So a new or changed picture or movement needs no new screen firmware.

Extra sounds (task 961) are plain WAV files (mono, 16 bit, 16 kHz) in <data>/screen_card/sounds, listed on the manifest as
'sound/<name>.wav <bytes> <crc>' (an older screen ignores those lines).

A pack: 'CLRA', version 1, 0, width, height, size, CRC32 of the pixels (20 bytes, little-endian), then width x height RGB565
and one alpha byte a pixel."""
import base64, binascii, io, json, os, re, struct, wave, zlib

NAME = re.compile(r'(arms|poses|props|wet|rooms|sounds)/[a-z0-9_]{1,40}')
HEAD = struct.Struct('<4sHHHHII')
MAX_FILE = HEAD.size + 448 * 368 * 3
MAX_FILES = 400
LAYER = re.compile(r'[a-z0-9_]{1,40}')   # a picture's own name; movements use it as a prop
MOVE = re.compile(r'[a-z][a-z0-9_]{0,23}')
MAX_MOVES_BYTES, MAX_MOVES = 65536, 120   # what the screen holds
SOUND = re.compile(r'[a-z0-9_]{1,24}')
MAX_SOUND_BYTES, MAX_SOUNDS = 262144, 16   # what the screen holds


def _path(root, name):
    return os.path.join(root, *name.split('/')) + '.bin'


def _header(data):
    """(width, height, size, crc), or None if these are not the first bytes of a pack"""
    if len(data) < HEAD.size:
        return None
    magic, version, _, w, h, size, crc = HEAD.unpack(data[:HEAD.size])
    return (w, h, size, crc) if magic == b'CLRA' and version == 1 and w and h and size == w * h * 3 else None


def good(data):
    head = _header(data)
    return bool(head) and len(data) == HEAD.size + head[2] and zlib.crc32(data[HEAD.size:]) == head[3]


def names(root):
    out = []
    try:
        folders = sorted(os.listdir(root))
    except FileNotFoundError:
        return out
    for folder in folders:
        sub = os.path.join(root, folder)
        for f in sorted(os.listdir(sub)) if os.path.isdir(sub) else []:
            if f.endswith('.bin') and NAME.fullmatch('%s/%s' % (folder, f[:-4])):
                out.append('%s/%s' % (folder, f[:-4]))
    return out


def _load(root, file):
    try:
        with open(os.path.join(root, file), 'rb') as f:
            return f.read()
    except FileNotFoundError:
        return None


def sound_names(root):
    try:
        files = sorted(os.listdir(os.path.join(root, 'sounds')))
    except FileNotFoundError:
        return []
    return [f[:-4] for f in files if f.endswith('.wav') and SOUND.fullmatch(f[:-4])]


def sound(root, name):
    """the WAV's bytes, or None. Only names of the allowed shape are ever opened."""
    return _load(root, 'sounds/%s.wav' % name) if SOUND.fullmatch(name) else None


def _good_wav(data):
    try:
        with wave.open(io.BytesIO(data)) as w:
            return w.getnchannels() == 1 and w.getsampwidth() == 2 and w.getframerate() == 16000 and w.getnframes() > 0
    except (wave.Error, EOFError):
        return False


def layout(root):
    try:
        got = json.loads(_load(root, 'layout.json') or b'{}')
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def moves(root):
    """moves.json's bytes, or None"""
    return _load(root, 'moves.json')


def layer_names(root):
    return {n.split('/')[1] for n in names(root)}


def move_names(root):
    try:
        return [m['name'] for m in json.loads(moves(root) or b'{"moves":[]}')['moves']]
    except (ValueError, KeyError, TypeError):
        return []


def manifest(root):
    """'clara-card 1', 'version <hex>', then '<folder>/<name> <file bytes> <pixel crc>' a line, followed for a picture in the
    layout by ' <x> <y> <w> <h> <arm> <arm2> <hand> <instead>' ('-' = none), and 'moves.json <bytes> <crc>' if movements were
    sent; None = no pictures yet. A screen reads the fields it knows and ignores the rest."""
    lines, places = [], layout(root)
    for name in names(root):
        path = _path(root, name)
        with open(path, 'rb') as f:
            head = _header(f.read(HEAD.size))
        if head and os.path.getsize(path) == HEAD.size + head[2]:
            line = '%s %d %08x' % (name, HEAD.size + head[2], head[3])
            at = places.get(name)
            if _entry(at):
                line += ' %d %d %d %d %s %s %s %d' % (at['x'], at['y'], head[0], head[1], at.get('arm') or '-', at.get('arm2') or '-',
                                                     at.get('hand') or '-', bool(at.get('instead')))
            lines.append(line)
    if not lines:
        return None
    for name in sound_names(root):
        data = sound(root, name)
        if data:
            lines.append('sound/%s.wav %d %08x' % (name, len(data), zlib.crc32(data)))
    own = moves(root)
    if own:
        lines.append('moves.json %d %08x' % (len(own), zlib.crc32(own)))
    return '\n'.join(['clara-card 1', 'version %08x' % zlib.crc32('\n'.join(lines).encode())] + lines) + '\n'


def read(root, name):
    """the pack's bytes, or None. Only names of the allowed shape are ever opened."""
    if not NAME.fullmatch(name):
        return None
    try:
        with open(_path(root, name), 'rb') as f:
            return f.read(MAX_FILE)
    except FileNotFoundError:
        return None


def _entry(at):
    """one picture's place in the layout: x, y, and the names of the pictures that go with it"""
    if not isinstance(at, dict) or set(at) - {'x', 'y', 'arm', 'arm2', 'hand', 'instead'}:
        return False
    if not all(type(at.get(k)) is int and -300 <= at[k] <= 300 for k in ('x', 'y')):
        return False
    return all(at.get(k) is None or isinstance(at[k], str) and LAYER.fullmatch(at[k]) for k in ('arm', 'arm2', 'hand'))


MAX_SOUND_RULES = 24
WHEN = re.compile(r'[a-z][a-z0-9_]{0,23}')


def _good_rules(rules):
    """moves.json's optional "sounds": {"asleep" or a movement: {sound, every (s, 6 to 600), volume (up to 1), night}}"""
    return isinstance(rules, dict) and len(rules) <= MAX_SOUND_RULES and all(
        WHEN.fullmatch(when) and isinstance(r, dict) and not set(r) - {'sound', 'every', 'volume', 'night'}
        and isinstance(r.get('sound'), str) and SOUND.fullmatch(r['sound'])
        and type(r.get('every', 20)) is int and 6 <= r.get('every', 20) <= 600
        and type(r.get('volume', 0.25)) in (int, float) and 0 < r.get('volume', 0.25) <= 1
        and type(r.get('night', False)) is bool
        for when, r in rules.items())


def _good_moves(text):
    try:
        doc = json.loads(text)
        got = doc['moves']
        return _good_rules(doc.get('sounds', {})) and 0 < len(got) <= MAX_MOVES and all(
            MOVE.fullmatch(m['name']) and isinstance(m['steps'], list) and m['steps'] for m in got)
    except (ValueError, KeyError, TypeError):
        return False


def _store(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'wb') as f:
        f.write(data)
    os.replace(path + '.tmp', path)


def change(root, body):
    """{"name", "data": base64 pack} stores one file; {"keep": [names]} removes every other one; {"layout": {name: {x, y, arm,
    arm2, hand, instead}}} and {"moves": "<moves.json>"} replace the layout and the movements. -> (status, answer)"""
    if not isinstance(body, dict):
        return 400, {'ok': False, 'why': 'a JSON object is needed'}
    if 'layout' in body:
        got = body['layout']
        if not isinstance(got, dict) or len(got) > MAX_FILES or not all(NAME.fullmatch(n) and _entry(a) for n, a in got.items()):
            return 400, {'ok': False, 'why': 'layout is {<folder>/<layer>: {x, y, arm, arm2, hand, instead}}'}
        _store(os.path.join(root, 'layout.json'), json.dumps(got).encode())
        return 200, {'ok': True, 'places': len(got)}
    if 'moves' in body:
        text = body['moves']
        if not isinstance(text, str) or len(text.encode()) > MAX_MOVES_BYTES or not _good_moves(text):
            return 400, {'ok': False, 'why': 'moves is the text of moves.json (at most %d movements, %d bytes)' % (MAX_MOVES, MAX_MOVES_BYTES)}
        _store(os.path.join(root, 'moves.json'), text.encode())
        return 200, {'ok': True, 'bytes': len(text.encode())}
    if 'sound' in body:
        name = body['sound']
        if not isinstance(name, str) or not SOUND.fullmatch(name):
            return 400, {'ok': False, 'why': 'sound is a name (a-z, 0-9, _; at most 24)'}
        try:
            data = base64.b64decode(str(body.get('data') or ''), validate=True)
        except (binascii.Error, ValueError):
            data = b''
        if len(data) > MAX_SOUND_BYTES or not _good_wav(data):
            return 400, {'ok': False, 'why': 'not a mono 16 bit 16 kHz WAV of at most %d bytes' % MAX_SOUND_BYTES}
        if name not in sound_names(root) and len(sound_names(root)) >= MAX_SOUNDS:
            return 400, {'ok': False, 'why': 'too many sounds'}
        _store(os.path.join(root, 'sounds', name + '.wav'), data)
        return 200, {'ok': True, 'sound': name, 'bytes': len(data)}
    keep = body.get('keep_sounds')
    if keep is not None:
        if not isinstance(keep, list) or not all(isinstance(n, str) for n in keep):
            return 400, {'ok': False, 'why': 'keep_sounds is a list of names'}
        gone = [n for n in sound_names(root) if n not in set(keep)]
        for n in gone:
            os.remove(os.path.join(root, 'sounds', n + '.wav'))
        return 200, {'ok': True, 'removed': len(gone)}
    keep = body.get('keep')
    if keep is not None:
        if not isinstance(keep, list) or not keep or not all(isinstance(n, str) for n in keep):
            return 400, {'ok': False, 'why': 'keep is a list of names'}
        gone = [n for n in names(root) if n not in set(keep)]
        for n in gone:
            os.remove(_path(root, n))
        return 200, {'ok': True, 'removed': len(gone)}
    name = body.get('name')
    if not isinstance(name, str) or not NAME.fullmatch(name):
        return 400, {'ok': False, 'why': 'name is <folder>/<layer>'}
    try:
        data = base64.b64decode(str(body.get('data') or ''), validate=True)
    except (binascii.Error, ValueError):
        data = b''
    if len(data) > MAX_FILE or not good(data):
        return 400, {'ok': False, 'why': 'not a pack file (header, size or CRC)'}
    path = _path(root, name)
    if not os.path.exists(path) and len(names(root)) >= MAX_FILES:
        return 400, {'ok': False, 'why': 'too many files'}
    _store(path, data)
    return 200, {'ok': True, 'name': name, 'bytes': len(data)}

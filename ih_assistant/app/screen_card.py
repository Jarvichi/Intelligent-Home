"""Pictures for the TF card in Clara's screen (task 954). The art is not in this repo: the owner's build script sends each
pack file here (api token); the screen lists and fetches them (screen token). Kept in <data>/screen_card.

A pack: 'CLRA', version 1, 0, width, height, size, CRC32 of the pixels (20 bytes, little-endian), then width x height RGB565
and one alpha byte a pixel."""
import base64, binascii, os, re, struct, zlib

NAME = re.compile(r'(arms|poses|props|wet|rooms|sounds)/[a-z0-9_]{1,40}')
HEAD = struct.Struct('<4sHHHHII')
MAX_FILE = HEAD.size + 448 * 368 * 3
MAX_FILES = 400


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


def manifest(root):
    """'clara-card 1', 'version <hex>', then '<folder>/<name> <file bytes> <pixel crc>' a line; None = no pictures yet"""
    lines = []
    for name in names(root):
        path = _path(root, name)
        with open(path, 'rb') as f:
            head = _header(f.read(HEAD.size))
        if head and os.path.getsize(path) == HEAD.size + head[2]:
            lines.append('%s %d %08x' % (name, HEAD.size + head[2], head[3]))
    if not lines:
        return None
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


def change(root, body):
    """{"name", "data": base64 pack} stores one file; {"keep": [names]} removes every other one. -> (status, answer)"""
    if not isinstance(body, dict):
        return 400, {'ok': False, 'why': 'a JSON object is needed'}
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
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'wb') as f:
        f.write(data)
    os.replace(path + '.tmp', path)
    return 200, {'ok': True, 'name': name, 'bytes': len(data)}

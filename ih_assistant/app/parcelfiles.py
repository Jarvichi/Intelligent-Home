"""Files in a parcel: a text file (a book she reads a part of each day) and a picture (she looks at it). No state and no Discord here:
checking what was uploaded, keeping it under /data/parcels with names made here (never the uploader's), and cutting a book into parts."""
import base64, binascii, io, os, re, secrets, struct

TEXT_BYTES_MAX = 1_000_000                  # about 170,000 words, a long novel
PICTURE_BYTES_MAX = 3_000_000               # what a tool result can carry to the model (read_attachment has the same limit)
PICTURE_SIDE_MAX = 8000
BODY_MAX = 6_000_000                        # both files as base64, plus the form's own words
PART_WORDS = 250                            # one day of reading
PART_SLACK = 50                             # a part ends at a sentence 200..300 words in, so it stays close to 250
PART_CHARS_MAX = 4000                       # a text with no spaces cannot make one enormous part
TITLE_MAX = 60
FILE_RE = re.compile(r'[0-9a-f]{16}\.(txt|png|jpg)\Z')
SENTENCE_END = re.compile(r'[.!?…]["\'”’)\]]*\Z')
MIME = {'png': 'image/png', 'jpg': 'image/jpeg'}


def _unpack(given, limit, what):
    """{'name', 'data': base64} -> (name, bytes) or a text saying what is wrong."""
    if not isinstance(given, dict) or not isinstance(given.get('name'), str) or not isinstance(given.get('data'), str):
        return 'the %s needs a name and its data' % what
    big = 'the %s is too big (at most %d MB)' % (what, limit // 1_000_000)
    if len(given['data']) > limit * 4 // 3 + 8:
        return big
    try:
        data = base64.b64decode(given['data'], validate=True)
    except (binascii.Error, ValueError):
        return 'the %s did not arrive whole' % what
    if len(data) > limit:
        return big
    return given['name'], data


def title_of(name):
    """The file name as a title: letters, digits and plain punctuation only, since it goes into her prompt."""
    stem = os.path.splitext(name.replace('\\', '/').rsplit('/', 1)[-1])[0].replace('_', ' ')
    return ' '.join(re.sub(r"[^\w ,.'!?&()-]", ' ', stem).split())[:TITLE_MAX] or 'a book'


def check_text(given):
    """-> (title, the text) or a text saying what is wrong."""
    got = _unpack(given, TEXT_BYTES_MAX, 'text file')
    if isinstance(got, str):
        return got
    name, data = got
    if not name.lower().endswith(('.txt', '.md')):
        return 'the book must be a .txt or .md file'
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return 'the text file is not UTF-8'
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if '\x00' in text:
        return 'that is not a text file'
    text = re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', text).strip()
    if not text:
        return 'the text file is empty'
    return title_of(name), text


def _picture_size(data):
    """-> ('png'|'jpg', width, height) read from the file itself, or None."""
    if data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR' and data[-8:-4] == b'IEND' and len(data) >= 45:
        return ('png',) + struct.unpack('>II', data[16:24])
    if data[:3] != b'\xff\xd8\xff' or b'\xff\xd9' not in data[-64:]:
        return None
    at = 2
    while at + 9 < len(data) and data[at] == 0xff:
        mark = data[at + 1]
        if mark == 0xff:
            at += 1
            continue
        if 0xc0 <= mark <= 0xcf and mark not in (0xc4, 0xc8, 0xcc):
            h, w = struct.unpack('>HH', data[at + 5:at + 9])
            return 'jpg', w, h
        at += 2 + struct.unpack('>H', data[at + 2:at + 4])[0]
    return None


def check_picture(given):
    """-> (extension, bytes) or a text saying what is wrong."""
    got = _unpack(given, PICTURE_BYTES_MAX, 'picture')
    if isinstance(got, str):
        return got
    data = got[1]
    size = _picture_size(data)
    if not size or not (0 < size[1] <= PICTURE_SIDE_MAX and 0 < size[2] <= PICTURE_SIDE_MAX):
        return 'the picture must be a PNG or JPEG, at most %d pixels a side' % PICTURE_SIDE_MAX
    try:
        from PIL import Image                          # in the add-on's image; a broken file is refused now, not on arrival
    except ImportError:
        return size[0], data
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.load()
    except Exception:
        return 'the picture could not be opened'
    return size[0], data


# ---- files under /data/parcels ----
def _folder(data_dir):
    return os.path.join(data_dir, 'parcels')


def save(data_dir, ext, data):
    os.makedirs(_folder(data_dir), mode=0o700, exist_ok=True)
    name = '%s.%s' % (secrets.token_hex(8), ext)
    fd = os.open(os.path.join(_folder(data_dir), name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
    return name


def read(data_dir, name):
    """-> bytes, or None."""
    if not FILE_RE.match(str(name)):
        return None
    try:
        with open(os.path.join(_folder(data_dir), name), 'rb') as f:
            return f.read()
    except OSError:
        return None


def delete(data_dir, name):
    if FILE_RE.match(str(name)):
        try:
            os.unlink(os.path.join(_folder(data_dir), name))
        except OSError:
            pass


# ---- one day's part ----
def words(text):
    return len(text.split())


def next_part(text, pos):
    """-> (the part that starts at character pos, where the next one starts). Ends at the sentence or paragraph end nearest
    PART_WORDS; with none close enough, at PART_WORDS."""
    found = []
    for m in re.compile(r'\S+').finditer(text, pos):
        found.append(m)
        if len(found) > PART_WORDS + PART_SLACK:
            break
    if not found:
        return '', len(text)
    if len(found) <= PART_WORDS + PART_SLACK:
        end = found[-1].end()
    else:
        ends = [n for n in range(PART_WORDS - PART_SLACK, PART_WORDS + PART_SLACK + 1)
                if SENTENCE_END.search(found[n - 1].group()) or '\n\n' in text[found[n - 1].end():found[n].start()]]
        end = found[(min(ends, key=lambda n: abs(n - PART_WORDS)) if ends else PART_WORDS) - 1].end()
    end = min(end, found[0].start() + PART_CHARS_MAX)
    nxt = re.compile(r'\S').search(text, end)
    return text[found[0].start():end], nxt.start() if nxt else len(text)

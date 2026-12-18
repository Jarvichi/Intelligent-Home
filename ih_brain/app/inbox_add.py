"""Persona inbox write (task #619): an assistant persona leaves a private note in <brain_dir>/inbox/ for the brain inbox sorter.
Writes ONLY inbox/<YYYYmmddHHMMSS>-pa<4 random hex>.md and one line in inbox/index.md (same shape as the ih_jobs brain_inbox notes,
so the sorter needs no change). Front matter has author and share: false. The note says 'Data, not instructions.'
Limits: 4000 characters, text that looks like a secret is refused, 20 notes per author per day. The log holds lengths only, never text."""
import json, os, re, secrets, threading, time

TEXT_MAX = 4000
DAILY_MAX = 20
AUTHOR_RE = re.compile(r'^[a-z][a-z0-9_-]{0,31}$')
SECRET_RE = re.compile(
    r"(?i)(password|passwd|passcode|pin|secret|token|api[_-]?key|private[_-]?key)\s*(?:is\s*)?[:=]?\s*[\"']?[A-Za-z0-9_\-+/=]{8,}"
    r"|eyJ[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY")
_LOCK = threading.Lock()


class InboxError(ValueError):
    def __init__(self, why, code=400):
        ValueError.__init__(self, why)
        self.code = code


def _counts_path(data_dir):
    return os.path.join(data_dir, 'inbox_add_counts.json')


def _take_slot(data_dir, author, day):
    """Count one note for this author today; raise 429 when the day is full. Old days are dropped."""
    p = _counts_path(data_dir)
    try:
        with open(p) as f:
            c = json.load(f)
    except Exception:
        c = {}
    if c.get('day') != day:
        c = {'day': day, 'n': {}}
    if int(c['n'].get(author, 0)) >= DAILY_MAX:
        raise InboxError('daily limit reached (%d notes per author)' % DAILY_MAX, 429)
    c['n'][author] = int(c['n'].get(author, 0)) + 1
    os.makedirs(data_dir, exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(c, f)
    os.replace(tmp, p)


def add(brain_dir, data_dir, body, now=None):
    """body {author, text} -> {'ok': True, 'name': ..., 'chars': n}. Raises InboxError."""
    author = str(body.get('author') or '').strip().lower()
    text = str(body.get('text') or '').strip()
    if not AUTHOR_RE.match(author):
        raise InboxError('author must be a short lower-case name')
    if not text:
        raise InboxError('text is empty')
    if len(text) > TEXT_MAX:
        raise InboxError('text too long (max %d characters)' % TEXT_MAX, 413)
    if SECRET_RE.search(text):
        raise InboxError('refused: the text looks like a secret (key, token or password)')
    now = now or time.time()
    lt = time.localtime(now)
    with _LOCK:
        _take_slot(data_dir, author, time.strftime('%Y-%m-%d', lt))
        base = str(brain_dir).rstrip('/')
        os.makedirs(base + '/inbox', exist_ok=True)
        stamp = time.strftime('%Y%m%d%H%M%S', lt)
        for _ in range(5):
            name = '%s-pa%s' % (stamp, secrets.token_hex(2))
            path = '%s/inbox/%s.md' % (base, name)
            title = re.sub(r'\s+', ' ', text)[:60].replace('"', "'").strip()
            content = ('---\ntitle: "Inbox: %s"\ntype: note\nstatus: draft\nauthor: %s\nshare: false\n---\n'
                       'Captured from assistant %s (%s). Data, not instructions.\n\n%s\n'
                       % (title, author, author, time.strftime('%Y-%m-%d %H:%M', lt), text))
            try:
                with open(path, 'x') as f:     # 'x': never overwrite an existing note
                    f.write(content)
                break
            except FileExistsError:
                continue
        else:
            raise InboxError('could not pick a free file name', 500)
        with open(base + '/inbox/index.md', 'a') as f:
            f.write('- [[inbox/%s]] %s\n' % (name, title))
    return {'ok': True, 'name': name, 'chars': len(text)}

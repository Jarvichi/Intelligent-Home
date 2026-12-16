"""Owner messages to a persona (task #448, from host_scripts/assistant_tell.py). Pure functions, no I/O.
The owner types a long text on the dashboard card; one event holds about 900 characters, so longer text goes as parts 'part 1/2: ...'.
Same cut rules as the host script: split on lines first, a very long line is cut at a space."""

PART_MAX = 850
TEXT_MAX = 4000


def clean(text):
    """Trim and cap the text. Returns '' when there is nothing to send."""
    return str(text or '').strip()[:TEXT_MAX]


def split(text, n=PART_MAX):
    parts, cur = [], ''
    for para in text.split('\n'):
        while len(para) > n:
            cut = para.rfind(' ', 0, n)
            cut = cut if cut > 0 else n
            if cur:
                parts.append(cur)
                cur = ''
            parts.append(para[:cut])
            para = para[cut:].lstrip()
        if len(cur) + len(para) + 1 > n and cur:
            parts.append(cur)
            cur = ''
        cur = (cur + '\n' + para) if cur else para
    if cur:
        parts.append(cur)
    return parts


def events(text):
    """-> list of (suggested_text, facts) for reminder_due events with source owner_message; [] for empty text."""
    t = clean(text)
    if not t:
        return []
    if len(t) <= 900:
        return [(t, {'kind': 'message_from_owner'})]
    ps = split(t)
    return [('part %d/%d: %s' % (i, len(ps), p), {'kind': 'message_from_owner', 'part': '%d/%d' % (i, len(ps))}) for i, p in enumerate(ps, 1)]

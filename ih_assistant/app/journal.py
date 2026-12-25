"""A persona's own journal (task #761): dated entries it writes and reads back, kept only in this add-on's database (table journal).
Separate from the private diary. Nothing here goes to ih_brain or /status, and entry text is never logged. Stdlib only."""
import re

from diary import SECRET_RE

KINDS = ('noticing', 'poem', 'changed my mind', 'other')
TEXT_MAX = 2000          # room for a poem
DAILY_MAX = 10           # per persona per local day
TOTAL_MAX = 5000         # per persona; a safety stop, not a rolling cap: nothing is ever dropped
LIMIT_DEFAULT, LIMIT_MAX = 20, 200
OWNER_VIEW = 'clara'     # the only journal the add-on page shows


def clean_text(v):
    """Line breaks are kept (poems); control characters and runs of blank lines are not."""
    text = str(v or '').replace('\r\n', '\n').replace('\r', '\n')
    text = ''.join(ch for ch in text if ch == '\n' or ch.isprintable())
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(line.rstrip() for line in text.split('\n'))).strip()


def add(adb, persona, body, now):
    """-> (code, json)."""
    text = clean_text(body.get('text'))
    kind = str(body.get('kind') or 'other').strip().lower()
    if not text or len(text) > TEXT_MAX:
        return 400, {'ok': False, 'why': 'text: 1..%d characters' % TEXT_MAX}
    if kind not in KINDS:
        return 400, {'ok': False, 'why': 'kind is one of ' + ', '.join(KINDS)}
    if SECRET_RE.search(text):
        return 400, {'ok': False, 'why': 'refused: this looks like a password, token or key'}
    day = now.strftime('%Y-%m-%d')
    if adb.journal_count(persona, day) >= DAILY_MAX:
        return 429, {'ok': False, 'why': 'daily limit reached (%d entries a day)' % DAILY_MAX}
    if adb.journal_count(persona) >= TOTAL_MAX:
        return 429, {'ok': False, 'why': 'the journal is full (%d entries)' % TOTAL_MAX}
    return 200, {'ok': True, 'id': adb.journal_insert(persona, day, now.strftime('%H:%M'), kind, text)}


def read(adb, persona, query):
    """Newest first. query: limit, before (an id, for older entries), kind. -> (code, json)."""
    try:
        limit = max(1, min(LIMIT_MAX, int(query.get('limit') or LIMIT_DEFAULT)))
        before = int(query['before']) if query.get('before') not in (None, '') else None
    except (TypeError, ValueError):
        return 400, {'ok': False, 'why': 'limit and before are numbers'}
    kind = str(query.get('kind') or '').strip().lower() or None
    if kind and kind not in KINDS:
        return 400, {'ok': False, 'why': 'kind is one of ' + ', '.join(KINDS)}
    rows = adb.journal_rows(persona, limit + 1, before, kind)
    more = len(rows) > limit
    rows = rows[:limit]
    return 200, {'ok': True, 'entries': rows, 'total': adb.journal_count(persona), 'next_before': rows[-1]['id'] if more else None}

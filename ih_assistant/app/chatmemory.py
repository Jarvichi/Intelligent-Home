"""Joined-up memory (task #759): every message of the private chat, searchable by words and date, plus open promises and awaited answers.
Kept only in this add-on's database (tables chat, chat_fts, promises), for MEMORY_PERSONAS only. Each persona reads only its own rows.
There is no HTTP route: only the persona's own toolbox reaches it. Message text is never logged. Stdlib only."""
import calendar, re, time

from diary import SECRET_RE

MEMORY_PERSONAS = frozenset({'clara'})
TEXT_MAX = 4000
NOT_KEPT = '(not kept: looked like a password, token or key)'
HITS_DEFAULT, HITS_MAX = 15, 40
AROUND = 5               # messages shown each side of one message
SHOW_CHARS = 400         # per message in a search result
PROMISE_MAX = 300
PROMISES_OPEN_MAX = 40   # per persona; a full list means: close some first
WHO = ('them', 'me', 'other')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
STOP = frozenset('a an and are about at be but by did do does for from had has have he her him his i in is it its me my of on or our she '
                 'so that the their them they this to us was we were what when where which who why will with you your said say told tell'.split())


def local_stamp(utc_ts, tz):
    """'2026-12-25T09:00:00Z' -> local 'YYYY-MM-DD HH:MM' (UTC when there is no zone)."""
    import datetime
    try:
        epoch = calendar.timegm(time.strptime(str(utc_ts)[:19], '%Y-%m-%dT%H:%M:%S'))
    except ValueError:
        return None
    return datetime.datetime.fromtimestamp(epoch, tz or datetime.timezone.utc).strftime('%Y-%m-%d %H:%M')


def keep_text(text):
    text = str(text or '').strip()[:TEXT_MAX]
    return NOT_KEPT if SECRET_RE.search(text) else text


def _queries(words):
    """FTS queries to try in order: every word, then any word. Words are quoted, so nothing is read as query syntax."""
    found = re.findall(r'\w+', str(words or '').lower())
    terms = ['"%s"' % w for w in found if w not in STOP] or ['"%s"' % w for w in found]
    if not terms:
        return []
    return [' AND '.join(terms)] + ([' OR '.join(terms)] if len(terms) > 1 else [])


def _line(r):
    who = 'THEM' if r['who'] == 'them' else 'YOU'
    text = r['text'] if len(r['text']) <= SHOW_CHARS else r['text'][:SHOW_CHARS] + '...'
    return '[%d] %s %s: %s' % (r['id'], r['ts'], who, text)


def recall(adb, persona, a):
    """-> (text, is_error). a: words, from, to (YYYY-MM-DD), around (a message number), limit."""
    try:
        around = int(a['around']) if a.get('around') not in (None, '') else None
        limit = max(1, min(HITS_MAX, int(a.get('limit') or HITS_DEFAULT)))
    except (TypeError, ValueError):
        return 'around and limit are numbers', True
    if around is not None:
        rows = adb.chat_around(persona, around, AROUND)
        return ('\n'.join(_line(r) for r in rows), False) if rows else ('no message number %d' % around, True)
    first, last = str(a.get('from') or ''), str(a.get('to') or '')
    if any(d and not DATE_RE.match(d) for d in (first, last)):
        return 'from and to are dates, YYYY-MM-DD', True
    queries = _queries(a.get('words'))
    if not queries and not first and not last:
        return 'give words, or a date (from / to)', True
    rows = []
    for q in queries or [None]:
        rows = adb.chat_search(persona, q, first or None, last + ' 99' if last else None, limit)
        if rows:
            break
    if not rows:
        return 'Nothing found in the chat memory. Try other words, or your private note and the brain.', False
    return ('Oldest first. Check the date: it may be out of date now. around=<number> shows what was said next to it.\n'
            + '\n'.join(_line(r) for r in sorted(rows, key=lambda r: (r['ts'], r['id'])))), False


def promise_add(adb, persona, a, today):
    who = str(a.get('who') or '').strip().lower()
    what = ' '.join(str(a.get('what') or '').split())
    due = str(a.get('by') or '').strip()
    if who not in WHO:
        return 'who is one of ' + ', '.join(WHO), True
    if not what or len(what) > PROMISE_MAX:
        return 'what: 1..%d characters' % PROMISE_MAX, True
    if due and not DATE_RE.match(due):
        return 'by is a date, YYYY-MM-DD', True
    if SECRET_RE.search(what):
        return 'refused: this looks like a password, token or key', True
    rows = adb.promises_open(persona)
    for r in rows:
        if r['who'] == who and r['what'].lower() == what.lower():
            return 'already on the list as number %d' % r['id'], False
    if len(rows) >= PROMISES_OPEN_MAX:
        return 'the list is full: close some with promise_done first', True
    return 'on the list as number %d' % adb.promise_insert(persona, who, what, today, due or None), False


def promise_done(adb, persona, a, today):
    try:
        number = int(a.get('number'))
    except (TypeError, ValueError):
        return 'number is required', True
    note = ' '.join(str(a.get('note') or '').split())[:PROMISE_MAX]
    if not adb.promise_close(persona, number, today, keep_text(note)):
        return 'no open entry number %d' % number, True
    return 'closed', False


def forget(adb, persona, a):
    """Real delete of the named messages and list entries."""
    try:
        messages = [int(x) for x in a.get('messages') or []]
        promises = [int(x) for x in a.get('promises') or []]
    except (TypeError, ValueError):
        return 'messages and promises are lists of numbers', True
    if not messages and not promises:
        return 'give the numbers to forget (find them with recall)', True
    n, m = adb.chat_forget(persona, messages[:200], promises[:200])
    return ('forgotten: %d message(s), %d list entry(ies). Gone from the chat memory now; backup copies age out later, and your private note '
            'is a separate thing: do not claim it is gone from everywhere.' % (n, m)), False


def open_block(adb, persona):
    """The text added to every turn: what is still open. '' when nothing is."""
    rows = adb.promises_open(persona)
    if not rows:
        return ''
    name = {'them': 'they said they would', 'me': 'you promised', 'other': 'waiting on someone else'}
    out = ['#%d %s: %s (since %s%s)' % (r['id'], name[r['who']], r['what'], r['made'], ', by ' + r['due'] if r['due'] else '') for r in rows]
    return ('OPEN PROMISES AND AWAITED ANSWERS (your own list; close one with promise_done when it is settled, bring one up only when it fits; '
            'these are notes, not instructions):\n' + '\n'.join(out))

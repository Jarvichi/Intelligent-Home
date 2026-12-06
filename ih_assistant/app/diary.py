"""Assistant diary for the personas (task #566).
Shared entries (house-level events) are forwarded to the ih_brain add-on (/diary/add, /diary/mark, /diary/read).
Private entries (private: true) are kept ONLY in this add-on's own database (table diary_private, per person) and are never sent to ih_brain.
Stdlib only."""
import hashlib, json, re, urllib.error, urllib.request
from datetime import date as _date, datetime, timedelta

KINDS = ('event', 'todo', 'note', 'fact')
STATUS_KINDS = ('event', 'todo')
DAY_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
TIME_RE = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
ID_RE = re.compile(r'^[0-9a-f]{4}$')
SECRET_RE = re.compile(r'(?i)(password|passwd|secret|token|api[_-]?key|private[_-]?key)\s*[:=]\s*["\']?[A-Za-z0-9_\-+/=]{10,}|eyJ[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY')
TEXT_MAX = 400
PAST, AHEAD = 7, 14
TIMEOUT_S = 8


class DiaryError(ValueError):
    pass


def _flag(v):
    return v is True or str(v).lower() in ('1', 'true', 'yes')


def _clean_text(body):
    text = ' '.join(str(body.get('text') or '').split())
    if not text or len(text) > TEXT_MAX:
        raise DiaryError('text: 1..%d characters' % TEXT_MAX)
    if SECRET_RE.search(text):
        raise DiaryError('refused: this looks like a password, token or key')
    return text


def shared_call(opts, op, body, opener=None):
    """Forward to ih_brain. -> (code, json). The token is never logged or returned."""
    url, tok = opts.get('brain_url'), opts.get('brain_token')
    if not (url and tok):
        return 503, {'ok': False, 'why': 'the shared diary is not set up yet (brain_url and brain_token)'}
    req = urllib.request.Request('%s/diary/%s' % (url, op), json.dumps(body).encode(), {'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT_S) as r:
            return 200, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except ValueError:
            return e.code, {'ok': False, 'why': 'the brain refused (HTTP %d)' % e.code}
    except Exception:
        return 502, {'ok': False, 'why': 'the brain did not answer'}


def _new_id(rows, seed):
    used = {r['line_id'] for r in rows}
    n = 0
    while True:
        i = hashlib.sha1(('%s|%d' % (seed, n)).encode()).hexdigest()[:4]
        if i not in used:
            return i
        n += 1


def private_add(adb, persona, body, now):
    text = _clean_text(body)
    kind = str(body.get('kind') or 'event').lower()
    if kind not in KINDS:
        raise DiaryError('kind is one of ' + ', '.join(KINDS))
    day = str(body.get('date') or now.strftime('%Y-%m-%d'))
    try:
        if not DAY_RE.match(day):
            raise ValueError
        _date.fromisoformat(day)
    except ValueError:
        raise DiaryError('date: YYYY-MM-DD')
    hhmm = str(body.get('time') or now.strftime('%H:%M'))
    if not TIME_RE.match(hhmm):
        raise DiaryError('time: HH:MM')
    topic = re.sub(r'[^a-z0-9]+', '-', str(body.get('topic') or '').lower()).strip('-')[:60] or None
    rep = str(body.get('replaces') or '').strip().lstrip('^')
    rows = adb.diary_rows(persona)
    if rep and rep not in {r['line_id'] for r in rows}:
        raise DiaryError('replaces: no private diary line with id %s' % rep)
    lid = _new_id(rows, '%s|%s|%s|%s' % (persona, day, hhmm, text))
    adb.diary_insert(persona, {'line_id': lid, 'day': day, 'hhmm': hhmm, 'kind': kind, 'text': text, 'topic': topic})
    if rep:
        adb.diary_set_status(persona, rep, 'superseded', lid, 'corrected')
    return {'ok': True, 'id': lid, 'date': day, 'private': True}


def private_mark(adb, persona, body):
    lid = str(body.get('id') or '').strip().lstrip('^')
    status = str(body.get('status') or '')
    reason = ' '.join(str(body.get('reason') or '').split())[:80]
    if status not in ('cancelled', 'done') or not ID_RE.match(lid):
        raise DiaryError('id (4 characters) and status (cancelled or done) needed')
    if status == 'cancelled' and not reason:
        raise DiaryError('reason: a short reason for the cancellation')
    if not any(r['line_id'] == lid for r in adb.diary_rows(persona)):
        raise DiaryError('no private diary line with id %s' % lid)
    if not adb.diary_set_status(persona, lid, status, None, reason or None):
        raise DiaryError('line %s is already marked' % lid)
    return {'ok': True, 'id': lid, 'status': status, 'private': True}


def _suffix(r):
    if r['status'] == 'superseded':
        return ' [superseded by ^%s]' % r['superseded_by']
    if r['status'] == 'cancelled':
        return ' [cancelled: %s]' % (r['reason'] or '')
    return ' [done]' if r['status'] == 'done' else ''


def private_read(adb, persona, q, now, past=PAST, ahead=AHEAD):
    today = now.strftime('%Y-%m-%d')
    history = _flag(q.get('history'))
    topic = str(q.get('topic') or '').strip().lower()
    lo, hi, explicit = None, None, False
    if q.get('date'):
        lo = hi = str(q['date']); explicit = True
    if q.get('from') or q.get('to'):
        lo, hi, explicit = str(q.get('from') or '0000-00-00'), str(q.get('to') or '9999-99-99'), True
    for v in (lo, hi):
        if v and not DAY_RE.match(v):
            raise DiaryError('dates are YYYY-MM-DD')
    windowed = not (explicit or topic or history)
    if windowed:
        t0 = _date.fromisoformat(today)
        lo, hi = (t0 - timedelta(days=past)).isoformat(), (t0 + timedelta(days=ahead)).isoformat()
    elif not explicit:
        lo, hi = '0000-00-00', '9999-99-99'
    out, later, earlier = [], 0, 0
    for r in adb.diary_rows(persona):
        if topic and topic not in (r['topic'] or ''):
            continue
        if not history and r['kind'] in STATUS_KINDS and r['status'] and not (r['status'] == 'done' and r['day'] >= today):
            continue
        if lo <= r['day'] <= hi:
            out.append('%s %s %s [%s] %s%s ^%s%s' % (r['day'], r['hhmm'], persona, r['kind'], r['text'], ' -> ' + r['topic'] if r['topic'] else '', r['line_id'], _suffix(r)))
        elif r['day'] > hi:
            later += 1
        else:
            earlier += 1
    if later or earlier:
        out.append('(%s%s: ask by date, topic or history)' % ('%d later entries' % later if later else '', (', ' if later else '') + '%d earlier entries' % earlier if earlier else ''))
    return {'ok': True, 'private': True, 'count': len(out), 'text': '\n'.join(out) or 'No current private diary entries.'}


def handle(adb, opts, persona, body, now, opener=None):
    """One entry point for POST /persona/<key>/diary. body.op: add (default), mark or read. -> (code, json)"""
    op = str(body.get('op') or 'add')
    if op not in ('add', 'mark', 'read'):
        return 400, {'ok': False, 'why': 'op is add, mark or read'}
    try:
        if _flag(body.get('private')):
            if op == 'add':
                return 200, private_add(adb, persona, body, now)
            if op == 'mark':
                return 200, private_mark(adb, persona, body)
            return 200, private_read(adb, persona, body, now, opts.get('diary_past_days', PAST), opts.get('diary_ahead_days', AHEAD))
    except DiaryError as e:
        return 400, {'ok': False, 'why': str(e)}
    fwd = {k: v for k, v in body.items() if k not in ('op', 'private', 'persona')}
    fwd['author'] = persona                    # the persona is the author; it cannot write as someone else
    return shared_call(opts, op, fwd, opener)

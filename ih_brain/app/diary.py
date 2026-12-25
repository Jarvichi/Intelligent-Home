"""Shared assistant diary (task #566): one brain note per date, diary/YYYY-MM-DD.md, house-level events only.
Line format:  - HH:MM (author) [kind] text -> [[topic]] ^id   (+ a status suffix once it is not current any more)
Old lines are never edited or deleted: a line only gets a status suffix ([superseded by ^id], [cancelled: why], [done]).
Private entries never come here (ih_assistant keeps them in its own database). Stdlib only."""
import functools
import hashlib
import re
from datetime import date as _date, datetime, timedelta

KINDS = ('event', 'todo', 'note', 'fact')
STATUS_KINDS = ('event', 'todo')          # note and fact stay current
DAY_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
TIME_RE = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,60}$')
ID_RE = re.compile(r'^[0-9a-f]{4}$')
LINE_RE = re.compile(r'^- (\d\d:\d\d) \(([^)]*)\) \[(\w+)\] (.*?)(?: -> \[\[([^\]]+)\]\])? \^([0-9a-f]{4})(?: (\[(?:superseded by \^[0-9a-f]{4}|cancelled: [^\]]*|done)\]))?$')
HUB = 'diary/diary.md'
TEXT_MAX = 400
REFUSE_RE = re.compile(
    r"(?i)\b(blood pressure|diagnos\w*|prescription\w*|medication\w*|medicine\w*|symptom\w*|therap\w+|cancer|pregnan\w*|surgery|"
    r"salary|mortgage|debt|loan|overdraft|bank balance|bank account|sort code|iban|credit card|tax return)\b")
REFUSE_MSG = 'keep this one out of the diary (health and money items are not shared)'
DEFAULT_PAST, DEFAULT_AHEAD = 7, 14


class DiaryError(ValueError):
    pass


def _locked(fn):
    """One diary change at a time: the day note, hub and topic notes are read, changed and written back."""
    @functools.wraps(fn)
    def inner(brain, *args, **kwargs):
        with brain.lock:
            return fn(brain, *args, **kwargs)
    return inner


def _day_path(day):
    return 'diary/%s.md' % day


STOP_WORDS = {'the', 'a', 'an', 'to', 'of', 'for', 'and', 'with', 'in', 'on', 'at', 'new', 'trip', 'plan', 'day', 'learning'}
SKIP_AREAS = ('diary/', 'inbox/', '_log')


def _clean_related(brain, related):
    """Existing note paths only (a list or a comma separated text); at most 5; never a diary note. Anything else is ignored."""
    if isinstance(related, str):
        related = [x for x in related.split(',')]
    out = []
    for x in related or []:
        rel = str(x or '').strip().strip('[]').removesuffix('.md')
        if not rel or rel.startswith(SKIP_AREAS) or rel in out:
            continue
        try:
            if brain._safe(rel + '.md').exists():
                out.append(rel)
        except ValueError:
            continue
    return out[:5]


def _suggest_related(brain, slug, limit=3):
    """Best-effort: existing notes whose TITLE or PATH holds at least two of the topic's words (or the one word of a one-word topic). Never diary or inbox notes."""
    words = [w for w in slug.split('-') if w and w not in STOP_WORDS and len(w) > 1]
    if not words:
        return []
    need = 1 if len(words) == 1 else 2
    scored = []
    for rel, f in brain._notes():
        if rel.startswith(SKIP_AREAS) or rel.startswith('process/') or rel.startswith('projects/done/'):
            continue
        try:
            hay = ' ' + re.sub(r'[^a-z0-9]+', ' ', (brain._title(rel, f.read_text()) + ' ' + rel).lower()) + ' '
        except (OSError, UnicodeDecodeError):
            continue
        n = sum(1 for w in words if (' ' + w + ' ') in hay)
        if n >= need:
            scored.append((-n, len(rel), rel.removesuffix('.md')))
    return [r for _, _, r in sorted(scored)[:limit]]


def _add_links(brain, rel, links, author, suggested=False):
    """Add `links` to the topic note's related: list and its See also section (skips links it already holds)."""
    f = brain._safe(rel + '.md')
    if not links or not f.exists():
        return
    text = f.read_text()
    new = [x for x in links if '[[%s]]' % x not in text]
    if not new:
        return
    meta = re.match(r'^---\n(.*?)\n---\n', text, re.S)
    if meta and 'related:' not in meta.group(1):
        text = text[:meta.end(1)] + '\nrelated:\n' + ''.join('  - "[[%s]]"\n' % x for x in new).rstrip('\n') + text[meta.end(1):]
    elif meta:
        text = re.sub(r'(^related:\n(?:[ \t]+-[^\n]*\n)*)', lambda m: m.group(1) + ''.join('  - "[[%s]]"\n' % x for x in new), text, count=1, flags=re.M)
    head = '## See also (suggested)' if suggested else '## See also'
    if head not in text and '## See also' not in text:
        text = text.rstrip('\n') + '\n\n' + head + '\n'
    text = text.rstrip('\n') + '\n' + ''.join('- [[%s]]\n' % x for x in new)
    brain._write(rel + '.md', text, author, 'diary topic links')
    for x in new:   # the other direction: the linked note points back at the topic
        t = brain._safe(x + '.md')
        back = 'Diary topic: [[%s]]' % rel
        if t.exists() and back not in t.read_text():
            brain._write(x + '.md', t.read_text().rstrip('\n') + '\n\n' + back + '\n', author, 'diary topic backlink')


def _topic_link(brain, topic, author, day, now, related=None):
    """Return the [[link]] text for topic; create a stub note (with a backlink to the day) when it does not exist yet.
    `related` = existing brain notes the topic belongs with (the assistant names them); a NEW topic also gets best-effort suggestions by title/path."""
    topic = (topic or '').strip()
    if not topic:
        return ''
    if '/' in topic:                                   # an existing note path (family/sam-driving) or a diary topic path
        rel = topic.removesuffix('.md')
        slug = None
    else:
        slug = re.sub(r'[^a-z0-9]+', '-', topic.lower()).strip('-')
        if not SLUG_RE.match(slug or ''):
            raise DiaryError('topic: a short name such as sam-learning-to-drive')
        rel = 'diary/topics/' + slug
    f = brain._safe(rel + '.md')
    if not f.exists():
        title = (slug or rel.rsplit('/', 1)[-1]).replace('-', ' ')
        brain._write(rel + '.md', '---\ntitle: %s\ntype: note\nstatus: current\nupdated: %s\n---\n# %s\n\nTopic note started from the diary. '
                     'Add the details here (times, places, why).\n\nDiary: [[diary/%s]]\n' % (title, day, title, day), author, 'diary topic stub')
        if slug:
            _add_links(brain, rel, [x for x in _clean_related(brain, related)], author)
            _add_links(brain, rel, [x for x in _suggest_related(brain, slug) if x not in _clean_related(brain, related)], author, suggested=True)
    else:
        text = f.read_text()
        if '[[diary/%s]]' % day not in text:
            brain._write(rel + '.md', text.rstrip('\n') + '\n\nDiary: [[diary/%s]]\n' % day, author, 'diary backlink')
        _add_links(brain, rel, _clean_related(brain, related), author)   # an assistant may add links to an existing topic later
    return rel


def _all_ids(brain):
    ids = {}
    for rel, f in brain._notes('diary'):
        m = re.fullmatch(r'diary/(\d{4}-\d{2}-\d{2})\.md', rel)
        if m:
            for ln in f.read_text(errors='replace').split('\n'):
                lm = LINE_RE.match(ln)
                if lm:
                    ids[lm.group(6)] = m.group(1)
    return ids


def _new_id(ids, seed):
    n = 0
    while True:
        i = hashlib.sha1(('%s|%d' % (seed, n)).encode()).hexdigest()[:4]
        if i not in ids:
            return i
        n += 1


def _head(day):
    return '---\ntitle: Diary %s\ntype: diary\nstatus: current\nupdated: %s\n---\n# Diary %s\n\n' % (day, day, day)


def _set_status(text, lid, suffix):
    """Add the status suffix to line ^lid (only when it has none). -> (new text, found, already)"""
    out, found, already = [], False, False
    for ln in text.split('\n'):
        m = LINE_RE.match(ln)
        if m and m.group(6) == lid:
            found = True
            if m.group(7):
                already = True
            else:
                ln = ln + ' ' + suffix
        out.append(ln)
    return '\n'.join(out), found, already


def _mutate_line(brain, lid, suffix, author, summary, day=None):
    days = {day} if day else None
    where = _all_ids(brain).get(lid)
    if not where or (days and where not in days):
        raise DiaryError('no diary line with id %s' % lid)
    p = _day_path(where)
    f = brain._safe(p)
    new, found, already = _set_status(f.read_text(), lid, suffix)
    if already:
        raise DiaryError('line %s is already marked' % lid)
    brain._write(p, new, author, summary)
    return where


@_locked
def add(brain, body, now=None):
    """Append one line. body: text, kind, topic, date (YYYY-MM-DD, default today), time (HH:MM, default now), author, replaces (an id)."""
    if body.get('private'):
        raise DiaryError('private entries do not belong in the shared diary')
    now = now or datetime.now()
    text = ' '.join(str(body.get('text') or '').split())
    if not text or len(text) > TEXT_MAX:
        raise DiaryError('text: 1..%d characters' % TEXT_MAX)
    if '[[' in text or '^' in text or ' -> ' in text:
        raise DiaryError("text: do not use '[[', '^' or ' -> ' (give the topic in the topic field)")
    if REFUSE_RE.search(text) or REFUSE_RE.search(str(body.get('topic') or '')):
        raise DiaryError(REFUSE_MSG)
    kind = str(body.get('kind') or 'event').lower()
    if kind not in KINDS:
        raise DiaryError('kind is one of ' + ', '.join(KINDS))
    day = str(body.get('date') or now.strftime('%Y-%m-%d'))
    if not DAY_RE.match(day):
        raise DiaryError('date: YYYY-MM-DD')
    try:
        _date.fromisoformat(day)
    except ValueError:
        raise DiaryError('date: not a real date')
    hhmm = str(body.get('time') or now.strftime('%H:%M'))
    if not TIME_RE.match(hhmm):
        raise DiaryError('time: HH:MM')
    author = re.sub(r'[^A-Za-z0-9_-]', '', str(body.get('author') or ''))[:20]
    if not author:
        raise DiaryError('author: who is writing (e.g. clara)')
    rep = str(body.get('replaces') or '').strip().lstrip('^')
    if rep and not ID_RE.match(rep):
        raise DiaryError('replaces: a 4-character id such as a1b2')
    ids = _all_ids(brain)
    if rep and rep not in ids:
        raise DiaryError('replaces: no diary line with id %s' % rep)
    link = _topic_link(brain, body.get('topic'), author, day, now, body.get('related'))
    lid = _new_id(ids, '%s|%s|%s|%s' % (day, hhmm, author, text))
    line = '- %s (%s) [%s] %s%s ^%s' % (hhmm, author, kind, text, ' -> [[%s]]' % link if link else '', lid)
    p = _day_path(day)
    f = brain._safe(p)
    created = not f.exists()
    base = _head(day) if created else f.read_text().rstrip('\n') + '\n'
    brain._write(p, base + line + '\n', author, 'diary add')
    if created:
        hub = brain._safe(HUB)
        entry = '- [[diary/%s]]' % day
        if hub.exists():
            t = hub.read_text()
            if entry not in t:
                brain._write(HUB, t.rstrip('\n') + '\n' + entry + '\n', author, 'diary day added')
        else:
            brain._write(HUB, '---\ntitle: Assistant diary\ntype: index\nstatus: current\nupdated: %s\n---\n# Assistant diary\n\n'
                         'One note per date, house-level events only (personal items are not kept here). Each line: time, who wrote it, '
                         'kind, text, topic link, id. Old lines are marked, never deleted.\n\n%s\n' % (day, entry), author, 'diary hub')
    if rep:
        try:
            _mutate_line(brain, rep, '[superseded by ^%s]' % lid, author, 'diary superseded')
        except DiaryError:
            pass                                             # already marked: the new line still stands
    return {'ok': True, 'id': lid, 'date': day, 'path': p, 'topic': link or None, 'created_day': created}


@_locked
def mark(brain, body):
    """cancel or done: body: id, status (cancelled|done), reason (for cancelled), author."""
    lid = str(body.get('id') or '').strip().lstrip('^')
    if not ID_RE.match(lid):
        raise DiaryError('id: a 4-character id such as a1b2')
    status = str(body.get('status') or '')
    if status == 'cancelled':
        reason = ' '.join(str(body.get('reason') or '').replace(']', ')').split())[:80]
        if not reason:
            raise DiaryError('reason: a short reason for the cancellation')
        if REFUSE_RE.search(reason):
            raise DiaryError(REFUSE_MSG)
        suffix = '[cancelled: %s]' % reason
    elif status == 'done':
        suffix = '[done]'
    else:
        raise DiaryError('status is cancelled or done')
    author = re.sub(r'[^A-Za-z0-9_-]', '', str(body.get('author') or ''))[:20] or '?'
    where = _mutate_line(brain, lid, suffix, author, 'diary ' + status)
    return {'ok': True, 'id': lid, 'date': where, 'status': status}


def _parse(brain, day):
    f = brain._safe(_day_path(day))
    out = []
    if f.exists():
        for ln in f.read_text(errors='replace').split('\n'):
            m = LINE_RE.match(ln)
            if m:
                out.append({'date': day, 'time': m.group(1), 'author': m.group(2), 'kind': m.group(3), 'text': m.group(4),
                            'topic': m.group(5), 'id': m.group(6), 'status': m.group(7)})
    return out


def _current(e, today):
    if e['kind'] not in STATUS_KINDS:
        return True                                          # notes and facts always count
    if not e['status']:
        return True
    return e['status'] == '[done]' and e['date'] >= today    # done today still shows; done and old does not


def read(brain, q, now=None, past=DEFAULT_PAST, ahead=DEFAULT_AHEAD):
    """q: date, from, to, topic, history. Default: the rolling window, current lines only, oldest date first."""
    now = now or datetime.now()
    today = now.strftime('%Y-%m-%d')
    days = sorted(m.group(1) for rel, _ in brain._notes('diary') for m in [re.fullmatch(r'diary/(\d{4}-\d{2}-\d{2})\.md', rel)] if m)
    history = q.get('history') in (True, 'true', '1', 1)
    d1, d2 = q.get('date'), None
    lo = hi = None
    explicit = False
    if d1:
        lo = hi = str(d1); explicit = True
    if q.get('from') or q.get('to'):
        lo, hi, explicit = str(q.get('from') or '0000-00-00'), str(q.get('to') or '9999-99-99'), True
    topic = str(q.get('topic') or '').strip().lower()
    for v in (lo, hi):
        if v and not DAY_RE.match(v):
            raise DiaryError('dates are YYYY-MM-DD')
    if not explicit and not topic and not history:
        t0 = _date.fromisoformat(today)
        lo, hi = (t0 - timedelta(days=past)).isoformat(), (t0 + timedelta(days=ahead)).isoformat()
    elif not explicit:
        lo, hi = '0000-00-00', '9999-99-99'
    rows, later, earlier = [], 0, 0
    for day in days:
        in_win = lo <= day <= hi
        for e in _parse(brain, day):
            if topic and topic not in (e['topic'] or '').lower():
                continue
            if not history and not _current(e, today):
                continue
            if in_win:
                rows.append(e)
            elif day > hi:
                later += 1
            else:
                earlier += 1
    lines = []
    for e in rows:
        s = '%s %s %s [%s] %s%s ^%s' % (e['date'], e['time'], e['author'], e['kind'], e['text'], ' -> ' + e['topic'] if e['topic'] else '', e['id'])
        if e['status']:
            s += ' ' + e['status']
        lines.append(s)
    if later or earlier:
        lines.append('(%s%s: ask by date, topic or history)' % (
            '%d later entries' % later if later else '', (', ' if later else '') + '%d earlier entries' % earlier if earlier else ''))
    return {'ok': True, 'count': len(rows), 'window': None if explicit or topic or history else [lo, hi],
            'text': '\n'.join(lines) or 'No current diary entries.', 'entries': rows}

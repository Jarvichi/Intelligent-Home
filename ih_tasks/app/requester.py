"""The limited 'requester' access (task #762): one assistant (Clara) may raise a task, read the ones it raised, comment on them and put a reminder on one.

It has its own token (option clara_token) and its own route table under /mine. Nothing here falls through to the general API, so it can never
approve, answer, reject, move, edit, close, merge, relate or import. Tasks that are not its own answer exactly like tasks that do not exist."""
import re

import model as M

NAME = 'clara'               # raised_by is always this, whatever the body says
PREFIX = 'Clara: '           # her comments and reminder notes carry this
DAILY_MAX = 7                # new tasks a day (UTC day)
MINE = re.compile(r'/mine/(\d{1,9})(?:/(comment|remind))?')
SUMMARY = ('id', 'title', 'stage', 'stage_label', 'waiting_on', 'needs_input', 'blocked_by', 'priority', 'due', 'pr', 'created_at', 'closed_reason')
DETAIL = SUMMARY + ('description', 'plan', 'closed_detail')


def moved_at(history):
    """When the task last moved: the newest event that is not her own comment."""
    for e in reversed(history):
        if not (e['kind'] == 'comment' and e['text'].startswith(PREFIX)):
            return e['at']
    return ''


def _own(store, task_id):
    try:
        t = store.get(task_id)
    except M.RuleError:
        t = None
    if not t or t['raised_by'] != NAME:
        raise M.RuleError('missing', 'no task of yours has that number')
    return t


def _view(t, fields):
    out = {k: t.get(k) for k in fields}
    out['moved_at'] = moved_at(t['history'])
    return out


def _status(t):
    out = _view(t, DETAIL)
    out['comments'] = [{'at': e['at'], 'text': e['text']} for e in t['comments'][-10:]]
    return out


def _fields(body, allowed, required):
    if not isinstance(body, dict):
        raise M.RuleError('bad', 'body must be a JSON object')
    if set(body) - set(allowed):
        raise M.RuleError('forbidden', 'you cannot set: %s' % ', '.join(sorted(str(x)[:30] for x in set(body) - set(allowed))[:3]))
    if set(required) - set(body):
        raise M.RuleError('bad', 'missing: %s' % ', '.join(sorted(set(required) - set(body))))


def dispatch(store, method, path, body):
    if path == '/mine':
        if method == 'GET':
            ids = [t['id'] for t in store.list() if t['raised_by'] == NAME]
            return {'tasks': [_view(store.get(i), SUMMARY) for i in ids[-50:]]}
        _fields(body, ('title', 'description', 'due', 'priority', 'labels'), ('title',))
        today = store.now()[:10]
        if sum(1 for t in store.list() if t['raised_by'] == NAME and str(t['created_at']).startswith(today)) >= DAILY_MAX:
            raise M.RuleError('conflict', 'you have already raised %d tasks today; try again tomorrow' % DAILY_MAX)
        r = store.create(body['title'], 'worker', body.get('description', ''), body.get('due', ''), priority=body.get('priority', ''),
                         labels=body.get('labels'), raised_by=NAME)
        return {'id': r['task']['id'], 'duplicate_of': r['duplicate_of']}
    m = MINE.fullmatch(path)
    if m:
        tid, action = int(m.group(1)), m.group(2)
        if method == 'GET' and not action:
            return _status(_own(store, tid))
        if method == 'POST' and action == 'comment':
            _fields(body, ('text',), ('text',))
            _own(store, tid)
            text = M.clean_text(body['text'], 1000, 'comment', required=True)
            return _status(store.comment(tid, 'worker', PREFIX + text))
        if method == 'POST' and action == 'remind':
            _fields(body, ('date', 'note'), ('date',))
            if _own(store, tid)['stage'] != 'todo':      # a reminder closes the task until the date: never park planned or approved work
                raise M.RuleError('conflict', 'only a task still in To do can get a reminder; comment on it instead')
            note = M.clean_text(body.get('note', ''), 300, 'note')
            return _status(store.set_reminder(tid, 'worker', body['date'], PREFIX + (note or 'reminder')))
    raise M.RuleError('forbidden', 'this token cannot do that')

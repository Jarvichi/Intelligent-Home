#!/usr/bin/env python3
"""Client + small CLI for the IH Tasks add-on (ih_tasks), 15 Nov 2026 (the owner: hard cutover from the [tag] to-do workflow).
ONE list of tasks with stages: To do -> Planning -> Approved -> Implementing -> Verifying -> Done; Closed needs a reason. Only the owner approves.
Brain: projects/ih-tasks/design, process/work-queue.

Tokens (git-ignored files, never printed): .claudecode/ih_tasks/api_token = WORKER. The owner token is read ONLY when a caller asks for
role='owner' (the Agents page backend needs_you.py does; workers and this CLI never do).

CLI (worker role; for Claude sessions, assistants and scripts that used to add to-dos):
  tasks_api.py add "title" [--due YYYY-MM-DD] [--priority high|normal|low] [--desc TEXT] [--source NAME] [--raised-by NAME] [--blocked-by N,N] [--depends-on N,N] [--relates-to N,N]   new task in To do (a near-duplicate of an open task is closed at once and reported)
  tasks_api.py list [--stage todo,planning] [--waiting owner|worker|check|interactive] [--q words] [--json]
  tasks_api.py show N [--json]
  tasks_api.py priority N high|normal|low   (workers pick high first, then stage, then due date)
  tasks_api.py interactive N [on|off] [--reason "why a worker cannot do it"]   flag a task that needs a daytime session (needs ih_tasks 0.16.0+; reason required for on)
  tasks_api.py comment N "text"
  tasks_api.py remind N YYYY-MM-DD ["note"]   set a reminder and close the task (Reminder set); it returns to To do on that date and Claude messages the owner
  tasks_api.py child N "title" [--desc TEXT]   add a child task under an Approved/Implementing task N (it inherits the approval; N waits for all its children)
  tasks_api.py status"""
import json, re, os, sys, urllib.error, urllib.parse, urllib.request

C = '/homeassistant' if os.path.isdir('/homeassistant') else '/config'
TOKEN_DIR = os.environ.get('IH_TASKS_TOKEN_DIR', C + '/.claudecode/ih_tasks')
URLS = [os.environ['IH_TASKS_URL']] if os.environ.get('IH_TASKS_URL') else ['http://32c8114c-ih-tasks:8818', 'http://172.30.32.1:8818', 'http://127.0.0.1:8818']   # add-on containers, hassio bridge, HA core (host network)
STAGES = ('todo', 'planning', 'approved', 'implementing', 'verifying', 'done', 'closed')
LABEL = {'todo': 'To do', 'planning': 'Planning', 'approved': 'Approved', 'implementing': 'Implementing', 'verifying': 'Verifying', 'done': 'Done', 'closed': 'Closed'}
OPEN = STAGES[:5]


class TasksError(ValueError):
    def __init__(self, msg, code=0):
        super().__init__(msg); self.code = code


_base = []; _tok = {}


def _token(role):
    if role not in _tok:
        f = os.path.join(TOKEN_DIR, 'owner_token' if role == 'owner' else 'api_token')
        try: t = open(f).read().strip()
        except OSError: t = ''
        if not t: raise TasksError('no %s token for the Tasks add-on (%s)' % (role, f))
        _tok[role] = t
    return _tok[role]


def _url():
    if not _base:
        for u in URLS:
            try: urllib.request.urlopen(u + '/healthz', timeout=3).read(); _base.append(u); break
            except Exception: continue
        if not _base: raise TasksError('cannot reach the Tasks add-on')
    return _base[0]


def api(method, path, body=None, role='worker', timeout=15):
    """One call. Raises TasksError(message, http code). role: worker (default) | owner (page backend only)."""
    r = urllib.request.Request(_url() + path, method=method, data=None if body is None else json.dumps(body).encode(),
                               headers={'Authorization': 'Bearer ' + _token(role), 'Content-Type': 'application/json'})
    try: return json.load(urllib.request.urlopen(r, timeout=timeout))
    except urllib.error.HTTPError as e:
        try: msg = json.load(e).get('error', 'HTTP %d' % e.code)
        except Exception: msg = 'HTTP %d' % e.code
        raise TasksError(str(msg), e.code)
    except (urllib.error.URLError, OSError) as e:
        _base.clear()
        raise TasksError('cannot reach the Tasks add-on (%s)' % type(e).__name__)


def tasks(stage=None, waiting=None, q=None, needs_input=None, role='worker'):
    p = {k: v for k, v in (('stage', stage), ('waiting', waiting), ('q', q), ('needs_input', needs_input)) if v}
    return api('GET', '/tasks' + ('?' + urllib.parse.urlencode(p) if p else ''), role=role)['tasks']


def get(n, role='worker'): return api('GET', '/tasks/%d' % int(n), role=role)
def by_legacy(kind, value):
    """The task that carries an old id (todo_uid, queue_id, ok_number, wy_id), or None."""
    try: r = api('GET', '/legacy?' + urllib.parse.urlencode({'kind': kind, 'value': str(value)}))
    except TasksError as e:
        if e.code == 404: return None
        raise
    return (r.get('task') or r) if isinstance(r, dict) and (r.get('task') or r.get('id')) else None


MODELS = ('haiku', 'sonnet')   # opus / fable only when the owner asked for them (pass model= explicitly then)
_labelset = {}


def label_set():
    """The labels already used on tasks (the allowed set for new tasks), cached for the process. -> {label: count}"""
    if not _labelset:
        try:
            for t in tasks(role='worker'):
                for l in t.get('labels') or []: _labelset[l] = _labelset.get(l, 0) + 1
        except TasksError: pass
    return _labelset


def guess_labels(title, description=''):
    """Existing labels whose name appears in the title/description (hyphen or space form); max 3. [] if none."""
    text = (str(title) + ' ' + str(description)).lower(); out = []
    for l in sorted(label_set(), key=lambda k: -label_set()[k]):
        if l.lower() in text or l.lower().replace('-', ' ') in text: out.append(l)
    return out[:3]


def create(title, description='', due='', source='', legacy=None, allow_duplicate=False, priority='', raised_by='', links=None, labels=None, model=''):
    """-> the add-on's reply {task, duplicate_of, similar, existing}. A near-duplicate of an open task is stored and closed at once (duplicate_of = that task).
    Fills every field it can (the owner 26 Nov, task #221): labels (given, else guessed from the existing label set; unknown labels are dropped), priority (normal),
    due (today + 7 days, because every task needs a due date), raised_by (claude), and the proposed AI model (haiku/sonnet; the add-on has no model field yet,
    so it is written as the first line of the description: 'Proposed AI model: X')."""
    import datetime
    title = str(title).strip()[:200]; description = str(description or '')
    model = str(model or 'sonnet').lower()
    if model not in ('haiku', 'sonnet', 'opus', 'fable'): model = 'sonnet'
    if not description.startswith('Proposed AI model:'): description = ('Proposed AI model: %s\n\n%s' % (model, description)).rstrip()
    known = label_set()
    labels = [str(l).strip().lower() for l in (labels or []) if str(l).strip()]
    labels = [l for l in labels if not known or l in known] or guess_labels(title, description)
    b = {'title': title}
    b['description'] = description[:20000]
    b['due'] = str(due or (datetime.date.today() + datetime.timedelta(days=7)))[:10]
    b['priority'] = str(priority or 'normal').lower()
    b['raised_by'] = str(raised_by or 'claude')[:40]
    if labels: b['labels'] = labels[:5]
    if source: b['source'] = str(source)[:40]
    if legacy: b['legacy'] = legacy
    if allow_duplicate: b['allow_duplicate'] = True
    for k, v in (links or {}).items():
        if v: b[k] = [int(x) for x in v]                    # blocked_by / depends_on / relates_to: task numbers that must exist
    return api('POST', '/tasks', b)


def post(n, action, role='worker', **body):
    return api('POST', '/tasks/%d/%s' % (int(n), action), {k: v for k, v in body.items() if v is not None}, role=role)


def child(n, title, description=''):
    """A child task under task n (Approved or Implementing). Created in Approved: it inherits the parent's approval. -> the new task."""
    return post(n, 'children', title=title, description=description or None)


COMMENT_CHUNK = 3800   # the Tasks add-on refuses a comment over 4000 characters (COMMENT_MAX in store.py)


def post_long(n, head, body, role='worker'):
    """A comment that must not be cut: split at paragraph/line ends into numbered comments (part 1/2 ...). `head` starts the first part (and every part's first line carries its marker)."""
    body = str(body).strip(); room = COMMENT_CHUNK - len(head) - 40; parts = []
    while len(body) > room:
        cut = max(body.rfind('\n\n', 0, room), body.rfind('\n', 0, room), body.rfind(' ', 0, room))
        cut = cut if cut > room // 2 else room
        parts.append(body[:cut].rstrip()); body = body[cut:].lstrip()
    parts.append(body)
    for k, p in enumerate(parts, 1):
        label = head if len(parts) == 1 else '%s (part %d/%d)' % (head, k, len(parts))
        post(n, 'comment', role=role, text=label + '\n\n' + p)
    return len(parts)


def _line(t):
    flag = ' · needs input' if t.get('needs_input') else (' · waits for ' + t['waiting_on'] if t.get('waiting_on') else '')
    pri = ' [%s]' % t['priority'] if t.get('priority') in ('high', 'low') else ''
    return '#%d  %s%s%s  %s  %s' % (t['id'], LABEL.get(t['stage'], t['stage']), pri, flag, t.get('due') or '-', t['title'])


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description='IH Tasks (worker role)'); sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('add'); a.add_argument('title'); a.add_argument('--due', default=''); a.add_argument('--priority', choices=('high', 'normal', 'low'), default=''); a.add_argument('--desc', default=''); a.add_argument('--source', default='claude'); a.add_argument('--allow-duplicate', action='store_true'); a.add_argument('--raised-by', default=''); a.add_argument('--blocked-by', default=''); a.add_argument('--depends-on', default=''); a.add_argument('--relates-to', default=''); a.add_argument('--labels', default='', help='comma list, from the existing label set'); a.add_argument('--model', default='', help='proposed AI model: haiku or sonnet (opus/fable only if the owner asked)')
    l = sp.add_parser('list'); l.add_argument('--stage'); l.add_argument('--waiting'); l.add_argument('--q'); l.add_argument('--json', action='store_true')
    s = sp.add_parser('show'); s.add_argument('n', type=int); s.add_argument('--json', action='store_true')
    p = sp.add_parser('priority'); p.add_argument('n', type=int); p.add_argument('level', choices=('high', 'normal', 'low'))
    an = sp.add_parser('answer', help="answer a task's open questions; ONLY when the owner has told me to (needs his message id)"); an.add_argument('n', type=int); an.add_argument('answers', nargs='+', help='q1=yes q2="free text" q3=a,b'); an.add_argument('--msg', default='', help='Discord message id of his instruction'); an.add_argument('--terminal', action='store_true', help='his instruction came in the terminal'); an.add_argument('--note', default='')
    ap_ = sp.add_parser('approve', help="approve listed Planning tasks; ONLY when the owner told me to (needs his message id). Dry run unless --yes"); ap_.add_argument('numbers', type=int, nargs='+', help='explicit task numbers (max 50; no ranges or all)'); ap_.add_argument('--msg', default='', help='Discord message id of his instruction'); ap_.add_argument('--terminal', action='store_true', help='his instruction came in the terminal'); ap_.add_argument('--yes', action='store_true', help='really approve (default is a dry run)')
    ia = sp.add_parser('interactive'); ia.add_argument('n', type=int); ia.add_argument('state', nargs='?', choices=('on', 'off'), default='on'); ia.add_argument('--reason', default='')
    c = sp.add_parser('comment'); c.add_argument('n', type=int); c.add_argument('text')
    r = sp.add_parser('remind'); r.add_argument('n', type=int); r.add_argument('date'); r.add_argument('note', nargs='?', default='')
    k = sp.add_parser('child'); k.add_argument('n', type=int); k.add_argument('title'); k.add_argument('--desc', default='')
    rl = sp.add_parser('relate', help='link task n to another: blocked_by | depends_on | relates_to'); rl.add_argument('n', type=int); rl.add_argument('kind', choices=('blocked_by', 'depends_on', 'relates_to')); rl.add_argument('other', type=int)
    sp.add_parser('status')
    x = ap.parse_args(argv)
    try:
        if x.cmd == 'add':
            if not x.blocked_by:   # 6 Dec 2026 (task #564): 'waits for #N' / 'after #N' / 'blocked by #N' in the text links blocked_by itself
                found = []
                for m in re.finditer(r'(?:wait(?:s|ing)?\s+(?:for|on)|after|blocked\s+by|behind)\s+(?:task\s+)?#(\d+)', x.title + ' ' + x.desc, re.I):
                    if m.group(1) not in found: found.append(m.group(1))
                if found:
                    x.blocked_by = ','.join(found); print('Linked blocked_by #' + ', #'.join(found) + ' from the text.')
            r = create(x.title, x.desc, x.due, x.source, allow_duplicate=x.allow_duplicate, priority=x.priority, raised_by=x.raised_by, labels=[l for l in x.labels.split(',') if l.strip()], model=x.model,
                       links={k: [n for n in v.replace(' ', '').split(',') if n] for k, v in (('blocked_by', x.blocked_by), ('depends_on', x.depends_on), ('relates_to', x.relates_to))}); t = r['task']
            if r.get('duplicate_of'): print('Task #%d stored but CLOSED as a duplicate of open task #%d (nothing lost; say so, do not add it again).' % (t['id'], r['duplicate_of']))
            else: print('Added ' + _line(t))
        elif x.cmd == 'list':
            ts = tasks(x.stage, x.waiting, x.q)
            print(json.dumps(ts, indent=1) if x.json else '\n'.join(_line(t) for t in ts) or 'none')
        elif x.cmd == 'show':
            t = get(x.n)
            if x.json: print(json.dumps(t, indent=1))
            else:
                print(_line(t)); print('Description:', t.get('description') or '(none)'); print('Plan:', t.get('plan') or '(none)')
                if t.get('question'): print('Open question set:', json.dumps(t['question']['questions'], ensure_ascii=False))
                for h in (t.get('history') or [])[-8:]: print('  %s %s %s %s' % (h['at'], h['actor'], h['kind'], (h.get('text') or '')[:160]))
        elif x.cmd == 'relate': post(x.n, 'relate', kind=x.kind, task=x.other); print('Task #%d %s #%d' % (x.n, x.kind.replace('_', ' '), x.other))
        elif x.cmd == 'interactive':
            if x.state == 'on' and not x.reason.strip(): raise SystemExit('interactive on needs --reason "why a worker cannot do this"')
            post(x.n, 'interactive', on=(x.state == 'on'), reason=x.reason or None); print('Task #%d needs an interactive session: %s' % (x.n, x.state))
        elif x.cmd == 'priority': post(x.n, 'edit', priority=x.level); print('Task #%d priority is now %s' % (x.n, x.level))
        elif x.cmd == 'answer':
            if not (x.msg or x.terminal): raise SystemExit('answer needs --msg <Discord message id of the owner\'s instruction> or --terminal; never answer on my own')
            qs = {q['id']: q['type'] for q in ((get(x.n).get('question') or {}).get('questions') or [])}
            ans = {}
            for a in x.answers:
                k, _, v = a.partition('=')
                t = qs.get(k)
                if t is None: raise SystemExit('no open question %r (open: %s)' % (k, ', '.join(qs) or 'none'))
                ans[k] = (v.strip().lower() in ('yes', 'y', 'true', '1')) if t == 'yesno' else ([i for i in v.split(',') if i] if t == 'multi' else v)
            post(x.n, 'answer', answers=ans, note=x.note or None, instruction={'via': 'terminal'} if x.terminal else {'via': 'discord', 'message_id': x.msg}); print('Answered task #%d on the owner\'s instruction' % x.n)
        elif x.cmd == 'approve':
            if not (x.msg or x.terminal): raise SystemExit('approve needs --msg <Discord message id of the owner\'s instruction> or --terminal; never approve on my own')
            nums = list(dict.fromkeys(x.numbers))
            if len(nums) > 50: raise SystemExit('at most 50 tasks per approve call')
            ok = []
            for n in nums:
                t = get(n)
                if t['stage'] == 'planning' and not t.get('needs_input'): ok.append(n); print('WOULD APPROVE ' + _line(t))
                else: print('SKIP (%s%s) %s' % (t['stage'], ', open question' if t.get('needs_input') else '', _line(t)))
            if not x.yes: print('Dry run: %d of %d would be approved. Re-run with --yes to approve.' % (len(ok), len(nums)))
            else:
                ins = {'via': 'terminal'} if x.terminal else {'via': 'discord', 'message_id': x.msg}; done = 0
                for n in ok:
                    try: post(n, 'approve', instruction=ins); done += 1
                    except TasksError as e: print('#%d refused: %s' % (n, e))
                print('Approved %d of %d on the owner\'s instruction' % (done, len(nums)))
        elif x.cmd == 'comment': post(x.n, 'comment', text=x.text); print('Comment saved on task #%d' % x.n)
        elif x.cmd == 'remind': post(x.n, 'remind', date=x.date, note=x.note or None); print('Task #%d closed as Reminder set for %s' % (x.n, x.date))
        elif x.cmd == 'child': c = child(x.n, x.title, x.desc); print('Child task #%d created under #%d (Approved)' % (c['id'], x.n))
        elif x.cmd == 'status': print(json.dumps(api('GET', '/status'), indent=1))
    except TasksError as e:
        print('Tasks add-on: %s' % e, file=sys.stderr); return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

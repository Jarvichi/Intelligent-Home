"""Agents dashboard data from the IH Tasks database (port of the host scripts claude_dash_data.py `todo` and todo_detail.py `task-N`).
Publishes one sensor (twin sensor.claude_todo_ih; the real id is sensor.claude_todo): state = number of open tasks, attributes todo_rows, built (HH:MM),
unit_of_measurement items, icon. Row keys are the ones the dashboard table already reads: u (task-<n>), n, what, due, w (label), c (e|w|m), b (bucket), st (stage), wf (who it waits for), tg.
detail(task, history) is the drill-down text (same keys as the host script: summary, stage, plan, description, history, status), served by GET /tasks/<n>/detail.
Pure functions; Dash.run() does the HA call. Task text is never logged."""
import datetime as dt

CAP = 6000
LIMIT_BYTES = 15000   # a Home Assistant state attribute set must stay under 16 KB
SIZES = ((200, 70), (200, 56), (200, 44), (120, 44), (80, 44))   # (rows, title width): shorten titles before dropping the latest-due rows


def _due(t):
    try:
        return dt.date.fromisoformat(t['due']) if t.get('due') else None
    except (ValueError, TypeError):
        return None


def _when(d, today):
    """-> (label, severity, bucket)"""
    if d is None:
        return '', 'm', 'no date'
    late = (today - d).days
    if late > 0:
        return '%d d late' % late, 'e', 'overdue'
    if late == 0:
        return 'today', 'w', 'this week'
    if late >= -2:
        return 'in %d d' % -late, 'w', 'this week'
    return 'in %d d' % -late, 'm', 'this week' if late >= -7 else 'later'


def rows(tasks, today, labels, n=200, w=70):
    """Open tasks as compact table rows, earliest due first (no date last), then by number."""
    ts = sorted(tasks, key=lambda t: (_due(t) is None, _due(t) or today, t['id']))
    out = []
    for t in ts[:n]:
        d = _due(t)
        lab, sev, bucket = _when(d, today)
        wf = 'You' if t.get('waiting_on') == 'owner' else 'A check' if t.get('waiting_on') == 'check' else 'Worker'
        r = dict(u='task-%d' % t['id'], n=t['id'], what=t['title'][:w], due=d.isoformat() if d else '', w=lab, c=sev, b=bucket, st=labels.get(t['stage'], t['stage']), wf=wf)
        if t.get('waiting_on') == 'tasks':
            r['tg'] = 'waits for other tasks'
        elif t.get('needs_input'):
            r['tg'] = 'needs your answer'
        elif t['stage'] == 'planning' and t.get('waiting_on') == 'owner':
            r['tg'] = 'waits for Approve'
        out.append(r)
    return out


def build(tasks, today, now, labels, open_stages):
    """-> {count, rows, built}: the largest row set that fits the attribute budget."""
    open_tasks = [t for t in tasks if t['stage'] in open_stages]
    for n, w in SIZES:
        r = rows(open_tasks, today, labels, n, w)
        out = {'count': len(open_tasks), 'rows': r, 'built': now.strftime('%H:%M')}
        if len(repr(out).encode()) < LIMIT_BYTES:
            break
    return out


def detail(t, history, labels, owner='Owner'):
    """Drill-down for one task (t = full task, history = list of events)."""
    def cut(x, cap=CAP):
        return x if len(x) <= cap else x[:cap] + '\n[... cut]'
    hist = '\n'.join('%s %s %s%s%s' % ((h.get('at') or '')[:16].replace('T', ' '), owner if h.get('actor') == 'owner' else h.get('actor', ''), h.get('kind', ''),
                                      ' to ' + labels.get(h['to'], h['to']) if h.get('to') else '', ': ' + h['text'][:300] if h.get('text') else '') for h in (history or [])[-15:])
    who = {'owner': 'you', 'worker': 'a worker', 'check': 'a check', 'tasks': 'other tasks', 'interactive': 'a daytime session'}.get(t.get('waiting_on'), 'nobody')
    return {'summary': 'Task #%d: %s' % (t['id'], t['title']),
            'stage': '%s. Waits for %s.%s' % (labels.get(t['stage'], t['stage']), who, ' It needs your answer (Needs you tab).' if t.get('needs_input') else ''),
            'plan': cut(t.get('plan') or '(no plan yet)'), 'description': cut(t.get('description') or '(none)'), 'history': cut(hist, 3000), 'status': t['stage']}


class Dash:
    def __init__(self, ha, store, model, clock=dt.datetime.now):
        self.ha, self.store, self.model, self.clock = ha, store, model, clock

    def build(self):
        now = self.clock()
        return build(self.store.list(), now.date(), now, self.model.STAGE_LABELS, self.model.OPEN_STAGES)

    def run(self, entity, mode, log):
        """mode dry: log only. live: write the sensor. -> the built data."""
        data = self.build()
        if mode != 'live' or not entity:
            log('agents dash (%s): %d open tasks, nothing published', mode, data['count'])
            return data
        self.ha.post('states/' + entity, {'state': str(data['count']), 'attributes': {
            'todo_rows': data['rows'], 'built': data['built'], 'unit_of_measurement': 'items', 'icon': 'mdi:format-list-checks', 'friendly_name': 'Claude todo'}})
        log('agents dash: published %d rows to %s', len(data['rows']), entity)
        return data

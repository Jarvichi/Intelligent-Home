"""Claude's day plan sensor (port of the host script day_plan.py, which read files an add-on cannot see).
Publishes one sensor (twin sensor.claude_day_plan_ih; the real id is sensor.claude_day_plan) whose state is the number of rows and whose attributes are
rows (list of {time, time_entity, what, who, kind, auto, done}), built (HH:MM), unit_of_measurement items, icon.

Where each source comes from now (the host script read files; these are the gaps and how each is closed):
  automations.yaml (timed automations)  -> HA REST: GET states (automation.* with attribute id), then GET config/automation/config/<id> for the
                                           trigger, condition and action text. Configs are cached for an hour (they change rarely). No file access.
  .storage/core.entity_registry         -> not needed: the automation entity id is in the state list (same id <-> entity link).
  Claude to-do ics (due today)          -> the IH Tasks database itself (open tasks due today or overdue, plus tasks done today). The old HA list is a copy of it now.
  .storage/backup (daily backup)        -> HA websocket backup/info (last attempted and completed automatic backup).
  overnight.log (01:00 worker row)      -> GAP: no source an add-on can see. The row is left out (the sensor has one row fewer). Decide: drop it for good or have the work-queue runner post it.
Pure functions below are tested; DayPlan.build() does the HA calls."""
import datetime as dt
import json
import re
import time

MSG = re.compile(r'notify\.|dm_send|house_bot|discord|kindle_message|persistent_notification|tts\.')   # house action names; privacy-scan: ignore LOCAL_TERM
CACHE_S = 3600


def _list(v):
    return v if isinstance(v, list) else ([] if v in (None, '') else [v])


def _times(cfg):
    out = []
    for t in _list(cfg.get('triggers') if 'triggers' in cfg else cfg.get('trigger')):
        if not isinstance(t, dict) or (t.get('trigger') or t.get('platform')) != 'time':
            continue
        for at in _list(t.get('at')):
            if isinstance(at, dict):
                at = at.get('entity_id') or at.get('at') or ''
            for m in re.finditer(r'(\d{1,2}:\d{2})(?::\d{2})?|(input_datetime\.[a-z0-9_]+|sensor\.[a-z0-9_]+)', str(at)):
                out.append(m.group(1) or m.group(2))
    return out


def _weekdays(cfg):
    days = []
    for c in _list(cfg.get('conditions') if 'conditions' in cfg else cfg.get('condition')):
        if isinstance(c, dict) and c.get('weekday'):
            days += [str(d).lower() for d in _list(c['weekday'])]
    return days


def automation_rows(configs, today, people=None):
    """configs: [{'id', 'alias', 'entity_id', ...HA automation config}] -> rows (one per time per automation).
    people: {discord id: first name} from the `dayplan_people` option; the 'who' of a row is every person whose id appears in the automation or whose
    name is a word of its id or alias. No people set = every row says House."""
    people = people or {}
    names = {n.lower(): n for n in people.values()}
    rows = []
    for cfg in configs:
        times = _times(cfg)
        if not times:
            continue
        alias = str(cfg.get('alias') or '').strip().strip('"\'')
        if not alias:
            continue
        days = _weekdays(cfg)
        if days and today.strftime('%a').lower()[:3] not in days:
            continue
        actions = json.dumps(cfg.get('actions') if 'actions' in cfg else cfg.get('action'), ensure_ascii=False)
        whole = json.dumps(cfg, ensure_ascii=False)
        ident = str(cfg.get('id') or '') + ' ' + alias
        who = sorted({people[i] for i in people if i in whole} | {names[n] for n in names if re.search(r'(?i)\b%s(?:_|\b)' % re.escape(n), ident)})
        kind = 'message' if MSG.search(actions) else 'routine'
        iso = re.search(r'(\d{4}-\d{2}-\d{2})', alias)
        dm = re.search(r'\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b', alias)
        if iso and iso.group(1) != today.isoformat():
            continue   # one-off automations name their date: skip them on any other day
        if dm and (int(dm.group(1)), dm.group(2)) != (today.day, today.strftime('%b')):
            continue
        for t in times:
            rows.append({'time': t if ':' in t else '', 'time_entity': t if ':' not in t else '', 'what': alias,
                         'who': ', '.join(who) or 'House', 'kind': kind, 'auto': cfg.get('entity_id') or '', 'done': None})
    return rows


def task_rows(tasks, today):
    """tasks: IH task summaries {title, stage, due, closed_at?}. Today's (done or not) and anything still open and overdue, as kind 'check'."""
    rows = []
    iso = today.isoformat()
    for t in tasks:
        due = (t.get('due') or '')[:10]
        if not due:
            continue
        done = t.get('stage') in ('done', 'closed')
        if due > iso or (due < iso and done):
            continue
        what = str(t.get('title') or '?').strip()
        if due < iso:
            what += ' (overdue since %s)' % dt.date.fromisoformat(due).strftime('%d %b')
        rows.append({'time': '', 'time_entity': '', 'what': what, 'who': 'Claude', 'kind': 'check', 'auto': '', 'done': done})
    return rows


def backup_rows(info, today):
    """info: the websocket backup/info result (or None)."""
    if not isinstance(info, dict):
        return []
    att = str(info.get('last_attempted_automatic_backup') or '')
    ok = str(info.get('last_completed_automatic_backup') or '')
    day = today.strftime('%Y-%m-%d')
    if att[:10] != day:
        what, done = 'Daily backup (Pi + house Google Drive): not run yet', False
    elif ok[:10] == day:
        what, done = 'Daily backup (Pi + house Google Drive): done', True
    else:
        what, done = 'Daily backup: attempted, not fully completed (see Settings > Backups)', False
    return [{'time': att[11:16] if att[:10] == day and att[11:16] else '04:55', 'time_entity': '', 'what': what, 'who': 'House', 'kind': 'backup', 'auto': '', 'done': done}]


def assemble(rows, now):
    rows = sorted(rows, key=lambda r: (r['time'] == '' and r['time_entity'] == '', r['time'] or '99:99'))
    return {'count': len(rows), 'jobs_today': len(rows), 'rows': rows, 'built': now.strftime('%H:%M')}


class DayPlan:
    def __init__(self, ha, store, clock=time.time, now=dt.datetime.now, people=None):
        self.ha, self.store, self.clock, self.now, self.people = ha, store, clock, now, people or {}
        self.cache, self.cache_at = [], 0.0

    def configs(self):
        if self.cache and self.clock() - self.cache_at < CACHE_S:
            return self.cache
        out = []
        for s in self.ha.get('states') or []:
            eid = s.get('entity_id', '')
            cid = (s.get('attributes') or {}).get('id')
            if not eid.startswith('automation.') or not cid:
                continue
            try:
                cfg = self.ha.get('config/automation/config/%s' % cid)
            except Exception:
                continue   # one broken automation does not stop the sensor
            if isinstance(cfg, dict):
                out.append(dict(cfg, id=cid, entity_id=eid))
        self.cache, self.cache_at = out, self.clock()
        return out

    def build(self, store=None):
        """store: the caller's own task store (each server thread has its own database connection); default the one given at start."""
        store = store or self.store
        now = self.now()
        today = now.date()
        try:
            info = self.ha.ws({'type': 'backup/info'})
        except Exception:
            info = None
        rows = backup_rows(info, today) + automation_rows(self.configs(), today, self.people) + task_rows(store.list(), today)
        return assemble(rows, now)

    def run(self, entity, mode, log):
        """mode dry: log only. live: write the sensor. -> the built plan."""
        plan = self.build()
        if mode != 'live' or not entity:
            log('day plan (%s): %d rows, nothing published', mode, plan['count'])
            return plan
        self.ha.post('states/' + entity, {'state': str(plan['count']), 'attributes': {
            'rows': plan['rows'], 'built': plan['built'], 'unit_of_measurement': 'items', 'icon': 'mdi:calendar-clock', 'friendly_name': 'Claude day plan'}})
        log('day plan: published %d rows to %s', plan['count'], entity)
        return plan

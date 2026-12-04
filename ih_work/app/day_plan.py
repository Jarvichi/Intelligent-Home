"""Today's day plan: what the house and Claude do today, as rows for the 'Day plan' page (port of the HA view built by day_plan.py).
Four sources, all through the Home Assistant API or this add-on's own data (no config-folder access):
  automations with a time trigger (config via the HA API, last_triggered from the entity), open IH tasks due today,
  last night's worker result (queue items finished today in the night window), the daily backup (HA backup sensors).
build() is pure (no network, no clock) so it is tested with fake data. Row: time, what, who, kind, done (True/False), auto (entity id)."""
import re
import time
from datetime import datetime, timedelta, timezone

MSG = re.compile(r'notify\.|dm_send|house_bot|discord|kindle_message|persistent_notification|tts\.')
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
KINDS = ('routine', 'message', 'check', 'overnight', 'backup')
CONFIG_TTL_S = 300
_cfg_cache = {}   # automation id -> (fetched_at, config dict or None)


def _flat(x):
    """All text in a nested config as one string (used to find who a message goes to and whether it notifies)."""
    return repr(x)


def _times(cfg):
    """-> list of 'HH:MM' strings or entity ids from the time triggers of one automation config."""
    out = []
    trig = cfg.get('triggers', cfg.get('trigger')) or []
    if isinstance(trig, dict):
        trig = [trig]
    for t in trig:
        if not isinstance(t, dict) or (t.get('trigger') or t.get('platform')) != 'time':
            continue
        at = t.get('at')
        for a in (at if isinstance(at, list) else [at]):
            if isinstance(a, dict):
                a = a.get('entity_id')
            a = str(a or '')
            m = re.match(r'^(\d{1,2}:\d{2})(?::\d{2})?$', a)
            if m:
                out.append(m.group(1).zfill(5))
            elif re.match(r'^(input_datetime|sensor)\.[a-z0-9_]+$', a):
                out.append(a)
    return out


def _weekday_ok(cfg, day):
    conds = cfg.get('conditions', cfg.get('condition')) or []
    if isinstance(conds, dict):
        conds = [conds]
    for c in conds:
        if isinstance(c, dict) and (c.get('condition') == 'time') and c.get('weekday'):
            wd = c['weekday']
            wd = wd if isinstance(wd, list) else [wd]
            if DAYS[day.weekday()] not in [str(w).lower()[:3] for w in wd]:
                return False
    return True


def _alias_for_other_day(alias, day):
    """One-off automations name their date in the alias: skip them on any other day."""
    iso = re.search(r'(\d{4}-\d{2}-\d{2})', alias)
    if iso and iso.group(1) != day.isoformat():
        return True
    dm = re.search(r'\b(\d{1,2}) (%s)\b' % '|'.join(MONTHS), alias)
    return bool(dm and (int(dm.group(1)), dm.group(2)) != (day.day, MONTHS[day.month - 1]))


def automation_rows(autos, day, now, people=()):
    """autos = [{'entity_id','state','last_triggered' (aware datetime or None),'config' (dict or None)}]. Switched-off automations are dropped."""
    rows = []
    for a in autos:
        cfg = a.get('config')
        if not cfg or a.get('state') != 'on':
            continue
        times = _times(cfg)
        alias = str(cfg.get('alias') or a.get('entity_id') or '').strip()
        if not times or not _weekday_ok(cfg, day) or _alias_for_other_day(alias, day):
            continue
        actions = _flat(cfg.get('actions', cfg.get('action')) or '')
        who = [p for p in people if re.search(r'(?i)\b%s(?:_|\b)' % re.escape(p), str(cfg.get('id', '')) + ' ' + alias)]
        last = a.get('last_triggered')
        for t in times:
            hhmm = t if ':' in t else ''
            done = bool(last and last.astimezone(now.tzinfo).date() == day and (not hhmm or last.astimezone(now.tzinfo).strftime('%H:%M') >= hhmm))
            rows.append({'time': hhmm, 'what': alias, 'who': ', '.join(sorted(who)) or 'House',
                         'kind': 'message' if MSG.search(actions) else 'routine', 'done': done, 'auto': a.get('entity_id', '')})
    return rows


def task_rows(tasks, day):
    """Open IH tasks due today (or overdue), plus tasks due today that are done or closed. tasks = list of dicts from the Tasks API."""
    rows = []
    for t in tasks:
        due = str(t.get('due') or '')[:10]
        stage = t.get('stage')
        if not due or not isinstance(t.get('id'), int):
            continue
        finished = stage in ('done', 'closed')
        if due > day.isoformat() or (due < day.isoformat() and finished):
            continue
        what = '#%d %s' % (t['id'], str(t.get('title') or '?')[:120])
        if due < day.isoformat():
            what += ' (overdue since %s)' % due
        rows.append({'time': '', 'what': what, 'who': 'Claude', 'kind': 'check', 'done': finished, 'auto': ''})
    return rows


def overnight_row(items, day, tz, night_start='01:00'):
    """Queue items finished today before 08:00 (local) count as the night's work."""
    from store import parse
    n = failed = 0
    for i in items:
        t = parse(i.get('finished_at'))
        if t and t.astimezone(tz).date() == day and t.astimezone(tz).hour < 8:
            if i.get('status') == 'done':
                n += 1
            elif i.get('status') == 'failed':
                failed += 1
    if not n and not failed:
        return {'time': night_start, 'what': 'Overnight worker: not run yet', 'who': 'Claude', 'kind': 'overnight', 'done': False, 'auto': ''}
    what = 'Overnight worker: %d job(s) done' % n + (', %d failed' % failed if failed else '')
    return {'time': night_start, 'what': what, 'who': 'Claude', 'kind': 'overnight', 'done': True, 'auto': ''}


def backup_row(attempted, ok, day, tz):
    """attempted / ok = aware datetimes (or None) from the HA backup sensors."""
    a = attempted.astimezone(tz) if attempted else None
    o = ok.astimezone(tz) if ok else None
    if not a or a.date() != day:
        what, done, t = 'Daily backup: not run yet', False, '04:55'
    elif o and o.date() == day:
        what, done, t = 'Daily backup: done', True, a.strftime('%H:%M')
    else:
        what, done, t = 'Daily backup: attempted, not fully completed (see Settings > Backups)', False, a.strftime('%H:%M')
    return {'time': t, 'what': what, 'who': 'House', 'kind': 'backup', 'done': done, 'auto': ''}


def build(autos, tasks, items, attempted, ok, now, people=()):
    """-> {'count', 'rows', 'built'}; now = aware local datetime."""
    day, tz = now.date(), now.tzinfo
    rows = [overnight_row(items, day, tz), backup_row(attempted, ok, day, tz)] + automation_rows(autos, day, now, people) + task_rows(tasks, day)
    rows.sort(key=lambda r: (r['time'] == '', r['time'] or '99:99', r['what']))
    return {'count': len(rows), 'rows': rows, 'built': now.strftime('%H:%M'), 'kinds': list(KINDS),
            'who': sorted({w.strip() for r in rows for w in r['who'].split(',')})}


# ---- live fetch (not unit tested against a real HA; tests use fakes) ----
def _dt(text):
    try:
        return datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None


def fetch_autos(ha, clock=time.time):
    """Automation entities from the states list + their configs (config cached 5 min; a failed config read just skips that automation)."""
    out = []
    for s in ha.get('states') or []:
        eid = s.get('entity_id', '')
        if not eid.startswith('automation.'):
            continue
        aid = (s.get('attributes') or {}).get('id')
        cfg = None
        if aid:
            hit = _cfg_cache.get(aid)
            if hit and clock() - hit[0] < CONFIG_TTL_S:
                cfg = hit[1]
            else:
                try:
                    cfg = ha.get('config/automation/config/%s' % aid, timeout=10)
                except Exception:
                    cfg = None
                _cfg_cache[aid] = (clock(), cfg)
        out.append({'entity_id': eid, 'state': s.get('state'), 'last_triggered': _dt((s.get('attributes') or {}).get('last_triggered')), 'config': cfg})
    return out


def fetch_people(ha):
    """First names of the household = friendly names of the person.* entities (nothing is hard coded)."""
    out = []
    for s in ha.get('states') or []:
        if s.get('entity_id', '').startswith('person.'):
            n = str((s.get('attributes') or {}).get('friendly_name') or '').split(' ')[0]
            if n:
                out.append(n)
    return out


def fetch_all(ha, tasks_get, items, tz, clock=time.time):
    """ha = ihlib.ha.HA, tasks_get = callable -> list of task dicts (or raises), items = queue items. Missing parts become empty, never an error."""
    now = datetime.fromtimestamp(clock(), timezone.utc).astimezone(tz)
    try:
        autos = fetch_autos(ha, clock)
    except Exception:
        autos = []
    try:
        tasks = tasks_get()
    except Exception:
        tasks = []
    att, ok = _dt(ha.state('sensor.backup_last_attempted_automatic_backup')), _dt(ha.state('sensor.backup_last_successful_automatic_backup'))
    try:
        people = fetch_people(ha)
    except Exception:
        people = []
    return build(autos, tasks, items, att, ok, now, people)

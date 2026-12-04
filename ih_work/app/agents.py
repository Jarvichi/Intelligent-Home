"""Agents dashboard data from IH Work (port of the host scripts work_queue/workers_sensor.py and ai_mailbox/job_note.py).
Workers sensor: twin sensor.claude_workers_ih (the real id is sensor.claude_workers): state = number of active workers, attributes md ('Working now' lines), rows.
Job notes: Andrew's note, flag and closed state per outside-AI job id, kept in /data/jobnotes.json (same shape as the host notes.json: {id: {note, updated, flagged, closed}}).
GAP (not ported): the job DETAIL text (prompt, response, attempts) comes from the host mailbox audit log, which an add-on cannot read. It needs a data source in ih_ai_layer first.
Task text and notes are never logged."""
import json
import os
import re
import threading
import time

from store import FileStore, StoreError

LABELS = {'starting': 'Starting', 'assessing': 'Assessing', 'planning': 'Planning', 'implementing': 'Implementing', 'reporting': 'Reporting', 'reviewing': 'Reviewing'}
NAMES = {'queue': 'Work queue', 'overnight': 'Overnight worker'}
JOB_ID = re.compile(r'\d{8}-\d{6}(-\d{1,3})?')
NOTE_CAP = 2000


def working_rows(view):
    """Rows for the sensor from Workers.view()['workers'] (same keys the host script gave)."""
    return [dict(worker=w['worker'], title=w.get('title', ''), stage=w['stage'], detail=w.get('detail', ''), elapsed_s=w.get('elapsed_s', 0),
                 stalled=bool(w.get('stalled')), progress=w.get('progress', '')) for w in view.get('workers', [])]


def working_md(rows):
    if not rows:
        return 'No worker is running.'
    out = []
    for r in rows:
        stage = '**Stalled** (last: %s)' % LABELS.get(r['stage'], r['stage']) if r['stalled'] else '**%s**' % LABELS.get(r['stage'], r['stage'])
        extra = ' - '.join(x for x in (r['detail'], r.get('progress')) if x)
        out.append('- %s: %s, %s, %d min%s' % (NAMES.get(r['worker'], r['worker']), r['title'] or '(no title)', stage, max(0, r['elapsed_s'] // 60), (' (' + extra + ')') if extra else ''))
    return '\n'.join(out)


def sensor_state(view):
    rows = working_rows(view)
    return {'state': str(len(rows)), 'attributes': {'md': working_md(rows), 'rows': rows, 'icon': 'mdi:run-fast', 'friendly_name': 'Claude workers'}}


def publish(ha, entity, mode, view, log):
    """mode dry: log only. live: write the sensor."""
    s = sensor_state(view)
    if mode != 'live' or not entity:
        log('workers sensor (%s): %s active, nothing published', mode, s['state'])
        return s
    ha.post('states/' + entity, s)
    return s


class JobNotes:
    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, 'jobnotes.json')
        self.lock = threading.Lock()

    def _load(self):
        try:
            with open(self.path, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def get(self, jid):
        if not JOB_ID.fullmatch(jid or ''):
            raise StoreError('bad', 'bad job id')
        e = self._load().get(jid, {})
        return {'id': jid, 'note': e.get('note', ''), 'flagged': bool(e.get('flagged')), 'closed': bool(e.get('closed')), 'note_updated': e.get('updated', '')}

    def set(self, jid, note=None, flagged=None, closed=None):
        """Save the note and/or flag and/or closed state of one job. A missing field is left as it was."""
        if not JOB_ID.fullmatch(jid or ''):
            raise StoreError('bad', 'bad job id')
        for v in (flagged, closed):
            if v is not None and not isinstance(v, bool):
                raise StoreError('bad', 'flagged and closed must be true or false')
        if note is not None and not isinstance(note, str):
            raise StoreError('bad', 'note must be text')
        with self.lock:
            d = self._load()
            e = d.get(jid, {})
            if note is not None:
                e['note'] = note.strip()[:NOTE_CAP]
                e['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
            if flagged is not None:
                e['flagged'] = flagged
            if closed is not None:
                e['closed'] = closed
            d[jid] = e
            FileStore.write_json(self.path, d)
        return self.get(jid)

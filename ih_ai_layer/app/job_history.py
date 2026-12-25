"""Private history of outside-AI jobs (prompt, answer, tries, verdict) plus the owner's notes and flags.
Stored only in this add-on's own database (<data>/ih.db). Never exposed as entities, status or the usage lines.
Table jobs: one JSON record per id (a later record with the same id replaces the earlier one).
Table job_notes: {note, flagged, closed, updated} per id, written only from the admin ingress page."""
import json, re, threading, time
import aistore

MAX_FIELD = 20000
MAX_NOTE = 2000
ID_RE = re.compile(r'^[A-Za-z0-9_.-]{1,64}$')
_LOCK = threading.Lock()
SHORT = ('id', 'title', 'ai', 'to', 'time', 'status')


def _s(v, n=MAX_FIELD):
    return v[:n] if isinstance(v, str) else ('' if v is None else str(v)[:n])


def clean(rec):
    """Return a safe record or None. Keeps only known fields, capped in size."""
    if not isinstance(rec, dict) or not isinstance(rec.get('id'), str) or not ID_RE.match(rec['id']):
        return None
    out = {'id': str(rec['id'])}
    for k in ('title', 'ai', 'to', 'time', 'status', 'verdict'):
        out[k] = _s(rec.get(k), 300 if k != 'verdict' else 2000)
    out['prompt'] = _s(rec.get('prompt'))
    out['response'] = _s(rec.get('response'))
    tries = []
    for t in (rec.get('attempts') or [])[:20]:
        if isinstance(t, dict):
            tries.append({'ai': _s(t.get('ai'), 60), 'result': _s(t.get('result'), 40), 'error': _s(t.get('error'), 400),
                          'seconds': t['seconds'] if isinstance(t.get('seconds'), (int, float)) else None})
    out['attempts'] = tries
    for k in ('queued_at', 'sent_at', 'answered_at'):
        out[k] = _s(rec.get(k), 40)
    return out


class Store:
    def __init__(self, data='/data'):
        self.data = data

    def _db(self):
        return aistore.get(self.data).db          # opened on first use

    def _get(self, table, jid):
        row = self._db().query('SELECT json FROM %s WHERE id=?' % table, (jid,))
        return json.loads(row[0][0]) if row else None

    def _records(self):
        return {i: json.loads(j) for i, j in self._db().query('SELECT id, json FROM jobs')}

    def _notes(self):
        return {i: json.loads(j) for i, j in self._db().query('SELECT id, json FROM job_notes')}

    def ingest(self, rec):
        r = clean(rec)
        if not r:
            return False
        self._db().execute('INSERT OR REPLACE INTO jobs(id, json) VALUES(?, ?)', (r['id'], json.dumps(r)))
        return True

    def add_note(self, jid, note):
        """Store a note record only when the job has none yet."""
        self._db().execute('INSERT OR IGNORE INTO job_notes(id, json) VALUES(?, ?)', (jid, json.dumps(note)))

    def list(self, flag=None, include_closed=True):
        """Summary rows only: never contains prompt, answer or note text."""
        notes, rows = self._notes(), []
        for jid, r in self._records().items():
            n = notes.get(jid, {})
            if flag is not None and bool(n.get('flagged')) != flag:
                continue
            if not include_closed and n.get('closed'):
                continue
            row = {k: r.get(k, '') for k in SHORT}
            row.update(flagged=bool(n.get('flagged')), closed=bool(n.get('closed')), has_note=bool(n.get('note')))
            rows.append(row)
        rows.sort(key=lambda x: (x.get('time') or '', x['id']), reverse=True)
        return rows

    def detail(self, jid):
        r = self._get('jobs', jid)
        if not r:
            return None
        n = self._get('job_notes', jid) or {}
        r.update(note=n.get('note', ''), flagged=bool(n.get('flagged')), closed=bool(n.get('closed')), note_updated=n.get('updated', ''))
        return r

    def update(self, jid, note=None, flagged=None, closed=None):
        if not ID_RE.match(str(jid)) or self._get('jobs', jid) is None:
            return False
        with _LOCK, self._db().tx():                 # read-change-write in one transaction
            n = self._get('job_notes', jid) or {}
            if note is not None:
                n['note'] = _s(note, MAX_NOTE)
            if flagged is not None:
                n['flagged'] = bool(flagged)
            if closed is not None:
                n['closed'] = bool(closed)
            n['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
            self._db().execute('INSERT OR REPLACE INTO job_notes(id, json) VALUES(?, ?)', (jid, json.dumps(n)))
        return True


def import_audit(store, audit_lines, notes=None):
    """One-off: fold old audit.jsonl events (list of dicts) into job records and ingest them. Returns the job count."""
    jobs = {}
    for e in audit_lines:
        if not isinstance(e, dict) or not e.get('id'):
            continue
        j = jobs.setdefault(e['id'], {'id': e['id'], 'attempts': [], 'status': 'queued'})
        ev = e.get('event')
        j['title'] = e.get('title') or j.get('title', '')
        if ev == 'queued':
            j['queued_at'] = e.get('time', ''); j['time'] = j.get('time') or e.get('time', ''); j['to'] = e.get('to', '')
        elif ev == 'sent':
            j['prompt'] = e.get('prompt', ''); j['sent_at'] = e.get('time', ''); j['status'] = 'sent'
        elif ev == 'answered':
            j['response'] = e.get('response', ''); j['ai'] = e.get('ai', ''); j['answered_at'] = e.get('time', ''); j['status'] = 'answered'
            j['attempts'].append({'ai': e.get('ai', ''), 'result': 'answered'})
        elif ev in ('retry', 'failed'):
            j['attempts'].append({'ai': e.get('ai', ''), 'result': ev, 'error': e.get('error', '')})
            if ev == 'failed':
                j['status'] = 'failed'
        elif ev == 'refused':
            j['status'] = 'refused'; j['prompt'] = e.get('prompt', '')
    n = 0
    for j in jobs.values():
        if store.ingest(j):
            n += 1
    if notes and isinstance(notes, dict):
        for jid, v in notes.items():
            if jid in jobs and isinstance(v, dict):
                store.add_note(jid, {'note': _s(v.get('note'), MAX_NOTE), 'flagged': bool(v.get('flagged')), 'closed': bool(v.get('closed')), 'updated': _s(v.get('updated'), 30)})
    return n

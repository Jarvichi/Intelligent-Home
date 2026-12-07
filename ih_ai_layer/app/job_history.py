"""Private history of outside-AI jobs (prompt, answer, tries, verdict) plus the owner's notes and flags.
Stored only in this add-on's own data folder. Never exposed as entities, status or the usage lines.
jobs.jsonl: one JSON record per line (a later line with the same id replaces the earlier one).
notes.json: {id: {note, flagged, closed, updated}} written only from the admin ingress page."""
import json, os, re, tempfile, threading, time

JOBS, NOTES = 'jobs.jsonl', 'notes.json'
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
        self.jobs, self.notes = os.path.join(data, JOBS), os.path.join(data, NOTES)

    def _records(self):
        recs = {}
        try:
            with open(self.jobs, encoding='utf-8') as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(r, dict) and r.get('id'):
                        recs[r['id']] = r
        except OSError:
            pass
        return recs

    def _notes(self):
        try:
            with open(self.notes, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_notes(self, d):
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.notes) or '.')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(d, f)
        os.replace(tmp, self.notes)

    def ingest(self, rec):
        r = clean(rec)
        if not r:
            return False
        with _LOCK:
            with open(self.jobs, 'a', encoding='utf-8') as f:
                f.write(json.dumps(r) + '\n')
        return True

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
        r = self._records().get(jid)
        if not r:
            return None
        n = self._notes().get(jid, {})
        r = dict(r)
        r.update(note=n.get('note', ''), flagged=bool(n.get('flagged')), closed=bool(n.get('closed')), note_updated=n.get('updated', ''))
        return r

    def update(self, jid, note=None, flagged=None, closed=None):
        if not ID_RE.match(str(jid)) or jid not in self._records():
            return False
        with _LOCK:
            d = self._notes()
            n = d.get(jid, {})
            if note is not None:
                n['note'] = _s(note, MAX_NOTE)
            if flagged is not None:
                n['flagged'] = bool(flagged)
            if closed is not None:
                n['closed'] = bool(closed)
            n['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
            d[jid] = n
            self._save_notes(d)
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
        with _LOCK:
            d = store._notes()
            for jid, v in notes.items():
                if jid in jobs and isinstance(v, dict) and jid not in d:
                    d[jid] = {'note': _s(v.get('note'), MAX_NOTE), 'flagged': bool(v.get('flagged')), 'closed': bool(v.get('closed')), 'updated': _s(v.get('updated'), 30)}
            store._save_notes(d)
    return n

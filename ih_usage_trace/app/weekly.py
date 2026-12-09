"""ih_usage_trace weekly report: Claude token use split by kind, model, day and component for the last 7 days.
Ported from the old usage_by_session.py --report. The output field names are the same as the old usage_weekly/latest.json:
  date, total, by_kind_pct, by_model, by_day, by_component, files, units.
build_report() reads Claude session transcripts (*.jsonl) under a folder. Only counts are kept: no message text leaves this
module (the first message is used in memory to tell the kind of session apart, then dropped). Stdlib only."""
import collections
import glob
import json
import os
import re
import time

W = {'in': 1, 'cw': 1.25, 'cr': 0.1, 'out': 5}
PR = {'opus': 5, 'fable': 5, 'sonnet': 3, 'haiku': 1}     # relative input price guess (same as the old script)
UNITS = 'relative API-price equivalents, not money'
FIELDS = ('date', 'total', 'by_kind_pct', 'by_model', 'by_day', 'by_component', 'files', 'units')
MAX_KEYS = 60
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def fam(m):
    m = (m or '').lower()
    for k in ('opus', 'fable', 'sonnet', 'haiku'):
        if k in m:
            return k
    return m or '?'


def kind(first, sub):
    first = first or ''
    if sub:
        return 'subagents'
    if 'Fresh start (automatic restart' in first:
        return 'discord session'
    if 'THE HOUSE MAILBOX' in first or 'brain inbox' in first.lower():
        return 'inbox/mailbox'
    if first.startswith('Reminder: send your reply FIRST'):
        return 'persona chats'
    return 'terminal / queue / other'


def transcript_files(root):
    return glob.glob(os.path.join(root, '*', '*.jsonl')) + glob.glob(os.path.join(root, '*', '*', 'subagents', '*.jsonl'))


def readable(root):
    """True if the transcript folder is visible to this process and holds at least one transcript."""
    try:
        return os.path.isdir(root) and bool(transcript_files(root))
    except OSError:
        return False


def read_file(path, cut_day):
    """One transcript -> (first_text, {cost, in, cw, cr, out}, {model: cost}, {day: cost}, turns) or None if no usage."""
    first = None
    tot = collections.Counter()
    models = collections.Counter()
    days = collections.Counter()
    seen = set()
    turns = 0
    with open(path, errors='ignore') as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict):
                continue
            ts = d.get('timestamp') or ''
            if ts and ts[:10] < cut_day:
                continue
            if d.get('type') == 'user' and first is None:
                c = (d.get('message') or {}).get('content')
                if isinstance(c, list):
                    c = ' '.join(x.get('text', '') for x in c if isinstance(x, dict))
                first = (c or '')[:90].replace('\n', ' ') if isinstance(c, str) or c is None else ''
            if d.get('type') == 'assistant':
                m = d.get('message') or {}
                u = m.get('usage')
                mid = m.get('id')
                if not isinstance(u, dict) or mid in seen:
                    continue
                seen.add(mid)
                turns += 1
                fm = fam(m.get('model'))
                if fm == '<synthetic>':
                    continue
                n = {k: u.get(v, 0) or 0 for k, v in (('in', 'input_tokens'), ('cw', 'cache_creation_input_tokens'),
                                                       ('cr', 'cache_read_input_tokens'), ('out', 'output_tokens'))}
                c = sum(n[k] * W[k] for k in W) * PR.get(fm, 3) / 1e6
                tot['cost'] += c
                for k in n:
                    tot[k] += n[k]
                models[fm] += c
                days[ts[:10]] += c
    return (first, dict(tot), dict(models), dict(days), turns) if turns else None


def build_report(root, now=None, days=7):
    """Scan the transcripts changed in the last `days` days. -> report dict with the old field names."""
    now = time.time() if now is None else now
    cut = now - days * 86400
    cut_day = time.strftime('%Y-%m-%d', time.gmtime(cut))
    rows = []
    for f in transcript_files(root):
        try:
            if os.path.getmtime(f) < cut:
                continue
            r = read_file(f, cut_day)
        except OSError:
            continue
        if r:
            rows.append((r[1].get('cost', 0), r[0], r[2], r[3], r[1], 'subagents' in f))
    total = sum(r[0] for r in rows)
    bm, bd, comp, by = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    for cost, first, models, dd, tot, sub in rows:
        for k, v in models.items():
            bm[k] += v
        for k, v in dd.items():
            bd[k] += v
        p = PR.get(max(models, key=models.get), 3) if models else 3
        comp['cache_read'] += tot.get('cr', 0) * .1 * p / 1e6
        comp['cache_write'] += tot.get('cw', 0) * 1.25 * p / 1e6
        comp['output'] += tot.get('out', 0) * 5 * p / 1e6
        comp['input'] += tot.get('in', 0) * p / 1e6
        by[kind(first, sub)] += cost
    return {'date': time.strftime('%Y-%m-%d', time.localtime(now)), 'total': round(total, 1),
            'by_kind_pct': {k: round(v / total * 100) for k, v in by.most_common()} if total else {},
            'by_model': {k: round(v, 1) for k, v in bm.items()}, 'by_day': {k: round(v, 1) for k, v in sorted(bd.items())},
            'by_component': {k: round(v, 1) for k, v in comp.items()}, 'files': len(rows), 'units': UNITS}


class BadReport(ValueError):
    pass


def _num_map(v, name):
    if not isinstance(v, dict) or len(v) > MAX_KEYS:
        raise BadReport('%s must be an object of numbers' % name)
    out = {}
    for k, x in v.items():
        if not isinstance(k, str) or isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or abs(x) > 1e9:
            raise BadReport('%s has a bad entry' % name)
        out[k[:60]] = x
    return out


def clean_report(body):
    """Check a report posted by the old collector and keep only the known fields (same names as latest.json)."""
    if not isinstance(body, dict):
        raise BadReport('body must be a JSON object')
    extra = sorted(set(body) - set(FIELDS))
    if extra:
        raise BadReport('unknown field: %s' % ', '.join(str(x)[:30] for x in extra[:3]))
    date = body.get('date')
    if not isinstance(date, str) or not DATE_RE.match(date):
        raise BadReport('date must be YYYY-MM-DD')
    total, files = body.get('total'), body.get('files', 0)
    if isinstance(total, bool) or not isinstance(total, (int, float)) or total != total or abs(total) > 1e9:
        raise BadReport('total must be a number')
    if isinstance(files, bool) or not isinstance(files, int) or files < 0:
        raise BadReport('files must be a whole number')
    return {'date': date, 'total': total, 'by_kind_pct': _num_map(body.get('by_kind_pct', {}), 'by_kind_pct'),
            'by_model': _num_map(body.get('by_model', {}), 'by_model'), 'by_day': _num_map(body.get('by_day', {}), 'by_day'),
            'by_component': _num_map(body.get('by_component', {}), 'by_component'), 'files': files, 'units': UNITS}


def due(now, last_date):
    """True on Sunday from 06:00 local time if no report is stored for today's date yet."""
    t = time.localtime(now)
    return t.tm_wday == 6 and t.tm_hour >= 6 and last_date != time.strftime('%Y-%m-%d', t)

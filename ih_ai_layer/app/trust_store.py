"""Pushed AI trust test results (POST /trust, admin token). Own file in the data folder: trust_pushed.json.

Fixed fields only: month, date, dry, forced and per AI: agent, test mark, scored count, 'made things up' flag. No question or answer text is ever accepted or kept.
Keeps the latest run per month, newest 12 months. A dry or forced run never replaces a real run of the same month."""
import json, os, re, threading

FILE = 'trust_pushed.json'
KEEP = 12
MAX_AGENTS = 30
_lock = threading.Lock()


def _num(v, lo=0, hi=100):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v < lo or v > hi:
        return None
    return int(round(v))


def clean(obj):
    """-> a safe record, or None when the payload is not usable. Unknown fields are dropped."""
    if not isinstance(obj, dict):
        return None
    month, date = str(obj.get('month') or ''), str(obj.get('date') or '')
    if not re.fullmatch(r'\d{4}-\d{2}', month) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        return None
    agents = obj.get('agents')
    if not isinstance(agents, list) or len(agents) > MAX_AGENTS:
        return None
    rows = []
    for a in agents:
        if not isinstance(a, dict) or not re.fullmatch(r'[a-z0-9_]{1,40}', str(a.get('agent') or '')):
            return None
        test = a.get('test')
        if test is not None and _num(test) is None:
            return None
        rows.append({'agent': a['agent'], 'test': None if test is None else _num(test), 'scored': _num(a.get('scored'), 0, 1000) or 0,
                     'invented': a.get('invented') is True})
    return {'month': month, 'date': date, 'dry': obj.get('dry') is not False, 'forced': obj.get('forced') is True, 'rows': rows}


def _load(data_dir):
    try:
        with open(os.path.join(data_dir, FILE)) as f:
            v = json.load(f)
        return v if isinstance(v, list) else []
    except (OSError, ValueError):
        return []


def ingest(data_dir, obj):
    """-> (ok, error text). Stores the record by month, newest KEEP months."""
    rec = clean(obj)
    if rec is None:
        return False, 'bad fields'
    with _lock:
        hist = _load(data_dir)
        old = next((h for h in hist if h.get('month') == rec['month']), None)
        if old and not old.get('dry') and (rec['dry'] or rec['forced']):
            return True, 'kept the real run for this month'
        hist = [h for h in hist if h.get('month') != rec['month']] + [rec]
        hist = sorted(hist, key=lambda h: h['month'])[-KEEP:]
        path = os.path.join(data_dir, FILE)
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(hist, f)
        os.replace(tmp, path)
    return True, ''


def history(data_dir):
    return sorted(_load(data_dir), key=lambda h: h.get('month', ''))


def latest_scores(data_dir):
    """Same shape as the old child's GET /scores ({'ok','date','dry','rows'}), or None when nothing was pushed yet."""
    h = history(data_dir)
    if not h:
        return None
    r = h[-1]
    return {'ok': True, 'month': r['month'], 'date': r['date'], 'dry': r['dry'], 'rows': r['rows']}

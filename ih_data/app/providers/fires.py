"""Fires provider: when the log burner was lit, read from the Fire Advisor plugin of ih_jobs (the owner keeps the history; this hub only reads it).

Options: `fires_url` (the plugin address, for example http://<host>:<port>/plugin/fire_advisor; empty = topic off) and `fires_token` (the plugin files token).
Neither is written in the repository. The token is sent only to fires_url and never returned or logged; errors are generic.
params: days=<1..3650> optional (only fires that started in the last N days), limit=<1..500> optional (newest N).
Only the start, end, room, temperatures and outside temperature are passed on; who was at home is NOT.
"""
import json, re, time, urllib.request
from datetime import datetime, timezone

TOPIC = 'fires'
DESCRIPTION = 'Log-burner fires from the Fire Advisor: start, end, room, room and outside temperature. params: days, limit. Newest first.'
MAX_BODY = 1_000_000
KEEP = ('start', 'end', 'room', 'temp_from', 'temp_to', 'outside_c')
URL = re.compile(r'^https?://[A-Za-z0-9._:\-\[\]]+(/[A-Za-z0-9._~/\-]*)?$')


def _ts(s):
    try:
        return datetime.fromisoformat(str(s)).astimezone(timezone.utc).timestamp()
    except (ValueError, TypeError):
        return None


class Fires:
    def __init__(self, opts, clock=time.time, opener=None):
        self.url = str(opts.get('fires_url') or '').strip().rstrip('/')
        self.token = str(opts.get('fires_token') or '').strip()
        self.clock = clock
        self.opener = opener or urllib.request.build_opener().open

    def load(self):
        if not self.url or not self.token or not URL.match(self.url):
            raise ValueError('fires not set up')
        req = urllib.request.Request(self.url + '/file/fires.json', headers={'Authorization': 'Bearer ' + self.token})
        with self.opener(req, timeout=12) as r:
            raw = r.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise RuntimeError('too big')
        rows = json.loads(raw)
        if not isinstance(rows, list) or any(not isinstance(x, dict) or not isinstance(x.get('start'), str) for x in rows):
            raise RuntimeError('bad shape')
        return rows


def _int(v, lo, hi):
    if v in (None, ''):
        return None
    try:
        n = int(str(v))
    except ValueError:
        raise ValueError('bad number')
    if not lo <= n <= hi:
        raise ValueError('number out of range')
    return n


def _row(x):
    end = x.get('end') or (datetime.fromtimestamp(x['end_ts'], timezone.utc).isoformat(timespec='minutes') if isinstance(x.get('end_ts'), (int, float)) else None)
    out = {k: x.get(k) for k in KEEP if k != 'end'}
    out['end'] = end
    return out


def get(f, params, now):
    days, limit = _int(params.get('days'), 1, 3650), _int(params.get('limit'), 1, 500)
    rows = f.load()
    keep = []
    for x in rows:
        t = _ts(x['start'])
        if t is None or (days and t < now - days * 86400):
            continue
        keep.append((t, _row(x)))
    keep.sort(key=lambda p: p[0], reverse=True)
    out = [r for _, r in keep][:limit] if limit else [r for _, r in keep]
    return {'count': len(out), 'fires': out}


def text(d):
    if not d.get('fires'):
        return 'No fires.'
    return '\n'.join('- %s %s' % (x['start'], x.get('room') or '') for x in d['fires'])

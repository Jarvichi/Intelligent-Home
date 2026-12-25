"""Seeing jobs through (task #762): a persona's tasks in ih_tasks through its limited token, and which of them are stuck.

The token (option tasks_token) only reaches ih_tasks /mine: raise, read own, comment, remind. It can never approve anything."""
import calendar, json, time, urllib.error, urllib.request

PERSONAS = ('clara',)
STUCK_S = 3 * 86400                     # no movement for this long = stuck
CHECK_EVERY_S = 3600
OPEN = ('todo', 'planning', 'approved', 'implementing', 'verifying')


def call(opts, method, path, body=None, opener=urllib.request.urlopen):
    """-> (status, reply or None). status 0 = not set up or not reachable."""
    url, tok = opts.get('tasks_url'), opts.get('tasks_token')
    if not url or not tok:
        return 0, {'error': 'the job tracker is not set up (tasks_token is empty)'}
    req = urllib.request.Request(url + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})
    try:
        with opener(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b'{}')
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, OSError, ValueError) as e:
        return 0, {'error': 'the job tracker did not answer (%s)' % type(e).__name__}


def stuck(tasks, nudged, now):
    """-> (the open tasks to nudge about now, the new nudged memory {number: moved_at}). One nudge per standstill: quiet until moved_at changes."""
    out, keep = [], {}
    for t in tasks:
        if t.get('stage') not in OPEN:
            continue
        n, moved = str(t['id']), t.get('moved_at') or ''
        try:
            age = now - calendar.timegm(time.strptime(moved[:19], '%Y-%m-%dT%H:%M:%S'))
        except ValueError:
            continue
        if nudged.get(n) == moved:
            keep[n] = moved
        elif age >= STUCK_S:
            out.append(t)
            keep[n] = moved
    return out, keep

"""Replay of the logged signal, cues and labels (task #727 part 2). Read-only: nothing here writes.

Pure functions over rows already fetched, so they are tested without a database or a clock.
A replay slot is one prediction window (STEP seconds) starting at a multiple of the slot length; a long range uses
longer slots so a reply stays small (at most MAX_SLOTS)."""
import calendar
import math
import time

import training as T

MAX_SLOTS = 400
MAX_RANGE_S = 7 * 86400


def slot_len(t0, t1):
    """Seconds between two replay points: a whole number of STEP windows, so that at most MAX_SLOTS points come back."""
    n = math.ceil((t1 - t0) / MAX_SLOTS / T.STEP)
    return max(1, n) * T.STEP


def label_at(stretch_list, t):
    """The room of the settled stretch that contains t, else None. stretch_list: [(start, end, room)]."""
    for a, b, r in stretch_list:
        if a <= t < b:
            return r
    return None


def predict_window(fetch, cues, model, devs, rooms, boards, adj, motion, t):
    """Best room of the window [t, t+STEP): signal model plus motion, no travel rule. None when nothing was heard or no room stands out."""
    path, scores, seen = T.predict(fetch, cues, model, devs, rooms, boards, adj, motion, t, t + T.STEP, use_travel=False)
    if not seen or not scores or max(scores.values()) - min(scores.values()) < T.MIN_SPREAD:
        return None
    return path[-1]


def score(pairs):
    """pairs: [(predicted or None, labelled)] -> {'windows', 'matched', 'score'}; windows with no prediction count as misses."""
    n = len(pairs)
    hit = sum(1 for p, l in pairs if p is not None and p == l)
    return {'windows': n, 'matched': hit, 'score': round(hit / n, 3) if n else None}


def build(fetch, cues, labels, model, person, devs, rooms, boards, adj, motion, t0, t1):
    """The replay of one person from t0 to t1.
    labels: [(ts, person, room)] sorted. -> {'from','to','slot_s','points':[{t, dbm:{board: mean dbm}, pred, label, match}],
    'cues':[[ts, entity, state]], 'labels':[{ts, room}], 'score'}.
    `label` is set only inside a settled stretch of a real room (the same rule the model trains on), and only there is `match` set."""
    t0 = int(t0) // T.STEP * T.STEP
    t1 = max(int(t1), t0 + T.STEP)
    step = slot_len(t0, t1)
    st = T.stretches(labels, person, rooms)
    points, pairs = [], []
    for t in range(t0, t1, step):
        rows = fetch(t, t + T.STEP)
        dbm = {}
        for b in boards:
            vals = [v for _ts, bb, w, v in rows if w in devs and bb == b]
            if vals:
                dbm[b] = round(sum(vals) / len(vals), 1)
        pred = predict_window(fetch, cues, model, devs, rooms, boards, adj, motion, t) if dbm else None
        lab = label_at(st, t)
        match = None if lab is None else (pred is not None and pred == lab)
        if lab is not None:
            pairs.append((pred, lab))
        points.append({'t': t, 'dbm': dbm, 'pred': pred, 'label': lab, 'match': match})
    return {'from': t0, 'to': t1, 'slot_s': step, 'points': points,
            'cues': [[ts, e, s] for ts, e, s in cues if t0 <= ts < t1][:2000],
            'labels': [{'ts': ts, 'room': r} for ts, p, r in labels if p == person and t0 <= ts < t1],
            'score': score(pairs)}


def day_scores(fetch, cues, labels, model, person, devs, rooms, boards, adj, motion, offset_min=0):
    """Match score per local day (offset_min = minutes east of UTC) over every labelled settled window of the person.
    -> [{'day': 'YYYY-MM-DD', 'from', 'to', 'windows', 'matched', 'score', 'labels'}], oldest first."""
    days = {}
    for a, b, room in T.stretches(labels, person, rooms):
        for t in range(int(a), int(b) - T.STEP + 1, T.STEP):
            day = _day(t, offset_min)
            d = days.setdefault(day, {'pairs': [], 'labels': set()})
            d['labels'].add(a)
            d['pairs'].append((predict_window(fetch, cues, model, devs, rooms, boards, adj, motion, t) if _heard(fetch, devs, t) else None, room))
    out = []
    for day in sorted(days):
        s = score(days[day]['pairs'])
        start = _day_start(day, offset_min)
        out.append({'day': day, 'from': start, 'to': start + 86400, 'labels': len(days[day]['labels']), **s})
    return out


def _heard(fetch, devs, t):
    return any(w in devs for _ts, _b, w, _v in fetch(t, t + T.STEP))


def _day(t, offset_min):
    return time.strftime('%Y-%m-%d', time.gmtime(t + offset_min * 60))


def _day_start(day, offset_min):
    return calendar.timegm(time.strptime(day, '%Y-%m-%d')) - offset_min * 60

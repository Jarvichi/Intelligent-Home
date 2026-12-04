"""Check-in planner (pure functions, no network, no files). Ported from the host planner and made generic per persona.
Times are minutes after midnight in the add-on time zone. The Assistant class does the reading (calendars, meal sensor) and the storing."""
import random, re

GAP_DEFAULT_H = 3
PAD = 10              # minutes of padding around a calendar event
MEAL_DEFAULT = [(12 * 60 + 30, 13 * 60 + 30), (18 * 60, 19 * 60 + 15)]
MIN_FREE = 20         # a free window shorter than this is not used


def hm(m):
    return '%02d:%02d' % (m // 60, m % 60)


def mins(s):
    return int(s[:2]) * 60 + int(s[3:])


def meal_windows(eat_min=None):
    """Default meal windows; with a planned eat time: that time -60..+45 min replaces any default window within 90 min of it."""
    meals = list(MEAL_DEFAULT)
    if eat_min is not None:
        meals = [m for m in meals if not (m[0] <= eat_min <= m[1] or abs(m[0] - eat_min) < 90)] + [(max(0, eat_min - 60), min(24 * 60, eat_min + 45))]
    return meals


def event_window(a, b):
    return (max(0, a - PAD), min(24 * 60, b + PAD))


def free_windows(wake, busy, in_quiet=None):
    """[(a, b)] inside the wake window with busy spans cut out; windows under MIN_FREE dropped."""
    cur = [wake]
    for x, y in busy:
        nxt = []
        for p, q in cur:
            if y <= p or x >= q:
                nxt.append((p, q))
            else:
                if x > p:
                    nxt.append((p, x))
                if y < q:
                    nxt.append((y, q))
        cur = nxt
    return [w for w in cur if w[1] - w[0] >= MIN_FREE]


DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']


def parse_window(text):
    """'mon-fri 09:00-17:00' / 'sat,sun 10:00-12:00' / 'daily 12:00-13:00' -> (set of weekday numbers, start_min, end_min) or None."""
    try:
        d, t = str(text).strip().lower().split()
        a, b = t.split('-')
        if not (re.match(r'^\d{1,2}:\d{2}$', a) and re.match(r'^\d{1,2}:\d{2}$', b)):
            return None
        a, b = mins(a.zfill(5)), mins(b.zfill(5))
        if not (0 <= a < b <= 24 * 60):
            return None
        days = set()
        if d == 'daily':
            days = set(range(7))
        else:
            for part in d.split(','):
                if '-' in part:
                    x, y = part.split('-')
                    i, j = DAYS.index(x), DAYS.index(y)
                    days |= set(range(i, j + 1)) if i <= j else set(range(i, 7)) | set(range(0, j + 1))
                else:
                    days.add(DAYS.index(part))
        return days, a, b
    except (ValueError, TypeError):
        return None


def windows_for(texts, weekday):
    return [(a, b) for w in (parse_window(t) for t in texts) if w for d, a, b in [w] if weekday in d]


def subtract(spans, cuts):
    """Remove the `cuts` spans from `spans`."""
    cur = list(spans)
    for x, y in cuts:
        nxt = []
        for p, q in cur:
            if y <= p or x >= q:
                nxt.append((p, q))
            else:
                if x > p:
                    nxt.append((p, x))
                if y < q:
                    nxt.append((y, q))
        cur = nxt
    return cur


def parse_perday(v):
    """2 / '2' / '2-3' -> (lo, hi) clamped to 0..4, or None."""
    m = re.match(r'^\s*([0-4])\s*(?:-\s*([0-4]))?\s*$', str(v))
    if not m:
        return None
    lo = int(m.group(1)); hi = int(m.group(2)) if m.group(2) else lo
    return (min(lo, hi), max(lo, hi))


def perday_option(v):
    """Normalised option value: int, or 'lo-hi' text; default 2."""
    r = parse_perday(v if v is not None else 2)
    return 2 if r is None else (r[0] if r[0] == r[1] else '%d-%d' % r)


def pick_target(v, seed):
    lo, hi = parse_perday(v) or (2, 2)
    return random.Random(seed).randint(lo, hi)


def make_plan(seed, wake, busy, agreed, target, gap_min, floor, quiet_fn=None, keep=()):
    """Plan for one day. agreed: list of 'HH:MM' (kept first, always). Then random slots up to `target` in total, inside the
    free windows, >= gap_min apart from every other slot, not before `floor`, not in quiet hours. Deterministic for a seed."""
    rng = random.Random(seed)
    slots = [dict(k) for k in keep]
    slots += [{'time': t, 'kind': 'agreed', 'status': 'pending'} for t in sorted(set(agreed)) if not any(k['time'] == t for k in slots)]
    free = free_windows(wake, busy)
    tries = 0
    while len(slots) < target and tries < 300:
        tries += 1
        cand = [(max(a, floor), b) for a, b in free if b - max(a, floor) >= 15]
        if not cand:
            break
        a, b = rng.choice(cand)
        t = rng.randrange(a, b - 5)
        t -= t % 5
        if quiet_fn and quiet_fn(t):
            continue
        if all(abs(t - mins(o['time'])) >= gap_min for o in slots) and wake[0] <= t <= wake[1]:
            slots.append({'time': hm(t), 'kind': 'random', 'status': 'pending'})
    slots.sort(key=lambda x: x['time'])
    return slots


# ---- adaptive check-ins (0.33.0, shadow only): learn from reply TIMES, never from message text ----
REPLY_WINDOW_MIN = 90      # a reply within this many minutes of a check-in counts as an answer
PRIOR_SCORE = 0.3          # starting guess for an hour with no history
PRIOR_WEIGHT = 2.0         # how many "virtual" check-ins the starting guess is worth
EXPLORE_EVERY = 5          # about 1 slot in 5 ignores the score, so new good times are found
ADAPT_GAP_H = 2.0


def parse_target(v):
    """'5-7' / 6 / '6' -> (lo, hi) clamped to 0..12, or None. Default for bad input is (5, 7)."""
    m = re.match(r'^\s*(\d{1,2})\s*(?:-\s*(\d{1,2}))?\s*$', str(v))
    if not m:
        return None
    lo = int(m.group(1)); hi = int(m.group(2)) if m.group(2) else lo
    return (min(12, min(lo, hi)), min(12, max(lo, hi)))


def target_option(v):
    r = parse_target(v if v is not None else '5-7')
    return '5-7' if r is None else (str(r[0]) if r[0] == r[1] else '%d-%d' % r)


def pick_adaptive_target(v, seed):
    lo, hi = parse_target(v) or (5, 7)
    return random.Random(seed).randint(lo, hi)


def reply_scores(sent, received, tz_offset_fn=None):
    """Score 0..1 per (weekday, hour) of the week from timestamps only.
    sent: unix times of check-ins; received: unix times of the person's messages. A check-in is answered if a message follows within
    REPLY_WINDOW_MIN; an answer scores 1 - delay/REPLY_WINDOW_MIN (fast = high), no answer scores 0. The hour's score is the average,
    pulled toward PRIOR_SCORE while there is little history. tz_offset_fn(ts) -> (weekday, hour) in local time."""
    import datetime as _dt
    loc = tz_offset_fn or (lambda t: (lambda d: (d.weekday(), d.hour))(_dt.datetime.fromtimestamp(t, _dt.timezone.utc)))
    recv = sorted(received)
    acc = {}
    for t in sorted(sent):
        nxt = next((r for r in recv if r > t), None)
        delay = (nxt - t) / 60.0 if nxt is not None else None
        sc = 0.0 if delay is None or delay > REPLY_WINDOW_MIN else 1.0 - delay / REPLY_WINDOW_MIN
        tot, n = acc.get(loc(t), (0.0, 0))
        acc[loc(t)] = (tot + sc, n + 1)
    return {k: (tot + PRIOR_SCORE * PRIOR_WEIGHT) / (n + PRIOR_WEIGHT) for k, (tot, n) in acc.items()}


def hour_score(scores, weekday, minute):
    return scores.get((weekday, minute // 60), PRIOR_SCORE)


def parse_reason_window(v):
    """'17:30-19:30' -> (start_min, end_min) or None (off / bad). Used for the health and Friday-pulse reasons."""
    m = re.match(r'^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$', str(v or ''))
    if not m: return None
    a, b = int(m[1]) * 60 + int(m[2]), int(m[3]) * 60 + int(m[4])
    return (a, b) if 0 <= a < b <= 24 * 60 else None


def reason_slots(rng, free, window, why, gap_min, taken, quiet_fn=None, wake=None):
    """One slot with a named reason inside `window` (a 'health' check-in, the 'friday_pulse'), placed in a free stretch of the day.
    None when no free time is left in the window."""
    spans = [(max(a, window[0]), min(b, window[1])) for a, b in free]
    spans = [(a, b) for a, b in spans if b - a >= 10]
    for _ in range(60):
        if not spans: return None
        a, b = rng.choice(spans)
        t = rng.randrange(a, b - 4); t -= t % 5
        if quiet_fn and quiet_fn(t): continue
        if wake and not (wake[0] <= t <= wake[1]): continue
        if any(abs(t - mins(o['time'])) < gap_min for o in taken): continue
        return {'time': hm(t), 'why': why, 'score': None}
    return None


def make_adaptive_plan(seed, wake, busy, target, gap_min, floor, scores, weekday, quiet_fn=None, away=False, reasons=None, taken=None):
    """Slots the adaptive planner WOULD pick for one day: [{'time','why','score'}]. Same gates as make_plan (wake window, busy and meal
    spans in `busy`, quiet hours, minimum gap, not before `floor`); away = none. Slots are drawn weighted by the hour's reply score;
    about 1 in EXPLORE_EVERY is drawn uniformly (exploration). The target is a ceiling, never a quota."""
    if away or target <= 0:
        return []
    rng = random.Random(seed)
    free = free_windows(wake, busy)
    slots = []
    fixed = [{'time': x} if isinstance(x, str) else x for x in (taken or [])]   # slots already in the plan (kept / agreed): only used for the gap
    # named reasons first (they count toward the target): reasons = [(why, (start_min, end_min), weekdays or None)]
    for why, window, days in (reasons or []):
        if days is not None and weekday not in days: continue
        if len(slots) >= target: break
        r = reason_slots(rng, [(max(a, floor), b) for a, b in free], window, why, gap_min, slots + fixed, quiet_fn, wake)
        if r: slots.append(r)
    tries = 0
    while len(slots) < target and tries < 400:
        tries += 1
        cand = [(max(a, floor), b) for a, b in free if b - max(a, floor) >= 15]
        if not cand:
            break
        explore = rng.randrange(EXPLORE_EVERY) == 0
        a, b = rng.choice(cand)
        t = rng.randrange(a, b - 5)
        t -= t % 5
        if quiet_fn and quiet_fn(t):
            continue
        if not (wake[0] <= t <= wake[1]) or any(abs(t - mins(o['time'])) < gap_min for o in slots + fixed):
            continue
        sc = hour_score(scores, weekday, t)
        if not explore and rng.random() > max(0.05, sc):
            continue
        slots.append({'time': hm(t), 'why': 'explore' if explore else 'score %.2f' % sc, 'score': round(sc, 2)})
    slots.sort(key=lambda x: x['time'])
    return slots

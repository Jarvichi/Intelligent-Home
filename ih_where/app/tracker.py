"""Forward filter pieces for Where 2.0 (pure functions, no I/O).

Andrew's model, 20 Dec 2026:
  Predict      where a person can go next (reach_set, leak)
  Deduce       one motion event belongs to ONE candidate person (assign)
  Triangulate  BLE only chooses WHO among the candidates and never moves anyone alone (BLE is applied to a belief, it never
               adds a room the belief rules out)
  Presence     a TV / light / hint is a reason to STAY (leak is suppressed there), never motion
  Motion       real rising edges, processed in time order, each subject to Predict

A belief is {room: probability} over the canonical rooms. Rooms the belief gives probability 0 stay impossible until a motion
event (or the person correcting us) opens them.
"""
REACH_MIN = 0.05      # a person is a candidate for an event when this much of their belief can reach the event's room
ASSIGN_MIN = 0.55     # a choice among several candidates needs this posterior, else the event is ambiguous
MAX_HOPS = 3          # sensorless rooms that can be crossed without any sensor firing
MIN_HOP_S = 2.0       # one person cannot fire two different rooms closer than this
LEAK = 0.002          # per 30 s tick: mass of a sensorless room that drifts to a neighbour that fires no sensor
PRESENCE_STAY = 0.1   # leak multiplier in a room where a TV / light / hint says it is in use
RULE_X = 4.0          # identity rule (room motion is this person): weight multiplier
SEED_MIN = 0.05       # a model-only seed keeps rooms with at least this share
SEED_CAP = 0.6        # a model-only seed never gives one room more than this; the rest is spread over every room so motion can correct it
BLE_FLOOR = 0.001     # BLE never zeroes a room the belief allows
UNTRAINED_FACTOR = 0.5  # a room with no training data: the signal can neither confirm nor exclude it
BLE_MIX = 0.1         # an event candidate's BLE factor is BLE_MIX + (1 - BLE_MIX) * share near the event
NEUTRAL_BLE = 0.5     # no device or no reading: neutral factor


def normalize(b):
    z = sum(b.values())
    return {r: v / z for r, v in b.items() if v > 0} if z > 0 else {}


def uniform(rooms):
    rooms = list(rooms)
    return {r: 1.0 / len(rooms) for r in rooms} if rooms else {}


def top(b, weak=()):
    """(room, probability) of the most likely room, or (None, 0). Ties go to a room not in `weak` (pathway rooms never win a tie
    against a normal room), then to the alphabetically first room (deterministic)."""
    if not b:
        return None, 0.0
    r = min(b, key=lambda k: (-round(b[k], 9), k in weak, k))
    return r, b[r]


def reach_set(room, adj, sensed, max_hops=MAX_HOPS):
    """Rooms a person can come from to cause an event in `room`: the room itself, its neighbours, and (through rooms with no
    sensor, where leaving fires nothing) their neighbours, up to max_hops. A sensed neighbour stops the walk: its own sensor
    would have fired on the way."""
    seen, level = {room}, [room]
    for hop in range(max_hops):
        nxt = []
        for x in level:
            for n in adj.get(x, ()):
                if n not in seen:
                    seen.add(n)
                    if n not in sensed:
                        nxt.append(n)
        level = nxt
        if not level:
            break
    return seen


def mass(belief, rooms):
    return sum(belief.get(r, 0.0) for r in rooms)


def leak(belief, adj, sensed, active, presence=(), rate=LEAK):
    """One tick of Predict without any event: probability slowly drifts from a sensorless room to a neighbour that fires no sensor
    on entry (another sensorless room, or a sensed room whose sensor is already on and so gives no new edge). Rooms in use
    (presence) hold on to their people. Nothing else moves without an event."""
    out = dict(belief)
    for r, p in belief.items():
        if r in sensed or p <= 0:
            continue
        targets = [n for n in sorted(adj.get(r, ())) if n not in sensed or n in active]
        if not targets:
            continue
        out_p = p * rate * (PRESENCE_STAY if r in presence else 1.0)
        out[r] = out.get(r, 0.0) - out_p
        for n in targets:
            out[n] = out.get(n, 0.0) + out_p / len(targets)
    return normalize(out)


def move_mass(belief, room, reach):
    """The person made the event in `room`: everything that could have got there is now there."""
    out = {r: p for r, p in belief.items() if r not in reach}
    out[room] = out.get(room, 0.0) + mass(belief, reach)
    return normalize(out)


def assign(cands):
    """cands: {person: {'reach': mass that can reach the event, 'ble': BLE share near the event or None, 'rule': bool}}.
    -> (person|None, kind, {person: posterior}); kind 'deduced' (one candidate), 'moved' (BLE chose among several),
    'ambiguous' (several, no clear choice), 'unassigned' (nobody could have made it). One event, one person."""
    if not cands:
        return None, 'unassigned', {}
    w = {}
    for p, c in cands.items():
        ble = NEUTRAL_BLE if c.get('ble') is None else c['ble']
        w[p] = c['reach'] * (BLE_MIX + (1 - BLE_MIX) * ble) * (RULE_X if c.get('rule') else 1.0)
    post = normalize(w)
    if len(cands) == 1:
        return next(iter(cands)), 'deduced', post
    best, p = top(post)
    return (best, 'moved', post) if p >= ASSIGN_MIN else (None, 'ambiguous', post)


def softmax(scores, temperature):
    """{room: log score} -> {room: probability} at the given temperature."""
    if not scores:
        return {}
    t = max(1e-6, float(temperature))
    m = max(scores.values())
    e = {r: pow(2.718281828459045, (v - m) / t) for r, v in scores.items()}
    z = sum(e.values())
    return {r: v / z for r, v in e.items()}


def seed_from_ble(post, near=(), cap=SEED_CAP):
    """Model-only seed after a restart or an arrival: keep the rooms the signal gives a real share (`post` holds trained rooms
    only), cap the top room at `cap` and give the rest to `near` (rooms the person can reach from the top room: it may be a
    sensorless neighbour, so a first movement event there can correct the seed). The spread never goes to a far room, so the
    signal cannot later amplify it into a room it was never near."""
    keep = normalize({r: p for r, p in post.items() if p >= SEED_MIN}) or normalize(post)
    if not keep:
        return keep
    r, p = top(keep)
    near = [x for x in near if x != r]
    if p <= cap or not near:
        return keep
    flat = uniform(near)
    out = dict(keep)
    out[r] = cap
    for x in near:
        out[x] = out.get(x, 0.0) + (p - cap) / len(near)
    return normalize(out)


def posterior(belief, ble, factors, untrained=()):
    """belief x BLE share x presence/other-evidence factors, within the belief's support only. -> normalised {room: p}.
    `untrained`: rooms the signal model has no data for (UNTRAINED_FACTOR instead of a share)."""
    out = {}
    for r, p in belief.items():
        if p <= 0:
            continue
        v = p * factors.get(r, 1.0)
        if ble is not None:
            v *= UNTRAINED_FACTOR if r in untrained else max(BLE_FLOOR, ble.get(r, BLE_FLOOR))
        out[r] = v
    return normalize(out)

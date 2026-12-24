"""Valve says warm, room is cold: pure logic. A radiator valve hidden behind furniture can reach its target while the room is
still cold. An event = for at least `minutes` the valve reads at/above (target - VALVE_SLACK) or is idle, while the room sensor
is at least `gap` below target, and the boiler was on for BOILER_MIN or more inside that stretch. No network, no HA calls."""
import math
from datetime import datetime, timezone

import ihlib.series as S

VALVE_SLACK = 0.3     # valve reading counts as 'warm' from target minus this
BOILER_MIN = 15       # minutes of boiler on needed inside the stretch (a cold room with the boiler off is normal)
STEP = 300            # seconds: the replay grid
BOILER_ON = ('on', 'heat', 'heating')


def _series_at(rs, t):
    return S.value_at(rs, t)


def valve_series(rows):
    """Climate history rows -> (cur_series, target_series, action_series), each [(ts, value)]."""
    return (S.num(S.series(rows, 'current_temperature')), S.num(S.series(rows, 'temperature')),
            S.series(rows, 'hvac_action'))


def find_events(valve_rows, room_rows, target_rows, boiler_rows, t0, t1, gap=1.0, minutes=30):
    """Replay [t0, t1) in 5-minute steps (unix seconds). target_rows may be empty: then the valve's own target is used.
    -> list of events: {start, minutes, valve, room, target, gap, boiler_min, ongoing} (valve/room = mean over the stretch, gap = largest)."""
    cur, vtgt, act = valve_series(valve_rows)
    room = S.num(S.series(room_rows))
    tgt = S.num(S.series(target_rows)) or vtgt
    boiler = S.series(boiler_rows)
    events, run = [], []

    def close(ongoing):
        if run:
            span = (run[-1]['t'] - run[0]['t']) / 60.0 + STEP / 60.0
            boil = sum(STEP / 60.0 for p in run if p['boiler'])
            if span >= minutes and boil >= BOILER_MIN:
                n = len(run)
                events.append({'start': datetime.fromtimestamp(run[0]['t'], timezone.utc).isoformat(),
                               'minutes': round(span), 'valve': round(sum(p['valve'] for p in run) / n, 1),
                               'room': round(sum(p['room'] for p in run) / n, 1), 'target': round(run[-1]['target'], 1),
                               'gap': round(max(p['gap'] for p in run), 1), 'boiler_min': round(boil), 'ongoing': ongoing})
        run.clear()

    t = math.ceil(t0 / STEP) * STEP   # fixed 5-minute grid, so a replay a few minutes later finds the same starts
    while t < t1:
        v, r, tg, a, b = _series_at(cur, t), _series_at(room, t), _series_at(tgt, t), _series_at(act, t), _series_at(boiler, t)
        if v is None or r is None or tg is None:
            close(False)
        else:
            warm = v >= tg - VALVE_SLACK or a == 'idle'
            if warm and tg - r >= gap:
                run.append({'t': t, 'valve': v, 'room': r, 'target': tg, 'gap': tg - r, 'boiler': str(b).lower() in BOILER_ON})
            else:
                close(False)
        t += STEP
    close(True)   # a stretch still open at the end of the window is 'ongoing'
    return events

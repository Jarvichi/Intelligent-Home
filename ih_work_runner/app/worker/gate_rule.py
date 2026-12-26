"""Pure queue-gate rule with hysteresis (the owner, 5 Nov 2026: "The aim is never to go more than -2. So at -1 nothing runs automatically.
At -2.1 it does. Stopping once we hit -1."). pace = week used % minus week elapsed % (negative = under pace).
IDLE: start draining only when pace < -2.0. DRAINING: keep taking FIFO items while pace < -1.0; at -1.0 or higher stop and go IDLE.
Session and week limits block a start but do not change the mode (except pace >= -1.0, which always ends DRAINING)."""
START_BELOW = -2.0; STOP_AT = -1.0; SESSION_STOP = 85; WEEK_STOP = 90; PER_HOUR = 3
def step(mode, pace, session, week):
    """-> (may_run, new_mode, reason). mode is 'idle' or 'draining'."""
    if pace >= STOP_AT:
        return False, "idle", f"pace {pace:+.1f}: above -1, nothing runs"
    if mode != "draining":
        if pace >= START_BELOW: return False, "idle", f"pace {pace:+.1f}: waiting until it drops below -2"
        mode = "draining"
    if session is not None and session >= SESSION_STOP: return False, mode, f"pace {pace:+.1f}: draining, paused: 5-hour session at {session}% (limit {SESSION_STOP}%)"
    if week >= WEEK_STOP: return False, mode, f"pace {pace:+.1f}: draining, paused: week at {week}% (stop {WEEK_STOP}%)"
    return True, mode, f"pace {pace:+.1f}: draining, stops at -1"
def eta_hours(pace):
    """Hours until pace is below -2 with no more usage (pace falls 100/168 points an hour)."""
    return 0.0 if pace < START_BELOW else round((pace - START_BELOW) / (100 / 168) + 0.1, 1)

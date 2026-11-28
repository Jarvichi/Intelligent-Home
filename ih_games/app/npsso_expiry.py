"""PSN NPSSO token expiry alert (task 199, Andrew 23 Nov 2026).
The token lives about 60 days. The option psn_npsso_expires (ISO UTC) says when it ends. 12 h before, one Discord message goes to
the first player's assistant and one IH Tasks item (shows as a Kindle TO DO row). The token itself is never read or logged here.
'Already alerted' lives in ih.db (ihlib KV) keyed by the expiry value + state: a restart never repeats, a new date re-arms."""
import datetime
import os

WARN_HOURS = 12
CHECK_EVERY_S = 900
KV_NAME = "alerts"


def parse(value):
    """ISO text -> aware UTC datetime, or None for empty/bad."""
    s = str(value or "").strip()
    if not s:
        return None
    try:
        d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.replace(tzinfo=datetime.timezone.utc) if d.tzinfo is None else d.astimezone(datetime.timezone.utc)


def hours_left(value, now=None):
    d = parse(value)
    if d is None:
        return None
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return round((d - now).total_seconds() / 3600.0, 1)


def check(value, now=None):
    """None (nothing to say) | 'warn' (0 < left <= 12 h) | 'expired'. Pure; empty/bad value -> None."""
    d = parse(value)
    if d is None:
        return None
    now = now or datetime.datetime.now(datetime.timezone.utc)
    left = (d - now).total_seconds()
    if left <= 0:
        return "expired"
    return "warn" if left <= WARN_HOURS * 3600 else None


def _kv(data_dir):
    from ihlib import db
    return db.KV(db.open_db(os.path.join(data_dir, "ih.db")), "npsso")


def run(value, ctx, kv, notify, make_task, now=None):
    """One check. notify(text) -> bool and make_task(title, desc, due_date) are supplied by the caller. Returns the state."""
    state = check(value, now)
    if state is None:
        if str(value or "").strip() and parse(value) is None:
            if not (kv.get(KV_NAME) or {}).get("bad_logged"):
                ctx.log("psn_npsso_expires is not an ISO date; no expiry alert")
                kv.update(KV_NAME, bad_logged=True)
        return None
    d = parse(value)
    key = "%s|%s" % (d.isoformat(), state)
    done = (kv.get(KV_NAME) or {}).get("sent", [])
    if key in done:
        return state
    when = d.strftime("%Y-%m-%d %H:%M UTC")
    text = ("The PSN NPSSO token %s at %s. Please renew it and set the add-on option psn_npsso_expires to the new date."
            % ("expires" if state == "warn" else "expired", when))
    if ctx.dry:
        ctx.log("[DRY] would alert: " + text)
        return state
    ok = notify(text)
    try:
        make_task("Renew PSN NPSSO (expires %s)" % when, text, d.date())
    except Exception as ex:
        ctx.log("npsso task failed (%s)" % type(ex).__name__)
    if ok:
        kv.update(KV_NAME, sent=(done + [key])[-20:])
    return state

"""Which stage a saved flight date is in, by the Europe/London calendar date. Pure: no I/O, the clock is passed in."""
import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

LONDON = ZoneInfo('Europe/London')
SHAPE = re.compile(r'\d{4}-\d{2}-\d{2}')

def parse(value):
    """Strict yyyy-mm-dd that is a real calendar date; returns datetime.date or raises ValueError."""
    if not isinstance(value, str) or not SHAPE.fullmatch(value): raise ValueError('Enter the date as yyyy-mm-dd.')
    try: return date.fromisoformat(value)
    except ValueError: raise ValueError('Enter a real date.') from None

def phase(value, now=None):
    """Returns (phase, days_until). phase is 'undated' (no date), 'upcoming' (before the flight date), 'active' (the flight date and the day after, so a flight that crosses midnight is still covered) or 'past'.
    days_until is whole London calendar days to the flight date (0 or negative once it is here), None when undated. `now` is an aware datetime (default: the current time)."""
    if not value: return 'undated', None
    day = parse(value)
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None: raise ValueError('now must be timezone-aware.')
    delta = (day - now.astimezone(LONDON).date()).days
    if delta > 0: return 'upcoming', delta
    if delta >= -1: return 'active', delta
    return 'past', delta

def windows(value, now=None):
    """Which hub calls a saved flight date allows: {'schedule': bool, 'live': bool}.
    schedule (ih_data flight_schedule, times / terminal / gate / status): any date that is set, from the day it is saved up to the day after the flight (so not once it is long past).
    live (OpenSky position): only on the flight day and the day after (phase 'active'), and for a flight with no date (undated), as before."""
    ph, _ = phase(value, now)
    return {'schedule': ph in ('upcoming', 'active'), 'live': ph in ('active', 'undated')}

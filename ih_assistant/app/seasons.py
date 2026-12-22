"""Seasons: every persona gets into the spirit for a few fixed weeks, then goes back to normal by itself. Prompt only: no extra messages, no change to
caps, levels or quiet hours. The dates are read in the add-on's own timezone (the caller passes its local date). Turn off with the `seasonal` option."""

# (name, first (month, day), last (month, day)), both days included; a season may run over the new year.
SEASONS = (
    ('Halloween', (10, 25), (10, 31)),
    ('Christmas', (12, 1), (1, 1)),
)

TEXT = ("It is the %s season: add a light festive touch where it fits, in your own voice and character and within your emoji and GIF limits. "
        "Never force it, and leave it out entirely of anything serious or urgent (alerts, safety, health, money problems, bad news, someone upset).")


def current(day):
    """-> the season name on this date, or ''."""
    md = (day.month, day.day)
    for name, first, last in SEASONS:
        if (first <= md <= last) if first <= last else (md >= first or md <= last):
            return name
    return ''


def line(day):
    """-> the sentence for the persona prompt, or '' out of season."""
    name = current(day)
    return TEXT % name if name else ''

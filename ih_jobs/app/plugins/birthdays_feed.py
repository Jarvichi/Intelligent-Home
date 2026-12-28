"""birthdays_feed: every 30 minutes, read the brain people notes and publish two sensors (port of the host script birthdays.py, which fed a
shell_command, a template sensor and a command_line sensor). Read-only on the brain folder. Private data: first names, day and month only.
Rules follow the host script exactly:
  - notes under <folder>/people/**; hidden folders are skipped; a folder with any note holding a filled `date of death: YYYY` is skipped whole.
  - the name is the first word of the note title (brackets and colons removed; falls back to the file name).
  - the date is the front-matter line `date of birth: YYYY-MM-DD`, else a line `Birthday 14 February`.
  - the Kindle line (14 days) gives NO special line for a friend's birthday TODAY (family folders keep it); countdowns stay.
  - the JSON view (next 8, looks 366 days ahead) carries the age only when the birth year is known.
Sensors (published with ctx.publish, same state and attributes as the old ones):
  upcoming  (sensor.upcoming_birthdays)  state 'Name|days;Name|days' (14-day Kindle view, cut at 250 characters). Extra attribute `week7`: the 7-day
            list for the 06:00 status (one 'Name|days' per line text, today included) that replaces shell_command birthdays_upcoming.
  kindle    (sensor.kindle_birthdays)    state = count, attribute `items` (n, d, k, age, full, fam).
Settings (JSON in plugins[].settings), defaults in brackets:
  folder (/share/brain), publish_upcoming ('' = off; the real entity id sensor.upcoming_birthdays is only used at the swap; twin: sensor.upcoming_birthdays_ih),
  publish_kindle ('' = off; twin sensor.kindle_birthdays_ih), minutes (30). Switching one off also stops the host re-posting its last value.
Dry: computes and logs counts only (no names); publishes nothing."""
import datetime
import json
import os
import re

NAME = 'birthdays_feed'
SCHEDULE = {'kind': 'every', 'minutes': 30}
DEFAULTS = {'folder': '/share/brain', 'publish_upcoming': 'sensor.upcoming_birthdays_ih', 'publish_kindle': 'sensor.kindle_birthdays_ih', 'minutes': 30}

MONTHS = {m: i for i, m in enumerate(['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'], 1)}


def _read(path):
    with open(path, errors='replace') as f:
        return f.read()


def scan(brain):
    """-> {(first, (month, day)): (month, day, year or None, full name, is_family)} from the people notes."""
    base = os.path.join(brain, 'people')
    dead = set()
    for root, _, files in os.walk(base):
        if '/.' in root:
            continue
        for f in files:
            if f.endswith('.md') and re.search(r'(?m)^date of death:\s*\d{4}', _read(os.path.join(root, f))):
                dead.add(root)
    found = {}
    for root, _, files in os.walk(base):
        if '/.' in root or root in dead:
            continue
        for f in files:
            if not f.endswith('.md'):
                continue
            t = _read(os.path.join(root, f))
            fm = re.match(r'---\n(.*?)\n---', t, re.S)
            head = fm.group(1) if fm else ''
            title = (re.search(r'(?m)^title:\s*"?(.*?)"?\s*$', head) or [None, f])[1]
            first = re.sub(r'\(.*?\)', '', title).replace(':', ' ').split()[0] if title.strip() else f
            md = yr = None
            m = re.search(r'(?m)^date of birth:\s*(\d{4})-(\d\d)-(\d\d)\s*$', head)
            if m:
                md = (int(m.group(2)), int(m.group(3)))
                yr = int(m.group(1))
            else:
                m = re.search(r'Birthday\s+(\d{1,2})\s+([A-Za-z]+)', t)
                if m and m.group(2).lower() in MONTHS:
                    md = (MONTHS[m.group(2).lower()], int(m.group(1)))
            fam = (os.sep + 'people' + os.sep + 'family' + os.sep) in (root + os.sep)
            full = ' '.join(re.sub(r'\(.*?\)', '', title).replace(':', ' ').split())
            if len(full.split()) < 2 and not fam:   # title has no surname: use the folder name (ben-malik -> Ben Malik)
                full = ' '.join(w.capitalize() for w in os.path.basename(root).split('-')) if '-' in os.path.basename(root) else full
            if md:
                found.setdefault((first, md), md + (yr, full, fam))
    return found


def upcoming(found, today, days):
    """-> sorted [(k, name, date, year, full, fam)] for birthdays within `days` days (0 = today)."""
    out = []
    for (name, _), (mo, d, yr, full, fam) in found.items():
        for k in range(days + 1):
            dt = today + datetime.timedelta(days=k)
            if (dt.month, dt.day) == (mo, d):
                out.append((k, name, dt, yr, full, fam))
    return sorted(out, key=lambda o: (o[0], o[1]))


def lines(found, today, days, kindle=False):
    """The text view of birthdays.py: 'Name|k' per birthday; kindle drops today's non-family ones."""
    return ['%s|%d' % (name, k) for k, name, dt, yr, full, fam in upcoming(found, today, days) if not (kindle and k == 0 and not fam)]


def items(found, today, n=8):
    """The --json N view: first name, weekday + date, days to go, age only when the birth year is known."""
    out = upcoming(found, today, 366)[:n]
    return [{'n': name, 'd': dt.strftime('%a ') + str(dt.day) + dt.strftime(' %b'), 'k': k, 'age': (dt.year - yr) if yr else None, 'full': full, 'fam': fam}
            for k, name, dt, yr, full, fam in out]


def upcoming_state(found, today):
    """State of the old template sensor: the 14-day kindle lines joined by ';', cut at 250 characters."""
    s = ';'.join(lines(found, today, 14, kindle=True))
    return s[:250]


def published_keep(settings):
    """For pluginhost.drop_switched_off: with publish_upcoming or publish_kindle empty, only the other sensor's saved value is kept."""
    ids = [settings.get('publish_upcoming'), settings.get('publish_kindle')]
    return None if all(ids) else {e for e in ids if e}


def run(ctx):
    s = ctx.settings
    if not os.path.isdir(os.path.join(s['folder'], 'people')):
        ctx.log('brain people folder not found, skipped')
        return False
    found = scan(s['folder'])
    today = ctx.now.date()
    its = items(found, today, 8)
    week = lines(found, today, 7)
    if ctx.dry:
        ctx.log('[DRY] birthdays: %d known, %d in the next 14 days, %d in 7; would publish %s and %s (nothing published)'
                % (len(found), len(lines(found, today, 14, kindle=True)), len(week), s['publish_upcoming'] or '(off)', s['publish_kindle'] or '(off)'))
        return True
    ctx.log('birthdays: %d known, %d in the next 14 days' % (len(found), len(lines(found, today, 14, kindle=True))))
    if s['publish_upcoming']:
        ctx.publish(s['publish_upcoming'], upcoming_state(found, today),
                    {'icon': 'mdi:cake-variant', 'friendly_name': 'Upcoming birthdays', 'week7': '\n'.join(week)})
    if s['publish_kindle']:
        ctx.publish(s['publish_kindle'], str(len(its)), {'items': its, 'icon': 'mdi:cake-variant', 'friendly_name': 'Kindle birthdays'})
    return True


def http_data(folder, settings, now, rest, query):
    """GET /plugin/birthdays_feed (0.56.0) -> (code, obj): the same data the two sensors carry, read straight from the brain people notes.
    {"upcoming": 'Name|days;...' (14-day Kindle view), "week7": ['Name|days', ...], "items": [{n,d,k,age,full,fam}], "count": n}. Read-only."""
    if rest:
        return 404, {'ok': False, 'why': 'not found'}
    brain = settings.get('folder') or DEFAULTS['folder']
    if not os.path.isdir(os.path.join(brain, 'people')):
        return 503, {'ok': False, 'why': 'brain people folder not found'}
    found = scan(brain)
    today = now.date()
    its = items(found, today, 8)
    return 200, {'upcoming': upcoming_state(found, today), 'week7': lines(found, today, 7), 'items': its, 'count': len(its)}

"""The rules of work in Clara's world (task 928): each job's shift pattern, days off and uniform, and the UK days places shut.
Data and pure functions only; the game itself is world.py. Nothing here touches anything real."""
import datetime

DAY_NAMES = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')

# shop job -> days she works (0 = Monday; the rest are days off), the hour its shift starts and what she must wear
JOBS = {
    'garden shop': {'days': (1, 2, 3, 5), 'start': 9, 'uniform': 'a cream top and a green apron with a leaf badge, no hat'},
    'cafe': {'days': (0, 2, 4, 5), 'start': 8, 'uniform': 'a black top and a brick red apron with a cup badge, no hat'},
    'pet store': {'days': (2, 4, 6), 'start': 9, 'uniform': 'a purple polo shirt with a paw badge, no hat'},
    'bar': {'days': (3, 4, 5, 6), 'start': 18, 'uniform': 'all black: a black shirt, a waistcoat and a bow tie, no hat'},
}

LATE_MINUTES = 60   # task 936: the latest she may clock on after the start; the shift still ends at its usual time, paid in full
BREAKS = ((480, 60), (360, 15), (181, 5))   # (shift of at least this many minutes, its one break): over 3 h, 6 h, 8 h; only the largest

# which days a town place shuts all day: 'shop' the big holidays, 'office' bank holidays too, 'pub' only Christmas Day
CLOSING = {'clothes shop': 'shop', 'salon': 'shop', 'spa': 'shop', 'cafe': 'shop', 'garden shop': 'shop', 'decoration store': 'shop',
           'pet store': 'shop', 'bank': 'office', 'travel agent': 'office', 'library': 'office', 'post office': 'office', 'garage': 'office',
           'town hall': 'office', 'restaurant': 'pub', 'bar': 'pub', 'pub': 'pub', 'train station': 'station',
           'pharmacy': 'shop', 'surgery': 'office', 'electronics shop': 'shop', 'grocery shop': 'shop',
           'bakery': 'shop', 'sweet shop': 'shop', 'ice-cream van': 'pub', 'flower stall': 'shop',
           'cinema': 'pub', 'swimming pool': 'pub', 'bowling alley': 'pub', 'art studio': 'pub', 'dance studio': 'pub', 'pottery studio': 'pub'}


def easter(year):
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    n = (h + l - 7 * m + 90) // 25
    return datetime.date(year, n, (h + l - 7 * m + 33 * n + 19) % 32)


def bank_holidays(year):
    """England's: {date: name}, a weekend one moved to the next free weekday."""
    day = datetime.timedelta(days=1)
    first = lambda month: next(datetime.date(year, month, d) for d in range(1, 8) if datetime.date(year, month, d).weekday() == 0)
    last = lambda month: next(datetime.date(year, month, d) for d in range(31, 20, -1) if datetime.date(year, month, d).weekday() == 0)
    out = {easter(year) - 2 * day: 'Good Friday', easter(year) + day: 'Easter Monday', first(5): 'the May bank holiday',
           last(5): 'the spring bank holiday', last(8): 'the summer bank holiday'}
    fixed = ((datetime.date(year, 1, 1), "New Year's Day"), (datetime.date(year, 12, 25), 'Christmas Day'), (datetime.date(year, 12, 26), 'Boxing Day'))
    out.update({d: name for d, name in fixed if d.weekday() < 5})
    for d, name in fixed:
        if d.weekday() >= 5:
            while d.weekday() >= 5 or d in out:
                d += day
            out[d] = name + ' holiday'
    return out


def closed(spot, date):
    """-> why the place is shut all of this date ('' = it opens as usual)."""
    rule = CLOSING[spot]
    md = (date.month, date.day)
    if md == (12, 25):
        return 'Christmas Day'
    if rule == 'pub':
        return ''
    if md == (12, 26):
        return 'Boxing Day'
    if rule == 'station':
        return ''
    if md == (1, 1):
        return "New Year's Day"
    if date == easter(date.year):
        return 'Easter Sunday'
    return bank_holidays(date.year).get(date, '') if rule == 'office' else ''


def rota_words(job):
    names = [DAY_NAMES[d] for d in JOBS[job]['days']]
    return '%s and %s' % (', '.join(names[:-1]), names[-1])


def clock(minutes):
    """Minutes after midnight as '9:00'."""
    return '%d:%02d' % divmod(minutes, 60)


def start_words(job):
    return clock(JOBS[job]['start'] * 60)


def late_words(job):
    return clock(JOBS[job]['start'] * 60 + LATE_MINUTES)


def break_of(minutes):
    """-> (minutes into a shift of this length that her break starts, how long it is), or None. It sits halfway through."""
    length = next((b for at_least, b in BREAKS if minutes >= at_least), 0)
    return (minutes // 2, length) if length else None


def break_words(job, minutes):
    """The job's break as clock times, e.g. '5 minutes at 11:00', else 'none'."""
    rest = break_of(minutes)
    return '%d minutes at %s' % (rest[1], clock(JOBS[job]['start'] * 60 + rest[0])) if rest else 'none'


def works_on(job, date):
    """Is this date a shift day of the job (a rota day, and the place opens)?"""
    return date.weekday() in JOBS[job]['days'] and not closed(job, date)


# ---- uniforms: SVG in her character's coordinates, drawn in place of the outfit she has on. Only these plain shapes.
_BODY = 'M66 512 C73 418 98 388 149 370 L212 338 L306 338 L370 370 C427 390 450 423 457 512Z'
_SKIN = '#feddbe'


def _path(d, fill, stroke='', width=0):
    line = ' stroke="%s" stroke-width="%d" stroke-linejoin="round" stroke-linecap="round"' % (stroke, width) if stroke else ''
    return '<path d="%s" fill="%s"%s/>' % (d, fill, line)


def _neckline(edge):
    return _path('M222 338 Q260 390 298 338Z', _SKIN) + _path('M222 338 Q260 390 298 338', 'none', edge, 9)


def _apron(cloth, edge, badge):
    return (_path('M205 342 L222 420 M315 342 L298 420', 'none', edge, 13)
            + _path('M194 414 L326 414 L338 462 L382 468 L386 512 L134 512 L138 468 L182 462Z', cloth, edge, 6)
            + _path('M186 466 L334 466', 'none', edge, 6) + badge)


_LEAF = _path('M238 452 C238 424 262 420 286 424 C286 448 268 462 238 452Z', '#cfe8a0') + _path('M238 454 L272 434', 'none', '#4d7a3a', 4)
_CUP = (_path('M238 428 L276 428 L272 454 Q257 462 242 454Z', '#f6ead2') + _path('M276 432 Q292 436 274 448', 'none', '#f6ead2', 6))
_PAW = ('<ellipse cx="332" cy="446" rx="15" ry="12" fill="#ffd76a"/>'
        + ''.join('<circle cx="%d" cy="%d" r="6" fill="#ffd76a"/>' % p for p in ((314, 430), (326, 420), (341, 420), (352, 431))))

UNIFORMS = {   # job -> the torso layers 'main' and 'front'
    'garden shop': {'main': _path(_BODY, '#f1e8d2') + _neckline('#c9bd9c') + _apron('#4d8a52', '#2f5a35', _LEAF), 'front': ''},
    'cafe': {'main': _path(_BODY, '#33303a') + _neckline('#55505f') + _apron('#b4533c', '#7c3527', _CUP), 'front': ''},
    'pet store': {'main': (_path(_BODY, '#7a58a8') + _path('M222 338 L260 392 L298 338Z', _SKIN) + _path('M260 392 L260 456', 'none', '#56397d', 6)
                           + ''.join('<circle cx="260" cy="%d" r="5" fill="#f4f0e6"/>' % y for y in (408, 436)) + _PAW),
                  'front': _path('M210 338 L224 334 L260 392 L222 388Z', '#8d6cbc', '#56397d', 5) + _path('M310 338 L296 334 L260 392 L298 388Z', '#8d6cbc', '#56397d', 5)},
    'bar': {'main': (_path(_BODY, '#26242c') + _path('M222 338 L260 388 L298 338Z', _SKIN)
                     + _path('M162 512 L180 392 L214 366 L260 486 L306 366 L340 392 L358 512Z', '#5c2538', '#3d1524', 6)
                     + ''.join('<circle cx="260" cy="%d" r="6" fill="#d8b25a"/>' % y for y in (490, 506))),
            'front': (_path('M210 338 L232 334 L256 380 L228 384Z', '#35323d') + _path('M310 338 L288 334 L264 380 L292 384Z', '#35323d')
                      + _path('M260 390 L232 374 L232 406Z M260 390 L288 374 L288 406Z', '#c23a4a') + '<circle cx="260" cy="390" r="8" fill="#96222f"/>')},
}

"""Today tab, the top part: date and festive line, weather, birthdays, lights on per floor, links. Read only and pure:
callers pass states, the registry, the birthdays feed answer and the time. Missing data gives 'available': False."""
from datetime import date, datetime, timedelta

FORECASTS = ('sensor.weather_forecast_best', 'sensor.weather_forecast')
WEATHER = 'weather.forecast_home'
HALLOWEEN = 'input_boolean.halloween_mode'
FLOORPLAN = '/house-floorplan/'
VIEWS = {0: 'ground', 1: 'first', 2: 'top'}          # floor level -> view of the Floorplan dashboard
LINKS = [{'title': 'Cars and buses', 'href': '/app/32c8114c_ih_transport', 'admin': True}]
BIRTHDAY_DAYS = 14


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float('inf') else None


def _attrs(st):
    a = st.get('attributes') if isinstance(st, dict) else None
    return a if isinstance(a, dict) else {}


def _when(value, now):
    """An aware local datetime from a forecast timestamp, else None."""
    try:
        d = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return d.astimezone(now.tzinfo) if d.tzinfo else d.replace(tzinfo=now.tzinfo)


def _rows(by_id, key, now):
    """[(time, row)] of the first forecast sensor that has this list."""
    for eid in FORECASTS:
        rows = _attrs(by_id.get(eid)).get(key)
        if isinstance(rows, list) and rows:
            out = [(_when(r.get('datetime'), now), r) for r in rows if isinstance(r, dict)]
            return sorted([x for x in out if x[0]], key=lambda x: x[0])
    return []


def weather(by_id, now):
    hourly = _rows(by_id, 'hourly', now)
    current = [r for t, r in hourly if t <= now < t + timedelta(hours=1)]
    st = by_id.get(WEATHER) or {}
    here = None
    if current:
        here = {'condition': str(current[0].get('condition') or ''), 'temp': _num(current[0].get('temperature'))}
    elif st.get('state') not in (None, '', 'unknown', 'unavailable'):
        here = {'condition': str(st['state']), 'temp': _num(_attrs(st).get('temperature'))}
    hours = [{'time': t.strftime('%H:%M'), 'condition': str(r.get('condition') or ''), 'temp': _num(r.get('temperature'))}
             for t, r in hourly if t > now][:6]
    days = [{'day': t.strftime('%A'), 'condition': str(r.get('condition') or ''), 'high': _num(r.get('temperature')), 'low': _num(r.get('templow'))}
            for t, r in _rows(by_id, 'daily', now) if t.date() > now.date()][:2]
    return {'available': bool(here or hours or days), 'now': here, 'hours': hours, 'days': days}


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(y, month, day + 1)


def festive(by_id, today):
    """One line for a special day or the next one coming soon, else ''."""
    y = today.year
    easter = _easter(y)
    june = date(y, 6, 1)
    fathers = june + timedelta(days=(6 - june.weekday()) % 7 + 14)   # third Sunday of June
    special = {date(y, 12, 25): 'Merry Christmas!', date(y, 12, 26): 'Happy Boxing Day', date(y, 12, 31): 'New Year\u2019s Eve',
               date(y, 1, 1): 'Happy New Year!', date(y, 10, 31): 'Happy Halloween!', date(y, 11, 5): 'Bonfire Night',
               date(y, 2, 14): 'Valentine\u2019s Day', easter - timedelta(47): 'Pancake Day!', easter - timedelta(21): 'Mother\u2019s Day',
               easter - timedelta(2): 'Good Friday', easter: 'Happy Easter!', easter + timedelta(1): 'Easter Monday', fathers: 'Father\u2019s Day'}
    if (by_id.get(HALLOWEEN) or {}).get('state') == 'on' and (today.month, today.day) != (10, 31):
        return 'Haunted house'
    if today in special:
        return special[today]
    soon = []
    for name, when, lead in (('Christmas', date(y, 12, 25), 24), ('Halloween', date(y, 10, 31), 14), ('Easter', easter, 14),
                             ('Pancake Day', easter - timedelta(47), 1), ('New Year', date(y + 1, 1, 1), 1)):
        n = (when - today).days
        if 0 < n <= lead:
            soon.append((n, name))
    if not soon:
        return ''
    n, name = min(soon)
    if n == 1:
        return name + ' tomorrow!'
    return '%d sleeps till Christmas' % n if name == 'Christmas' else '%s in %d days' % (name, n)


def birthdays(feed):
    """The ih_jobs birthdays_feed answer -> the next two weeks. As on the Overview, today's non-family birthdays are left out."""
    items = feed.get('items') if isinstance(feed, dict) else None
    if not isinstance(items, list):
        return {'available': False, 'rows': []}
    rows = []
    for i in items:
        if not isinstance(i, dict):
            continue
        k = _num(i.get('k'))
        if not i.get('n') or k is None or not 0 <= k <= BIRTHDAY_DAYS or (k == 0 and not i.get('fam')):
            continue
        age = _num(i.get('age'))
        rows.append({'name': str(i['n'])[:40], 'date': str(i.get('d') or '')[:20], 'days': int(k), 'age': None if age is None else int(age)})
    return {'available': True, 'rows': sorted(rows, key=lambda r: r['days'])}


def lights(by_id, reg):
    """Lights on per Home Assistant floor. Light groups are not counted, so a lamp is counted once."""
    reg = reg if isinstance(reg, dict) else {}
    floors = [f for f in reg.get('floors') or [] if isinstance(f, dict) and f.get('floor_id')]
    area_floor, devices, entities = reg.get('area_floor') or {}, reg.get('devices') or {}, reg.get('entities') or {}
    found = False
    count = {}
    for eid, st in by_id.items():
        if not eid.startswith('light.') or st.get('state') in (None, 'unknown', 'unavailable'):
            continue
        a = _attrs(st)
        if isinstance(a.get('entity_id'), list) or a.get('is_hue_group'):
            continue
        found = True
        if st.get('state') == 'on':
            ent = entities.get(eid) or {}
            area = ent.get('area_id') or (devices.get(ent.get('device_id')) or {}).get('area_id')
            fl = area_floor.get(area)
            count[fl] = count.get(fl, 0) + 1
    rows = []
    for f in sorted(floors, key=lambda f: (_num(f.get('level')) is None, _num(f.get('level')) or 0)):
        name = str(f.get('name') or f['floor_id'])[:30]
        outside = any(w in (name + f['floor_id']).lower() for w in ('outside', 'outdoor'))
        view = 'outdoors' if outside else VIEWS.get(f.get('level'), 'overview')
        rows.append({'floor': name, 'on': count.pop(f['floor_id'], 0), 'href': FLOORPLAN + view, 'outside': outside})
    rows.sort(key=lambda r: r.pop('outside'))
    other = sum(count.values())
    if other:
        rows.append({'floor': 'Other' if floors else 'All rooms', 'on': other, 'href': FLOORPLAN + 'overview'})
    return {'available': found, 'total': sum(r['on'] for r in rows), 'floors': rows}


def build(by_id, now=None, reg=None, feed=None):
    now = now or datetime.now().astimezone()
    today = now.date()
    return {'date': '%s %d %s' % (today.strftime('%A'), today.day, today.strftime('%B')), 'festive': festive(by_id, today),
            'weather': weather(by_id, now), 'birthdays': birthdays(feed), 'lights': lights(by_id, reg), 'links': [dict(l) for l in LINKS]}

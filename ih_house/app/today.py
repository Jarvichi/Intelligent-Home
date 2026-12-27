"""Today tab: one to-do list, with the same conditions as the Overview dashboard's to-do rows. Read only.

Each rule adds rows {kind, title, detail, urgent, more}. Robots, the Octopus events and the batteries are found by
pattern, so no account or device ids are written here."""
import re
from datetime import datetime, timedelta

BINS = {'rubbish_collection': 'Rubbish', 'recycling_collection': 'Recycling', 'food_recycling': 'Food', 'garden_waste_collection': 'Garden waste'}
BIN_PREFIX = 'sensor.waste_collection_schedule_'
PARTS = {'main_brush': 'main brush', 'side_brush': 'side brush', 'filter': 'filter', 'blade': 'blades', 'lens_brush': 'lens brush'}
BATTERY_TYPES = {'BILRESA scroll wheel': '2×AAA', 'BILRESA dual button': '2×AAA', 'MD': '1×CR123A', 'SWD': '2×AAA', 'TWINGUARD': '6×AA',
                 'RWL021': '1×CR2450', 'Hue dimmer switch': '1×CR2450', 'SML001': '2×AAA', 'SML002': '2×AA', 'RDM001': '1×CR2450',
                 'TRVZB': '3×AA', 'TEST200228': '4×AA', 'SD': 'replace alarm (sealed)', 'T8113': 'recharge', 'T8162': 'recharge'}
OUT_STATES = ('cleaning', 'returning', 'mowing')
WET = ('rainy', 'pouring', 'lightning-rainy', 'snowy', 'snowy-rainy')
GONE = (None, '', 'unknown', 'unavailable')


class Ctx:
    def __init__(self, by_id, now, reg):
        self.by_id, self.now, self.reg, self.rows = by_id, now, reg or {}, []

    def st(self, eid):
        return self.by_id.get(eid)

    def state(self, eid):
        s = self.by_id.get(eid)
        return str(s.get('state')) if s else ''

    def attrs(self, eid):
        s = self.by_id.get(eid)
        return (s.get('attributes') or {}) if s else {}

    def on(self, eid):
        return self.state(eid) == 'on'

    def num(self, eid):
        return num(self.state(eid))

    def when(self, value):
        """An aware local datetime from a HA timestamp (naive text is local time), else None."""
        try:
            d = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        except ValueError:
            return None
        return d.astimezone(self.now.tzinfo) if d.tzinfo else d.replace(tzinfo=self.now.tzinfo)

    def time_of(self, eid):
        return self.when(self.state(eid))

    def changed(self, eid):
        s = self.by_id.get(eid)
        return self.when(s.get('last_changed')) if s else None

    def add(self, kind, title, detail='', urgent=False, more=()):
        self.rows.append({'kind': kind, 'title': title, 'detail': detail, 'urgent': bool(urgent), 'more': [m for m in more if m]})


def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def hm(d):
    return d.strftime('%H:%M')


def day_name(d, now):
    return 'today' if d.date() == now.date() else d.strftime('%a')


def slug(text):
    return re.sub(r'[^a-z0-9]+', '_', str(text).lower()).strip('_')


# ---------------------------------------------------------------- smoke, CO, Pi-hole, backup, frost, HA
def safety(c):
    for eid, s in sorted(c.by_id.items()):
        if not eid.startswith('binary_sensor.') or s.get('state') != 'on':
            continue
        a = s.get('attributes') or {}
        name = a.get('friendly_name') or eid
        if a.get('device_class') == 'smoke':
            c.add('smoke', 'SMOKE ALARM', name, True)
        elif a.get('device_class') == 'carbon_monoxide' or eid == 'binary_sensor.co_alarm_safety':
            c.add('co', 'CARBON MONOXIDE ALARM', name, True)
    if c.on('binary_sensor.smoke_alarm_offline'):
        c.add('smoke_offline', 'Smoke alarm is offline', 'check its battery', True)
    if c.on('binary_sensor.pi_hole_down'):
        c.add('pihole', 'Pi-hole is down, house DNS off', 'check the Pi-hole', True)


def backup(c):
    last = c.time_of('sensor.backup_last_successful_automatic_backup')
    if last and c.now - last > timedelta(days=3):
        c.add('backup', 'No backup for %d days' % (c.now - last).days, 'check Settings > System > Backups', True,
              ['Last successful automatic backup: ' + last.strftime('%a %d %b %H:%M')])


def forecast(c):
    return c.attrs('sensor.weather_forecast_best' if c.st('sensor.weather_forecast_best') else 'sensor.weather_forecast')


def frost(c):
    daily = forecast(c).get('daily') or []
    hour, lows = c.now.hour, []
    if hour < 9 and daily:
        lows.append(daily[0].get('templow'))
    if hour >= 12:
        if len(daily) > 1:
            lows.append(daily[1].get('templow'))
        if hour >= 18 and daily:
            lows.append(daily[0].get('templow'))
    lows = [x for x in lows if isinstance(x, (int, float))]
    if lows and min(lows) <= 2:
        c.add('frost', 'Frost %s, %d°' % ('this morning' if hour < 9 else 'tonight', round(min(lows))))


def health(c):
    bad = []
    disk, temp, off = c.num('sensor.system_monitor_disk_free'), c.num('sensor.system_monitor_processor_temperature'), c.num('sensor.attention_offline_devices')
    if disk is not None and disk < 10:
        bad.append('disk almost full')
    if temp is not None and temp > 80:
        bad.append('Pi too hot')
    if off is not None and off >= 15:
        bad.append('%d devices offline' % off)
    if bad:
        c.add('health', 'Home Assistant: ' + bad[0], ', '.join(bad[1:]), True)


# ---------------------------------------------------------------- kitchen and energy
def dishwasher(c):
    flag = 'input_boolean.dishwasher_needs_unloading'
    if not c.on(flag):
        return
    done = c.time_of('input_datetime.dishwasher_finished_at') or c.changed(flag)
    if not done:
        c.add('dishwasher', 'Dishwasher ready to unload')
    elif c.now - done < timedelta(hours=4):
        c.add('dishwasher', 'Dishwasher finished, cooling', 'ready to unload at ' + hm(done + timedelta(hours=4)))
    else:
        c.add('dishwasher', 'Dishwasher ready to unload', 'finished %s%s' % ('' if done.date() == c.now.date() else 'yesterday ', hm(done)))


def power_up_events(c):
    """[(start, end)] of the free-electricity sessions that have not ended, joined when back to back."""
    out = []
    for eid in c.by_id:
        if eid.startswith('event.octopus_energy_') and eid.endswith('_octoplus_power_up_events'):
            for ev in c.attrs(eid).get('events') or []:
                a, b = c.when(ev.get('start')), c.when(ev.get('end'))
                if a and b and b > c.now:
                    out.append((a, b))
    joined = []
    for a, b in sorted(out):
        if joined and joined[-1][1] == a:
            joined[-1] = (joined[-1][0], b)
        else:
            joined.append((a, b))
    return joined


def energy(c):
    events = power_up_events(c)
    for a, b in events:
        if a - c.now >= timedelta(hours=48):
            continue
        live = a <= c.now
        title = 'Free electricity NOW, until ' + hm(b) if live else 'Free electricity %s %s–%s' % (day_name(a, c.now), hm(a), hm(b))
        c.add('free_power', title, 'use it!' if live else 'save laundry, dishwasher, oven', live or a - c.now < timedelta(hours=2))
    booking = 'input_text.free_electricity_auto_book_status'
    at = c.changed(booking)
    if c.state(booking).startswith('failed') and at and c.now - at < timedelta(days=3):
        c.add('booking', 'Free-hour booking failed', 'book in the Octopus app')
    wheel = 'input_text.wheel_of_fortune_result'
    at = c.changed(wheel)
    if c.state(wheel).startswith('spun') and at and at.date() == c.now.date():
        m = re.match(r'\s*(\d+)', c.state(wheel)[5:])
        if m and int(m.group(1)) > 0:
            c.add('wheel', 'Spun the Octopus wheel ×%s' % m.group(1), 'prizes in the Octopus app')
    if c.on('input_boolean.oven_needs_a_clean'):
        when = 'run it in the free hour, %s %s' % (day_name(events[0][0], c.now), hm(events[0][0])) if events else 'run it in the next free hour'
        c.add('oven', 'Oven needs a clean', when)


# ---------------------------------------------------------------- robots
def robots(c):
    """[(name, entity id, is_mower, [id prefixes])]. Companion sensors may use the entity's or the friendly name's spelling."""
    out = []
    for eid in sorted(c.by_id):
        domain, _, obj = eid.partition('.')
        if domain not in ('vacuum', 'lawn_mower'):
            continue
        name = c.attrs(eid).get('friendly_name') or obj
        out.append((name, eid, domain == 'lawn_mower', list(dict.fromkeys([slug(name), obj]))))
    return out


def companion(c, prefixes, suffix):
    for p in prefixes:
        eid = 'sensor.%s_%s' % (p, suffix)
        if c.st(eid):
            return eid
    return ''


def error_text(c, eid):
    code = c.num(eid)
    if not code:
        return ''
    text = c.attrs(eid).get('description') or ('stuck' if code == 520 else '')
    if not text:
        return ''
    text = str(text)
    if re.search('water', text, re.I):
        return 'water tank empty'
    if re.search('dust ?bag', text, re.I):
        return 'dust bag full'
    if re.search('stuck|trapped', text, re.I):
        return 'stuck'
    return re.sub(r'^[A-Za-z]+Error:\s*', '', text).lower()


def why(c, mower, prefixes, last_run):
    """Best explanation for a robot that has not run."""
    code_eid = companion(c, prefixes, 'error')
    code = c.num(code_eid)
    if code and code > 0 and (code == 520 or c.attrs(code_eid).get('description')):
        return ('stuck, ' if code == 520 else '') + 'error %d' % code
    le = companion(c, prefixes, 'last_error')
    when = c.time_of(le)
    if when and (not last_run or when > last_run) and num(c.attrs(le).get('code')) == 520:
        return 'stuck, error 520'
    blade = c.num(companion(c, prefixes, 'blade_lifespan'))
    if mower and blade is not None and blade <= 5:
        return 'blades worn out'
    battery = c.num(companion(c, prefixes, 'battery'))
    if battery is not None and battery < 20:
        return 'battery low %d%%' % round(battery)
    if mower:
        daily = forecast(c).get('daily') or []
        rain = num(daily[0].get('precipitation')) if daily else None
        sky = c.state('weather.forecast_home')
        for h in forecast(c).get('hourly') or []:
            t = c.when(h.get('datetime'))
            if t and t <= c.now < t + timedelta(hours=1):
                sky = h.get('condition')
                break
        if sky in WET:
            return 'raining now'
        if rain and rain >= 0.5:
            return 'rain today, %g mm' % round(rain, 1)
        ended = c.time_of('sensor.last_rain_ended')
        if ended and timedelta(0) <= c.now - ended < timedelta(hours=12):
            hours = (c.now - ended).total_seconds() / 3600
            return 'wet lawn? rain %sh ago' % ('<1' if hours < 1 else round(hours))
    return 'cause unknown'


def robot_rows(c):
    for name, eid, mower, prefixes in robots(c):
        if mower and any(c.on('input_boolean.%s_stored_for_winter' % p) for p in prefixes):
            continue
        worn = []
        for part, label in PARTS.items():
            left = c.num(companion(c, prefixes, part + '_lifespan'))
            if left is not None and left <= (0 if part == 'lens_brush' else 10):
                worn.append(label)
        if worn:
            c.add('parts', '%s: replace %s' % (name, ', '.join(worn)))
        state = c.state(eid)
        if state == 'unavailable':
            c.add('robot', name + ' is offline')
            continue
        last_run = c.time_of(companion(c, prefixes, 'last_completed_run'))
        fault = error_text(c, companion(c, prefixes, 'error'))
        since = c.changed(eid)
        le = companion(c, prefixes, 'last_error')
        failed = c.time_of(le)
        battery = c.num(companion(c, prefixes, 'battery'))
        stopped = state in ('paused', 'idle') or (state == 'error' and battery is not None and battery < 98)
        if fault:
            c.add('robot', '%s: %s' % (name, fault), '', True)
        elif mower and state == 'error' and c.num(companion(c, prefixes, 'error')) is None:
            blade = c.num(companion(c, prefixes, 'blade_lifespan'))
            c.add('robot', '%s: %s' % (name, 'blades worn out' if blade is not None and blade <= 5 else 'mower stopped'), '', True)
        elif state in OUT_STATES and since and c.now - since > timedelta(hours=2.5):
            c.add('robot', '%s: lost? out %dh' % (name, (c.now - since).total_seconds() // 3600), '', True)
        elif failed and (not last_run or failed > last_run) and c.now - failed < timedelta(hours=24) and stopped:
            code = c.attrs(le).get('code')
            c.add('robot', '%s: stopped, error %s' % (name, code or ''), 'at ' + hm(failed), True)
        if mower and c.now.month in (1, 2, 11, 12):
            continue
        seen = c.time_of(companion(c, prefixes, 'last_active'))
        if seen and (not last_run or seen > last_run):
            last_run = seen
        limit = timedelta(days=5) if mower and c.now.month >= 9 else timedelta(hours=26)
        if last_run and c.now - last_run > limit:
            days = (c.now - last_run).days
            c.add('robot', name + (' hasn’t run for %d days' % days if days >= 2 else ' hasn’t run today'), why(c, mower, prefixes, last_run),
                  more=['Last run: ' + last_run.strftime('%a %d %b %H:%M')])


# ---------------------------------------------------------------- Kindle
def kindle(c):
    seen = c.time_of('sensor.kindle_last_seen')
    if not seen:
        return
    attrs = c.attrs('sensor.kindle_battery')
    charging = attrs.get('charging') in (True, 'True')
    limit = 360 if charging else (75 if seen.hour >= 23 or seen.hour < 6 else 30)
    minutes = round((c.now - seen).total_seconds() / 60)
    if minutes > limit:
        c.add('kindle', 'Kindle hasn’t checked in, %s' % ('%d min' % minutes if minutes < 120 else '%d h' % round(minutes / 60)),
              more=['Last check-in: ' + seen.strftime('%a %d %b %H:%M')])
    level = c.num('sensor.kindle_battery')
    if level is not None and level <= 25 and not charging and minutes < limit:
        c.add('kindle_charge', 'Charge the Kindle, %d%%' % level, '', level <= 10)


# ---------------------------------------------------------------- batteries
def batteries(c):
    devices, entities = c.reg.get('devices') or {}, c.reg.get('entities') or {}
    areas = c.reg.get('area_names') or {}
    skip = ['iphone', 'ipad', 'watch', 'cooper_e'] + [p for r in robots(c) for p in r[3]]
    ignored = c.state('input_text.kindle_ignored_devices')
    fc = c.attrs('sensor.battery_forecast').get('forecast') or {}
    offline = set()
    for eid in sorted(c.by_id):
        domain = eid.partition('.')[0]
        s = c.by_id[eid]
        attrs = s.get('attributes') or {}
        if domain not in ('sensor', 'binary_sensor') or 'battery' not in eid or attrs.get('device_class') != 'battery' or any(w in eid for w in skip):
            continue
        ent = entities.get(eid) or {}
        did = ent.get('device_id')
        if did and did in ignored:
            continue
        dev = devices.get(did) or {}
        model = BATTERY_TYPES.get(dev.get('model_id')) or BATTERY_TYPES.get(dev.get('model')) or ''
        recharge = model == 'recharge'
        area = areas.get(ent.get('area_id') or dev.get('area_id')) or ''
        if devices and not area and not recharge:
            continue
        name = (dev.get('name_by_user') or dev.get('name') or attrs.get('friendly_name') or eid).strip()
        where = name if not area or area.split()[0].lower() in name.lower() else '%s (%s)' % (name, area)
        sensor = 'Sensor: %s' % (attrs.get('friendly_name') or eid)
        kind = '' if not model or recharge else 'Battery type: ' + model
        state = s.get('state')
        if state == 'unavailable':
            if (did or eid) not in offline:
                offline.add(did or eid)
                c.add('battery', where + ': offline, check battery', more=[sensor, kind])
            continue
        if domain == 'binary_sensor':
            if state == 'on':
                c.add('battery', where + ': battery low', more=[sensor, kind])
            continue
        level = num(state)
        if level is None:
            continue
        f = fc.get(eid) or {}
        left = num(f.get('d'))
        if (left < 20 or level <= 5) if left is not None else level <= 15:
            est = ', about %d days' % max(1, -(-left // 1)) if left is not None else ''
            c.add('battery', '%s%s: %d%%%s' % ('Recharge ' if recharge else '', where, round(level), est), '',
                  (left is not None and left < 7) or level <= 5, [sensor, kind])
        elif (num(f.get('f')) or 0) >= 2:
            c.add('battery', where + ': dropping out, battery?', more=[sensor, kind])


# ---------------------------------------------------------------- calendar, messages, bins
def tomorrow(c):
    text = c.state('sensor.family_tomorrow_first_event')
    if c.now.hour >= 18 and text.find('|') > 0:
        at, _, what = text.partition('|')
        c.add('tomorrow', 'Tomorrow %s%s' % ('' if at == 'All day' else at + ', ', what))


def messages(c):
    for k in '123':
        text = c.state('input_text.kindle_msg_' + k).strip()
        if text not in GONE:
            parts = text.split('|')
            c.add('message', parts[0].strip(), parts[1].strip() if len(parts) > 1 else '')


def bins(c):
    days = {}
    for key, label in BINS.items():
        dates = sorted(k for k in c.attrs(BIN_PREFIX + key) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', k))
        if dates:
            days.setdefault(dates[0], []).append(label)
    today = c.now.date().isoformat()
    cal = 'calendar.waste_collection_schedule_bins'
    if c.on(cal) and str(c.attrs(cal).get('start_time') or '')[:10] == today and today not in days:
        days[today] = ['Today’s bins']
    done = lambda k: k == today and c.now.hour >= 12
    keys = sorted(days)
    for k in ([k for k in keys if not done(k)] + [k for k in keys if done(k)])[:2]:
        names = ', '.join(days[k])
        d = datetime.fromisoformat(k).date()
        n = (d - c.now.date()).days
        if done(k):
            c.add('bins', 'Bins collected today: ' + names, 'next dates arrive overnight')
        elif n == 0:
            c.add('bins', 'Bins TODAY: ' + names, 'put out now, by 7am' if c.now.hour < 7 else 'collection this morning', True)
        elif n == 1:
            c.add('bins', 'Bins TOMORROW: ' + names, 'put out tonight', True)
        else:
            c.add('bins', 'Bins %s: %s' % (d.strftime('%a %d %b'), names), 'in %d days' % n)


RULES = (messages, safety, dishwasher, energy, robot_rows, kindle, backup, frost, health, batteries, tomorrow, bins)


def build(by_id, now=None, reg=None):
    if not by_id:
        return {'available': False, 'rows': [], 'issues': []}
    c = Ctx(by_id, now or datetime.now().astimezone(), reg)
    issues = []
    for rule in RULES:
        try:
            rule(c)
        except Exception:
            issues.append('The %s check failed' % rule.__name__.replace('_', ' '))
    for r in c.rows:
        if not r['more']:
            r['more'] = [r['detail'] or r['title']]
    c.rows.sort(key=lambda r: (not r['urgent'], r['kind'] == 'bins'))   # urgent first, plain bin days last; stable otherwise
    return {'available': True, 'rows': c.rows, 'issues': issues}

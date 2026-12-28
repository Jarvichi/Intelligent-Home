"""daily_status: the 06:00 Discord morning card (port of the Home Assistant automation daily_status_message; task #633).
One embed in a channel: weather and what to wear, yesterday's electricity and gas, bins, the car charge, dishwasher, low batteries, family calendar
today and birthdays in the next 7 days. The weather icon is the embed thumbnail. Birthdays come straight from the birthdays_feed data
(its `folder` setting; no sensor needed); calendar events with 'birth' in the title are added when that name is not already listed.
Every house value is a setting (JSON in plugins[].settings); an empty entity setting leaves that line out. Defaults, in brackets:
  channel_id ('')  token_option (discord_token)  at (06:00, daily)
  weather_entity (sensor.weather_forecast; attribute `daily`, first item = today)
  icons_dir (/media/weather_icons; files weather_<condition>.png, fallback weather_cloudy.png)
  electricity_kwh_entity ('')  electricity_cost_entity ('')  gas_kwh_entity ('')  gas_cost_entity ('')   (yesterday's totals)
  bins_entity ('': a calendar entity, state attributes start_time and message)
  car_history_entity ('': attribute `last` = {end, why, p, cost})   car_name (the car)
  dishwasher_entity ('': input_boolean, on = needs unloading)   low_batteries_entity ('': a count)
  calendar_entity ('': family calendar)
Dry (default): builds the card, logs it, posts nothing, saves nothing. Live: posts once per day (state last_day).
SWAP: set it live only after automation.daily_status_message is switched off (never both)."""
import datetime as dt
import os

from plugins import birthdays_feed

NAME = 'daily_status'
SCHEDULE = {'kind': 'daily', 'at': '06:00'}
DEFAULTS = {'channel_id': '', 'token_option': 'discord_token', 'weather_entity': 'sensor.weather_forecast', 'icons_dir': '/media/weather_icons',
            'electricity_kwh_entity': '', 'electricity_cost_entity': '', 'gas_kwh_entity': '', 'gas_cost_entity': '',
            'bins_entity': '', 'car_history_entity': '', 'car_name': 'Car', 'dishwasher_entity': '', 'low_batteries_entity': '',
            'calendar_entity': ''}
RAINY = ('rainy', 'pouring', 'lightning-rainy', 'snowy-rainy')


def _f(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def colour(hi):
    return 15105570 if hi >= 24 else (3447003 if hi <= 10 else (1752220 if hi <= 15 else 3066993))


def wear(hi, lo):
    if hi >= 24:
        return 'hot, dress light and drink plenty'
    if hi <= 10 or (lo is not None and lo <= 2):
        return 'cold, dress warm'
    if hi <= 15:
        return 'cool, a warm layer'
    return 'mild, normal clothes'


def event_start(ev):
    """ISO text of an event start from the REST shape ({'date'|'dateTime'}) or a plain string."""
    st = ev.get('start')
    if isinstance(st, dict):
        st = st.get('dateTime') or st.get('date')
    return st if isinstance(st, str) else ''


def when_word(d):
    return 'TODAY' if d == 0 else ('tomorrow' if d == 1 else 'in %d days' % d)


def birthday_parts(week7, events, today):
    """Lines 'Name's birthday <when>' from week7 text, plus calendar birthdays (next 8 days) whose first name is not already listed."""
    out, names = [], []
    for line in str(week7 or '').split('\n'):
        if '|' not in line:
            continue
        name, _, d = line.partition('|')
        d = int(_f(d, 99))
        out.append("%s's birthday %s" % (name, when_word(d)))
        names.append(name.split(' ')[0].lower())
    for d in range(8):
        day = (today + dt.timedelta(days=d)).isoformat()
        for e in events:
            summ = str(e.get('summary') or '')
            if 'birth' in summ.lower() and event_start(e)[:10] == day and not any(n in summ.lower() for n in names):
                out.append('%s %s' % (summ, when_word(d)))
    return out


def week7_text(ctx):
    """'Name|days' lines for the next 7 days from the birthdays_feed data; '' when it cannot be read."""
    try:
        code, data = birthdays_feed.http_data('', ctx.sibling_settings(birthdays_feed.NAME), ctx.now, [], {})
        if code == 200:
            return '\n'.join(data['week7'])
        ctx.log('birthdays not available (%s), card without them' % data.get('why'))
    except Exception as e:
        ctx.log('birthdays failed (%s), card without them' % type(e).__name__)
    return ''


def build(states, events, now, s, week7=''):
    """-> (title, description, colour, condition). states = {entity_id: {state, attributes}}; events = calendar events (REST dicts); week7 = 'Name|days' lines."""
    def st(e):
        return (states.get(e) or {}).get('state') if e else None

    def at(e):
        return (states.get(e) or {}).get('attributes') or {} if e else {}
    today = now.date()
    daily = at(s['weather_entity']).get('daily') or [{}]
    w = daily[0] if daily and isinstance(daily[0], dict) else {}
    hi, lo = _f(w.get('temperature')), _f(w.get('templow'))
    rain = _f(w.get('precipitation'), 0.0)
    cond = str(w.get('condition') or '')
    L = []
    if hi is not None:
        L.append('\U0001F321 **Today:** %d°%s' % (round(hi), ' (low %d°)' % round(lo) if lo is not None else ''))
        L.append('☁ **Sky:** ' + cond.replace('partlycloudy', 'partly cloudy').replace('-', ' '))
        L.append('\U0001F455 **Wear:** ' + wear(hi, lo))
        if rain >= 0.5 or cond in RAINY:
            L.append('☔ **Wet:** %.1f mm, take a waterproof' % rain)
    ec, ep = _f(st(s['electricity_kwh_entity'])), _f(st(s['electricity_cost_entity']))
    if ec is not None:
        L.append('⚡ Yesterday: %.1f kWh%s' % (ec, ' (£%.2f)' % ep if ep is not None else ''))
    gc, gp = _f(st(s['gas_kwh_entity'])), _f(st(s['gas_cost_entity']))
    if gc is not None:
        L.append('\U0001F525 Gas yesterday: %.1f kWh%s' % (gc, ' (£%.2f)' % gp if gp is not None else ''))
    b = at(s['bins_entity'])
    if b.get('start_time'):
        try:
            bd = dt.datetime.fromisoformat(str(b['start_time']).replace('Z', '+00:00'))
            bd = (bd.astimezone(now.tzinfo) if bd.tzinfo else bd).date()
            if (bd - today).days in (0, 1):
                L.append('\U0001F5D1 %s %s' % (str(b.get('message') or 'Bins').replace(' Collection', ''), 'today' if bd == today else 'tomorrow'))
        except ValueError:
            pass
    mc = at(s['car_history_entity']).get('last') or {}
    if mc.get('end'):
        try:
            end = dt.datetime.fromisoformat(str(mc['end']))
            end = end.replace(tzinfo=now.tzinfo) if end.tzinfo is None else end
            if (now - end).total_seconds() < 64800:
                charging = mc.get('why') == 'charging'
                L.append('\U0001F697 %s %s %s%s, cost %s' % (s['car_name'], 'charging' if charging else 'charged',
                         str(mc.get('p', '')).replace(' → ', '% → '), ' so far' if charging else '', mc.get('cost', '')))
        except ValueError:
            pass
    if s['dishwasher_entity'] and st(s['dishwasher_entity']) == 'on':
        L.append('\U0001F37D Dishwasher needs unloading')
    lb = int(_f(st(s['low_batteries_entity']), 0))
    if lb > 0:
        L.append('\U0001F50B %d low batteries' % lb)
    ti = today.isoformat()
    tev = [e for e in events if event_start(e)[:10] == ti]
    if tev:
        L.append('\U0001F4C5 Today (family calendar): ' + '; '.join(
            '%s%s' % (e.get('summary', ''), ' at ' + event_start(e)[11:16] if 'T' in event_start(e) else '') for e in tev))
    bd_parts = birthday_parts(week7, events, today)
    if bd_parts:
        L.append('\U0001F382 ' + ' · '.join(bd_parts))
    return 'Good morning · ' + now.strftime('%A %-d %B'), '\n'.join(L), colour(hi if hi is not None else 15.0), cond or 'cloudy'


def run(ctx):
    s = ctx.settings
    if not s['channel_id']:
        ctx.log('not configured (needs channel_id in settings)')
        return False
    today = ctx.now.date()
    if ctx.state.load('state').get('last_day') == today.isoformat():
        ctx.log('already posted today, skipped')
        return True
    states = {x['entity_id']: x for x in (ctx.ha.get('states') or []) if x.get('entity_id')}
    events = []
    if s['calendar_entity']:
        t0 = ctx.now.replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            events = ctx.ha.calendar_events(s['calendar_entity'], t0, t0 + dt.timedelta(days=8))
        except Exception as e:
            ctx.log('calendar failed (%s), card without it' % type(e).__name__)
    title, body, col, cond = build(states, events, ctx.now, s, week7_text(ctx))
    icon = 'weather_%s.png' % cond
    path = os.path.join(s['icons_dir'], icon)
    if not os.path.isfile(path):
        icon, path = 'weather_cloudy.png', os.path.join(s['icons_dir'], 'weather_cloudy.png')
    file = None
    try:
        with open(path, 'rb') as fh:
            file = (icon, fh.read())
    except OSError:
        ctx.log('weather icon not found, card without thumbnail')
    embed = {'title': title, 'description': body, 'color': col, 'footer': {'text': 'Daily status · every day 06:00'}}
    if file:
        embed['thumbnail'] = {'url': 'attachment://' + icon}
    if not ctx.discord.post_rich(s['channel_id'], '', embeds=[embed], file=file, token_option=s['token_option']):
        return True   # dry run (logged by the helper, with the card text)
    ctx.state.save('state', {'last_day': today.isoformat()})
    ctx.log('posted the daily status')
    return True

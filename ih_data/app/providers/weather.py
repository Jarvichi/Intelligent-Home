"""Weather provider: one weather answer for every IH add-on (assistants, jobs, displays).

Sources, best first: sensor.weather_forecast_best (the Jobs Met Office job: Met Office with met.no fallback, 3 h stale rule), then the Home Assistant
weather entity (`fallback_weather_entity`, default weather.forecast_home). Days beyond the 3 the job publishes come from the weather entity's daily forecast.
Fixed fields only: words from a fixed list and numbers. Nothing from a sensor is passed through, so no keys, addresses or place names can leak.
"""
import time
from datetime import datetime, timezone

TOPIC = 'weather'
DESCRIPTION = 'Weather now and the next days (high/low, condition, rain chance). params: days=1..7 (default 3).'
STALE_S = 3 * 3600
MAX_DAYS = 7
BEST, MET = 'sensor.weather_forecast_best', 'sensor.met_office_forecast'
DEFAULT_ENTITY = 'weather.forecast_home'
SOURCES = {'met_office': 'Met Office', 'met.no': 'met.no', 'home_assistant': 'Home Assistant weather'}
CONDITIONS = {'clear-night': 'Clear', 'cloudy': 'Cloudy', 'exceptional': 'Exceptional', 'fog': 'Foggy', 'hail': 'Hail', 'lightning': 'Thunder',
              'lightning-rainy': 'Thunder and rain', 'partlycloudy': 'Part cloudy', 'pouring': 'Heavy rain', 'rainy': 'Rainy', 'snowy': 'Snowy',
              'snowy-rainy': 'Sleet', 'sunny': 'Sunny', 'windy': 'Windy', 'windy-variant': 'Windy'}
NAMES = ('today', 'tomorrow')


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def _round(v, n=1):
    return None if v is None else round(v, n)


def _when(text):
    try:
        d = datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _day(d, name, date=None):
    prob = _num(d.get('precipitation_probability'))
    return {'name': name, 'date': date, 'condition': CONDITIONS.get(d.get('condition')), 'high_c': _round(_num(d.get('temperature'))),
            'low_c': _round(_num(d.get('templow'))), 'rain_chance_pct': None if prob is None else int(round(max(0.0, min(100.0, prob)))),
            'rain_mm': _round(_num(d.get('precipitation')))}


def _label(i, dt, now):
    """today / tomorrow, then the weekday name (monday ...)."""
    if dt is None:
        return NAMES[i] if i < 2 else 'day_%d' % (i + 1)
    gap = (dt.date() - datetime.fromtimestamp(now, dt.tzinfo).date()).days
    return NAMES[gap] if gap in (0, 1) else dt.strftime('%A').lower()


def build(best, met=None, entity_daily=None, entity_now=None, now=None, days=3):
    """HA state dicts -> weather dict, or None when no forecast exists. entity_daily = the weather entity's daily forecast list (for days beyond the job's 3)."""
    now = time.time() if now is None else now
    days = max(1, min(MAX_DAYS, int(days)))
    a = best.get('attributes') if isinstance(best, dict) and isinstance(best.get('attributes'), dict) else {}
    daily = [d for d in (a.get('daily') or []) if isinstance(d, dict)]
    source = str(a.get('source') or (best or {}).get('state') or '') if daily else ''
    ma = met.get('attributes') if isinstance(met, dict) and isinstance(met.get('attributes'), dict) else {}
    fetched = _when(ma.get('fetched_at'))
    age = None if fetched is None else max(0.0, now - fetched.timestamp())
    stale = source == 'met_office' and age is not None and age > STALE_S
    ent = [d for d in (entity_daily or []) if isinstance(d, dict)]
    if not daily or stale:
        if not ent:
            return None
        daily, source, stale_note = ent, 'home_assistant', ('Met Office data older than 3 hours: using Home Assistant weather' if stale else '')
        age = None
    else:
        stale_note = ''
        if days > len(daily) and ent:       # the job publishes 3 days: take the rest from the weather entity, matched by date
            have = {(_when(d.get('datetime')) or datetime.fromtimestamp(0, timezone.utc)).date() for d in daily}
            daily = daily + [d for d in ent if (_when(d.get('datetime')) or datetime.fromtimestamp(0, timezone.utc)).date() not in have]
    hourly = [h for h in (a.get('hourly') or []) if isinstance(h, dict)]
    ea = entity_now.get('attributes') if isinstance(entity_now, dict) and isinstance(entity_now.get('attributes'), dict) else {}
    if hourly:
        cur_temp, cur_cond = _num(hourly[0].get('temperature')), hourly[0].get('condition')
    else:   # no hourly: the weather entity's own reading; never today's high passed off as 'now'
        cur_temp = _num(ea.get('temperature'))
        cur_cond = entity_now.get('state') if isinstance(entity_now, dict) and entity_now.get('state') in CONDITIONS else daily[0].get('condition')
    out_days = []
    for i, d in enumerate(daily[:days]):
        dt = _when(d.get('datetime'))
        out_days.append(_day(d, _label(i, dt, now), dt.date().isoformat() if dt else None))
    if not out_days:
        return None
    return {'now': {'condition': CONDITIONS.get(cur_cond), 'temperature_c': _round(cur_temp)},
            'days': out_days,
            'source': SOURCES.get(source, 'unknown'), 'source_note': stale_note,
            'forecast_age_min': None if age is None else int(age // 60)}


def text(s):
    """One short plain-text block from build()."""
    def f(v, unit=''):
        return 'n/a' if v is None else ('%g%s' % (v, unit))
    n = s['now']
    lines = ['Now: %s, %s' % (n['condition'] or 'n/a', f(n['temperature_c'], '°C'))]
    for d in s['days']:
        lines.append('%s: %s, high %s, low %s, rain chance %s, rain %s' % (d['name'].replace('_', ' ').capitalize(), d['condition'] or 'n/a', f(d['high_c'], '°C'),
                                                                          f(d['low_c'], '°C'), f(d['rain_chance_pct'], '%'), f(d['rain_mm'], ' mm')))
    lines.append('Source: %s%s' % (s['source'], ' (%s)' % s['source_note'] if s['source_note'] else ''))
    return '\n'.join(lines) + '\n'


def read_states(ha, entity=DEFAULT_ENTITY, want_entity_forecast=True):
    """-> (best, met, entity_daily, entity_state). Every read is best effort; a failed one is None / []."""
    def st(e):
        try:
            return ha.get('states/' + e, 5)
        except Exception:
            return None
    daily = []
    if want_entity_forecast:
        try:
            r = ha.post('services/weather/get_forecasts?return_response', {'entity_id': entity, 'type': 'daily'}, 10)
            daily = ((r or {}).get('service_response') or {}).get(entity, {}).get('forecast') or []
        except Exception:
            daily = []
    return st(BEST), st(MET), daily, st(entity)


def get(ha, params, now, entity=DEFAULT_ENTITY, mo=None):
    """-> weather dict; raises LookupError when there is no forecast at all. params['days'] = 1..7.
    mo = providers.metoffice.MetOffice or None. shadow: serve the old answer, compare the direct one. live: serve the direct one only while it matches."""
    try:
        days = int(params.get('days', 3))
    except (TypeError, ValueError):
        days = 3
    best, met, ent_daily, ent_state = read_states(ha, entity, want_entity_forecast=True)
    s = build(best, met, ent_daily, ent_state, now, days)
    if mo is not None and mo.enabled():
        try:
            nb, nm = mo.states(ha)
            new = build(nb, nm, ent_daily, ent_state, now, days) if nb else None
            if new is not None:
                mo.record(s, new)
                if mo.mode == 'live' and mo.matching():
                    s = new
        except Exception as e:
            mo.log('metoffice shadow failed (%s)' % type(e).__name__)
    if s is None:
        raise LookupError('no forecast')
    return s


def card(ha, now, entity=DEFAULT_ENTITY):
    """Rows for the ingress 'Today' card (same row format the shared status page draws)."""
    s = get(ha, {'days': 3}, now, entity)
    rows = []
    for d in s['days']:
        row = {'name': d['name'].capitalize(), 'state': s['source']}
        if d['high_c'] is not None:
            row['value'] = ('%.1f' % d['high_c']).rstrip('0').rstrip('.') + '°'
        else:
            row['plain'] = True
        words = [d['condition']] if d['condition'] else []
        if d['low_c'] is not None:
            words.append('Low ' + ('%.1f' % d['low_c']).rstrip('0').rstrip('.') + '°')
        if words:
            row['model'] = '. '.join(words)
        if d['rain_chance_pct'] is not None:
            row['pct'] = float(d['rain_chance_pct'])
            row['note'] = '%d%% chance of rain' % d['rain_chance_pct']
        rows.append(row)
    return {'title': 'Weather', 'subtitle': 'What the house answers when asked: ' + s['source'] + (' (%s)' % s['source_note'] if s['source_note'] else ''), 'rows': rows}

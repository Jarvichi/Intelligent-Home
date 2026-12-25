"""battery_watch: the house battery scripts as one plugin (port of battery_forecast.py, battery_swap.py; task #468, part of #421).
FORECAST (at start-up and every 6 h): days left per battery sensor, from hourly long-term statistics over the HA websocket (+ the entity, device and area
registries, and history for the solo drop-out check). Published as sensor.battery_forecast: state = now (ISO), attribute `forecast` = {entity_id: {...}}.
Keys per sensor: d days left, r percent lost per 30 days, e empty date, c change-by date (empty - 7 days), p percent now (the state text), n device name,
a area, k kind, b battery type, s 1 = stuck at exactly 100% for 7+ days (blind), f solo drop-outs in 2 days. The maths is the same as battery_forecast.py:
Theil-Sen slope over the daily means since the last reset (a day-on-day rise > 10 points), at least 7 days and a fall of 2+ points, per-model empty level
(5%; Hue motion sensors 25%), a new battery (jump of 20+ points) clears the drop-out count.
SWAP DETECTOR (every 5 min): reads the battery % over REST for the devices in the last forecast whose type is "N×type"; a rise of `jump` (30) points over
the last real reading (seen < 24 h ago) that still holds `hold_s` (540) seconds later = battery replaced. It then sets input_number.battery_stock_<type>
itself (never below 0). State and the last 10 events live in the plugin state ('swap', 'swap_log'); sensor.battery_swap_log = number of events, attribute `rows`.
Settings (JSON in plugins[].settings), defaults in brackets:
  forecast_entity (sensor.battery_forecast)  swap_log_entity (sensor.battery_swap_log)  forecast_hours (6)  lookback_days (150)
  jump (30)  hold_s (540)  stock_prefix (input_number.battery_stock_)  skip_entities (sensor.kindle_battery, sensor.glanceclock_battery)
  skip_platforms (cardata, bmw_connected_drive, polestar_api): integrations whose battery sensors are cars, not gadget batteries; never
                        forecast or alerted (a parked car's "charge at end of trip" sat at 36% and was DMed as a battery to change).
  device_battery_types ({}: HA device id -> battery text for one device, e.g. {"<device id>": "recharge the battery pack"}; the old script had one)
ALERT: with `alert_user_id` set, one Discord DM per battery when its change-by date is within `alert_days` (21) days or it is at or under `alert_pct` (25) %.
It is sent once; the battery is armed again when it is no longer due (a new battery). Settings alert_user_id (''= off), alert_token_option (discord_token).
Dry (default): reads everything, logs what it would publish and set; publishes nothing, sets no helper, saves no state.
SWAP: set the plugin live only after the old shell_command / automation 'battery_swap_watch' / 'battery_forecast_refresh' are switched off (never both)."""
import json
import re
from datetime import datetime, timezone

NAME = 'battery_watch'
SCHEDULE = {'kind': 'every', 'minutes': 5}
DEFAULTS = {'forecast_entity': 'sensor.battery_forecast', 'swap_log_entity': 'sensor.battery_swap_log', 'forecast_hours': 6, 'lookback_days': 150,
            'jump': 30.0, 'hold_s': 540, 'stock_prefix': 'input_number.battery_stock_',
            'skip_entities': ['sensor.kindle_battery', 'sensor.glanceclock_battery'], 'device_battery_types': {},
            'skip_platforms': ['cardata', 'bmw_connected_drive', 'polestar_api'],
            'alert_user_id': '', 'alert_token_option': 'discord_token', 'alert_days': 21, 'alert_pct': 25.0}

_LAST = {'ts': 0, 'fc': None}   # when the forecast last ran in this process, and its result
FLOOR = 5.0
KIND = {'TRVZB': 'radiator valve', 'RWL021': 'Hue dimmer', 'SML001': 'Hue motion sensor', 'SML002': 'Hue outdoor motion sensor', 'RDM001': 'Hue wall module',
        'TEST200228': 'door lock', 'NONE': 'door lock', 'MD': 'motion detector', 'SWD': 'door/window contact', 'TWINGUARD': 'smoke alarm',
        'T8113': 'Eufy camera', 'T8162': 'Eufy solar camera'}
BTYPE = {'BILRESA scroll wheel': '2×AAA', 'BILRESA dual button': '2×AAA', 'MD': '1×CR123A', 'SWD': '2×AAA', 'TWINGUARD': '6×AA', 'RWL021': '1×CR2450',
         'Hue dimmer switch': '1×CR2450', 'SML001': '2×AAA', 'SML002': '2×AA', 'RDM001': '1×CR2450', 'TRVZB': '3×AA', 'TEST200228': '4×AA',
         'T8113': 'recharge the camera (USB)', 'T8162': 'recharge the camera (solar, or USB in winter)'}
FLOOR_MODEL = {'SML001': 25.0, 'SML002': 25.0}
MIN_DAYS = 7
RESET_JUMP = 10.0
MIN_DROP = 2.0
SWAP_MAXAGE = 86400
SWAP_KEEP = 10


def theil_sen(pts):
    slopes = sorted((pts[j][1] - pts[i][1]) / (pts[j][0] - pts[i][0])
                    for i in range(len(pts)) for j in range(i + 1, len(pts)) if pts[j][0] != pts[i][0])
    return slopes[len(slopes) // 2] if slopes else None


def day_series(stat_rows):
    """{statistic_id: {day: [mean, ...]}} from the websocket result {id: [{start, mean}]}. start = ms since epoch (or seconds, or ISO text)."""
    out = {}
    for sid, rows in (stat_rows or {}).items():
        for r in rows or []:
            m, st = r.get('mean'), r.get('start')
            if m is None or st is None:
                continue
            if isinstance(st, str):
                st = datetime.fromisoformat(st.replace('Z', '+00:00')).timestamp()
            elif st > 1e11:
                st = st / 1000.0
            out.setdefault(sid, {}).setdefault(int(st // 86400), []).append(m)
    return out


def _ts(text):
    return datetime.fromisoformat(str(text).replace('Z', '+00:00')).timestamp()


def drop_outs(history, now):
    """history = {entity_id: REST history rows}. Returns ({entity: count of solo drop-outs in the last 2 days}, unavailable events)
    Solo = fewer than 4 other battery entities went unavailable within 2 minutes (so not a Home Assistant restart)."""
    since3 = now - 2 * 86400
    un, series = [], {}
    for eid, rows in history.items():
        prev, vals = None, []
        for r in sorted(rows or [], key=lambda r: _ts(r.get('last_updated') or r.get('last_changed'))):
            ts = _ts(r.get('last_updated') or r.get('last_changed'))
            st = r.get('state')
            if st == 'unavailable' and prev not in (None, 'unavailable', 'unknown') and ts >= since3:
                un.append((eid, ts))
            prev = st
            try:
                vals.append((ts, float(st)))
            except (TypeError, ValueError):
                pass
        series[eid] = vals

    def near(eid, t):
        return sum(1 for e2, t2 in un if e2 != eid and abs(t2 - t) < 120)
    solo = {}
    for eid, ts in un:
        if near(eid, ts) < 4:
            solo[eid] = solo.get(eid, 0) + 1
    for eid in list(solo):
        jump, prev = 0, None
        for ts, v in series.get(eid, []):
            if ts >= since3 - 86400 and prev is not None and v - prev >= 20:
                jump = ts
            if ts >= since3 - 86400:
                prev = v
        if jump:
            n = sum(1 for e2, t in un if e2 == eid and t > jump and near(eid, t) < 4)
            if n:
                solo[eid] = n
            else:
                del solo[eid]
    return solo


def forecast(days_by_id, states, entities, devices, areas, solo, now, tz, skip=(), dev_types=None, skip_platforms=()):
    """The forecast dict. states = {entity_id: state text}; entities/devices/areas = registry lists; now = unix seconds."""
    ent = {e['entity_id']: e for e in entities or []}
    dev = {d['id']: d for d in devices or []}
    area = {a.get('area_id') or a.get('id'): a['name'] for a in areas or []}
    out = {}
    today = int(now // 86400)
    for sid, days in days_by_id.items():
        pts = [(d, sum(v) / len(v)) for d, v in sorted(days.items())]
        cut = 0
        for i in range(1, len(pts)):
            if pts[i][1] - pts[i - 1][1] > RESET_JUMP:
                cut = i
        seg = pts[cut:]
        en = ent.get(sid, {})
        if en.get('platform') in skip_platforms:
            continue
        dv = dev.get(en.get('device_id'), {})
        floor = FLOOR_MODEL.get(dv.get('model_id') or '', FLOOR_MODEL.get(dv.get('model') or '', FLOOR))
        res = {'d': None, 'r': None, 'e': None, 'c': None}
        if len(seg) >= MIN_DAYS and seg[0][1] - seg[-1][1] >= MIN_DROP:
            slope = theil_sen(seg)
            if slope is not None and slope < 0:
                dl = max(0.0, (seg[-1][1] - floor) / -slope)
                res = {'d': round(dl, 1), 'r': round(-slope * 30, 1),
                       'e': datetime.fromtimestamp(now + dl * 86400, tz).strftime('%Y-%m-%d'),
                       'c': datetime.fromtimestamp(now + max(0.0, dl - 7) * 86400, tz).strftime('%Y-%m-%d')}
        last7 = [v for d, v in pts if d >= today - 7]
        if len(last7) >= 7 and all(v >= 99.95 for v in last7):
            res['s'] = 1
        if solo.get(sid):
            res['f'] = solo[sid]
        pn = states.get(sid)
        res['p'] = pn if pn is not None else None
        res['n'] = dv.get('name_by_user') or dv.get('name') or en.get('original_name') or sid
        mdl = dv.get('model_id') or dv.get('model') or ''
        res['k'] = KIND.get(mdl, KIND.get(dv.get('model') or '', 'IKEA button' if 'BILRESA' in mdl.upper() else ''))
        res['b'] = (dev_types or {}).get(dv.get('id')) or BTYPE.get(dv.get('model_id') or '') or BTYPE.get(dv.get('model') or '') or ''
        ar = en.get('area_id') or dv.get('area_id')
        res['a'] = area.get(ar, '') if ar else ''
        if pn is None or sid in skip:
            continue
        out[sid] = res
    return out


def swap_run(readings, stocks, st, now, jump=30.0, hold=540):
    """The swap detector (same rules as battery_swap.py). readings = [(entity, value text, battery type 'N×type', device name)].
    Mutates st. Returns (events, new stock values {type: n}, seeded count)."""
    ev, setv, seeded = [], {}, 0
    for eid, val, b, name in readings:
        try:
            v = float(val)
        except (TypeError, ValueError):
            continue
        if not 0 <= v <= 100:
            continue
        s = st.get(eid)
        if not s or now - s['t'] > SWAP_MAXAGE:
            st[eid] = {'base': v, 't': now}
            seeded += 1
            continue
        c = s.get('cand')
        if c:
            if v - s['base'] >= jump and v >= c['v'] - 10:
                if now - c['t'] >= hold:
                    m = re.match(r'^(\d+)×(.+)$', b or '')
                    s.update(base=v, t=now)
                    s.pop('cand')
                    if not m:
                        continue
                    cells, typ = int(m.group(1)), m.group(2).strip()
                    if typ not in stocks:
                        ev.append({'dev': name, 'type': typ, 'cells': cells, 'skip': 'no stock helper'})
                        continue
                    before = setv.get(typ, stocks[typ])
                    after = max(0, before - cells)
                    setv[typ] = after
                    ev.append({'ts': int(now), 'dev': name, 'type': typ, 'cells': cells, 'pct_before': c['b'], 'pct_after': v,
                               'stock_before': before, 'stock_after': after})
                continue
            s.pop('cand')
            continue
        if v - s['base'] >= jump:
            s['cand'] = {'v': v, 't': now, 'b': s['base']}
            s['t'] = now
        else:
            s['base'] = v
            s['t'] = now
    return ev, setv, seeded


def log_rows(log, tz):
    return [dict(e, line='%s: %s, -%d x %s, spares %d to %d (battery %d%% to %d%%)' % (
        datetime.fromtimestamp(e['ts'], tz).strftime('%a %d %b %H:%M'), e['dev'], e['cells'], e['type'],
        e['stock_before'], e['stock_after'], e['pct_before'], e['pct_after'])) for e in log]


def _battery_states(all_states, skip=()):
    """{entity_id: state text} for sensor.*battery* entities measured in %."""
    return {s['entity_id']: s.get('state') for s in all_states or []
            if s.get('entity_id', '').startswith('sensor.') and 'battery' in s['entity_id']
            and (s.get('attributes') or {}).get('unit_of_measurement') == '%'}


def run_forecast(ctx, all_states):
    s = ctx.settings
    now = ctx.now.timestamp()
    states = _battery_states(all_states)
    ids = sorted(states)
    start = ctx.now.timestamp() - float(s['lookback_days']) * 86400
    iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')
    stats, ents, devs, areas = ctx.ha.ws_many([
        {'type': 'recorder/statistics_during_period', 'start_time': iso(start), 'end_time': iso(now + 3600), 'statistic_ids': ids,
         'period': 'hour', 'types': ['mean']},
        {'type': 'config/entity_registry/list'}, {'type': 'config/device_registry/list'}, {'type': 'config/area_registry/list'}])
    hist = {}
    hstart = datetime.fromtimestamp(now - 3 * 86400, ctx.now.tzinfo)
    for eid in ids:
        try:
            hist[eid] = ctx.ha.history(eid, hstart, ctx.now)
        except Exception as e:
            ctx.log('history for %s failed (%s)' % (eid, type(e).__name__))
    solo = drop_outs(hist, now)
    out = forecast(day_series(stats), states, ents, devs, areas, solo, now, ctx.now.tzinfo, s['skip_entities'], s['device_battery_types'], s['skip_platforms'])
    _LAST['ts'], _LAST['fc'] = now, out   # in memory: a start-up always forecasts; dry mode saves nothing to disk
    if not ctx.dry:
        ctx.state.save('forecast', out)
    ctx.publish(s['forecast_entity'], ctx.now.isoformat(), {'forecast': out, 'icon': 'mdi:battery-clock', 'friendly_name': 'Battery Forecast'})
    ctx.log('forecast: %d batteries, %d with a number of days left' % (len(out), sum(1 for v in out.values() if v['d'] is not None)))
    return out


def due_alerts(fc, sent, today, days, pct):
    """(rows to DM, new sent list). fc = forecast dict, sent = entity ids already alerted, today = date. A battery that is no longer due is forgotten."""
    rows, keep = [], []
    for sid, v in sorted(fc.items()):
        try:
            p = float(v.get('p'))
        except (TypeError, ValueError):
            continue
        c = v.get('c')
        due = p <= pct
        if c and not due:
            try:
                due = (datetime.strptime(c, '%Y-%m-%d').date() - today).days <= days
            except ValueError:
                pass
        if not due:
            continue
        keep.append(sid)
        if sid not in sent:
            what = ' '.join(x for x in (v.get('k'), v.get('a') and 'in the ' + v['a']) if x)
            rows.append((sid, '\U0001f50b **%s** (%s) is at %d%%%s.%s' % (
                v.get('n') or sid, what or sid, round(p), '; change it by ' + datetime.strptime(c, '%Y-%m-%d').strftime('%a %d %b') if c else '',
                ' ' + v['b'][0].upper() + v['b'][1:] + '.' if v.get('b') else '')))
    return rows, keep


def run_alerts(ctx, fc):
    s = ctx.settings
    if not s.get('alert_user_id') or not fc:
        return
    sent = ctx.state.load('alerts_sent', default=[])
    if not isinstance(sent, list):
        sent = []
    rows, keep = due_alerts(fc, sent, ctx.now.date(), float(s['alert_days']), float(s['alert_pct']))
    for sid, text in rows:
        ctx.log('%sDM: %s' % ('[DRY] ' if ctx.dry else '', text))
        if ctx.dry or ctx.discord.dm(s['alert_user_id'], text, token_option=s['alert_token_option']):
            keep.append(sid)
    if not ctx.dry:
        ctx.state.save('alerts_sent', keep)


def run_swap(ctx, all_states, fc):
    s = ctx.settings
    now = ctx.now.timestamp()
    by_id = {x['entity_id']: x for x in all_states or []}
    readings = [(e, (by_id.get(e) or {}).get('state'), v.get('b'), re.sub(r'[^A-Za-z0-9 ._-]', '', v.get('n') or e))
                for e, v in fc.items() if re.match(r'^\d+×', v.get('b') or '')]
    prefix = s['stock_prefix']
    stocks = {}
    for e, x in by_id.items():
        if e.startswith(prefix):
            try:
                stocks[(x.get('attributes') or {}).get('friendly_name', '').replace('Battery stock ', '') or e[len(prefix):].upper()] = int(float(x['state']))
            except (TypeError, ValueError):
                pass
    st = ctx.state.load('swap')
    ev, setv, seeded = swap_run(readings, stocks, st, now, float(s['jump']), float(s['hold_s']))
    real = [e for e in ev if 'skip' not in e]
    log = ctx.state.load('swap_log', default=[])
    if not isinstance(log, list):
        log = []
    if ctx.dry:
        ctx.log('[DRY] swap: %d readings, %d seeded, %d events%s (no state saved, no helper set)' % (len(readings), seeded, len(ev), ': ' + json.dumps(ev, ensure_ascii=False) if ev else ''))
        for typ, val in setv.items():
            ctx.log('[DRY] would set %s%s to %d' % (prefix, typ.lower(), val))
        if real:
            ctx.log('[DRY] would publish %s with %d rows' % (s['swap_log_entity'], len(real) + len(log)))
        return
    ctx.state.save('swap', st)
    for typ, val in setv.items():
        ctx.service('input_number', 'set_value', {'entity_id': prefix + typ.lower(), 'value': max(0, val)})
    first = not ctx.state.load('swap_published')
    if real:
        log = (real + log)[:SWAP_KEEP]
        ctx.state.save('swap_log', log)
    if real or first:
        rows = log_rows(log, ctx.now.tzinfo)
        ctx.publish(s['swap_log_entity'], str(len(rows)), {'rows': rows, 'icon': 'mdi:battery-sync', 'friendly_name': 'Battery swap log'})
        ctx.state.save('swap_published', {'ts': now})


def run(ctx):
    s = ctx.settings
    now = ctx.now.timestamp()
    all_states = ctx.ha.get('states') or []
    fc = None
    if now - _LAST['ts'] >= float(s['forecast_hours']) * 3600:
        try:
            fc = run_forecast(ctx, all_states)
        except Exception as e:
            ctx.log('forecast failed (%s: %s)' % (type(e).__name__, str(e)[:80]))
    if fc is None:
        fc = _LAST['fc'] or ctx.state.load('forecast')
    if not fc:
        ctx.log('no forecast yet, swap detector skipped')
        return False
    try:
        run_alerts(ctx, fc)
    except Exception as e:
        ctx.log('alerts failed (%s: %s)' % (type(e).__name__, str(e)[:80]))
    run_swap(ctx, all_states, fc)
    return True

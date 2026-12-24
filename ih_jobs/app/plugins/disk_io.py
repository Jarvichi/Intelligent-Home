"""disk_io: every 5 minutes, measure how much the Pi writes to its SSD, name the top writers, project the SSD's life and DM when writes run high (task 745).
Reads (read-only, Supervisor API, needs hassio_api + hassio_role manager): each started add-on's /addons/<slug>/stats blk_write, /core/stats blk_write and /host/info
disk_life_time. The counters only count up from the container start, so a reading lower than the last one is a restart: that interval is skipped for that add-on
(the next one counts normally). Where /sys/block/<disk>/stat is readable the whole-disk figure is used too; the gap is whole disk minus container sum (filesystem, host).
Settings (JSON in plugins[].settings; defaults in brackets):
  user_id           Discord user id to DM (empty = never DM, log only)
  token_option      option holding the Discord bot token (discord_token)
  disk              block device for the whole-disk counter (nvme0n1; missing/unreadable = container sum only)
  limit_gb_day      alert when the 24 h average is over this (45)
  addon_limit_gb_day  per add-on limit over the last hour (15); addon_limits {slug: GB/day} overrides one add-on
  tbw_total_tb      the drive's total endurance in TB, used for the life projection (200; ESTIMATE from 22% used after ~19.9 TB, set the real rating when known)
  alert_gap_hours   at most one alert per kind (and per add-on) in this time (24)
  min_hours         the 24 h average is trusted (and can alert) only with at least this many hours of data (6)
  entity_prefix     sensor ids: sensor.<prefix>_write_gb_day, _top_writers, _projected_life_years, _life_used (nvme)
Sensors: write rate GB/day (24 h, whole disk if readable else container sum), top 3 writers (state = the top add-on; attributes list GB/day), projected life in years
(remaining endurance / 7-day average, or the 24 h average with less data) and the drive's life used in percent.
Alerts (DM): 24 h average over the limit; one add-on over its limit for the last hour; drive life used went up a step.
The leftover-preview-server check from task 742 cannot be done here (an add-on cannot see host processes): that stays with the preview runner itself.
State (state.json) holds hourly buckets for 8 days; dry: logs the numbers and the alerts it would send, publishes nothing; the counters are still tracked."""
import os
import time

NAME = 'disk_io'
SCHEDULE = {'kind': 'every', 'minutes': 5}
DEFAULTS = {'user_id': '', 'token_option': 'discord_token', 'disk': 'nvme0n1', 'limit_gb_day': 45, 'addon_limit_gb_day': 15, 'addon_limits': {},
            'tbw_total_tb': 200, 'alert_gap_hours': 24, 'min_hours': 6, 'entity_prefix': 'nvme', 'minutes': 5, 'sys_block': '/sys/block'}
SUP = 'http://supervisor/'
GB = 1e9
KEEP_H = 8 * 24
DAY = 86400.0


def sup_get(ctx, path):
    tok = os.environ.get('SUPERVISOR_TOKEN', '') or ctx.option('SUPERVISOR_TOKEN')
    d = ctx.http.get_json(SUP + path, headers={'Authorization': 'Bearer ' + tok})
    return (d or {}).get('data') or {}


def read_disk(root, disk):
    """Bytes written to the whole disk since boot, or None when the counter cannot be read."""
    try:
        with open(os.path.join(root, disk, 'stat')) as f:
            return int(f.read().split()[6]) * 512
    except (OSError, ValueError, IndexError):
        return None


def counters(ctx):
    """({key: blk_write bytes}, {key: display name}) for the core and every started add-on. A failing add-on is skipped."""
    out, names = {}, {}
    try:
        out['core'] = int(sup_get(ctx, 'core/stats').get('blk_write') or 0)
        names['core'] = 'Home Assistant core'
    except Exception as e:
        ctx.log('core stats unreadable (%s)' % type(e).__name__)
    for a in (sup_get(ctx, 'addons').get('addons') or []):
        slug = a.get('slug')
        if not slug or a.get('state') != 'started':
            continue
        try:
            out[slug] = int(sup_get(ctx, 'addons/%s/stats' % slug).get('blk_write') or 0)
            names[slug] = a.get('name') or slug
        except Exception as e:
            ctx.log('stats unreadable for one add-on (%s)' % type(e).__name__)
    return out, names


def add_interval(st, now, cur, disk_now):
    """Fold one reading into the state: per-add-on deltas (restart = skipped) go to the hourly bucket and the 1 h ring."""
    last = st.get('last') or {}
    deltas = {}
    for k, v in cur.items():
        if k in last and v >= last[k]:
            deltas[k] = v - last[k]
    disk_d = None
    if disk_now is not None and st.get('last_disk') is not None and disk_now >= st['last_disk']:
        disk_d = disk_now - st['last_disk']
    prev_t = st.get('last_t')
    st['last'], st['last_disk'], st['last_t'] = cur, disk_now, now
    if prev_t is None:
        return None
    secs = now - prev_t
    if secs <= 0:
        return None
    hour = str(int(now // 3600))
    b = st.setdefault('hours', {}).setdefault(hour, {'secs': 0.0, 'disk': 0, 'w': {}})
    b['secs'] += secs
    b['disk'] += disk_d or 0
    b['disk_secs'] = b.get('disk_secs', 0.0) + (secs if disk_d is not None else 0.0)
    for k, d in deltas.items():
        b['w'][k] = b['w'].get(k, 0) + d
    ring = st.setdefault('ring', [])
    ring.append([now, secs, deltas])
    del ring[:-12]
    for h in [h for h in st['hours'] if int(h) < int(now // 3600) - KEEP_H]:
        del st['hours'][h]
    return deltas


def window(st, now, hours):
    """(container sum bytes, whole-disk bytes or None, seconds covered, per-add-on bytes) over the last `hours` hours."""
    first = int(now // 3600) - hours + 1
    secs = dsecs = disk = 0
    per = {}
    for h, b in (st.get('hours') or {}).items():
        if int(h) >= first:
            secs += b['secs']
            disk += b['disk']
            dsecs += b.get('disk_secs', 0.0)
            for k, v in b['w'].items():
                per[k] = per.get(k, 0) + v
    return sum(per.values()), (disk if dsecs else None), secs, per


def gb_day(bytes_, secs):
    return round(bytes_ / secs * DAY / GB, 1) if secs > 0 else None


def projected_years(life_used, rate_gb_day, tbw_tb):
    if life_used is None or not rate_gb_day or rate_gb_day <= 0:
        return None
    left_gb = tbw_tb * 1000.0 * max(0.0, 100.0 - float(life_used)) / 100.0
    return round(left_gb / rate_gb_day / 365.0, 1)


def due(st, key, now, gap_h):
    t = (st.setdefault('alerted', {})).get(key)
    return t is None or now - t >= gap_h * 3600


def alerts(st, now, s, avg24, hours24, per_hour_gb_day, life_used, names):
    """[(key, text)] to send now (kinds not alerted within alert_gap_hours)."""
    out = []
    gap = s['alert_gap_hours']
    if avg24 is not None and hours24 >= s['min_hours'] * 3600 and avg24 > s['limit_gb_day'] and due(st, 'avg24', now, gap):
        out.append(('avg24', 'Disk writes are high: %.0f GB/day over the last 24 hours (limit %s). Biggest writers: %s.' % (avg24, s['limit_gb_day'], top_text(st, now, names))))
    for k, rate in per_hour_gb_day.items():
        limit = float((s['addon_limits'] or {}).get(k, s['addon_limit_gb_day']))
        if rate > limit and due(st, 'addon:' + k, now, gap):
            out.append(('addon:' + k, '%s has been writing %.0f GB/day for the last hour (its limit is %.0f).' % (names.get(k, k), rate, limit)))
    prev = st.get('life_used')
    if life_used is not None and prev is not None and life_used > prev and due(st, 'life', now, 0):
        out.append(('life', 'The SSD life used went up from %g%% to %g%%.' % (prev, life_used)))
    return out


def top_text(st, now, names):
    _, _, secs, per = window(st, now, 24)
    top = sorted(per.items(), key=lambda kv: -kv[1])[:3]
    return ', '.join('%s %s GB/day' % (names.get(k, k), gb_day(v, secs)) for k, v in top) or 'unknown'


def run(ctx):
    s = ctx.settings
    now = ctx.now.timestamp() if hasattr(ctx.now, 'timestamp') else time.time()
    st = ctx.state.load('state')
    try:
        cur, names = counters(ctx)
    except Exception as e:
        ctx.log('Supervisor not reachable (%s): skipped' % type(e).__name__)
        return False
    if not cur:
        ctx.log('no counters read: skipped')
        return False
    st.setdefault('names', {}).update(names)
    names = st['names']
    try:
        life = sup_get(ctx, 'host/info').get('disk_life_time')
        life = float(life) if life is not None else None
    except Exception:
        life = None
    add_interval(st, now, cur, read_disk(s['sys_block'], s['disk']))

    csum24, disk24, secs24, per24 = window(st, now, 24)
    csum7, disk7, secs7, _ = window(st, now, 7 * 24)
    cont24 = gb_day(csum24, secs24)
    whole24 = gb_day(disk24, secs24) if disk24 is not None else None
    rate24 = whole24 if whole24 is not None else cont24
    if secs7 >= 24 * 3600:
        rate7 = gb_day(disk7, secs7) if disk7 is not None else gb_day(csum7, secs7)
    else:
        rate7 = rate24
    years = projected_years(life, rate7, float(s['tbw_total_tb']))
    top = sorted(per24.items(), key=lambda kv: -kv[1])[:3]
    top_attrs = {('writer_%d' % (i + 1)): '%s: %s GB/day' % (names.get(k, k), gb_day(v, secs24)) for i, (k, v) in enumerate(top)}
    ring = st.get('ring') or []
    hour_secs = sum(r[1] for r in ring)
    per_hour = {}
    for r in ring:
        for k, d in r[2].items():
            per_hour[k] = per_hour.get(k, 0) + d
    per_hour_rate = {k: gb_day(v, hour_secs) for k, v in per_hour.items()} if hour_secs >= 1800 else {}
    todo = alerts(st, now, s, rate24, secs24, per_hour_rate, life, names)

    ctx.log('writes: 24h %s GB/day (containers %s, whole disk %s), projected life %s years, life used %s%%; %d alert(s) due'
            % (rate24, cont24, whole24, years, life, len(todo)))
    if rate24 is not None:
        p = s['entity_prefix']
        gap = round(whole24 - cont24, 1) if whole24 is not None and cont24 is not None else None
        ctx.publish('sensor.%s_write_gb_day' % p, str(rate24), {'unit_of_measurement': 'GB/day', 'state_class': 'measurement', 'icon': 'mdi:harddisk',
                    'friendly_name': 'SSD writes (24 h average)', 'containers_gb_day': cont24, 'whole_disk_gb_day': whole24, 'gap_gb_day': gap,
                    'hours_of_data': round(secs24 / 3600, 1), 'source': 'whole disk' if whole24 is not None else 'containers only'})
        ctx.publish('sensor.%s_top_writers' % p, names.get(top[0][0], top[0][0]) if top else 'none',
                    dict(top_attrs, icon='mdi:format-list-numbered', friendly_name='SSD top writers (24 h)'))
        if years is not None:
            ctx.publish('sensor.%s_projected_life_years' % p, str(years), {'unit_of_measurement': 'years', 'icon': 'mdi:timer-sand', 'friendly_name': 'SSD projected life',
                        'based_on_gb_day': rate7, 'tbw_total_tb': s['tbw_total_tb'], 'note': 'estimate: remaining endurance divided by the average write rate'})
    if life is not None:
        ctx.publish('sensor.%s_life_used' % s['entity_prefix'], str(life), {'unit_of_measurement': '%', 'state_class': 'measurement', 'icon': 'mdi:harddisk',
                    'friendly_name': 'SSD life used'})

    for key, text in todo:
        sent = False
        try:
            if s['user_id']:
                sent = ctx.discord.dm(s['user_id'], text, token_option=s['token_option'])
            else:
                ctx.log('[no user_id] alert: ' + text)
        except Exception as e:
            ctx.log('alert not sent (%s)' % type(e).__name__)
        if sent:
            st['alerted'][key] = now
        elif key == 'life':
            life = None   # keep the old value so the step is reported on the next pass
    if life is not None:
        st['life_used'] = life
    ctx.state.save('state', st)
    return True

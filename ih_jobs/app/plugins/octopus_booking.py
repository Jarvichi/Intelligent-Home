"""octopus_booking: books the Octoplus free-electricity hours (replaces the Home Assistant automation of the same job).
Facts come from the ih_data hub topic `octopus` (token balance, slots on offer, booked free hours still to come, 8-week usage per weekday and hour); needs the
add-on options data_url and data_token. The decision (best back-to-back pair that fits the tokens, scored by the kWh the house normally uses then) is in _octopus_core.
Runs every 5 minutes. DRY (default): works out what it would book, keeps that in its state (shown on the plugin page) and writes 'would book ...' to the status text
entity, but never overwrites a 'booked ...' line there and books nothing. LIVE (plugins[].live true, no STOP_LIVE / STOP_octopus_booking file):
  - refuses while the old Home Assistant automation is on (old_automation setting);
  - saves the attempt time BEFORE booking, and waits 6 hours before trying again (a booking cannot be undone);
  - after booking it re-reads the event entity and writes 'booked <codes>' or 'failed <day time>' to the status text entity.
Nothing is booked while the pause switch (pause_entity) is off.
Settings (JSON in plugins[].settings): max_pairs 2, pause_entity, status_entity (input_text), old_automation (automation entity id), event_entity ('' = found by name).
State in /data/octopus_booking: 'state' = {last: the decision, log: [{time, text}], last_attempt: epoch}."""
from logfail import fail
import datetime as dt
import time
from zoneinfo import ZoneInfo

from plugins import _octopus_core as core

NAME = 'octopus_booking'
SCHEDULE = {'kind': 'every', 'minutes': 5}
DEFAULTS = {'max_pairs': 2, 'pause_entity': 'input_boolean.auto_book_free_electricity', 'status_entity': 'input_text.free_electricity_auto_book_status',
            'old_automation': 'automation.octopus_auto_book_free_hours', 'event_entity': ''}
EVENT_PREFIX, EVENT_SUFFIX = 'event.octopus_energy_', '_octoplus_power_up_events'
LIVE_COOLDOWN = 6 * 3600
KEEP_LOG = 100
HUB_TIMEOUT = 25
SLEEP = time.sleep      # tests replace it


class HubError(Exception):
    pass


def hub_facts(ctx):
    """The `data` of the ih_data octopus topic. HubError with a plain text when it cannot answer."""
    url, tok = ctx.option('data_url').strip().rstrip('/'), ctx.option('data_token').strip()
    if not (url.startswith(('http://', 'https://')) and tok):
        raise HubError('ih_data hub not set up: set the add-on options data_url and data_token')
    try:
        doc = ctx.http.get_json(url + '/data/octopus', headers={'Authorization': 'Bearer ' + tok}, timeout=HUB_TIMEOUT)
    except Exception as e:
        raise HubError('ih_data hub unreachable or refused (%s)' % type(e).__name__)
    d = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
    if not isinstance(d, dict):
        raise HubError('ih_data hub gave no usable answer for /data/octopus')
    return d


def find_event_entity(ctx, s):
    if s.get('event_entity'):
        return s['event_entity']
    for row in ctx.ha.get('states') or []:
        eid = row.get('entity_id', '') if isinstance(row, dict) else ''
        if eid.startswith(EVENT_PREFIX) and eid.endswith(EVENT_SUFFIX):
            return eid
    return ''


def _tz(name):
    try:
        return ZoneInfo(name or 'UTC')
    except Exception:
        return dt.timezone.utc


def _note(st, now, text):
    st['log'] = ([{'time': now.isoformat(timespec='seconds'), 'text': text}] + st.get('log', []))[:KEEP_LOG]


def read_state(folder):
    """Plugin state for the UI (names and statuses only). {} when nothing was saved."""
    import ihlib.state
    return ihlib.state.Store(folder).load('state')


def write_status(ctx, s, text, keep_booked=False):
    ent = s.get('status_entity')
    if not (ent and text):
        return
    cur = ctx.ha.state(ent) or ''
    if cur == text[:255] or (keep_booked and cur.startswith('booked ')):
        return    # never overwrite the record of a real booking with a dry-run note
    try:
        ctx.ha.call_service('input_text', 'set_value', {'entity_id': ent, 'value': text[:255]})
    except Exception as e:
        fail(ctx.log, 'writing the status text', e)


def book_live(ctx, s, st, d, now, event):
    """Live booking. Returns after the check. The attempt time is saved first."""
    old = s.get('old_automation')
    if old and ctx.ha.state(old) == 'on':
        msg = 'live booking blocked: the old automation (%s) is still on, turn it off first' % old
        ctx.log(msg)
        _note(st, now, msg)
        return
    if time.time() - st.get('last_attempt', 0) < LIVE_COOLDOWN:
        return
    st['last_attempt'] = time.time()    # saved before booking: a crash must never lead to a second attempt
    ctx.state.save('state', st)
    codes = [c for p in d['pairs'] for c in p['codes']]
    for c in codes:
        try:
            ctx.ha.call_service('octopus_energy', 'join_octoplus_weekend_happy_hour_event', {'entity_id': event, 'event_code': c})
        except Exception as e:
            _note(st, now, 'booking call failed for %s (%s)' % (c, type(e).__name__))
    SLEEP(120)
    try:
        ctx.ha.call_service('homeassistant', 'update_entity', {'entity_id': event})
    except Exception:
        pass
    SLEEP(30)
    try:
        booked = core.future_booked((ctx.ha.get('states/' + event).get('attributes') or {}).get('events'), now)
    except Exception:
        booked = 0
    tz = _tz(d.get('timezone'))
    if booked:
        write_status(ctx, s, 'booked ' + ','.join(codes))
        _note(st, now, 'booked %s' % ', '.join(p['text'] for p in d['pairs']))
    else:
        write_status(ctx, s, 'failed ' + now.astimezone(tz).strftime('%a %H:%M'))
        _note(st, now, 'booking failed: no booked free hour appeared afterwards')


def run(ctx):
    s = ctx.settings
    now = ctx.now.astimezone(dt.timezone.utc)
    st = ctx.state.load('state')
    st.setdefault('log', [])
    try:
        f = hub_facts(ctx)
    except HubError as e:
        ctx.log(str(e))
        st['last_error'] = str(e)
        ctx.state.save('state', st)
        return False
    st['last_error'] = ''
    tz = _tz(f.get('timezone'))
    pause = ctx.ha.state(s['pause_entity']) if s.get('pause_entity') else 'on'
    profile = core.profile_from_hub(f.get('usage'))
    n_booked = f.get('booked_future') if isinstance(f.get('booked_future'), int) else 0     # the hub already counted the booked hours still to come
    booked = [{'end': (now + dt.timedelta(hours=1)).isoformat()}] * n_booked
    d = core.decide(now, tz, f.get('tokens'), f.get('available') or [], booked, profile, int(s.get('max_pairs') or 2), pause == 'off')
    d['time'], d['mode'], d['flat_scores'], d['timezone'] = now.isoformat(timespec='seconds'), 'dry' if ctx.dry else 'live', not profile, str(tz)
    last = st.get('last') or {}
    changed = last.get('reason') != d['reason'] or [p['codes'] for p in last.get('pairs', [])] != [p['codes'] for p in d['pairs']]
    st['last'] = d
    if changed:
        txt = d['reason'] if d['action'] != 'book' else d['reason'] + ': ' + ', '.join(p['text'] for p in d['pairs'])
        _note(st, now, ('would book: ' if ctx.dry and d['action'] == 'book' else '') + txt)
    ctx.state.save('state', st)
    if d['action'] != 'book':
        return True
    if ctx.dry:
        ctx.log('[DRY] ' + core.status_text(d, False))
        write_status(ctx, s, core.status_text(d, False), keep_booked=True)
        return True
    event = find_event_entity(ctx, s)
    if not event:
        ctx.log('Octopus power-up event entity not found')
        return False
    book_live(ctx, s, st, d, now, event)
    ctx.state.save('state', st)
    return True

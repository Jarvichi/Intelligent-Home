"""Bedtime check, household controls and the away-motion warning.

Controls are a fixed list of named actions (ACTIONS). The client sends a name only (plus a time for the wake-up time); it can never
choose a service or an entity. Every signed-in household user may run them."""
import re

CHECK_SENSOR = 'sensor.bedtime_check'
# (attribute of the check sensor, row name, text when nothing is wrong)
CHECKS = (('lights', 'Lights', 'All off'), ('doors', 'Doors', 'Shut and locked'), ('alarm', 'Alarm', 'Set'),
          ('media', 'TVs and music', 'All off'), ('plugs', 'Plugs', 'All off'), ('oven', 'Oven', 'Off'), ('bins', 'Bins', 'Nothing to put out'))
LOCK_SCRIPT = 'script.bedtime_lock_up'
PAUSE_SCRIPT = 'script.pihole_pause_toggle'
DISMISS_SCRIPT = 'script.dismiss_away_motion'
ALARM = 'alarm_control_panel.intrusion_detection_system'
WAKE_TIME = 'input_datetime.wake_up_time'
WAKE_AUTOMATION = 'automation.wake_up_light_sunrise_before_the_wake_time'
HALLOWEEN = 'input_boolean.halloween_mode'
PIHOLE = 'switch.pi_hole'
AWAY_FLAG = 'input_boolean.away_motion_alert'
AWAY_LOG = 'input_text.away_motion_log'
ROOMS = {'living': 'Living room', 'hall': 'Hall', 'kitchen': 'Kitchen', 'utility': 'Utility', 'landing': 'Landing', 'top': 'Top floor'}

# name -> (domain, service, fixed data). wake_time also takes the checked value.
ACTIONS = {
    'lock_up': ('script', 'turn_on', {'entity_id': LOCK_SCRIPT}),
    'alarm_night': ('alarm_control_panel', 'alarm_arm_home', {'entity_id': ALARM}),
    'wake_time': ('input_datetime', 'set_datetime', {'entity_id': WAKE_TIME}),
    'wake_on': ('automation', 'turn_on', {'entity_id': WAKE_AUTOMATION}),
    'wake_off': ('automation', 'turn_off', {'entity_id': WAKE_AUTOMATION}),
    'pause_ads': ('script', 'turn_on', {'entity_id': PAUSE_SCRIPT}),
    'halloween_on': ('input_boolean', 'turn_on', {'entity_id': HALLOWEEN}),
    'halloween_off': ('input_boolean', 'turn_off', {'entity_id': HALLOWEEN}),
    'dismiss_motion': ('script', 'turn_on', {'entity_id': DISMISS_SCRIPT}),
}
NEEDS_CONFIRM = ('lock_up', 'alarm_night')


def _ok(st):
    return isinstance(st, dict) and st.get('state') not in (None, 'unknown', 'unavailable')


def bedtime_payload(by_id, today):
    """The house check rows and the state of each control. A control whose entity is missing is 'available': False."""
    st = by_id.get(CHECK_SENSOR)
    attrs = (st.get('attributes') or {}) if _ok(st) else None
    checks = []
    if attrs is not None:
        for key, name, good in CHECKS:
            if key not in attrs:
                checks.append({'name': name, 'ok': None, 'text': 'Not available'})
                continue
            text = str(attrs.get(key) or '').strip()[:300]
            checks.append({'name': name, 'ok': not text, 'text': text or good})
    wake, auto, ads, hw = (by_id.get(e) for e in (WAKE_TIME, WAKE_AUTOMATION, PIHOLE, HALLOWEEN))
    hw_on = _ok(hw) and hw['state'] == 'on'
    controls = {
        'lock_up': {'available': LOCK_SCRIPT in by_id},
        'alarm': {'available': _ok(by_id.get(ALARM)), 'state': str((by_id.get(ALARM) or {}).get('state') or '')[:20]},
        'wake_time': {'available': _ok(wake), 'time': str(wake['state'])[:5] if _ok(wake) else ''},
        'wake_on': {'available': _ok(auto), 'on': _ok(auto) and auto['state'] == 'on'},
        'pause_ads': {'available': PAUSE_SCRIPT in by_id and _ok(ads), 'paused': _ok(ads) and ads['state'] == 'off'},
        # seasonal, as on the Overview: October and 1 November, or whenever it is on
        'halloween': {'available': _ok(hw) and (hw_on or today.month == 10 or (today.month, today.day) == (11, 1)), 'on': hw_on},
    }
    return {'available': bool(attrs is not None or any(c['available'] for c in controls.values())), 'checks': checks,
            'fire': bool(attrs and attrs.get('fire') in (True, 'True', 'true')), 'controls': controls}


def away_motion(by_id):
    """'Motion while you were out': [{room, when}] while the warning is latched, else []. `when` is 'MM-DD HH:MM'."""
    flag, log = by_id.get(AWAY_FLAG), by_id.get(AWAY_LOG)
    if not (_ok(flag) and flag['state'] == 'on' and _ok(log)):
        return []
    out = []
    for part in str(log['state']).split(','):
        room, _, when = part.partition('@')
        if room in ROOMS and when:
            out.append({'room': ROOMS[room], 'when': when[:11]})
    return out


def run_action(body, ha):
    """POST /api/action {action, value?, confirm?} -> (http code, dict)."""
    name = body.get('action') if isinstance(body, dict) else None
    if not isinstance(name, str) or name not in ACTIONS:
        return 400, {'ok': False, 'error': 'Unknown action.'}
    if name in NEEDS_CONFIRM and body.get('confirm') is not True:
        return 400, {'ok': False, 'error': 'This action must be confirmed.'}
    domain, service, data = ACTIONS[name]
    data = dict(data)
    if name == 'wake_time':
        value = body.get('value')
        if not isinstance(value, str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', value):
            return 400, {'ok': False, 'error': 'Give the time as HH:MM.'}
        data['time'] = value + ':00'
    try:
        ha.call_service(domain, service, data)
    except Exception:
        return 502, {'ok': False, 'error': 'Home Assistant did not accept the change.'}
    return 200, {'ok': True, 'action': name}

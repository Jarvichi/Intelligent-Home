"""Playing provider: what is playing now on the house speakers (read only, no outside call, no new secret). Task #663.

A fixed list of media_player entities, each with a room name (the plain kitchen, dining_room and snug entities are duplicates and are not read).
Only speakers that are playing or paused are returned: room, title, artist, state. No album art, volume, position or controls; attributes are not copied
beyond the title and artist, cut to a short length. Nothing playing is a normal answer (count 0), not an error.
"""
TOPIC = 'playing'
DESCRIPTION = 'What is playing now on the house speakers (Home Assistant media players): room, title, artist, playing or paused. Nothing playing = empty list.'
SPEAKERS = (('kitchen_2', 'Kitchen'), ('dining_room_dining_room', 'Dining room'), ('snug_snug', 'Snug'), ('living_room_3', 'Living room'),
            ('living_room_living_room_2', 'Living room'), ('bedroom_2', 'Bedroom'))
STATES = ('playing', 'paused')
MAX_LEN = 120


def _clean(v):
    return ' '.join(str(v).split())[:MAX_LEN] if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ''


def build(states, now):
    """{entity_id: HA state dict or None} -> answer. states of None/unreadable speakers count as 'unreadable'."""
    rows, unreadable = [], 0
    for ent, room in SPEAKERS:
        row = states.get('media_player.' + ent)
        if not isinstance(row, dict):
            unreadable += 1
            continue
        state = str(row.get('state')).lower()
        if state not in STATES:
            continue
        a = row.get('attributes') if isinstance(row.get('attributes'), dict) else {}
        rows.append({'room': room, 'state': state, 'title': _clean(a.get('media_title')), 'artist': _clean(a.get('media_artist'))})
    return {'count': len(rows), 'playing': rows, 'unreadable': unreadable, 'read_at': now}


def get(ha, params, now):
    """Every speaker unreadable: LookupError (the hub serves its last good answer stale). Otherwise the answer."""
    states = {}
    for ent, _ in SPEAKERS:
        eid = 'media_player.' + ent
        try:
            states[eid] = ha.get('states/' + eid, 5)
        except Exception:
            states[eid] = None
    out = build(states, now)
    if out['unreadable'] == len(SPEAKERS):
        raise LookupError('no speaker readable')
    return out


def text(d):
    if not d.get('playing'):
        return 'Nothing playing.'
    parts = []
    for r in d['playing']:
        what = r['title'] or 'something'
        if r['artist']:
            what += ' by ' + r['artist']
        parts.append('%s: %s%s' % (r['room'], what, ' (paused)' if r['state'] == 'paused' else ''))
    return '\n'.join(parts)

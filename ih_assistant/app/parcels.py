"""Send a parcel: the owner's present to Clara in her world. It travels, she is told, and she keeps it among her belongings
(world.py `things`). Kept in her own state in the add-on database, beside the world. Nothing shows on her screen."""
import world

NAME_MAX, NOTE_MAX, DOES_MAX = 60, 400, 200
KEEP = 50                                    # history rows kept (a parcel still on its way is never dropped)
WHEN = {'now': 0, 'tomorrow': 24 * 3600}
SOURCE = 'parcel'


def _clean(value, limit):
    return ' '.join(str(value or '').split())[:limit] if isinstance(value, (str, type(None))) else None


def check(body):
    """-> (name, note, does, delay seconds) or a text saying what is wrong."""
    if not isinstance(body, dict):
        return 'name needed'
    name, note, does = (_clean(body.get(k), n) for k, n in (('name', NAME_MAX), ('note', NOTE_MAX), ('does', DOES_MAX)))
    when = body.get('when') or 'tomorrow'
    if not name:
        return 'say what it is'
    if note is None or does is None:
        return 'the note and what it does are text'
    if not isinstance(when, str) or when not in WHEN:
        return 'when is now or tomorrow'
    return name, note, does, WHEN[when]


def told(p):
    """What she is handed when it arrives."""
    text = 'A parcel has arrived for you at home in your world, from your person. You open it: inside is %s.' % p['name']
    if p['note']:
        text += ' The note says: "%s"' % p['note']
    if p['does']:
        text += ' What it does: %s' % p['does']
    return text + ' It is yours to keep. Tell them what you think, in your own words.'


class Parcels:
    """Methods mixed into the Assistant. Shut when the clara_world option is off."""

    def parcel_send(self, body):
        if not self.world_on():
            return 404, {'ok': False, 'why': 'her world is switched off'}
        got = check(body)
        if isinstance(got, str):
            return 400, {'ok': False, 'why': got}
        if not self.is_live(world.KEY):
            return 409, {'ok': False, 'why': 'test mode: nothing is sent'}
        name, note, does, delay = got
        now = self.clock()

        def add(state):
            rows = state.setdefault('parcels', [])
            if sum(1 for p in rows if not p.get('arrived')) >= 10:
                return False
            state['parcel_seq'] = n = state.get('parcel_seq', 0) + 1
            rows.append({'id': n, 'name': name, 'note': note, 'does': does, 'sent': now, 'due': now + delay, 'arrived': None})
            waiting = [p for p in rows if not p.get('arrived')]
            state['parcels'] = sorted([p for p in rows if p.get('arrived')][-KEEP:] + waiting, key=lambda p: p['id'])
            return True
        if not self.stores[world.KEY].update_state(add):
            return 429, {'ok': False, 'why': 'ten parcels are already on their way'}
        self.log('persona %s: parcel sent, %d chars' % (world.KEY, len(name) + len(note) + len(does)))
        if not delay:
            self.tick_parcels(world.KEY)
        return 200, {'ok': True}

    def parcel_list(self):
        if not self.world_on():
            return 404, {'ok': False, 'why': 'her world is switched off'}
        rows = self.stores[world.KEY].state().get('parcels') or []
        return 200, {'ok': True, 'parcels': [
            {'name': p['name'], 'note': p['note'], 'does': p['does'], 'sent': p['sent'], 'due': p['due'],
             'status': 'delivered' if p.get('arrived') else 'on its way', 'arrived': p.get('arrived')}
            for p in reversed(rows)]}

    def tick_parcels(self, key):
        """Deliver what is due: into her belongings, and an event telling her. While she is away on holiday it waits."""
        if key != world.KEY or not self.world_on() or not self.is_live(key):
            return
        store, now = self.stores[key], self.clock()
        if not any(not p.get('arrived') and p['due'] <= now for p in store.state().get('parcels') or []):
            return
        if self._world(lambda w, t: bool(w.get('holiday'))):
            return

        def take(state):
            w = world.load(state, now, self.tz)
            due = [p for p in state.get('parcels') or [] if not p.get('arrived') and p['due'] <= now]
            for p in due:
                p['arrived'] = now
                thing = p['name'] if p['name'] not in w['things'] else '%s (parcel %d)' % (p['name'], p['id'])
                w['things'][thing] = {'at': now, 'parcel': p['id']}
            return [dict(p) for p in due]
        for p in store.update_state(take):
            code, r = self.event(key, {'type': 'reminder_due', 'source': SOURCE, 'facts': {'kind': 'parcel_arrived', 'name': p['name']},
                                       'suggested_text': told(p)})
            if code != 200:
                self.log('persona %s: parcel delivered but not announced (%s)' % (key, r.get('why')))

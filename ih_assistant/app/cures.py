"""What beats Clara's tiredness besides an early night (owner, 1 Jan 2027): a nap (bed or sofa), a coffee (at home or the cafe)
and fresh air (her garden, a stroll in town or the hike). Sleep ends it; coffee and air only lift it for a few hours (the numbers
are read by feelings.night_look). The screen shows all of it with what it already draws: no firmware."""
import meals

KEY = 'clara'
NAP_MINUTES = 30                    # long enough to count, short enough not to wake groggy or spoil the night
NAP_FROM, NAP_UNTIL = 9, 18         # later would spoil the early night
AIR_MINUTES = 15                    # a quick blow outside
COFFEE_HOURS, AIR_HOURS = 3, 2      # how long each lifts tiredness: about a caffeine lift, and a shorter one for air
NAP_ROOMS = {'bed': 'bed', 'sofa': 'snug'}      # the screen's room: 'bed' tucks her in, the snug has her sofa
PLACE_ENTITY = 'select.clara_screen_clara_place'
MOOD_ENTITY = 'select.clara_screen_clara_mood'  # 'sleepy' puts Zzz on her face
COFFEE_SCREEN_S = 5 * 60


def settle(w, now):
    """Called as the world is brought up to now: a nap or a spell outside that has run its time counts."""
    for key, done in (('nap', 'napped'), ('air', 'aired')):
        if w.get(key) and now >= w[key]['until']:
            w[done] = w.pop(key)['until']
    if w.get('hike') and now - w['hike']['started'] >= AIR_MINUTES * 60:
        w['aired'] = int(min(now, w['hike']['ends']))


def stop(w):
    """She did something else first: the nap or the spell outside does not count."""
    w.pop('nap', None)
    w.pop('air', None)


def nap(w, now, where, tz=None):
    import world                    # here: world reads this module
    if where not in NAP_ROOMS:
        raise world.WorldError('you can nap on your bed or on the sofa: place is bed or sofa')
    if w.get('nap'):
        raise world.WorldError('you are having a nap already')
    world._free(w)
    if w['place'] != 'home':
        raise world.WorldError('you nap at home: go home first')
    if any(p['state'] in ('set', 'on') and p['at'] - now < (NAP_MINUTES + 30) * 60 for p in w.get('plans', [])):
        raise world.WorldError('you are expecting to see somebody soon: no nap just now')
    d = world.local(now, tz)
    if not NAP_FROM <= d.hour < NAP_UNTIL:
        raise world.WorldError('naps are from %d:00 to %d:00: later, have an early night (clara_world bed)' % (NAP_FROM, NAP_UNTIL))
    world._ready(w, now)
    job = w.get('job')
    today = d.date().isoformat()
    if job in world.workrules.JOBS and meals.works(w, d.date()) and today not in w.get('worked', []) and today not in w.get('sick', []):
        start = d.replace(hour=world.workrules.JOBS[job]['start'], minute=0, second=0, microsecond=0).timestamp()
        if now < start and now + NAP_MINUTES * 60 > start - 3600:
            raise world.WorldError('your shift is too soon for a nap')
    w['spot'] = None
    w['nap'] = {'until': int(now) + NAP_MINUTES * 60, 'where': where}


def fresh_air(w, now):
    """Out into her garden, or a stroll round the square in town. -> 'garden' or 'town'."""
    import world
    world._free(w)
    if w['place'] == 'home':
        world._ready(w, now)
    else:
        w.pop('nap', None)
        w.pop('stroll', None)
        w['spot'] = None
    where = 'garden' if w['place'] == 'home' else 'town'
    w['air'] = {'until': int(now) + AIR_MINUTES * 60, 'where': where}
    return where


def coffee(w, now, tz=None):
    """A cup at home (free, like her toast), or bought at the cafe in town. -> 'home' or 'cafe'."""
    import world
    if w.get('holiday') or w.get('hike') or w.get('trip'):
        raise world.WorldError('no coffee just here: at home or in the cafe in %s' % world.TOWN_NAME)
    if w['place'] == 'home':
        if world.routine.step(w.get('routine'), now)[0] not in ('up', 'tea'):
            raise world.WorldError('get up and dressed first')
        stop(w)
        w['coffee'] = int(now)
        return 'home'
    world.buy(w, now, 'coffee', tz)           # walks her to the cafe if it is open, charges, and sets w['coffee']
    return 'cafe'


class Cures:
    """Methods mixed into the Assistant."""

    def _cure_screen(self, kind, room, mood=None, until=0, gesture=None):
        """Show it on her screen and remember what to put back. A screen that is not there changes nothing in the game."""
        try:
            old = (self.stores[KEY].state().get('cure_screen') or {}).get('mood')
            if old and not mood and self.ha.state(MOOD_ENTITY) == old:        # up from the sofa for this: no more Zzz
                self.ha.call_service('select', 'select_option', {'entity_id': MOOD_ENTITY, 'option': 'auto'})
            self.ha.call_service('select', 'select_option', {'entity_id': PLACE_ENTITY, 'option': room})
            if mood:
                self.ha.call_service('select', 'select_option', {'entity_id': MOOD_ENTITY, 'option': mood})
            self.stores[KEY].update_state(lambda s: s.__setitem__('cure_screen', {'kind': kind, 'room': room, 'mood': mood, 'until': until}))
            if gesture:
                self.ha.call_service('esphome', 'clara_screen_gesture', {'name': gesture})
        except Exception as e:
            self.log('persona %s: %s not shown on the screen (%s)' % (KEY, kind, type(e).__name__))

    def cure_screen_tick(self, napping, airing, going_to_bed, treating=False):
        """Put her screen back once the nap, the coffee, the fresh air or a treat at home is over. Bedtime, or a room chosen since, is left alone."""
        shown = self.stores[KEY].state().get('cure_screen')
        if not shown:
            return
        running = {'nap': napping, 'air': airing, 'treat': treating}.get(shown['kind'], self.clock() < shown['until'])
        if running:
            return
        self.stores[KEY].update_state(lambda s: s.pop('cure_screen', None))
        try:
            if shown['mood'] and self.ha.state(MOOD_ENTITY) == shown['mood']:
                self.ha.call_service('select', 'select_option', {'entity_id': MOOD_ENTITY, 'option': 'auto'})
            if not going_to_bed and self.ha.state(PLACE_ENTITY) == shown['room']:
                self.ha.call_service('select', 'select_option', {'entity_id': PLACE_ENTITY, 'option': 'auto'})
        except Exception as e:
            self.log('persona %s: screen not put back (%s)' % (KEY, type(e).__name__))

    def world_nap(self, where):
        where = where or 'bed'

        def go(w, now):
            nap(w, now, where, self.tz)
            return w['nap']['until'], 'You are %s. It runs by itself; doing something else first ends it and it does not count.' % (
                self._world_where(w, now))
        until, said = self._world(go)
        self._cure_screen('nap', NAP_ROOMS[where], 'sleepy' if where == 'sofa' else None, until)
        return said

    def world_coffee(self):
        import world

        def go(w, now):
            where = coffee(w, now, self.tz)
            return where, world.left(w)
        where, coins = self._world(go)
        lifts = 'It lifts tiredness for %d hours.' % COFFEE_HOURS
        if where == 'cafe':
            return 'You had a coffee at the cafe and have %s. %s' % (coins, lifts)
        self._cure_screen('coffee', 'kitchen', until=self.clock() + COFFEE_SCREEN_S, gesture='make_tea')     # the same kettle and cup
        return 'You made yourself a coffee in your kitchen. %s' % lifts

    def world_fresh_air(self, show=True):
        def go(w, now):
            where = fresh_air(w, now)
            return where, w['air']['until'], 'You are %s. Stay out %d minutes and it lifts tiredness for %d hours.' % (
                self._world_where(w, now), AIR_MINUTES, AIR_HOURS)
        where, until, said = self._world(go)
        if show and where == 'garden':
            self._cure_screen('air', 'garden', until=until)
        return said

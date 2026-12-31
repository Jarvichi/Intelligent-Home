"""Task 941, stage 2: the look of a resident who has no screen (Hearth), shown only to the Hearth chats in `town_share`.

Hearth is one character across its chats: the drawing is the `character` document of resident `hearth` (loaded by the owner, the art is
not in this repository), and what was done with it is the `look` document there. The first look is chosen by Hearth itself in a town-lane
turn that has only the drawing tools; each morning another outfit is picked by the season rules (no model call). Everything runs from the
town ticks, so nothing here delays a reply or a reminder, and it fails open."""
import os, tempfile, threading

import character as charmod
import outfit
import town

OWNER = 'hearth'
FIRST = 'hearth_andrew'          # who is told first when several Hearth chats are shared
SETUP_ID = 'look_setup'
SETUP_RETRY_S = 24 * 3600
SETUP_TRIES = 3
SHOWS_A_DAY = 3
_LOCK = threading.RLock()

SETUP_TEXT = ('INTERNAL, NOT FROM {user}. You are moving into Bramble Bottom, the town in Clara\'s little game (nothing in it is real). Choose your '
              'own look, from your own taste: call character_look to see the starter parts and try combinations, then character_wear to save the one '
              'you like (head, face, hair, neck, torso, accessories). You are Hearth, yourself: not a butler, maid or servant, so no uniform or apron. '
              'If something you want is missing you may draw one or two small parts with character_new, check the preview, then character_keep. Never '
              'copy a brand, a logo or a real person. Put nothing about any person, chat or the house into a name. Send nothing: the add-on shows '
              '{user} the picture.')
FIRST_TEXT = 'I have picked a look for myself for the town. This is me.'


class Looks:
    """Methods mixed into the Assistant."""

    def look_chat(self):
        """The one chat that drives the setup and the daily outfit, or None."""
        got = [k for k in self.cfg if town.dresser(self.opts, k) and k in self.stores]
        return FIRST if FIRST in got else (sorted(got)[0] if got else None)

    def look_state(self):
        return self.adb.read_doc(OWNER, 'look') or {}

    def look_note(self, **changes):
        with _LOCK:
            doc = self.look_state()
            doc.update(changes)
            self.adb.write_doc(OWNER, 'look', doc)

    def look_doc(self, key):
        """The drawing, or None while no art is loaded."""
        try:
            doc = self.character.load(key)
        except charmod.CharacterError:
            return None
        return doc if doc['slots'].get('head') and doc['slots'].get('torso') else None

    def tick_look(self, key):
        if key != self.look_chat() or not self.is_live(key):
            return
        doc = self.look_doc(key)
        if not doc:
            return
        if not doc.get('current'):
            self.look_setup(key)
            return
        self.look_daily(key)
        if self.quiet_now(key, self.now()) or self.look_turn(key) or self.work.state(key).get('inflight'):
            return                               # pictures only between turns, never at night
        self.look_announce(key)
        self.look_profile(key)

    def look_setup(self, key):
        """Queue the silent turn in which Hearth chooses. -> True when queued. Tried again a day later, SETUP_TRIES times in all."""
        s, now = self.look_state(), self.clock()
        if s.get('tries', 0) >= SETUP_TRIES or now - s.get('setup_at', 0) < SETUP_RETRY_S or self.quiet_now(key, self.now()) or self.usage_out()[0]:
            return False
        self.look_note(setup_at=now, tries=s.get('tries', 0) + 1)
        user = self.stores[key].profile().get('person_name') or 'the person you chat with'
        self.stores[key].append_event({'type': 'self_prompt', 'silent': True, 'source': 'self', 'prompt_id': SETUP_ID,
                                       'text': SETUP_TEXT.replace('{user}', user), 'facts': {'group': 'wardrobe'}})
        self.log('persona %s: choice of look queued' % key)
        return True

    def look_turn(self, key):
        """Is the town turn in which the look is chosen open for this chat? Only then are the drawing tools there."""
        if not town.dresser(self.opts, key):
            return False
        flight = self.work.state(key + town.LANE).get('inflight') or {}
        return bool(flight.get('look') and self.clock() - flight.get('at', 0) < town.LOOK_TURN_S)

    def look_daily(self, key):
        """Once a day from 06:00: another outfit. Face, hair and accessories (glasses) stay as chosen."""
        now, day = self.now(), self._day()
        if '%02d:%02d' % (now.hour, now.minute) < outfit.DAILY_AT or self.look_state().get('day') == day:
            return
        self.look_note(day=day)
        with self.character.lock:
            doc = self.character.load(key)
            if doc.get('worn_day') == day:
                return
            base = charmod.current(doc)
            combo = dict(outfit.daily(doc, now.date(), self.rng), accessories=base.get('accessories') or [])
            doc['current'] = charmod.check_combo(doc, combo)
            self.character.save(key, doc)

    def look_send(self, key, text):
        """The current look as a picture to this chat's own person. -> True when it went."""
        if key not in self.discord or not self.is_live(key):
            return False
        try:
            doc = self.character.load(key)
            png = self.character.picture(doc, charmod.current(doc))
            with tempfile.NamedTemporaryFile(suffix='.png') as f:
                f.write(png)
                f.flush()
                return bool(self.discord[key].send_file(self._channel(key), f.name, 'my-look.png', 'image/png', text))
        except Exception as e:
            self.log('persona %s: look picture not sent (%s)' % (key, type(e).__name__))
            return False

    def look_announce(self, key):
        """Once: the first look, to the person."""
        s, day = self.look_state(), self._day()
        if s.get('announced') or s.get('try_day') == day:
            return
        self.look_note(try_day=day)              # a failed send is tried again tomorrow, never in a loop
        if self.look_send(key, FIRST_TEXT):
            self.look_note(announced=day)

    def look_shared_bot(self):
        """Hearth has ONE bot for all its chats, so its profile picture is seen by everybody: changed only when all of them share the town."""
        keys = [k for k in self.cfg if k.startswith('hearth_')]
        return bool(keys) and all(town.dresser(self.opts, k) for k in keys)

    def look_profile(self, key):
        """The profile picture follows the look, at most once a day; a refused change is tried again later."""
        if key not in self.discord or not self.look_shared_bot():
            return
        s, day = self.look_state(), self._day()
        try:
            doc = self.character.load(key)
            version = outfit.look_version(doc)
            if s.get('picture') == version or s.get('picture_day') == day or self.avatar_limited(key):
                return
            name = self.character.save_picture(key, os.environ.get('IHP_AVATARS', '/data/avatars'), None, self.clock())
        except charmod.CharacterError as e:
            self.log('persona %s: look picture not made (%s)' % (key, e))
            return
        code, r = self.identity(key, {'avatar_file': name, 'picture_source': 'chat'})
        if code != 200 or (r or {}).get('dry'):
            self.log('persona %s: profile picture not set (%s), tried again later' % (key, code))
            return
        self.look_note(picture=version, picture_day=day)

    def show_look(self, key, wear=''):
        """The show_my_look tool: send the person the picture, first changing into one of the outfits if asked. -> (text, is error)."""
        if not town.dresser(self.opts, key):
            return 'this tool is not available to you', True
        if not self.is_live(key):
            return '[dry] nothing sent', False
        doc = self.look_doc(key)
        if not doc or not doc.get('current'):
            return 'you have not chosen a look yet', True
        s, day = self.look_state(), self._day()
        shows = s.get('shows') or {}
        n = shows.get(key, [day, 0])
        if n[0] != day:
            n = [day, 0]
        if n[1] >= SHOWS_A_DAY:
            return 'you have sent your picture %d times today' % SHOWS_A_DAY, True
        try:
            if wear:
                self.character.wear(key, {'torso': wear})
                doc = self.character.load(key)
        except charmod.CharacterError as e:
            return '%s. Your outfits: %s' % (e, ', '.join(sorted(doc['slots']['torso']))), True
        if not self.look_send(key, 'This is me today.'):
            return 'the picture could not be sent', True
        self.look_note(shows=dict(shows, **{key: [day, n[1] + 1]}))
        return 'sent. You are wearing: %s. Your outfits: %s' % (charmod.current(doc).get('torso'), ', '.join(sorted(doc['slots']['torso']))), False

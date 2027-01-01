"""Life in the town (task 941, stage 1): who lives there, who may see it, and the rules that keep it out of the way of real work.

The owner's rule: the town and its games never delay or block a reminder, check-in, reply or tool. So
- town ticks run after the reminder and check-in ticks, in their own threads, with a timeout and a circuit breaker (Ticks);
- game turns (shopping, garden, decorations, parcels) are never part of the reply queue: only a town lane runs them (persona_work);
- work turns get no town line, chat turns at most one short one (line);
- everything here fails open."""
import threading, time

from ihlib import log as ihlog

RESIDENTS = ('clara', 'rob', 'claire', 'hearth')
DEFAULT = ['clara']                     # both options: who lives there, and which chats may see it
SCREEN = ('clara',)                     # residents with a screen: only they move rooms or change clothes on one
LANE = '_town'                          # executor key <chat><LANE> = that chat's town lane
CHAT_EVENTS = ('message', 'voice', 'button', 'reaction', 'still_waiting')
GAME_SOURCES = ('garden', 'decor', 'parcel')
GAME_PROMPTS = ('shopping_trip', 'look_setup')   # outfit.SHOP_ID, looks.SETUP_ID
LOOK_TOOLS = ('character_look', 'character_wear', 'character_new', 'character_keep')   # the whole toolbox of the choice of look
LOOK_TURN_S = 900
GAME_TOOLS = ('character_look', 'character_wear', 'character_new', 'character_keep', 'character_shop', 'character_remove', 'clara_world',
              'screen_garden', 'screen_decorate', 'parcel_picture', 'send_message', 'selfdone', 'note_read', 'note_append')
EVENT_MAX_AGE_S = 24 * 3600             # a game turn nobody ran for this long is dropped
LINE_MAX = 900
TICKS = ('tick_neighbours', 'tick_avatar', 'tick_outfit', 'tick_routine', 'tick_garden', 'tick_parcels', 'tick_decor', 'tick_look', 'tick_party', 'tick_plans')
TICK_TIMEOUT_S, FAILS_MAX, OFF_S = 10, 3, 3600


def resident_of(key):
    return 'hearth' if key == 'hearth' or key.startswith('hearth_') else key


def lives(opts, resident):
    if resident not in RESIDENTS:
        return False
    return resident in opts.get('town_residents', DEFAULT) or (resident not in SCREEN and opts.get('town_neighbours') is True)


def shared(opts, key):
    """May this chat see, hear about or be sent the town? Read on every call, so a change applies at once."""
    return key in opts.get('town_share', DEFAULT) and lives(opts, resident_of(key))


def dresser(opts, key):
    """A Hearth chat that shares the town: it has Hearth's look (looks.py, stage 2). Read on every call, so switching off applies at once."""
    return key.startswith('hearth_') and shared(opts, key)


def townee(opts, key):
    """A chat of one of the other assistants that shares the town: it may ring and look from there (neighbours.py)."""
    return resident_of(key) not in SCREEN and shared(opts, key)


def has_screen(resident):
    return resident in SCREEN


def game_turn(ev):
    """True for an event whose model turn is only for the game: it never goes into the reply queue."""
    return ((ev.get('type') == 'reminder_due' and ev.get('source') in GAME_SOURCES)
            or (ev.get('type') == 'self_prompt' and ev.get('prompt_id') in GAME_PROMPTS))


def chat_turn(evs, handoff_results):
    return bool(evs) and not handoff_results and all(e.get('type') in CHAT_EVENTS for e in evs)


def line(text):
    """One line of at most LINE_MAX characters, cut after a sentence."""
    text = ' '.join(str(text or '').split())
    if len(text) <= LINE_MAX:
        return text
    cut = text[:LINE_MAX]
    return cut[:cut.rfind('. ') + 1] or cut


class Ticks:
    """Runs the town ticks of one chat in a thread of their own. A tick that raises or takes too long counts a failure; FAILS_MAX in a
    row switches that tick off for OFF_S. A tick still hanging is not started again, and holds up no other."""

    def __init__(self, app, timeout=TICK_TIMEOUT_S):
        self.app, self.timeout = app, timeout
        self.threads, self.running, self.fails, self.off_until = {}, {}, {}, {}

    def kick(self, key):
        """Never blocks. -> the thread, or None while the last round is still going."""
        try:
            old = self.threads.get(key)
            if old and old.is_alive():
                return None
            t = self.threads[key] = threading.Thread(target=self.run, args=(key,), daemon=True)
            t.start()
            return t
        except Exception as e:
            ihlog.report(self.app.log, 'persona %s: town ticks not started' % key, e)
            return None

    def wait(self, key, timeout=30):
        t = self.threads.get(key)
        if t:
            t.join(timeout)

    def run(self, key):
        for name in TICKS:
            at = (key, name)
            busy = self.running.get(at)
            if (busy and busy.is_alive()) or self.app.clock() < self.off_until.get(at, 0):
                continue
            failed = []

            def job(name=name, failed=failed):
                try:
                    getattr(self.app, name)(key)
                except Exception as e:
                    failed.append(True)
                    ihlog.report(self.app.log, 'persona %s: %s' % (key, name), e)
            t = self.running[at] = threading.Thread(target=job, daemon=True)
            t.start()
            t.join(self.timeout)
            if not failed and not t.is_alive():
                self.fails[at] = 0
                continue
            self.fails[at] = self.fails.get(at, 0) + 1
            if self.fails[at] >= FAILS_MAX:
                self.fails[at], self.off_until[at] = 0, self.app.clock() + OFF_S
                self.app.log('persona %s: %s failed %d times, off for an hour' % (key, name, FAILS_MAX))

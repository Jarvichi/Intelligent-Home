"""Clara's room tours on her own screen: "Let me take you to the ballroom", the conversation ends, she walks there, THEN she describes it.
screen_face(place, then_say) starts one while a spoken question is waiting. The room is changed only once the screen is quiet (the screen walks
when no conversation is running and swaps at once, without walking, while she is thinking), and the description is spoken after the walk with
assist_satellite.start_conversation, so the listener can answer ("next"). Nothing is kept on disk: a restart forgets a pending description."""
import threading
import urllib.error

KEY = 'clara'
SATELLITE = 'assist_satellite.clara_screen_assist_satellite'
VOICE_STATE = 'sensor.clara_screen_voice_state'      # the screen's own idea of the conversation: idle only once the sound has ended
NEEDED = (('light.clara_screen_screen_brightness', 'on', 'the screen is off'),
          ('switch.clara_screen_clara_drawn_face', 'on', 'your drawn face is off'),
          ('switch.clara_screen_clara_room', 'on', 'the rooms are off'),
          ('switch.clara_screen_ghost_mode', 'off', 'ghost mode is on'),
          ('binary_sensor.clara_screen_muted', 'off', 'the microphone is muted'))
POLL_S = 0.5
QUIET_S = 90         # longest wait for the short line to be said and the screen to fall quiet
WALK_S = 5           # the walk into the new room (firmware script change_place), with room to spare
SPEAK_TIMEOUT_S = 90  # Home Assistant answers only after the description has been said
AFTER_S = 180        # something said this soon after a description is probably an answer to it


class Tour:
    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.pending = None
        self.told = None      # (place, when the description started)

    def why_not(self, place, place_entity):
        """'' when she can walk there now, else the reason she should simply describe it in her voice_reply."""
        ha = self.app.ha
        if place == 'auto':
            return 'auto is not a room to walk to'
        now = ha.state(place_entity)
        if now in (None, 'unknown', 'unavailable'):
            return 'your screen cannot be read'
        if now == place:
            return 'you are already there'
        for entity, want, why in NEEDED:
            if ha.state(entity) != want:
                return why
        return ''

    def start(self, place, text, move):
        """move() changes the room. -> the pending job; voice_reply's wait must end it with heard() or hush()."""
        job = {'place': place, 'text': text, 'move': move, 'heard': threading.Event(), 'hush': False, 'replaced': False}
        with self.lock:
            if self.pending:
                self.pending['replaced'] = True
                self.pending['heard'].set()
            self.pending = job
        threading.Thread(target=self.run, args=(job,), daemon=True).start()
        return job

    def heard(self, job):
        """Her short line was handed to Home Assistant."""
        job['heard'].set()

    def hush(self, job=None):
        """Say nothing after all (someone spoke again, or her line came too late). The room still changes."""
        with self.lock:
            job = job or self.pending
            if job:
                job['hush'] = True
                job['heard'].set()

    def replace(self):
        """A newer room choice: the pending one neither moves nor speaks."""
        with self.lock:
            if self.pending:
                self.pending['replaced'] = True
                self.pending['heard'].set()
                self.pending = None

    def after(self):
        """The room she described out loud a moment ago, or None."""
        told = self.told
        return told[0] if told and self.app.clock() - told[1] < AFTER_S else None

    def _quiet(self):
        return self.app.ha.state(SATELLITE) == 'idle' and self.app.ha.state(VOICE_STATE) == 'idle'

    def _wait_quiet(self, job):
        end, calm = self.app.clock() + QUIET_S, 0
        while self.app.clock() < end and not job['replaced'] and not job['hush']:
            calm = calm + 1 if self._quiet() else 0
            if calm >= 2:
                return True
            self.app.sleep(POLL_S)
        return False

    def run(self, job):
        try:
            job['heard'].wait(QUIET_S)
            quiet = job['heard'].is_set() and self._wait_quiet(job)
            if job['replaced']:
                return
            job['move']()
            if not quiet or job['hush']:
                self.app.log('screen tour: moved, description not said (%s)' % ('someone spoke' if job['hush'] else 'the screen never fell quiet'))
                return
            self.app.sleep(WALK_S)
            if job['replaced'] or job['hush'] or not self._quiet() or not self.app.is_live(KEY) or self.app.ha.state('switch.clara_screen_ghost_mode') != 'off':
                self.app.log('screen tour: description dropped')
                return
            self.say(job)
        except Exception as e:                                  # a background job never dies silently
            self.app.log('screen tour failed (%s)' % type(e).__name__)
        finally:
            with self.lock:
                if self.pending is job:
                    self.pending = None

    def say(self, job):
        """start_conversation, so that they can answer; a plain announcement if the microphone is muted or Home Assistant refuses."""
        ha = self.app.ha
        self.told = (job['place'], self.app.clock())
        if ha.state('binary_sensor.clara_screen_muted') == 'off':
            try:
                ha.post('services/assist_satellite/start_conversation', {'entity_id': SATELLITE, 'start_message': job['text'], 'preannounce': False}, SPEAK_TIMEOUT_S)
                return
            except urllib.error.HTTPError as e:                 # refused, so nothing was said (a timeout may have been said: never repeat it)
                self.app.log('screen tour: start_conversation refused (http %s), announcing' % e.code)
        ha.post('services/assist_satellite/announce', {'entity_id': SATELLITE, 'message': job['text'], 'preannounce': False}, SPEAK_TIMEOUT_S)

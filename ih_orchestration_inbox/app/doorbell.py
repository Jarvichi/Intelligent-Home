"""Doorbell inside the inbox add-on (task 660): types ONE fixed line into the Claude tmux session when records wait.
Ported from the host script claude_inbox/doorbell.py (same timing rules, same tests). It reads the queue in-process, so no HTTP long poll.
The typed line holds numbers and checked kind names only, never text a sender wrote. The only path to the terminal is `type_line(notice(...))`:
the add-on has no other way to put text into the session. The tmux socket is the new access (anything that can write to it can type commands into Claude).
Dry by default: the option doorbell_live must be true AND no STOP file in the socket folder. Dry mode logs '[DRY] would ring ...' only."""
import os, re, subprocess, threading, time

from ihlib import log as ihlog

SESSION = 'discord'
SOCKET = '/share/agents/tmux-discord.sock'
STOP_NAME = 'STOP'                 # file next to the socket: forces dry at once
READ_CMD = 'python3 /homeassistant/claude_scripts/claude_inbox/inbox_client.py read'
CONSUMER = 'claude'
SETTLE_S = 20                      # ring only when no new record arrived for this long: a burst is one notice
MAX_HOLD_S = 90                    # ... but never hold a notice longer than this
RERING_S = 900                     # unread records and no read: ring again after 15 min (a typed line can be lost)
MAX_RINGS = 3                      # notices per unread batch; then wait for a read or a session restart
SESSION_WARMUP_S = 60              # a new session needs about 45 s before it accepts input
KEY_GAP_S = 1
LOOP_S = 5
KIND_RE = re.compile(r'^[a-z][a-z0-9_]{0,23}$')


def notice(d):
    """The one line to type. Only numbers and checked kind names go in."""
    kinds = ', '.join('%d %s' % (int(n), k) for k, n in sorted(d.get('kinds', {}).items()) if KIND_RE.match(str(k)))
    return 'Claude inbox: %d new (%s). Read them with one Bash call: %s' % (int(d['new']), kinds or 'other', READ_CMD)


class Bell:
    """Decides WHEN to ring. No I/O: digest, ring and session age are passed in, so tests use fakes."""
    def __init__(self, ring, session_age, clock=time.time, log=print):
        self.ring, self.session_age, self.clock, self.log = ring, session_age, clock, log
        self.batch_cursor = None
        self.rings = 0
        self.last_ring = 0.0
        self.first_seen = None
        self.last_growth = None
        self.seen_seq = 0

    def step(self, d):
        """-> 'idle' | 'settling' | 'warming' | 'rang' | 'waiting' | 'gave_up'."""
        now = self.clock()
        if not d.get('new'):
            self.first_seen = self.last_growth = None
            return 'idle'
        newest, cursor = int(d['newest_seq']), int(d.get('cursor') or 0)
        age = self.session_age()
        restarted = age is not None and self.last_ring and age < now - self.last_ring
        fresh = self.batch_cursor is None or cursor != self.batch_cursor or restarted
        if fresh:
            if self.first_seen is None:
                self.first_seen = self.last_growth = now; self.seen_seq = newest
            elif newest > self.seen_seq:
                self.last_growth = now; self.seen_seq = newest
            if now - self.last_growth < SETTLE_S and now - self.first_seen < MAX_HOLD_S:
                return 'settling'
            self.rings = 0
        elif self.rings >= MAX_RINGS:
            return 'gave_up'
        elif now - self.last_ring < RERING_S:
            return 'waiting'
        if age is None or age < SESSION_WARMUP_S:
            return 'warming'
        self.ring(notice(d))
        self.batch_cursor, self.last_ring, self.rings = cursor, now, self.rings + 1
        self.first_seen = self.last_growth = None
        return 'rang'


def _tmux(sock, *args):
    return ['tmux', '-S', sock] + list(args)


def session_age(sock=SOCKET, session=SESSION, run=subprocess.run, clock=time.time):
    """Seconds since the tmux session was created, or None when there is no such session or socket."""
    try:
        r = run(_tmux(sock, 'display', '-p', '-t', session, '#{session_created}'), capture_output=True, text=True, timeout=5)
        return clock() - int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def type_line(line, sock=SOCKET, session=SESSION, run=subprocess.run, sleep=time.sleep):
    """Types one line, literally, then Enter. Refuses anything that is not a single plain line."""
    if '\n' in line or '\r' in line or len(line) > 300:
        raise ValueError('not a single short line')
    run(_tmux(sock, 'send-keys', '-t', session, '-l', line), timeout=5)
    sleep(KEY_GAP_S)
    run(_tmux(sock, 'send-keys', '-t', session, 'Enter'), timeout=5)


def is_live(enabled, sock=SOCKET):
    return bool(enabled) and not os.path.exists(os.path.join(os.path.dirname(sock), STOP_NAME))


class Doorbell:
    def __init__(self, digest, enabled, sock=SOCKET, log=print, clock=time.time, run=subprocess.run, sleep=time.sleep):
        self.digest, self.enabled, self.sock, self.log = digest, enabled, sock, log
        self.run, self.sleep = run, sleep
        self.state = 'idle'
        self.rung = 0
        self.would = 0
        self.bell = Bell(self.ring, lambda: session_age(sock, run=run, clock=clock), clock=clock, log=log)

    def ring(self, line):
        if is_live(self.enabled, self.sock):
            type_line(line, self.sock, run=self.run, sleep=self.sleep)
            self.rung += 1; self.log('doorbell rang: ' + line)
        else:
            self.would += 1; self.log('[DRY] doorbell would ring: ' + line)

    def tick(self):
        """One check. Never raises."""
        try:
            st = self.bell.step(self.digest(CONSUMER))
            if st != self.state and st != 'rang':
                self.log('doorbell state %s' % st)
            self.state = st
        except Exception as e:
            ihlog.report(self.log, 'doorbell', e)
        return self.state

    def status(self):
        return {'live': is_live(self.enabled, self.sock), 'enabled': bool(self.enabled), 'state': self.state, 'rung': self.rung, 'would_ring': self.would}


def start(digest, enabled, log=print, sock=SOCKET):
    d = Doorbell(digest, enabled, sock, log)
    log('doorbell start %s' % ('LIVE' if is_live(enabled, sock) else 'DRY'))
    def loop():
        while True:
            d.tick(); time.sleep(LOOP_S)
    threading.Thread(target=loop, daemon=True).start()
    return d

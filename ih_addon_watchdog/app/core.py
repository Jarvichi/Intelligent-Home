"""Add-on watchdog logic. Everything that talks to the outside (Supervisor, HTTP probes, Tasks add-on, Discord, clock) is injected,
so the tests run with fakes. Why: the HA Codex terminal hung on 22 Nov 2026 and nothing restarted it (brain projects/ih-addon-watchdog)."""
import re, time
from datetime import datetime

REDACT = [
    (re.compile(r'(?i)(authorization|bearer)[:= ]+\S+'), r'\1 [secret]'),
    (re.compile(r'(?i)\b([\w.-]*(?:token|password|passwd|secret|api[_-]?key|apikey|key)[\w.-]*)\s*[=:]\s*\S+'), r'\1=[secret]'),
    (re.compile(r'\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b'), '[mac]'),
    (re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b'), '[addr]'),
    (re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+'), '[email]'),
    (re.compile(r'\b[A-Za-z0-9_\-]{32,}\b'), '[secret]'),
    (re.compile(r'\x1b\[[0-9;]*m'), ''),
]
LOG_LINES = 80
MIGRATIONS = [
    (1, 'CREATE TABLE incidents(id INTEGER PRIMARY KEY, at REAL NOT NULL, slug TEXT NOT NULL, name TEXT, probe TEXT, action TEXT, dry INTEGER, task INTEGER, excerpt TEXT)'),
    (2, 'CREATE TABLE restarts(id INTEGER PRIMARY KEY, at REAL NOT NULL, slug TEXT NOT NULL)'),
    (3, 'CREATE INDEX restarts_slug ON restarts(slug, at)'),
]


ACKS = re.compile(r"^\W*(ok(ay)?|k|thanks?|thank you|ty|cheers|ta|nice|great|cool|lol|yes|no|night|👍|🙏|❤️|😂)\W*$", re.I)


def waiting_info(msgs, me, now):
    """(age s, message id) of the oldest message from a person with no Claude-bot answer after it; (0, None) if none.
    msgs newest first; a bot other than ourselves (`me`, the id of the bot we read with) counts as the answer. Acks and messages
    already reacted to need no reply."""
    oldest = None
    for m in msgs:
        a = m.get('author', {})
        if a.get('bot') and a.get('id') != me:
            break
        if a.get('bot'):
            continue
        if ACKS.match(m.get('content', '')) or any(r.get('me') for r in m.get('reactions', [])):
            break
        oldest = m
    if not oldest:
        return 0, None
    return max(0, now - datetime.fromisoformat(oldest['timestamp'].replace('Z', '+00:00')).timestamp()), oldest.get('id')


def redact(text):
    for rx, rep in REDACT:
        text = rx.sub(rep, text)
    return text


def excerpt(raw, lines=LOG_LINES):
    return redact('\n'.join((raw or '').splitlines()[-lines:]))


def listed(slug, entries):
    """True when slug equals an entry or ends with '_<entry>' (repo prefix like 32c8114c_ is ignored)."""
    return any(slug == e or slug.endswith('_' + e) for e in entries)


class Watchdog:
    def __init__(self, db, kv, sup, http_probe, tasks, notify, media, get_opts, clock=time.time, discord=None):
        self.db, self.kv, self.sup, self.http_probe = db, kv, sup, http_probe
        self.discord = discord
        self.tasks, self.notify, self.media = tasks, notify, media
        self.opts, self.clock = get_opts, clock
        self.health = {}          # slug -> row shown on the page

    # ---- state kept in kv ----
    def st(self, slug):
        return self.kv.load('addon.' + slug, {'fails': 0, 'seen_started': False, 'last_action': 0, 'last_comment': 0, 'task': None, 'enabled': True})

    def save(self, slug, s):
        self.kv.save('addon.' + slug, s)

    def restarts_last_hour(self, slug):
        r = self.db.query('SELECT COUNT(*) FROM restarts WHERE slug=? AND at>?', (slug, self.clock() - 3600))
        return r[0][0]

    def restarts_today(self, slug):
        t = time.localtime(self.clock())
        start = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
        return self.db.query('SELECT COUNT(*) FROM restarts WHERE slug=? AND at>=?', (slug, start))[0][0]

    # ---- one probe ----
    def probe(self, slug, info):
        """Prefer a health endpoint, falling back to the ingress page if unavailable or protected."""
        state = info.get('state')
        if state != 'started':
            return False, 'state=%s' % state
        port, ip = info.get('ingress_port'), info.get('ip_address')
        if info.get('ingress') and port and ip:
            base = 'http://%s:%s' % (ip, port)
            ok, why = self.http_probe(base + '/healthz')
            if why in ('HTTP 401', 'HTTP 403', 'HTTP 404', 'HTTP 405'):
                ok, why = self.http_probe(base + '/')
            if not ok:
                return False, 'started but no HTTP answer on its ingress port (%s)' % why
            return True, 'started, HTTP ok (%s)' % why
        return True, 'started (no HTTP probe: add-on has no ingress port)'

    # ---- one cycle ----
    def cycle(self):
        opts = self.opts()
        self.retry_tasks()
        out = []
        for a in self.sup.addons():
            slug = a['slug']
            try:
                out.append(self.check(slug, a.get('name') or slug, opts))
            except Exception as e:     # one broken add-on must not stop the loop
                self.health[slug] = {'slug': slug, 'name': a.get('name') or slug, 'state': 'error', 'probe': 'watchdog error: %s' % type(e).__name__,
                                     'last_probe': self.clock(), 'restarts_today': 0, 'enabled': True, 'fails': 0}
        return out

    def retry_tasks(self):
        """Retry recording incidents even if the add-on has recovered in the meantime."""
        rows = self.db.query("SELECT id,slug,name,probe,action,dry,excerpt FROM incidents WHERE task IS NULL AND slug NOT LIKE 'media.%' ORDER BY id LIMIT 50")
        for incident, slug, name, probe, action, dry, logs in rows:
            s = self.st(slug)
            s['fails'] = max(s.get('fails', 0), 1)
            task = self.file_task(slug, name, probe, action, logs or '', s, not dry)
            if task:
                self.db.execute('UPDATE incidents SET task=? WHERE id=?', (task, incident))
                self.save(slug, s)
            else:
                break

    def check(self, slug, name, opts):
        info = self.sup.info(slug)
        s = self.st(slug)
        ok, text = self.probe(slug, info)
        state = info.get('state')
        # a stopped add-on counts only if we saw it running before and it starts on boot (a person stopping it from the UI looks the same: use the toggle)
        if state != 'started' and not (s['seen_started'] and info.get('boot') == 'auto'):
            ok, text = True, 'stopped (not expected to run: %s)' % ('boot manual' if info.get('boot') != 'auto' else 'never seen running')
        if state == 'started':
            s['seen_started'] = True
        s['fails'] = 0 if ok else s['fails'] + 1
        row = {'slug': slug, 'name': name, 'state': state, 'probe': text, 'last_probe': self.clock(), 'enabled': s.get('enabled', True),
               'restarts_today': self.restarts_today(slug), 'fails': s['fails']}
        self.health[slug] = row
        if ok:
            if s.get('task') and s['fails'] == 0:
                pass            # keep the task link: a repeat becomes a comment on the same open task
            self.save(slug, s)
            return row
        if s['fails'] >= opts['failed_probes'] and s.get('enabled', True):
            self.fail(slug, name, info, text, s, opts, row)
        self.save(slug, s)
        return row

    def fail(self, slug, name, info, text, s, opts, row):
        now = self.clock()
        if now - s['last_action'] < opts['cooldown_minutes'] * 60:
            row['action'] = 'cool-down'
            return
        live = opts['mode'] == 'live'
        if listed(slug, opts['never_restart']):
            action = 'not restarted (on the never-restart list): task only'
        elif self.restarts_last_hour(slug) >= opts['max_restarts_per_hour']:
            action = 'not restarted (limit of %d restarts per hour reached): escalated' % opts['max_restarts_per_hour']
        elif not live:
            action = 'DRY: would restart'
        else:
            try:
                self.sup.restart(slug)
                self.db.execute('INSERT INTO restarts(at,slug) VALUES(?,?)', (now, slug))
                action = 'restarted'
            except Exception as e:
                action = 'restart FAILED (%s)' % type(e).__name__
        s['last_action'] = now
        try:
            logs = excerpt(self.sup.logs(slug))
        except Exception as e:
            logs = '(could not read the log: %s)' % type(e).__name__
        task = self.file_task(slug, name, text, action, logs, s, live)
        self.db.execute('INSERT INTO incidents(at,slug,name,probe,action,dry,task,excerpt) VALUES(?,?,?,?,?,?,?,?)',
                        (now, slug, name, text, action, 0 if live else 1, task, logs))
        row['action'] = action
        if action in ('restarted',) or action.startswith('restart FAILED') or 'escalated' in action:
            self.notify('Add-on watchdog: %s - %s (%s)' % (name, action, text))
        elif action.startswith('not restarted'):
            self.notify('Add-on watchdog: %s is failing and is on the never-restart list (%s). %s' % (name, text, 'Task filed.' if task else 'Task could not be filed; will retry.'))

    def file_task(self, slug, name, text, action, logs, s, live):
        tag = '' if live else '[DRY] '
        body = 'Add-on: %s (%s)\nSymptom: %s after %d failed probes in a row\nAction: %s\nMode: %s\n\nLast log lines (secrets and addresses removed):\n%s' % (
            name, slug, text, s['fails'], action, 'live' if live else 'DRY (nothing restarted)', logs[-3000:])
        try:
            if s.get('task') and self.tasks.is_open(s['task']):
                if self.clock() - s['last_comment'] > 1800 or action == 'restarted':
                    self.tasks.comment(s['task'], 'Again: %s. Action: %s' % (text, action))
                    s['last_comment'] = self.clock()
                return s['task']
            n = self.tasks.add('%sAdd-on %s failed: %s' % (tag, name, text[:80]), body)
            s['task'], s['last_comment'] = n, self.clock()
            return n
        except Exception:
            return None

    # ---- Discord Claude session: a message nobody answered (alert only; task #658) ----
    def discord_check(self):
        """Looks at the last messages in #claude. A message from a person that no Claude bot answered within claude_unanswered_minutes
        is reported once (Discord note + one task; DRY: incident only). It never types into or restarts the Pi's tmux session:
        a container cannot reach it, so the Pi script claude_scripts/discord_watchdog stays the one that retries."""
        o = self.opts(); slug = 'discord.claude'
        ch = o.get('claude_channel_id', '')
        if not ch or self.discord is None:
            self.health.pop(slug, None); return None
        s = self.kv.load('claude_chat', {'alerted': None, 'task': None, 'enabled': True})
        s['enabled'] = self.st(slug).get('enabled', True)    # the page's Watch switch (POST /api/toggle)
        row = {'slug': slug, 'name': 'Discord Claude session (#claude)', 'state': 'started', 'probe': 'every message answered', 'last_probe': self.clock(),
               'enabled': s['enabled'], 'restarts_today': 0, 'fails': 0}
        self.health[slug] = row
        if not s['enabled']:
            row['probe'] = 'watch switched off'; return row
        try:
            me = self.discord.me()
            age, mid = waiting_info(self.discord.messages(ch), me, self.clock())
        except Exception as e:
            row['probe'] = 'could not read #claude (%s)' % type(e).__name__; return row
        limit = o.get('claude_unanswered_minutes', 5) * 60
        if mid is None or age < limit:
            if mid is not None: row['probe'] = 'message waiting %d s (alert after %d s)' % (age, limit)
            return row
        row['state'] = 'waiting'; row['fails'] = 1
        row['probe'] = 'a message has had no reply for %d min' % (age // 60)
        if s.get('alerted') == mid:
            return row
        live = o['mode'] == 'live'
        action = 'alert sent' if live else 'DRY: would alert'
        text = 'A message in #claude has had no Discord reply for %d min (message %s). The session may be stuck, or it answered in the terminal only.' % (age // 60, mid)
        task = None
        if live:
            try:
                task = self.tasks.add('Discord Claude session has not answered #claude (%d min)' % (age // 60), text + '\nCheck tmux session discord on the Pi; the Pi watchdog (tmux discordwd) should be running.')
            except Exception:
                task = None
            self.notify('Add-on watchdog: ' + text + (' Task #%s filed.' % task if task else ''))
        self.db.execute('INSERT INTO incidents(at,slug,name,probe,action,dry,task,excerpt) VALUES(?,?,?,?,?,?,?,?)',
                        (self.clock(), slug, row['name'], row['probe'], action, 0 if live else 1, task, text))
        s['alerted'] = mid; s['task'] = task
        self.kv.save('claude_chat', s)
        row['action'] = action
        return row

    # ---- media probe (live mode only, once per 30 min) ----
    def media_cycle(self):
        o = self.opts()
        if o['mode'] != 'live' or not o['media_probe_enabled']:
            return []
        out = []
        for ent in o['media_players']:
            k = self.kv.load('media.' + ent, {'last': 0})
            if self.clock() - k['last'] < 1800:
                continue
            if self.media.busy(ent):      # someone is listening: never interrupt, look again next cycle
                continue
            k['last'] = self.clock()
            ok = self.media.play_probe(ent)
            res = 'ok' if ok else 'failed'
            if not ok:
                self.media.reload_entry(ent)
                ok2 = self.media.play_probe(ent)
                res = 'failed; reloaded the config entry; retry %s' % ('ok' if ok2 else 'failed')
                self.db.execute('INSERT INTO incidents(at,slug,name,probe,action,dry,task,excerpt) VALUES(?,?,?,?,?,?,?,?)',
                                (self.clock(), 'media.' + ent, ent, 'did not reach playing within 10 s', res, 0, None, ''))
                self.notify('Add-on watchdog: %s did not play the silent clip; %s.' % (ent, res))
                if not ok2:
                    n = self.tasks.add('Media player %s does not play after a reload' % ent, 'The silent-clip probe failed twice, even after reloading its config entry.')
                    k['task'] = n
            self.kv.save('media.' + ent, k)
            out.append((ent, res))
        return out

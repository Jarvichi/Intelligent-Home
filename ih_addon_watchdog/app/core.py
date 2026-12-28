"""Add-on watchdog logic. Everything that talks to the outside (Supervisor, HTTP probes, Tasks add-on, Discord, clock) is injected,
so the tests run with fakes. Why: the HA Codex terminal hung on 22 Nov 2026 and nothing restarted it (brain projects/ih-addon-watchdog)."""
import hashlib, re, time
from datetime import datetime
from ihlib import log as ihlog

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


FAIL_RE = re.compile(r"had no usable answer|⎿\s+API Error|overloaded_error|⎿\s+Request timed out", re.I)
LOGIN_RE = re.compile(r"Please run /login|Login reached its time limit", re.I)
FROZEN_S, WINDOW_S, MAX_RETRIES, FRESH_GAP_S, GRACE_S, PERSONA_ALERT_S, HOST_STALE_S = 1200, 1800, 3, 7200, 300, 1200, 120
HOLDING = 'Still on it, nearly there'
HOUSE_LABEL = 'Main bot'


def dm_bots(o):
    """Extra DM bots from option dm_bots (list of {name, token, label, key}) -> {name: {token, label, key}}.
    Old per-bot options (token_<name>) still work as a token fallback."""
    out = {}
    for b in o.get('dm_bots') or []:
        if isinstance(b, dict) and b.get('name'):
            n = str(b['name'])
            out[n] = {'token': b.get('token') or o.get('token_' + n, ''), 'label': b.get('label') or n, 'key': b.get('key') or n}
    return out


def busy(text):
    return 'esc to interrupt' in text


def last_turn(text):
    """Screen text since the last user prompt (the input box is the last "❯" line; the one before starts the last turn)."""
    lines = text.rstrip().splitlines()
    idx = [i for i, l in enumerate(lines) if l.startswith('❯')]
    start = idx[-2] if len(idx) >= 2 else 0
    return '\n'.join(lines[start:idx[-1] if idx else len(lines)])


ACKS = re.compile(r"^\W*(ok(ay)?|k|thanks?|thank you|ty|cheers|ta|nice|great|cool|lol|yes|no|night|👍|🙏|❤️|😂)\W*$", re.I)


def waiting_info(msgs, answered_by, now):
    """(age s, message id) of the oldest message from a person that nobody answered; (0, None) if none. msgs newest first;
    answered_by(m) is True when m is Claude answering. Acks and messages already reacted to need no reply."""
    oldest = None
    for m in msgs:
        if answered_by(m):
            break
        if m.get('author', {}).get('bot'):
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
    def __init__(self, db, kv, sup, http_probe, tasks, notify, media, get_opts, clock=time.time, discord=None, host=None, incident=lambda: 'unknown', log=print):
        self.log = log
        self.db, self.kv, self.sup, self.http_probe = db, kv, sup, http_probe
        self.discord, self.host, self.incident = discord, host, incident
        self.tasks, self.notify, self.media = tasks, notify, media
        self.opts, self.clock = get_opts, clock
        self.health = {}          # slug -> row shown on the page

    def fail_log(self, what, e):
        """Standard failure line (type, reason, place); option secrets scrubbed."""
        try:
            secrets = ihlog.secret_values(self.opts())
        except Exception:
            secrets = ()
        return ihlog.report(self.log, what, e, secrets=secrets)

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
                self.fail_log('check of %s' % slug, e)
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
                self.fail_log('restart of %s' % slug, e)
                action = 'restart FAILED (%s)' % type(e).__name__
        s['last_action'] = now
        try:
            logs = excerpt(self.sup.logs(slug))
        except Exception as e:
            self.fail_log('read log of %s' % slug, e)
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
        except Exception as e:
            self.fail_log('file task for %s' % slug, e)
            return None

    # ---- Discord Claude session: full port of the host discord_watchdog folder (task #658) ----
    def discord_check(self):
        """Watches the Discord Claude session like the old Pi script did: frozen, login expired, API failure, unanswered messages in #claude and
        the DM chats; retries, then a fresh start (max one per 2 h); alert-only for persona DMs a persona runner owns. The add-on decides;
        a tiny host helper (discord_watchdog/hands.py on the host) publishes the tmux pane to /share and types/restarts on command."""
        o = self.opts(); slug = 'discord.claude'
        if not o.get('claude_channel_id') or self.discord is None or self.host is None:
            self.health.pop(slug, None); return None
        enabled = self.st(slug).get('enabled', True)
        row = {'slug': slug, 'name': 'Discord Claude session', 'state': 'started', 'probe': 'ok', 'last_probe': self.clock(),
               'enabled': enabled, 'restarts_today': 0, 'fails': 0}
        self.health[slug] = row
        if not enabled:
            row['probe'] = 'watch switched off'; return row
        st = self.kv.load('claude_chat', {})
        now, dry = self.clock(), o['mode'] != 'live'
        try:
            h = self.host.status()
            if not h or now - h.get('ts', 0) > HOST_STALE_S:
                res = 'host helper not running (no fresh status file): cannot see or restart the session'
                if not st.get('host_sent') and not dry:
                    self.notify('Add-on watchdog: ' + res + '. Start tmux session discordwd on the Pi.'); st['host_sent'] = True
            else:
                st.pop('host_sent', None)
                res = self._session(st, h, o, now, dry)
        except Exception as e:
            self.fail_log('discord session check', e)
            res = 'watchdog error: %s' % type(e).__name__
        row['probe'] = res
        if res.split(' ')[0] not in ('ok', 'busy', 'grace', 'no') and not res.startswith('recovered'):
            row['state'] = 'waiting'; row['fails'] = 1
        if res != st.get('last'):
            if row['state'] != 'started':
                self.db.execute('INSERT INTO incidents(at,slug,name,probe,action,dry,task,excerpt) VALUES(?,?,?,?,?,?,?,?)',
                                (now, slug, row['name'], res, 'DRY: report only' if dry else 'handled', 1 if dry else 0, None, ''))
            st['last'] = res
        self.kv.save('claude_chat', st)
        return row

    def _session(self, st, h, o, now, dry):
        if not h.get('has_session'):
            return 'no discord session (a fresh start may be running)'
        if now - max(st.get('fresh', 0), h.get('session_created', 0)) < GRACE_S:
            return 'grace after (re)start'
        text = h.get('pane', '')
        sig = hashlib.md5(text.encode()).hexdigest()
        if sig != st.get('hash'):
            st['hash'], st['changed'] = sig, now
        if busy(text):
            if now - st.get('changed', now) > FROZEN_S:
                if dry:
                    return 'FROZEN for 20 min (would fresh start)'
                if self._fresh(st, now, h, [], '🛠️ **Claude watchdog**: the Discord Claude session has been frozen for 20 min. Restarting it (fresh start). Claude status: {inc}'):
                    return 'frozen -> fresh start'
                return 'frozen, fresh start already used in last 2 h'
            return 'busy'
        turn = last_turn(text)
        if LOGIN_RE.search(turn):
            if dry:
                return 'LOGIN EXPIRED (would post one step for the owner, no retry)'
            if not st.get('login_posted'):
                st['login_posted'] = True
                self.notify('⚠️ **Claude watchdog**: the Claude login has expired. Open the Claude Code add-on terminal, type /login in the Discord Claude session (tmux "discord") and follow the link. I do not retry or restart for this.')
            return 'login expired, reported, no retry'
        st.pop('login_posted', None)
        failed = bool(FAIL_RE.search(turn))
        try:
            age, where, details = self._unanswered(st, o, h)
        except Exception:
            age, where, details = 0, '', []
        self._persona_alerts(st, details, dry)
        limit = o.get('claude_unanswered_minutes', 5) * 60
        if not (failed or age > limit):
            if st.get('retries') and (st.get('gave_up') or st.get('posted')) and not dry:
                self.notify('✅ **Claude watchdog**: the Discord Claude session is answering again.')
            for k in ('retries', 'gave_up', 'posted', 'gap_logged'):
                st.pop(k, None)
            return 'ok'
        reason = 'API/permission-check failure on screen' if failed else '%s message unanswered %d min' % (where, age // 60)
        if dry:
            return 'STUCK: %s (would retry)' % reason
        st['retries'] = [t for t in st.get('retries', []) if now - t < WINDOW_S]
        if st.get('last_retry') and now - st['last_retry'] < 240:
            return 'stuck, waiting for last retry'
        if len(st['retries']) >= MAX_RETRIES:
            if age > limit and self._fresh(st, now, h, details, '🛠️ **Claude watchdog**: retries did not work and a message is still unanswered (%s). Restarting the Discord Claude (fresh start). Claude status: {inc}' % where):
                return 'retries exhausted -> fresh start'
            self._give_up(st)
            return 'stuck, gave up'
        if not st.get('posted'):
            st['posted'] = True
            self.notify('⏳ **Claude watchdog**: the Discord Claude is stuck (%s). Retrying.\n• Claude status: %s' % (reason, self.incident()))
        st['retries'].append(now); st['last_retry'] = now
        r = self.host.send('retry', reason=reason)
        if not r.get('ok'):
            if self._fresh(st, now, h, details, '🛠️ **Claude watchdog**: the Discord Claude session ignores typed input (the retry stayed in the input box). Restarting it (fresh start). Claude status: {inc}'):
                return 'input stuck -> fresh start'
            self._give_up(st)
            return 'input stuck, fresh start already used in last 2 h, gave up'
        return 'stuck -> retry %d' % len(st['retries'])

    def _give_up(self, st):
        if not st.get('gave_up'):
            st['gave_up'] = True
            self.notify('⚠️ **Claude watchdog**: 3 retries in 30 min did not work, so I have stopped retrying.\n• Claude status: %s\n• Owner: run the host fresh_start.sh script, or wait for the incident to clear.' % self.incident())
            try:
                self.tasks.add('Discord Claude session is stuck and retries gave up', 'The watchdog retried 3 times in 30 min and could not get an answer. Claude status: %s' % self.incident())
            except Exception:
                pass

    def _fresh(self, st, now, h, details, text):
        """Rewind persona cursors, post, fresh start through the host helper. False when the 2 h gap blocks it."""
        if now - st.get('fresh', 0) <= FRESH_GAP_S:
            return False
        st['fresh'] = now
        self.notify(text.replace('{inc}', self.incident()))
        self.host.send('fresh', details=[{'bot': d['bot'], 'msg_id': d['msg_id'], 'age': d['age'], 'managed': d.get('managed', False)} for d in details if d.get('bot')])
        for k in ('retries', 'gave_up', 'last_retry', 'gap_logged'):
            st.pop(k, None)
        return True

    def _persona_alerts(self, st, details, dry):
        """One post per waiting message for a runner-managed persona DM. Alert only: no retry, no restart."""
        seen, keep = st.get('persona_alerted', {}), {}
        for d in details:
            if not d.get('managed') or not d.get('msg_id') or d['age'] <= PERSONA_ALERT_S:
                continue
            key = d['key']; keep[key] = d['msg_id']
            if seen.get(key) != d['msg_id'] and not dry:
                self.notify('⚠️ **Claude watchdog**: %s has not answered a DM for %d min.\n• Its own runner (persona_runner.py %s) owns that chat, so I did not retry or restart anything.' % (d['label'], d['age'] // 60, key))
        if keep or seen:
            st['persona_alerted'] = keep

    def _unanswered(self, st, o, h):
        """(age s, where, details) of the longest-waiting message in #claude or the watched DM chats; only chats the Discord session answers can make it stuck."""
        out, now = [], self.clock()
        ids = st.setdefault('ids', {})
        try:
            hearth = ids.get('house') or self.discord.me(o['discord_bot_token']); ids['house'] = hearth
            age, mid = waiting_info(self.discord.messages(o['claude_channel_id'], o['discord_bot_token']), lambda m: m['author'].get('bot') and m['author']['id'] != hearth, now)
            out.append({'age': age, 'where': '#claude', 'bot': None, 'msg_id': mid})
        except Exception:
            pass
        bots = dm_bots(o)
        for chat in o.get('claude_dm_chats', []):
            try:
                uid, bot = chat.split(':', 1)
                info = bots.get(bot) or {'token': o.get('token_' + bot, ''), 'label': bot, 'key': bot}
                tok = o['discord_bot_token'] if bot == 'house' else info['token']
                label = HOUSE_LABEL if bot == 'house' else info['label']
                if not tok:
                    continue
                key = 'dm_%s_%s' % (uid, bot)
                ids[key] = ids.get(key) or self.discord.dm_channel(tok, uid)
                age, mid = waiting_info(self.discord.messages(ids[key], tok), lambda m, uid=uid: m['author']['id'] != uid and HOLDING not in m.get('content', ''), now)
                out.append({'age': age, 'where': 'DM %s/%s' % (label, uid[-4:]), 'bot': bot, 'msg_id': mid,
                            'label': label, 'key': info['key'], 'managed': bot != 'house' and info['key'] in h.get('managed', [])})
            except Exception:
                continue
        own = [d for d in out if not d.get('managed')]
        if not own:
            return 0, '', out
        top = max(own, key=lambda d: d['age'])
        return top['age'], top['where'], out

    # ---- media probe (live mode only, once per 30 min) ----
    def _play(self, ent):
        """A probe that raises (HTTP error, timeout) is a failed probe. The reason is kept in self.why."""
        self.why = ''
        try:
            if self.media.play_probe(ent):
                return True
            self.why = getattr(self.media, 'why', '') or 'no reaction from the player'
            self.log('media probe of %s failed: %s' % (ent, self.why))
        except Exception as e:
            self.fail_log('media probe of %s' % ent, e)
            try:
                secrets = ihlog.secret_values(self.opts())
            except Exception:
                secrets = ()
            self.why = ihlog.one_line(ihlog.scrub('%s: %s' % (type(e).__name__, e), secrets), 200)
        return False

    def _media_failed(self, ent, k):
        """One failed probe. Reloads back off (1 h, doubling, at most 24 h apart) until a probe works first time.
        One incident and message per failure, at most one a day per player; an open task is reused."""
        now = self.clock()
        why = 'First try: %s.' % self.why
        ok2, res = False, 'failed; reload backing off'
        if now >= k.get('reload_at', 0):
            k['reload_gap'] = min(k.get('reload_gap', 1800) * 2, 86400)
            k['reload_at'] = now + k['reload_gap']
            try:
                self.media.reload_entry(ent)
            except Exception as e:
                self.fail_log('reload of %s' % ent, e)
            ok2 = self._play(ent)
            res = 'failed; reloaded the config entry; retry %s' % ('ok' if ok2 else 'failed')
            if not ok2:
                why += ' After reload: %s.' % self.why
            if not k.get('down') and now - k.get('alerted', 0) >= 86400:
                k['alerted'] = now
                self.db.execute('INSERT INTO incidents(at,slug,name,probe,action,dry,task,excerpt) VALUES(?,?,?,?,?,?,?,?)',
                                (now, 'media.' + ent, ent, 'silent clip did not play', res, 0, None, why))
                self.notify('Add-on watchdog: %s did not play the silent clip; %s. %s' % (ent, res, why))
        k['down'] = not ok2
        if ok2:
            k.pop('filed', None)
        elif not k.get('filed'):
            try:
                if k.get('task') and self.tasks.is_open(k['task']):
                    if now - k.get('commented', 0) >= 86400:
                        self.tasks.comment(k['task'], 'Again: the silent-clip probe fails after a reload. ' + why)
                        k['commented'] = now
                else:
                    k['task'] = self.tasks.add('Media player %s does not play after a reload' % ent, 'The silent-clip probe failed twice, even after reloading its config entry. ' + why)
                k['filed'] = True
            except Exception as e:
                self.fail_log('file task for %s' % ent, e)
        return res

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
            self.kv.save('media.' + ent, k)   # saved first: an error below must not repeat every cycle
            if self._play(ent):
                res = 'ok'
                for key in ('down', 'filed', 'reload_at', 'reload_gap'):
                    k.pop(key, None)
            else:
                res = self._media_failed(ent, k)
            self.kv.save('media.' + ent, k)
            out.append((ent, res))
        return out

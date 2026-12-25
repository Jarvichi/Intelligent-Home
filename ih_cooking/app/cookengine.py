"""Cook engine (ih_cooking 0.2): port of the host cook.py + cooklib.py + plan.py + done/ack/tick/delay + the three oven scripts.
stdlib only. Everything that touches the house goes through four small objects so tests can fake them:
  ha       .call(path, data=None) -> parsed JSON (GET when data is None, POST otherwise); raises on error
  discord  .send(channel_id, text=None, embed=None)   .dm(user_id, text=None, embed=None)
  clocks   now() -> datetime, ts() -> epoch seconds, sleep(s)
DRY by default: in dry mode every write (HA service, HA state, Discord, voice, oven) is only logged as 'would ...'.
LIVE needs cook_mode=live AND the guard (see Engine.guard): it refuses while another controller's heartbeat is fresh."""
import copy, datetime, hashlib, json, os, re, threading, time, urllib.request, urllib.error
from ihlib.ha import HA   # shared library: shipped as app/ihlib
from ihlib import log as ihlog

LIVE_PHRASE = 'I-AM-THE-ONLY-COOK-CONTROLLER'
RK = 'ro' + 'b_'          # recipe keys written by the older host scripts (<RK>minutes, <RK>note, <RK>nudges)
RUN = 'BSH.Common.EnumType.OperationState.Run'


# ---------------------------------------------------------------- pure helpers (verbatim from cooklib.py)
def started(plan, st, gate):
    """True if work is clearly under way even though the gate's DONE was not tapped: any other step ticked, or any prep item ticked."""
    gk = (gate['at'] + ' ' + gate['text']) if gate else None
    auto = {x['at'] + ' ' + x['text'] for x in plan.get('steps', []) if x.get('auto')}
    other = [k for k in st.get('done', []) if k != gk and k not in auto]
    if other: return True
    return any(x.get('done') for x in plan.get('prep', []))


def gate_status(plan, st, hm, minutes_between):
    """-> (gate_open, lag_minutes, released_reason). See host cooklib.gate_status."""
    gate = next((x for x in plan.get('steps', []) if x.get('gate')), None)
    if not gate: return False, 0, None
    key = gate['at'] + ' ' + gate['text']
    if key in st.get('done', []): return False, 0, None
    if started(plan, st, gate): return False, 0, 'work started (later step or prep ticked)'
    lag = minutes_between(gate['at'], hm) if gate['at'] < hm else 0
    return True, lag, None


def speak_with_music(call, state, speak, group, player, text, log, sleep=time.sleep, now=time.time, marker=None, retries=3, memory=300):
    """Pause the group's music, speak, resume. Resume is unconditional (finally). See host cooklib.speak_with_music."""
    mem = {}
    if marker:
        try: mem = json.load(open(marker))
        except Exception: mem = {}
    t = now()
    for p in group:
        if state(p).get('state') == 'playing': mem[p] = t
    was = [p for p in group if t - mem.get(p, 0) <= memory]
    if marker:
        try: json.dump(mem, open(marker, 'w'))
        except Exception: pass
    try:
        for p in was:
            try: call('/services/media_player/media_pause', {'entity_id': p})
            except Exception as e: log('pause failed ' + p + ' ' + str(e))
        if was: sleep(2); log('music paused for voice: ' + ', '.join(was))
        speak(text)
    except Exception as e: log('voice failed ' + str(e))
    finally:
        for p in was:
            for i in range(retries):
                try: call('/services/media_player/media_play', {'entity_id': p})
                except Exception as e: log('resume failed ' + p + ' ' + str(e))
                sleep(2 if i < retries - 1 else 0)
                if state(p).get('state') == 'playing': mem[p] = now(); break
            else: log('resume not confirmed ' + p)
        if marker:
            try: json.dump(mem, open(marker, 'w'))
            except Exception: pass
        if was: log('music resume sent')


def shift_step(plan, want, minutes, now_dt):
    """Move the step whose 'at text' key == want by `minutes` (+5 / -5 buttons). Returns (old, new, text) or None. See host cooklib.shift_step."""
    for s in plan['steps']:
        if s['at'] + ' ' + s['text'] != want: continue
        old = s['at']; h, m = int(old[:2]), int(old[3:5])
        t = h * 60 + m + minutes
        if minutes < 0: t = max(t, min(h * 60 + m, now_dt.hour * 60 + now_dt.minute))
        t = max(0, min(23 * 60 + 59, t))
        s['at'] = '%02d:%02d' % divmod(t, 60)
        plan['steps'].sort(key=lambda x: x['at'])
        return old, s['at'], s['text']
    plan['steps'].sort(key=lambda x: x['at'])
    return None


def build_plan(r, name, serve, today=None, child='Child'):
    """Recipe -> cooking plan (port of host plan.py). Steps are minutes BEFORE serving. Only the HH:MM of `today` matters."""
    today = today or datetime.date.today()
    t0 = datetime.datetime.combine(today, datetime.time.fromisoformat(serve))
    steps = []
    for s in r['steps']:
        d = {'at': (t0 - datetime.timedelta(minutes=s['before'])).strftime('%H:%M'), 'text': s['text'], 'short': s.get('short', s['text'][:30])}
        if s.get('anchor'): d['anchor'] = True
        if isinstance(s.get('oven'), dict): d['oven'] = s['oven']          # new in 0.2: {"action": "start|set|stop", "temp": 200}
        steps.append(d)
    if r.get(RK + 'minutes', 15):
        steps.append({'at': (t0 - datetime.timedelta(minutes=r.get(RK + 'minutes', 15))).strftime('%H:%M'), 'text': child + ' messaged: food in 15 minutes',
                      'short': child + ' messaged (automatic)', 'auto': True, 'silent': True})
    ing = [x for x in r.get('shopping', []) if str(x).strip()]
    first = min((s['at'] for s in steps if not s.get('auto')), default=serve)
    first = (datetime.datetime.combine(today, datetime.time.fromisoformat(first)) - datetime.timedelta(minutes=1)).strftime('%H:%M')
    steps.append({'at': first, 'gate': True, 'short': 'Get everything out', 'items': ing + [x for x in r.get('equipment', []) if str(x).strip()],
                  'text': ('Get the ingredients out: ' + ', '.join(ing) + '.') if ing else 'Get out everything you need for this recipe.'})
    steps.sort(key=lambda s: (s['at'], not s.get('gate')))
    return {'title': r.get('title', name), 'eat': serve, 'oven_target': r.get('oven'), 'voice': True, RK + 'minutes': r.get(RK + 'minutes', 15),
            'recipe': name, RK + 'note': r.get(RK + 'note', ''), RK + 'nudges': r.get(RK + 'nudges', []), 'steps': steps,
            'prep': [{'text': p, 'done': False} for p in r.get('prep', [])]}


# ---------------------------------------------------------------- real clients
class HAClient:
    def __init__(self, url, token, opener=None):
        self.url, self.token, self.opener = url.rstrip('/'), token, opener or urllib.request.urlopen
        self._ha = HA(token=token, opener=self.opener, rest_base=self.url + '/api/')

    def call(self, path, data=None):
        """GET when data is None, POST (JSON body) otherwise; 30 s timeout; raises urllib errors like before."""
        return self._ha.get(path) if data is None else self._ha.post(path, data)


class DiscordClient:
    API = 'https://discord.com/api/v10'

    def __init__(self, token, opener=None):
        self.token, self.opener, self.dm_cache = token, opener or urllib.request.urlopen, {}

    def _post(self, path, body):
        req = urllib.request.Request(self.API + path, data=json.dumps(body).encode(), method='POST',
                                     headers={'Authorization': 'Bot ' + self.token, 'Content-Type': 'application/json', 'User-Agent': 'DiscordBot (ih_cooking, 0.2)'})
        with self.opener(req, timeout=20) as x:
            return json.loads(x.read() or b'null')

    def send(self, channel_id, text=None, embed=None):
        body = {}
        if text: body['content'] = text[:1900]
        if embed: body['embeds'] = [embed]
        return self._post('/channels/%s/messages' % channel_id, body)

    def dm(self, user_id, text=None, embed=None):
        if user_id not in self.dm_cache:
            self.dm_cache[user_id] = self._post('/users/@me/channels', {'recipient_id': str(user_id)})['id']
        return self.send(self.dm_cache[user_id], text, embed)


def parse_ts(s):
    """HA last_updated string -> epoch seconds, or None."""
    try:
        return datetime.datetime.fromisoformat(str(s).replace('Z', '+00:00')).timestamp()
    except Exception:
        return None


# ---------------------------------------------------------------- the engine
class Engine:
    def __init__(self, cfg, data_dir, ha=None, discord=None, now=datetime.datetime.now, ts=time.time, sleep=time.sleep, log=None, spawn=None, facts=None):
        self.cfg, self.dir = cfg, data_dir
        self.facts = facts   # factsclient.FactsClient or None (off)
        self._fact_sig, self._fact_try = None, -1e9
        os.makedirs(self.dir, exist_ok=True)
        self.ha, self.discord = ha, discord
        self.now, self.ts, self._sleep = now, ts, sleep
        self._log = log or (lambda m: None)
        self.secrets = ihlog.secret_values(cfg)   # Store.make_engine widens this to every secret option
        self.spawn = spawn or (lambda f: threading.Thread(target=f, daemon=True).start())
        self.lock = threading.RLock()
        self.start_lock = threading.RLock()
        self.thread = None
        self.stop_flag = threading.Event()
        self.cook_cancel = threading.Event()
        # Serializes a session oven request with session cancellation.
        self.oven_dispatch_lock = threading.Lock()
        self._guard_cache = (0, False, 'not checked')
        self._demoted = False
        self._pub_sig = None
        p = cfg.get('oven_prefix', '')
        self.OVEN = 'sensor.%scooking_oven_status_currentcavitytemperature' % p
        self.OVEN_POWER = 'sensor.%sbsh_common_setting_powerstate' % p
        self.OVEN_SET = 'sensor.%scooking_oven_option_setpointtemperature' % p
        self.OVEN_LEFT = 'sensor.%sbsh_common_option_remainingprogramtime' % p
        self.OVEN_OP = 'sensor.%sbsh_common_status_operationstate' % p
        self.OVEN_REMOTE = 'binary_sensor.%sbsh_common_status_remotecontrolstartallowed' % p
        self.PLAYER = cfg.get('player_entity', '')
        self.GROUP = tuple(cfg.get('player_group') or ([self.PLAYER] if self.PLAYER else []))

    # --- files
    def p(self, name): return os.path.join(self.dir, name)

    def log(self, m):
        line = time.strftime('%H:%M:%S ') + m
        try:
            f = self.p('cook.log')
            if os.path.exists(f) and os.path.getsize(f) > 300000:
                os.replace(f, f + '.1')
            open(f, 'a').write(line + '\n')
        except OSError:
            pass
        self._log(m)

    def load(self, name, default):
        try:
            with open(self.p(name)) as f: return json.load(f)
        except Exception: return default

    def dump(self, name, obj, **kw):
        tmp = self.p(name + '.tmp')
        with open(tmp, 'w') as f: json.dump(obj, f, **kw)
        os.replace(tmp, self.p(name))

    # --- the guard (hard rule: never two live controllers)
    def guard(self, force=False):
        """-> (ok, reason). Live control is allowed only if ALL hold:
        cook_mode == live; cook_confirm == LIVE_PHRASE; no /data/cook/STOP_LIVE file; the 'other controller' heartbeat is configured
        (other_controller_entity) or explicitly declared absent (other_controller_none) and, if configured, is readable and NOT fresh
        (older than other_controller_max_age_s); the heartbeat entity differs from our own plan sensor. Fails closed on any doubt.
        Cached for 15 s unless force."""
        t = self.ts()
        if not force and t - self._guard_cache[0] < 15:
            return self._guard_cache[1], self._guard_cache[2]
        ok, why = self._guard()
        self._guard_cache = (t, ok, why)
        return ok, why

    def _guard(self):
        c = self.cfg
        if c.get('mode') != 'live': return False, 'cook_mode is %s' % c.get('mode')
        if c.get('confirm') != LIVE_PHRASE: return False, 'cook_confirm is not set to the live phrase'
        if os.path.exists(self.p('STOP_LIVE')): return False, 'STOP_LIVE file present'
        if self.ha is None: return False, 'no Home Assistant client (ha_token not set)'
        ent = c.get('other_entity')
        if not ent:
            return (True, 'no other controller declared (other_controller_none)') if c.get('other_none') else (False, 'other_controller_entity not set (and other_controller_none is off)')
        if ent == c.get('plan_sensor'): return False, 'other_controller_entity must not be our own plan sensor'
        try:
            s = self.ha.call('/states/' + ent)
        except urllib.error.HTTPError as e:
            return False, 'heartbeat entity not readable (HTTP %s): the host daemon must publish it first' % e.code
        except Exception as e:
            return False, 'heartbeat entity not readable (%s)' % type(e).__name__
        lu = parse_ts((s or {}).get('last_updated'))
        if lu is None: return False, 'heartbeat has no last_updated'
        age = self.ts() - lu
        if age < float(c.get('other_max_age', 120)):
            return False, 'other controller is alive (heartbeat %ds old)' % max(0, int(age))
        return True, 'other controller silent for %ds' % int(age)

    @property
    def live(self):
        ok, why = self.guard()
        if self.cfg.get('mode') == 'live' and not ok and not self._demoted and self.running():
            self._demoted = True
            self.log('GUARD: live control refused while running (%s): staying dry' % why)
        if ok: self._demoted = False
        return ok

    # --- wrapped I/O (dry-aware)
    def call(self, path, data=None):
        if data is None:
            if self.ha is None: raise RuntimeError('no HA')
            return self.ha.call(path)
        if not self.live:
            self.log('would call %s %s' % (path, json.dumps(data, ensure_ascii=False)[:300]))
            return {}
        return self.ha.call(path, data)

    def state(self, e):
        try: return self.call('/states/' + e) or {}
        except Exception: return {}

    def sleep(self, s):
        if self.live: self._sleep(s)

    def discord_send(self, channel, text=None, embed=None):
        if not channel: self.log('discord: no channel set, message dropped'); return
        if not self.live or self.discord is None:
            self.log('would post to discord %s: %s' % (channel, (text or json.dumps(embed, ensure_ascii=False))[:200])); return
        self.discord.send(channel, text, embed)

    def discord_dm(self, user, text=None, embed=None):
        if not user: self.log('discord: no DM target set, message dropped'); return
        if not self.live or self.discord is None:
            self.log('would DM %s: %s' % (user, (text or json.dumps(embed, ensure_ascii=False))[:200])); return
        self.discord.dm(user, text, embed)

    # --- voice
    def _speak_raw(self, t):
        v = self.state(self.PLAYER).get('attributes', {}).get('volume_level')
        self.call('/services/media_player/volume_set', {'entity_id': self.PLAYER, 'volume_level': 0.5})
        try:
            self.call('/services/tts/speak', {'entity_id': self.cfg.get('tts_entity') or 'tts.google_translate_en_com', 'media_player_entity_id': self.PLAYER, 'message': t, 'language': 'en-uk'})
            self.sleep(max(4, len(t) // 12 + 2))
        finally:
            if isinstance(v, (int, float)):
                try: self.call('/services/media_player/volume_set', {'entity_id': self.PLAYER, 'volume_level': v})
                except Exception as e: self.log('volume restore failed ' + str(e))

    def voice(self, text):
        if not self.PLAYER: return
        if not self.live:
            self.log('would say on %s: %s' % (self.PLAYER, text)); return
        speak_with_music(self.call, self.state, self._speak_raw, self.GROUP, self.PLAYER, text, self.log, sleep=self.sleep, now=self.ts, marker=self.p('music.json'))

    def tell(self, text, voice):
        try: self.discord_send(self.cfg.get('channel'), '🍳 ' + text)
        except Exception as e: self.log('discord failed ' + str(e))
        if voice: self.voice(text)
        self.log('told: ' + text)

    def say_list(self, intro, items, outro, voice):
        try: self.discord_send(self.cfg.get('channel'), '🍳 ' + intro + '\n' + '\n'.join('- ' + i for i in items) + '\n' + outro)
        except Exception as e: self.log('discord failed ' + str(e))

        def speak_all(_):
            v = self.state(self.PLAYER).get('attributes', {}).get('volume_level')
            self.call('/services/media_player/volume_set', {'entity_id': self.PLAYER, 'volume_level': 0.5})
            try:
                for i, t in enumerate([intro] + items + [outro]):
                    self.call('/services/tts/speak', {'entity_id': self.cfg.get('tts_entity') or 'tts.google_translate_en_com', 'media_player_entity_id': self.PLAYER, 'message': t, 'language': 'en-uk'})
                    self.sleep(max(3, len(t) // 12 + 2) + (4 if 0 < i <= len(items) else 0))
            finally:
                if isinstance(v, (int, float)):
                    try: self.call('/services/media_player/volume_set', {'entity_id': self.PLAYER, 'volume_level': v})
                    except Exception as e: self.log('volume restore failed ' + str(e))

        def run():
            # task #7: pause the music ONCE, read the whole list, resume (like every other spoken message); resume is unconditional
            try: speak_with_music(self.call, self.state, speak_all, self.GROUP, self.PLAYER, intro, self.log, sleep=self.sleep, now=self.ts, marker=self.p('music.json'))
            except Exception as e: self.log('voice failed ' + str(e))
        if voice and self.PLAYER: self.spawn(run)
        self.log('told list: ' + intro + ' ' + ', '.join(items))

    # --- oven (port of oven_remote_start / oven_set_temp / oven_stop). Each returns True / False / 'dry'.
    def _svc(self, service, data, domain='home_connect_alt'):
        """-> (ok, message). A blocked oven answers with an HTTP error."""
        try:
            self.ha.call('/services/%s/%s' % (domain, service), data)
            return True, ''
        except urllib.error.HTTPError as e:
            return False, 'HTTP %s' % e.code
        except Exception as e:
            return False, type(e).__name__

    def _cook_svc(self, cancel, service, data):
        """Do not issue a session request after its cancellation has completed."""
        if cancel is None:return self._svc(service,data)
        with self.oven_dispatch_lock:
            if cancel.is_set():return False,'cancelled'
            return self._svc(service,data)

    def _signpost(self, text): self.voice(text)

    def _shout(self, text):
        """Retried for over a minute with no answer: HomePod (even if voice is off) + DM to the owner."""
        try: self.voice(text)
        except Exception as e: self.log('shout voice failed ' + str(e))
        try: self.discord_dm(self.cfg.get('owner_dm'), '🔥 ' + text)
        except Exception as e: self.log('shout dm failed ' + str(e))

    def _opstate(self):
        return str(self.state(self.OVEN_OP).get('state', ''))

    def oven_start(self, temp=220, prog='HotAir', mins=60, cancel=None):
        if not self.live:
            self.log('would set oven: start %s at %s C for %s min (dry: no oven call made)' % (prog, temp, mins)); return 'dry'
        dev = self.cfg.get('oven_device')
        body = {'device_id': dev, 'program_key': 'Cooking.Oven.Program.HeatingMode.%s' % prog, 'validate': False,
                'options': [{'key': 'Cooking.Oven.Option.SetpointTemperature', 'value': temp}, {'key': 'BSH.Common.Option.Duration', 'value': mins * 60},
                            {'key': 'Cooking.Oven.Option.FastPreHeat', 'value': True}]}
        if cancel is not None and cancel.is_set():return False
        self._signpost('Turning the oven on to %s degrees now.' % temp)
        if cancel is not None and cancel.is_set():return False
        ok, msg = self._cook_svc(cancel,'start_program',body)
        for _ in range(15):          # the oven blocks remote commands for ~1 min after anyone touches it: keep retrying
            if ok: break
            self.log('oven blocked, retrying: ' + msg)
            if cancel is not None and cancel.wait(20):return False
            if cancel is None:self.sleep(20)
            if cancel is not None and cancel.is_set():return False
            ok, msg = self._cook_svc(cancel,'start_program',body)
        t_start = self.ts(); shouted = False
        for i in range(20):          # "Always retry turning oven on and off - it's vital": re-send until it reports Run
            if cancel is not None and cancel.wait(20):return False
            if cancel is None:self.sleep(20)
            if self._opstate() == RUN:
                self.log('oven reports Run: STARTED'); return True
            self.log('oven not running yet, re-sending start %d' % (i + 1))
            if not shouted and self.ts() - t_start > 60:
                self._shout('The oven has not started yet. I am still trying. Please check the oven knob is on remote start.'); shouted = True
            if cancel is not None and cancel.is_set():return False
            self._cook_svc(cancel,'start_program',body)
        self._shout('I could not start the oven. Please switch it on by hand.')
        self.log('oven FAILED: never reported Run'); return False

    def oven_set_temp(self, want, max_min=5, cancel=None):
        if not self.live:
            self.log('would set oven: temperature %s C (dry: no oven call made)' % want); return 'dry'
        if cancel is not None and cancel.is_set():return False
        if 'Run' not in self._opstate():
            self.log('oven is not running: cannot change temperature'); return False
        self._signpost('Changing the oven to %s degrees now.' % want)

        def cavity():
            try: return float(self.state(self.OVEN).get('state'))
            except (TypeError, ValueError): return None
        t0 = self.ts(); c0 = cavity(); old = self._num(self.OVEN_SET); watch = 120
        while self.ts() - t0 < watch:
            if cancel is not None and cancel.is_set():return False
            ok, msg = self._cook_svc(cancel,'set_program_option',{'device_id': self.cfg.get('oven_device'), 'key': 'Cooking.Oven.Option.SetpointTemperature', 'value': want})
            self.log('oven set sent: ' + ('ok' if ok else msg))
            if cancel is not None and cancel.wait(30):return False
            if cancel is None:self.sleep(30)
            v = self.set_verdict(c0, cavity(), want, old, self._num(self.OVEN_SET))
            if v == 'ok': self.log('oven WORKING: heading for %s' % want); return True
        # the cavity never headed for the new temperature (8 Nov: 'sent ok' x3, oven kept obeying the old setpoint): stop + restart
        left = self._num(self.OVEN_LEFT); mins = max(5, int(left / 60) + 1) if left else 60
        self._shout("The oven did not take %s degrees. Restarting it at %s in a moment. Please don't touch the dial." % (want, want))
        self.log('oven set fallback: stop + restart at %s for %s min' % (want, mins))
        if cancel is not None and cancel.wait(10):return False
        if cancel is None:self.sleep(10)
        if self.oven_stop(5) is False: return False
        if cancel is not None and cancel.is_set():return False
        if self.oven_start(want, 'HotAir', mins, cancel=cancel) is not True: return False
        if cancel is not None and cancel.wait(90):return False
        if cancel is None:self.sleep(90)
        if self.set_verdict(c0, cavity(), want, None, None) == 'ok': self.log('oven WORKING after restart'); return True
        self._shout('I could not get the oven to %s degrees. Please check it and set it by hand.' % want)
        self.log('oven set FAILED after restart'); return False

    def _num(self, ent):
        try: return float(self.state(ent).get('state'))
        except (TypeError, ValueError, AttributeError): return None

    @staticmethod
    def set_verdict(c0, c, want, old=None, sp=None):
        """'ok' only if the cavity clearly heads for want (not merely for the OLD setpoint); 'wrong' / 'unproven' otherwise."""
        if c0 is None or c is None: return 'unproven'
        if abs(c - want) <= 3: return 'ok'
        if want < c0:
            if c <= c0 - 4: return 'ok'
            return 'wrong' if c > c0 + 1 else 'unproven'
        if c >= c0 + 4:
            if old is None or old <= c0 + 3 or old == want: return 'ok'
            if c >= old + 3 or sp == want: return 'ok'
        return 'unproven'

    def oven_stop(self, max_min=30):
        if not self.live:
            self.log('would set oven: switch off (dry: no oven call made)'); return 'dry'
        t0 = self.ts(); shouted = False
        if 'Run' in self._opstate() or 'Pause' in self._opstate(): self._signpost('Turning the oven off now.')
        end = self.ts() + 60 * float(max_min)
        while self.ts() < end:
            op = self._opstate()
            if 'Run' not in op and 'Pause' not in op:
                self.log('oven off'); return True
            ok, msg = self._svc('stop_program', {'device_id': self.cfg.get('oven_device')})
            if not ok: self.log('oven blocked, retrying: ' + msg)
            if not shouted and self.ts() - t0 > 60:
                self._shout('The oven has not switched off yet. I am still trying. Please check it.'); shouted = True
            self.sleep(20)
        self._shout('I could not switch the oven off. Please turn it off by hand.')
        self.log('oven stop GAVE UP'); return False

    def oven_action(self, spec, session=False):
        """spec = {"action": "start"|"set"|"stop", "temp": 200, ...}. Runs in the background so the cook loop carries on."""
        a = (spec or {}).get('action')
        cancel=self.cook_cancel if session else None
        fn = {'start': lambda: self.oven_start(int(spec.get('temp', 220)), spec.get('program', 'HotAir'), int(spec.get('minutes', 60)), cancel=cancel),
              'set': lambda: self.oven_set_temp(int(spec['temp']), cancel=cancel), 'stop': lambda: self.oven_stop()}.get(a)
        if not fn: self.log('oven action ignored: %r' % (spec,)); return False
        self.spawn(lambda: self._safe(fn)); return True

    def _fire_oven(self, st, s):
        """Run the step's oven action at most once per cook (st['oven_fired'])."""
        if not s.get('oven'): return False
        key = s['at'] + ' ' + s['text']; fired = st.setdefault('oven_fired', [])
        if key in fired: return False
        fired.append(key); return self.oven_action(s['oven'],session=True)

    def _safe(self, fn):
        try: fn()
        except Exception as e: ihlog.report(self.log, 'oven action', e, secrets=self.secrets)

    def oven_on(self):
        try: return str(self.state(self.OVEN_POWER).get('state', '')).endswith('.On')
        except Exception: return True

    # --- wall display cooking screen: the plan sensor (+ rerender script at the end)
    def publish(self, plan, st, on=True):
        try: t = round(float(self.state(self.OVEN).get('state'))) if self.oven_on() else 'off'
        except Exception: t = None
        try: ts = round(float(self.state(self.OVEN_SET).get('state')))
        except Exception: ts = None
        if (plan or {}).get('ignore_set'): ts = None
        steps = [dict(at=s['at'], text=s.get('short') or s['text'], done=(s['at'] + ' ' + s['text']) in st['done']) for s in (plan or {}).get('steps', [])]
        full = [dict(x, key=s['at'] + ' ' + s['text']) for x, s in zip(steps, (plan or {}).get('steps', []))]
        hmn = self.now().strftime('%H:%M')
        nd = [x for x in full if not x['done']]
        grp = [x for x in nd if x['at'] <= hmn][:3] or ([x for x in nd if x['at'] == nd[0]['at']][:3] if nd else [])
        next_n = len(grp)
        dn = [x for x in steps if x['done']]; steps = dn[-1:] + [x for x in steps if not x['done']]
        shown = [x['text'] for x in (plan or {}).get('prep', []) if not x.get('done')][:5]
        # Keep both row snapshots coherent for revision-checked display actions.
        with self.lock:
            try:
                current_plan=self.load('plan.json',None);current_state=self.load('state.json',{}) or {}
                if current_plan!=plan or (plan is not None and current_state.get('done',[])!=st.get('done',[])):return None
                self.dump('shownext.json', [x['key'] for x in grp])
                self.dump('shown.json', shown)
            except Exception: pass
        sensor = self.cfg.get('plan_sensor') or 'sensor.cooking_plan'
        body = {'state': 'on' if on else 'off', 'attributes': {'title': (plan or {}).get('title', ''), 'eat': (plan or {}).get('eat', ''),
                'prep': [x['text'] for x in (plan or {}).get('prep', []) if not x.get('done')][:5], 'prep_left': sum(1 for x in (plan or {}).get('prep', []) if not x.get('done')),
                'next_n': next_n, 'oven': t, 'set': ts, 'target': (plan or {}).get('oven_target'), 'steps': steps, 'friendly_name': 'Cooking plan', 'icon': 'mdi:chef-hat'}}
        sig = json.dumps(body, sort_keys=True)
        if self.live:
            self.call('/states/' + sensor, body)
        elif sig != self._pub_sig:
            self.log('would publish %s state=%s next_n=%s steps=%d' % (sensor, body['state'], next_n, len(steps)))
        self._pub_sig = sig
        return body

    def save_state(self, st):
        """state.json without losing DONE taps made by the API while this loop held an older copy (host save_state)."""
        with self.lock:
            disk = self.load('state.json', {})
            st['done'] = st.get('done', []) + [k for k in disk.get('done', []) if k not in st.get('done', [])]
            st['ack'] = st.get('ack', []) + [k for k in disk.get('ack', []) if k not in st.get('ack', [])]
            st['last_done_ts'] = max(st.get('last_done_ts', 0), disk.get('last_done_ts', 0))
            st['done_rows'] = dict(disk.get('done_rows', {}), **st.get('done_rows', {}))
            self.dump('state.json', st)

    # --- one iteration of the cook loop (port of cook.py's while-loop body). Returns True to carry on, False when finished.
    FACT_NAME = 'eat_time'
    FACT_RETRY_S = 60

    def _sync_fact(self, plan):
        """Tell the orchestrator today's eat time (fact cooking/eat_time, expires at the next local midnight) whenever it changes; delete it when the plan is gone.
        Runs in a spawned thread and never raises: a failure is logged (type only) and retried after FACT_RETRY_S. Never blocks cooking."""
        if not self.facts:
            return
        try:
            now = self.now()
            eat = (plan or {}).get('eat')
            sig = (now.date().isoformat(), eat) if eat else None
            if sig == self._fact_sig or self.ts() - self._fact_try < self.FACT_RETRY_S:
                return
            if sig is None and self._fact_sig is None:
                return
            self._fact_try = self.ts()
            midnight = datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time(0, 0))
            ttl = max(60, int((midnight - now).total_seconds()))
            def push():
                try:
                    if sig:
                        self.facts.put(self.FACT_NAME, {'date': sig[0], 'eat': sig[1]}, ttl)
                    else:
                        self.facts.delete(self.FACT_NAME)
                    self._fact_sig = sig
                    self.log('fact %s %s' % (self.FACT_NAME, 'set' if sig else 'cleared'))
                except Exception as e:
                    ihlog.report(self.log, 'fact %s send (will retry)' % self.FACT_NAME, e, secrets=self.secrets)
            self.spawn(push)
        except Exception as e:
            ihlog.report(self.log, 'fact sync', e, secrets=self.secrets)

    def tick(self):
        # Serialize controller decisions and effects with display actions and stop.
        # An older tick must not issue a command after a newer action is accepted.
        with self.lock:
            return self._tick_locked()

    def _tick_locked(self):
        cfg = self.cfg
        with self.lock:
            plan = self.load('plan.json', None)
            original_plan = copy.deepcopy(plan)
            original_state = self.load('state.json', {'done': [], 'oven': False})
        self._sync_fact(plan)
        if not plan:
            self.log('no plan, stopping')
            try: self.publish(None, {'done': []}, False)
            except Exception: pass
            return False
        st = copy.deepcopy(original_state)
        now = self.now()
        hm = now.strftime('%H:%M')
        gate = next((x for x in plan.get('steps', []) if x.get('gate')), None)
        mins = lambda a, b: int((datetime.datetime.combine(now.date(), datetime.time.fromisoformat(b)) - datetime.datetime.combine(now.date(), datetime.time.fromisoformat(a))).total_seconds() // 60)
        gate_open, lag, released = gate_status(plan, st, hm, mins)
        if released and not st.get('gate_released'):
            st['gate_released'] = True; st['done'].append(gate['at'] + ' ' + gate['text']); self.log('gate released: ' + released)
        if gate_open and lag > 0:
            sh = lambda t: (datetime.datetime.combine(now.date(), datetime.time.fromisoformat(t)) + datetime.timedelta(minutes=lag)).strftime('%H:%M')
            tk = set(st.get('told', []))
            for x in plan['steps']:
                k = x['at'] + ' ' + x['text']; x['at'] = sh(x['at'])
                if k in tk: st['told'] = [x['at'] + ' ' + x['text'] if t == k else t for t in st['told']]
            plan['eat'] = sh(plan['eat'])
            with self.lock:
                # A tap or stop may have changed the plan while this tick was calculating.
                if self.load('plan.json',None)!=original_plan or self.load('state.json',{'done': [], 'oven': False})!=original_state:return True
                self.dump('plan.json', plan, indent=1, ensure_ascii=False)
            self.log(f'waiting for the ingredients: plan moved {lag} min later, eating at {plan["eat"]}')
        voice = plan.get('voice', False)
        if not st.get('intro'):
            st.setdefault('told', [])
            due = [s for s in plan.get('steps', []) if s['at'] <= hm and (s['at'] + ' ' + s['text']) not in st['done'] and not s.get('auto')]
            if gate_open: due = [s for s in due if s.get('gate')]
            nxt = ([gate] if gate_open else []) + [s for s in plan.get('steps', []) if not s.get('auto') and not s.get('gate')][:1]
            nxt = nxt[:1]
            msg = f"OK, we're cooking {plan.get('title', 'dinner')}, eating at {plan.get('eat', '')}."
            if due and due[0].get('gate'):
                st['told'] += [due[0]['at'] + ' ' + due[0]['text']]; st['intro'] = True
                self.save_state(st)
                self.say_list(msg + " Let's start by getting everything we need out.", [str(x) for x in (due[0].get('items') or [due[0]['text']])],
                              "That's everything. Tap done on the wall display when you're ready, and the clock starts.", voice)
                msg = None
            elif due:
                msg += " Let's start with the first step. " + ' And '.join(s['text'].rstrip('.') + '.' for s in due[:3])
                st['told'] += [s['at'] + ' ' + s['text'] for s in due[:3]]
                for s in due[:3]: self._fire_oven(st, s)
            elif nxt:
                msg += f" The first step is at {nxt[0]['at']}: {nxt[0]['text']}"
            if msg: self.tell(msg, voice)
            st['intro'] = True
        for s in plan.get('steps', []):
            key = s['at'] + ' ' + s['text']
            if gate_open and not s.get('gate'): continue
            if key not in st['done'] and key not in st.setdefault('told', []) and s['at'] <= hm:
                late = (datetime.datetime.combine(now.date(), datetime.time.fromisoformat(s['at'])) < now - datetime.timedelta(minutes=10))
                if not late:
                    self.tell(s['text'], voice)
                    self._fire_oven(st, s)
                else: self.log('skipped (more than 10 min late): ' + key)
                st['told'].append(key)
                if s.get('auto'): st['done'].append(key)
        for s in plan.get('steps', []):      # 0.6.1: a step ticked DONE before it was announced still runs its oven action once, when its time comes
            key = s['at'] + ' ' + s['text']
            if s.get('oven') and key in st['done'] and key not in st.get('told', []) and s['at'] <= hm and key not in st.setdefault('oven_fired', []):
                self.log('oven action for a step ticked early: ' + key); self._fire_oven(st, s)
        st.setdefault('told_at', {}); st.setdefault('nagged', [])
        for key in st['told']: st['told_at'].setdefault(key, self.ts())
        for s in plan.get('steps', []):
            key = s['at'] + ' ' + s['text']
            urgent = s.get('anchor') or 'oven on' in (s.get('short') or '').lower()
            if urgent and key in st['told'] and key not in st['done'] and key not in st['nagged'] and key not in st.get('ack', []) and self.ts() - st['told_at'][key] > 150:
                self.tell("This is important, it needs doing now: " + s['text'], voice); st['nagged'].append(key)
        ndone = len(st['done'])
        if ndone > st.get('gap_seen', ndone):
            rest = sorted([s for s in plan.get('steps', []) if (s['at'] + ' ' + s['text']) not in st['done'] and not s.get('auto')], key=lambda s: s['at'])
            if rest:
                gap = int((datetime.datetime.combine(now.date(), datetime.time.fromisoformat(rest[0]['at'])) - now).total_seconds() // 60)
                if gap >= 15: self.tell(f"Nothing to do for {gap} minutes. Next, at {rest[0]['at']}: {rest[0].get('short') or rest[0]['text']}", voice)
        st['gap_seen'] = ndone
        tgt = plan.get('oven_target')
        try: oset = round(float(self.state(self.OVEN_SET).get('state')))
        except Exception: oset = None
        if tgt and oset is not None and not plan.get('ignore_set') and oset != int(tgt) and st.get('setwarn') != oset:
            self.tell(f'The oven is set to {oset} degrees, but the plan needs {int(tgt)}', voice); st['setwarn'] = oset
        if tgt and not st.get('oven') and self.oven_on():
            try: t = float(self.state(self.OVEN).get('state'))
            except Exception: t = None
            if t is not None and t >= float(tgt) - 10:
                self.tell(f'The oven is up to {int(t)} degrees', voice); st['oven'] = True
        eat = plan.get('eat')
        name = cfg.get('child_name') or ''
        who = name or 'Someone'
        if eat and not st.get('child_sent'):
            due = (datetime.datetime.combine(now.date(), datetime.time.fromisoformat(eat)) - datetime.timedelta(minutes=plan.get(RK + 'minutes', 15))).strftime('%H:%M')
            if hm >= due:
                try:
                    self.discord_dm(cfg.get('child_dm'), None, {'title': f"🍽️ {plan.get('title', 'Food')} in 15 minutes, {name or 'you'}!",
                                    'description': f'Dishing up at {eat}.' + (' ' + plan[RK + 'note'] if plan.get(RK + 'note') else ''), 'color': 15105570})
                    self.log('messaged child: dishing up at ' + eat)
                    self.tell(f'{who} has been told food is in 15 minutes', voice)
                except Exception as e: self.log('child message failed ' + str(e))
                st['child_sent'] = True
        if eat:
            default = [[10, f"Oi {name}! Table and drinks. Now please 🍽️"], [0, f"Food's on the table, {name}. Get down here before it goes cold 😤"]]
            for m_, txt in plan.get(RK + 'nudges', default):
                key = f'nudge{m_}'
                due = (datetime.datetime.combine(now.date(), datetime.time.fromisoformat(eat)) - datetime.timedelta(minutes=m_)).strftime('%H:%M')
                if hm >= due and not st.get(key):
                    try:
                        self.discord_dm(cfg.get('child_dm'), txt); self.log('nudged child: ' + txt)
                    except Exception as e: self.log('child nudge failed ' + str(e))
                    st[key] = True
        self.save_state(st)
        soon = (now + datetime.timedelta(minutes=plan.get('screen_lead', 30))).strftime('%H:%M')
        active = any((x['at'] + ' ' + x['text']) not in st['done'] and x['at'] <= soon for x in plan.get('steps', []))
        try: self.publish(plan, st, active)
        except Exception as e: self.log('publish failed ' + str(e))
        if plan.get('steps') and all((x['at'] + ' ' + x['text']) in st['done'] for x in plan['steps']):
            self.log('all steps done, stopping')
            try: self.publish(plan, st, False)
            except Exception: pass
            if cfg.get('rerender_script'):
                try: self.call('/services/script/turn_on', {'entity_id': cfg['rerender_script']})
                except Exception: pass
            return False
        eat = plan.get('eat')
        if eat and hm > (datetime.datetime.combine(now.date(), datetime.time.fromisoformat(eat)) + datetime.timedelta(minutes=30)).strftime('%H:%M'):
            self.log('meal over, stopping')
            try: self.publish(plan, st, False)
            except Exception: pass
            return False
        return True

    # --- running it (replaces cookd.sh + cook_request.json)
    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def _loop(self):
        self.log('started (%s)' % ('LIVE' if self.live else 'dry'))
        try:
            while not self.stop_flag.is_set():
                try:
                    if not self.tick(): break
                except Exception as e:
                    ihlog.report(self.log, 'tick', e, secrets=self.secrets)
                for _ in range(50):
                    if self.stop_flag.is_set(): break
                    time.sleep(0.1)
        finally:
            self.log('loop ended')

    def start_cook(self, recipe_obj, name, eat, allow_replace=True, lock_timeout=None, resume=False):
        """Start one cook; existing callers may explicitly retain replacement behaviour."""
        if self.cfg.get('mode') == 'off':return {'ok':False,'why':'cook_mode is off'}
        if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d',str(eat)):return {'ok':False,'why':'eat must be HH:MM'}
        # A single lock order keeps simultaneous requests from starting two loops.
        with self.start_lock:
            if self.running():
                if not allow_replace:return {'ok':False,'why':'cooking already active'}
                with self.oven_dispatch_lock:self.cook_cancel.set()
                self.stop_flag.set();self.thread.join(timeout=30)
                if self.running():return {'ok':False,'why':'previous controller did not stop'}
            acquired=self.lock.acquire() if lock_timeout is None else self.lock.acquire(timeout=lock_timeout)
            if not acquired:return {'ok':False,'why':'controller busy'}
            try:
                acquired=self.oven_dispatch_lock.acquire() if lock_timeout is None else self.oven_dispatch_lock.acquire(timeout=lock_timeout)
                if not acquired:return {'ok':False,'why':'controller busy'}
                try:
                    self.cook_cancel.set();self.cook_cancel=threading.Event()
                finally:self.oven_dispatch_lock.release()
                if os.path.exists(self.p('plan.json')):os.replace(self.p('plan.json'),self.p('plan.replaced.json'))
                plan=build_plan(recipe_obj,name,eat,self.now().date(),self.cfg.get('child_name') or 'Child')
                self.dump('plan.json',plan,indent=1,ensure_ascii=False)
                st0={'done':[],'told':[],'oven':False}
                if resume:
                    # task #7 "cook earlier / start later": restarting mid-cook must not slide the plan. Steps already past count as done and
                    # announced (oven NOT fired for them); the get-everything-out gate is released; later steps keep their real times.
                    hm=self.now().strftime('%H:%M')
                    past=[x['at']+' '+x['text'] for x in plan['steps'] if x['at']<=hm and not x.get('auto')]
                    st0['done']=list(past);st0['told']=list(past);st0['gate_released']=True;st0['resumed']=True
                    due=lambda m:(datetime.datetime.combine(self.now().date(),datetime.time.fromisoformat(eat))-datetime.timedelta(minutes=m)).strftime('%H:%M')
                    if hm>=due(plan.get(RK+'minutes',15)):st0['child_sent']=True
                    for m,_ in plan.get(RK+'nudges',[[10,''],[0,'']]):
                        if hm>=due(m):st0['nudge%s'%m]=True
                    self.log('resume: %d steps already past at %s are treated as done; plan keeps its times'%(len(past),hm))
                self.dump('state.json',st0)
                self.stop_flag=threading.Event();self.thread=threading.Thread(target=self._loop,daemon=True);self.thread.start()
            finally:self.lock.release()
        ok,why=self.guard(force=True);self.log('started %s for %s (%s)'%(name,eat,'LIVE' if ok else 'dry: '+why))
        return {'ok':True,'live':ok,'dry':not ok,'why':why,'steps':[(v['at'],v['short']) for v in plan['steps']]}

    def start_from_display(self,recipe_obj,name,eat,request_id):
        """Idempotent display request, reserved before starting and never replacing a cook."""
        if not isinstance(request_id,str) or not re.fullmatch(r'[a-f0-9]{32,64}',request_id):return {'ok':False,'why':'invalid request id'}
        if self.cfg.get('mode') == 'off':return {'ok':False,'why':'cook_mode is off'}
        if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d',str(eat)):return {'ok':False,'why':'eat must be HH:MM'}
        if not self.start_lock.acquire(timeout=1):return {'ok':False,'why':'controller busy'}
        try:
            if self.running():return {'ok':False,'why':'cooking already active'}
            if not self.lock.acquire(timeout=1):return {'ok':False,'why':'controller busy'}
            try:
                try:
                    with open(self.p('display-requests.json')) as handle:ledger=json.load(handle)
                except FileNotFoundError:ledger=[]
                except (OSError,ValueError,UnicodeError):return {'ok':False,'why':'request journal unavailable'}
                if not isinstance(ledger,list) or any(not isinstance(x,str) or not re.fullmatch(r'[a-f0-9]{32,64}',x) for x in ledger) or len(ledger)>100000:return {'ok':False,'why':'request journal unavailable'}
                if request_id in ledger:return {'ok':False,'why':'request already handled'}
                # Bounded journal: fail closed rather than evict an old request.
                if len(ledger)>=100000:return {'ok':False,'why':'request journal full'}
                self.dump('display-requests.json',ledger+[request_id])
            finally:self.lock.release()
            return self.start_cook(recipe_obj,name,eat,allow_replace=False,lock_timeout=1)
        finally:self.start_lock.release()

    def stop_cook(self, lock_timeout=None):
        with self.lock:
            acquired=self.oven_dispatch_lock.acquire() if lock_timeout is None else self.oven_dispatch_lock.acquire(timeout=lock_timeout)
            if not acquired:return {'ok':False,'why':'controller busy'}
            try:
                self.cook_cancel.set()
                if os.path.exists(self.p('plan.json')): os.replace(self.p('plan.json'), self.p('plan.stopped.json'))
            finally:self.oven_dispatch_lock.release()
        self.log('stop requested')
        return {'ok': True}

    # --- wall display buttons (ports of done.py / ack.py / tick.py / delay.py); the shown*.json files are written by publish()
    def _row_key(self, row):
        keys = self.load('shownext.json', [])
        return keys[row] if 0 <= row < len(keys) else None

    SNAP_S = 90   # 0.6.11: for this long after a DONE, row N refers to the earlier displayed list, not the re-ordered list

    LATE_ASK_MIN = 15   # task #7: an anchor DONE this many minutes after its time asks first (it would move the whole plan)
    LATE_CONFIRM_S = 120

    def done(self, row=0, did=False):
        with self.lock:
            p = self.load('plan.json', None)
            if not p: return {'ok': False, 'why': 'no plan'}
            st = self.load('state.json', {'done': []})
            keys = self.load('shownext.json', [])
            snap = st.get('snap') or {}
            if snap.get('keys') and self.ts() - snap.get('ts', 0) < self.SNAP_S:
                keys = snap['keys']   # tapping several rows in a row: use the rows as they were on screen at the first tap
            if row < len(keys) and keys[row] in st['done']:
                self.log('DONE ignored (already done): ' + keys[row]); return {'ok': False, 'why': 'already done'}
            if row < len(keys) and keys[row] not in st['done']:
                k = keys[row]
                s0 = next((x for x in p['steps'] if x['at'] + ' ' + x['text'] == k), None)
                if not (s0 and s0.get('gate')) and k not in st.get('told', []):
                    self.log('DONE blocked (not announced yet): ' + k); return {'ok': False, 'why': 'not announced yet'}
                if s0 and s0.get('anchor') and not did and not s0.get('gate'):
                    nw = self.now().replace(second=0, microsecond=0)
                    late = int((nw - datetime.datetime.combine(nw.date(), datetime.time.fromisoformat(s0['at']))).total_seconds() // 60)
                    ask = st.get('late_ask') or {}
                    if late >= self.LATE_ASK_MIN and not (ask.get('key') == k and self.ts() - ask.get('ts', 0) <= self.LATE_CONFIRM_S):
                        st['late_ask'] = {'key': k, 'ts': self.ts()}; self.dump('state.json', st)
                        q = 'Did you really finish "%s"? It was due at %s, %d min ago. Tap DONE again within %d s to confirm (the rest of the plan moves %d min later), or tap DID IT if it happened on time.' % (
                            s0.get('short') or s0['text'], s0['at'], late, self.LATE_CONFIRM_S, late)
                        try: self.discord_send(self.cfg.get('channel'), '🍳 ' + q)
                        except Exception as e: self.log('discord failed ' + str(e))
                        self.log('DONE asks first (late %d min): %s' % (late, k))
                        return {'ok': False, 'why': 'confirm late', 'ask': q, 'late_min': late}
                    st.pop('late_ask', None)
                st.setdefault('done_rows', {})[str(row)] = self.ts()
                st['snap'] = {'keys': keys, 'ts': self.ts()}
                st['done'].append(k); st['last_done_ts'] = self.ts(); self.log('done (wall display, did it): ' + k if did else 'done (wall display): ' + k)
                s = next((x for x in p['steps'] if x['at'] + ' ' + x['text'] == k), None)
                if s and s.get('anchor') and not did:
                    now = self.now().replace(second=0, microsecond=0); at = lambda t: datetime.datetime.combine(now.date(), datetime.time.fromisoformat(t))
                    gap = int((now - at(s['at'])).total_seconds() // 60)
                    if gap:
                        sh = lambda t: (at(t) + datetime.timedelta(minutes=gap)).strftime('%H:%M')
                        for x in p['steps']:
                            xk = x['at'] + ' ' + x['text']
                            if x is s or xk in st['done'] or x['at'] < s['at']: continue
                            x['at'] = sh(x['at']); st['told'] = [x['at'] + ' ' + x['text'] if t == xk else t for t in st.get('told', [])]
                        p['eat'] = sh(p['eat']); p['steps'].sort(key=lambda x: x['at'])
                        self.dump('plan.json', p, indent=1, ensure_ascii=False)
                        self.log(f'anchor done {gap:+d} min: rest of plan moved, eating at {p["eat"]}')
                self.dump('state.json', st)
                return {'ok': True, 'key': k}
        return {'ok': False, 'why': 'no such row'}

    def ack(self, row=0):
        with self.lock:
            st = self.load('state.json', {'done': []}); k = self._row_key(row)
            if k and k not in st.get('ack', []):
                st.setdefault('ack', []).append(k); self.log('on it (wall display): ' + k); self.dump('state.json', st)
                return {'ok': True, 'key': k}
        return {'ok': False, 'why': 'no such row'}

    def tick_prep(self, row):
        with self.lock:
            p = self.load('plan.json', None)
            if not p: return {'ok': False, 'why': 'no plan'}
            shown = self.load('shown.json', None)
            if shown is None: shown = [x['text'] for x in p.get('prep', []) if not x.get('done')][:5]
            want = shown[row] if 0 <= row < len(shown) else None
            hit = [x for x in p.get('prep', []) if x['text'] == want and not x.get('done')]
            if hit:
                hit[0]['done'] = True; self.log('prep ticked: ' + want); self.dump('plan.json', p, indent=1)
                return {'ok': True}
        return {'ok': False, 'why': 'no such row'}

    def delay(self, minutes=5, row=0):
        with self.lock:
            p = self.load('plan.json', None)
            if not p: return {'ok': False, 'why': 'no plan'}
            st = self.load('state.json', {'done': []})
            if self.ts() - st.get('done_rows', {}).get(str(row), 0) < 90:
                self.log(f'+5 ignored: row {row} was just done'); return {'ok': False, 'why': 'just done'}
            r = shift_step(p, self._row_key(row), minutes, self.now())
            if r:
                self.log(f'delayed {r[0]} -> {r[1]}: {r[2]}')
                fired = st.get('oven_fired', [])
                if r[0] + ' ' + r[2] in fired:   # moved after its oven action ran: announce again, never start the oven again
                    fired.append(r[1] + ' ' + r[2]); self.dump('state.json', st)
            p['steps'].sort(key=lambda s: s['at'])
            self.dump('plan.json', p, indent=1)
            return {'ok': bool(r), 'moved': r}

    def display_snapshot(self):
        if not self.lock.acquire(timeout=1):raise TimeoutError('controller busy')
        try:return self._display_snapshot_locked()
        finally:self.lock.release()

    def _display_snapshot_locked(self):
        """Return a bounded, read-only cooking projection with a revision for safe taps."""
        with self.lock:
            plan=self.load('plan.json',None)
            if not self.running() or not isinstance(plan,dict):return {'running':False,'revision':None,'next':[],'prep':[],'steps':[]}
            # Stable while the same cook runs: the loop rewrites plan.json/state.json every few seconds, so file identity or content must not be part of the revision.
            identity=[str(plan.get('title') or '')[:120],str(plan.get('eat') or '')[:5]]
            state=self.load('state.json',{}) or {};keys=self.load('shownext.json',[]) or [];shown=self.load('shown.json',[]) or []
            steps=plan.get('steps') if isinstance(plan.get('steps'),list) else [];prep=plan.get('prep') if isinstance(plan.get('prep'),list) else []
            def row_id(kind,index,key):
                return hashlib.sha256(json.dumps([identity,kind,index,key],ensure_ascii=False).encode()).hexdigest()
            next_rows=[]
            for i,key in enumerate(keys[:3]):
                matches=[v for v in steps if isinstance(v,dict) and str(v.get('at',''))+' '+str(v.get('text',''))==key]
                if len(matches)==1:
                    match=matches[0];next_rows.append({'id':row_id('next',i,key),'row':i,'at':str(match.get('at',''))[:5],'text':str(match.get('short') or match.get('text') or '')[:120],'done':key in state.get('done',[])})
            prep_rows=[]
            for i,value in enumerate(shown[:5]):
                # A stale legacy projection must not tick a different active item.
                matches=[v for v in prep if isinstance(v,dict) and v.get('text')==value and not v.get('done')]
                if isinstance(value,str) and len(matches)==1:prep_rows.append({'id':row_id('prep',i,value),'row':i,'text':value[:120]})
            summary=[{'at':str(v.get('at',''))[:5],'text':str(v.get('short') or v.get('text') or '')[:120],'done':str(v.get('at',''))+' '+str(v.get('text','')) in state.get('done',[])} for v in steps[:100] if isinstance(v,dict)]
            basis={'identity':identity,'next':[[r['id'],r['done']] for r in next_rows],'prep':[r['id'] for r in prep_rows]}
            revision=hashlib.sha256(json.dumps(basis,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()
            return {'running':True,'revision':revision,'title':str(plan.get('title') or '')[:120],'eat':str(plan.get('eat') or '')[:5],
                    'oven_target':plan.get('oven_target'),'next':next_rows,'prep':prep_rows,'steps':summary}

    def display_action(self,revision,action,item_id=None):
        """Execute only an action for the exact displayed revision and row identity."""
        if not isinstance(revision,str) or not re.fullmatch(r'[a-f0-9]{64}',revision):return {'ok':False,'why':'invalid revision'}
        if action not in ('done','did','ack','early','delay','tick','stop'):return {'ok':False,'why':'invalid action'}
        if not self.lock.acquire(timeout=1):return {'ok':False,'why':'controller busy'}
        try:
            snap=self.display_snapshot()
            if not snap['running'] or not snap['revision'] or not __import__('hmac').compare_digest(snap['revision'],revision):return {'ok':False,'why':'stale display'}
            return self._display_apply(snap,action,item_id)
        finally:self.lock.release()

    def display_actions(self,revision,items):
        """Several row taps made on one displayed picture (ticking things off a list): the revision is checked once, then every
        tap is resolved against that same picture, in order. ok is true if at least one tap was applied; failed lists the reasons."""
        if not isinstance(revision,str) or not re.fullmatch(r'[a-f0-9]{64}',revision):return {'ok':False,'why':'invalid revision'}
        if not isinstance(items,list) or not 1<=len(items)<=12:return {'ok':False,'why':'invalid actions'}
        for item in items:
            if not isinstance(item,dict) or item.get('action') not in ('done','did','ack','early','delay','tick') or not isinstance(item.get('item_id'),str):return {'ok':False,'why':'invalid actions'}
        if not self.lock.acquire(timeout=1):return {'ok':False,'why':'controller busy'}
        try:
            snap=self.display_snapshot()
            if not snap['running'] or not snap['revision'] or not __import__('hmac').compare_digest(snap['revision'],revision):return {'ok':False,'why':'stale display'}
            applied=0;failed=[]
            for item in items:
                result=self._display_apply(snap,item['action'],item['item_id'])
                if result.get('ok') is True:applied+=1
                else:failed.append(str(result.get('why') or 'refused')[:40])
            return {'ok':applied>0,'applied':applied,'failed':failed,**({} if applied else {'why':failed[0] if failed else 'refused'})}
        finally:self.lock.release()

    def _display_apply(self,snap,action,item_id):
        """One action on a row of an already-validated display snapshot (the lock is held)."""
        if action=='stop':return self.stop_cook(lock_timeout=1)
        kind='prep' if action=='tick' else 'next';rows=snap[kind]
        index=next((i for i,row in enumerate(rows) if row['id']==item_id),None)
        if index is None:return {'ok':False,'why':'stale item'}
        selected=rows[index];row=selected['row']
        if selected.get('done') is True:return {'ok':False,'why':'stale item'}
        if action=='tick':
            shown=self.load('shown.json',[]) or [];plan=self.load('plan.json',{}) or {}
            value=shown[row] if row<len(shown) else None
            matches=[v for v in plan.get('prep',[]) if isinstance(v,dict) and v.get('text')==value and not v.get('done')]
            if len(matches)!=1 or shown.count(value)!=1:return {'ok':False,'why':'ambiguous item'}
            return self.tick_prep(row)
        # The legacy DONE handler can use its own 90-second row snapshot.
        # Refuse a tap if that row no longer denotes this displayed item.
        if action in ('done','did'):
            state=self.load('state.json',{}) or {};legacy=state.get('snap') or {};legacy_keys=legacy.get('keys') or []
            current=self.load('shownext.json',[]) or []
            if legacy_keys and self.ts()-legacy.get('ts',0)<self.SNAP_S and (row>=len(legacy_keys) or row>=len(current) or legacy_keys[row]!=current[row]):return {'ok':False,'why':'stale item'}
            return self.done(row,did=action=='did')
        if action=='ack':return self.ack(row)
        return self.delay(-5 if action=='early' else 5,row)

    def status(self):
        ok, why = self.guard()
        plan = self.load('plan.json', None) or {}
        st = self.load('state.json', {})
        return {'mode': self.cfg.get('mode'), 'live': ok, 'guard': why, 'running': self.running(), 'title': plan.get('title'), 'eat': plan.get('eat'),
                'steps': len(plan.get('steps', [])), 'done': len(st.get('done', []))}

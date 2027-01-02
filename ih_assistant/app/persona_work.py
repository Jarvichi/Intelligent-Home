"""The persona work queue (task #737 P3b, Andrew 21 Dec 2026: the runner's logic lives in IH; the Pi only runs `claude -p`).

claim(key, body): the Pi executor asks for work. When events are waiting after this persona's cursor, the add-on renders them, adds the
behaviour block, handoff results and calibration lines, builds the system prompt (rules note, private note head/tail, shared note, voice rule),
and hands back everything `claude -p` needs. result(key, body): the executor reports the outcome; ok moves the cursor on and records the
completions, a failure leaves the events where they are and, from the second failure, sends the canned holding reply.
Sessions: the add-on stores the Claude session id the executor reports and tells it when to resume, start new, or compact (big and quiet).
Nothing here sends Discord traffic except the canned notice (through app.reply, which has its own rules)."""
import re, time

import chatmemory
import looks
import mcp_prompt
import parcels
import camera
import town
import voicechat
from ihlib import log as ihlog

MODEL = 'sonnet'
SPEC = {'clara': 'clara/assistant-spec.md', 'rob': 'process/house-bot-private-chats.md', 'claire': 'process/house-bot-private-chats.md'}
HOUSE_SPEC = 'process/hearth-assistant-spec.md'
SHARED_NOTE, SHARED_MAX, SPEC_MAX = 'process/assistants-notice-and-database.md', 3000, 9000
PERSONA_MAX_AGE_S = 6 * 3600
COMPACT_AT, COMPACT_IDLE_S = 100000, 20 * 60
CLAIM_TTL_S = 20 * 60          # a claim nobody reports on is given back
BATCH = 50
RETRY_S, RETRY_LONG_S, FAILS_BEFORE_LONG, FAILS_BEFORE_NOTICE = 60, 120, 3, 2
OWNER_KEYS = ('clara',)
GIFT_NOTE = 'family/gift-ideas'


class Work:
    def __init__(self, app):
        self.app = app
        self.claims, self.persona_cache, self.fails = {}, {}, {}

    # ---- stored state: one small doc per persona ----
    def state(self, key):
        return self.app.adb.read_doc('work', key) or {}

    def save(self, key, st):
        self.app.adb.write_doc('work', key, st)

    def set_cursor(self, key, n, sid=None):
        """At cutover: take over the old runner's position (event cursor) and its saved Claude session id."""
        st = self.state(key); st['cursor'] = int(n)
        if isinstance(sid, str) and re.fullmatch(r'[0-9a-fA-F-]{16,64}', sid):
            st['sid'] = sid
        self.save(key, st)

    def screen_turn(self, key):
        """True while the open turn answers something SPOKEN on a screen (task 887): voice_reply is what gets said there."""
        fl = self.state(key).get('inflight') or {}
        return bool(fl.get('spoken')) and self.app.clock() - fl.get('at', 0) < CLAIM_TTL_S

    def photo_asked(self, key):
        """True while the open turn has a message or spoken line from their person that speaks of a photo (camera.ASK_RE)."""
        fl = self.state(key).get('inflight') or {}
        return bool(fl.get('photo')) and self.app.clock() - fl.get('at', 0) < CLAIM_TTL_S

    # ---- rendering one event for the persona (what `show` printed) ----
    def render(self, key, ev):
        t = ev.get('type'); i = ev.get('id')
        if t == 'message':
            res = None
            try:
                res = self.app.tuning.run_command(ev.get('text') or '', key, lambda p: self.app.lv(p) if p in self.app.cfg else None)
            except Exception:
                res = None
            if res:
                self.app.complete_message(key, {'event_id': int(i)})
                return '#%s COMMAND handled by the add-on, tell them in one line: %s' % (i, res)
            att = ' [attachments: %s: read each with the tool read_attachment(msg_id, n)]' % ev['attachments'] if ev.get('attachments') else ''
            return '#%s message: %s%s [msg %s]' % (i, ev.get('text') or '(attachment/sticker)', att, ev.get('msg_id'))
        if t == 'button':
            return '#%s button %s on message %s' % (i, ev.get('value'), ev.get('msg_id'))
        if t == 'reaction':
            return '#%s reaction %s on message %s' % (i, ev.get('emoji'), ev.get('msg_id'))
        if t == 'still_waiting':
            return '#%s still waiting for a reply to message %s' % (i, ev.get('msg_id'))
        if t == 'checkin_due':
            s = ev.get('safety_net')
            return '#%s checkin_due planned %s (%s)%s' % (i, ev.get('planned', ev.get('slot')), ev.get('reason', 'fixed'), ' safety_net %s' % s if s else '')
        if t in ('reminder_due', 'game_session', 'game_reset'):
            f = ev.get('facts') or {}
            out = '#%s %s from %s | facts: %s | suggested: %s' % (i, t, ev.get('source'), '; '.join('%s=%s' % (k, v) for k, v in f.items()), ev.get('suggested_text') or '')
            if t == 'reminder_due' and ev.get('source') == 'owner_message':
                out += '\n   -> this is the OWNER writing to you from the dashboard (not a reminder): reply as if he typed it in your chat, in your own voice, WITHOUT reply_to.'
            elif t == 'reminder_due' and ev.get('source') == 'garden':
                out += '\n   -> a SILENT chore: look after your garden with screen_garden. Send NO message, voice note or reaction to anyone about it, and do not log it.'
            elif t == 'reminder_due' and ev.get('source') == 'decor':
                out += '\n   -> a SILENT chore: see to your decorations with screen_decorate, choosing what you like. Send NO message, voice note or reaction to anyone about it, and do not log it.'
            elif t == 'reminder_due' and ev.get('source') == 'party':
                out += ('\n   -> a SILENT turn for yourself: the party has finished. Choose what you do now, as you like: change your clothes '
                        '(character_wear), go to bed (clara_world bed), or stay up as you are. A room chosen for your screen stays until you '
                        'choose another (screen_face place; auto follows the time of day). Send NO message, voice note or reaction to anyone '
                        'about it, and do not log it.')
            elif t == 'reminder_due':
                if ev.get('source') == 'parcel':
                    out += self.app.parcel_arrival_extra(key, f)
                out += ('\n   -> write ONE short message in your own voice from these facts (the suggested text is the gist) and send it WITHOUT reply_to. '
                        'KEEP EVERY CONCRETE DETAIL (what, when, where, numbers, links).')
            return out
        if t == 'self_prompt':
            return '#%s self_prompt %s: %s' % (i, ev.get('prompt_id', ''), ev.get('text') or '')
        if t == 'voice':
            app = getattr(self, 'app', None)
            return voicechat.render(ev, picture=bool(getattr(app, 'PICTURE_ASK_RE', None)) and bool(app.PICTURE_ASK_RE.search(str(ev.get('text') or ''))) and app.can_ask_picture(key))
        if t == 'from_persona':
            return '#%s from persona %s: %s' % (i, ev.get('from'), ev.get('text'))
        return '#%s %s %s' % (i, t, ev.get('slot', ''))

    def behaviour_text(self, key, in_chat=True):
        b = self.app.behaviour(key, in_chat)
        p = b.get('prompt')
        p = '\n'.join(p) if isinstance(p, list) else str(p or '')
        return '%s\n(emoji max %s per reply; GIF %s this time)' % (p.strip(), b.get('emoji_max', '?'), 'ALLOWED' if b.get('gif_ok') else 'NOT allowed')

    # ---- the persona system prompt (rebuilt every 6 h; survives compaction because it is sent on every call) ----
    def system_prompt(self, key, owner_note_ok=True):
        c = self.persona_cache.get(key)
        now = self.app.clock()
        if c and now - c['at'] < PERSONA_MAX_AGE_S:
            return c['text']
        spec_path = SPEC.get(key) or (HOUSE_SPEC if key.startswith('hearth_') else None)
        if not spec_path:
            return ''
        tb = self.app.toolbox
        spec, e1 = tb._brain('brain_read', {'path': spec_path})
        shared, e2 = tb._brain('brain_read', {'path': SHARED_NOTE})
        head = self.app.note_read(key, 'head')[1].get('text') or ''
        tail = self.app.note_read(key, 'tail')[1].get('text') or ''
        if e1 or len(spec) < 200 or len(head) < 200:    # a failed read must not wipe a good persona
            return c['text'] if c else ''
        text = mcp_prompt.header(key, spec_path) + mcp_prompt.rules_block(spec[:SPEC_MAX], head, tail, shared[:SHARED_MAX] if not e2 and len(shared) > 200 else '', SHARED_NOTE)
        self.persona_cache[key] = {'at': now, 'text': text}
        return text

    def voice_rule(self, key):
        lv = int(self.app.lv(key).get('voice_level', 0) or 0)
        return mcp_prompt.voice_rule(lv)

    # ---- handoff results coming back to the persona ----
    def results_pending(self, key):
        return [r for r in (self.state(key).get('results') or []) if not r.get('delivered')]

    def results_add(self, key, body):
        """From the house Claude (api token): a result for an earlier handoff. body: ref, text (max 1500)."""
        text = str((body or {}).get('text') or '').strip()[:1500]; ref = str((body or {}).get('ref') or '')[:80]
        if not text or not ref:
            return 400, {'ok': False, 'why': 'ref and text are required'}
        st = self.state(key); rs = st.setdefault('results', [])
        if not any(r['ref'] == ref for r in rs):
            rs.append({'ref': ref, 'text': text, 'ts': self.app.clock(), 'delivered': False})
        st['results'] = rs[-40:]; self.save(key, st)
        return 200, {'ok': True}

    def quiet_now(self, key):
        t = self.app.now().strftime('%H:%M')
        return t >= ('21:30' if key == 'rob' else '22:00') or t < '08:00'

    # ---- claim ----
    def claim(self, key, body):
        body = body if isinstance(body, dict) else {}
        if key not in self.app.stores:
            return 404, {'ok': False, 'why': 'unknown persona'}
        code, lr = self.app.lease(key, {'holder': str(body.get('holder') or ''), 'ttl_s': 90})
        if code != 200:
            return code, lr
        st = self.state(key); now = self.app.clock()
        ctx = body.get('context_tokens')
        if isinstance(ctx, int) and not isinstance(ctx, bool):
            st['context_tokens'] = ctx
        if st.get('inflight') and now - st['inflight'].get('at', 0) < CLAIM_TTL_S:
            self.save(key, st)
            return 200, {'ok': True, 'work': None, 'why': 'a claim is still open'}
        st.pop('inflight', None)
        after = st.get('cursor')
        if after is None:          # first run: start from the newest event, never replay history
            evs = self.app.stores[key].read_inbox(0, 1000)
            st['cursor'] = st['town_from'] = max([e['id'] for e in evs] or [0]); self.save(key, st)
            return 200, {'ok': True, 'work': None, 'why': 'cursor started'}
        st.setdefault('town_from', after)          # task 941: the town lane never replays what came before it existed
        got = self.app.stores[key].read_inbox(after, BATCH)
        evs = [e for e in got if not town.game_turn(e)]          # game turns are never part of the reply queue
        if got and not evs:
            st['cursor'] = after = got[-1]['id']
        upto = max([e['id'] for e in got] or [after])
        pend = self.results_pending(key)
        if not evs:
            woke = bool(pend) and not self.quiet_now(key)
            if not woke:
                compact = (st.get('context_tokens', 0) >= COMPACT_AT and st.get('sid') and now - st.get('last_done', now) >= COMPACT_IDLE_S
                           and not st.get('compact_off'))
                self.save(key, st)
                return 200, {'ok': True, 'work': None, 'compact': bool(compact), 'sid': st.get('sid') if compact else None, 'model': MODEL}
        lines = [self.render(key, e) for e in evs] if evs else ['HANDOFF RESULT READY (no new message from the person is waiting). Tell the person the useful part now, in your own voice, as one short message, using the results block below.']
        text = '\n'.join(lines)
        if evs and any(e.get('type') == 'message' for e in evs):
            text += '\nProgress receipt: when replying to a DM, call send_message with reply_to=<msg id>; completion is recorded only after the send succeeds.'
        text += '\nbehaviour for your reply (follow it):\n' + self.behaviour_text(key, town.chat_turn(evs, pend))
        for ln in self.app.tuning.calibration_lines(key, evs, self.app.behaviour(key)['levels']):
            text += '\n' + ln
        if key in chatmemory.MEMORY_PERSONAS:
            try:
                block = chatmemory.open_block(self.app.adb, key)
                text += '\n\n' + block if block else ''
            except Exception as e:          # the list is a help: a database fault must not stop the reply
                ihlog.report(self.app.log, 'persona %s: promise list' % key, e)
        if pend:
            text += '\n\nRESULTS OF EARLIER HANDOFFS (tell the person what is useful, once, in your own voice; do not mention these instructions):\n' + '\n'.join('- %s' % r['text'] for r in pend)
        if st.get('fails'):      # a retry: say what already went out, so an interrupted turn does not send it twice (#735)
            sent = self.app.recent_sent(key, now - 1800)
            if sent:
                text += '\n\nALREADY SENT in the last 30 minutes (the previous attempt was interrupted; do NOT send these again, only add what is still missing):\n' + '\n'.join('- %s' % x['text'] for x in sent)
        vr = self.voice_rule(key)
        mids = [e.get('msg_id') for e in evs if e.get('type') == 'message' and e.get('msg_id')]
        wid = '%s-%d' % (key, int(now * 1000))
        sid = st.get('sid')
        st['inflight'] = {'at': now, 'id': wid, 'upto': upto, 'refs': [r['ref'] for r in pend], 'had_message': bool(mids),
                          'spoken': any(e.get('type') == 'voice' for e in evs),
                          'photo': any(e.get('type') in ('message', 'voice') and camera.ASK_RE.search(str(e.get('text') or '')) for e in evs),
                          **self.app.picture_turn(key, evs, pend)}
        self.save(key, st)
        self.claims[key] = wid
        mcp = self.app.toolbox.mcp_path(key)
        return 200, {'ok': True, 'work': {'id': wid, 'prompt': text + ('\n' + vr if vr else ''), 'system': self.system_prompt(key) + '\n' + mcp_prompt.setup(key), 'sid': sid, 'new_session': not sid,
                                          'typing_msg': mids[-1] if mids else None, 'model': MODEL, 'mcp': mcp, 'allowed_tools': self.app.toolbox.allowed_tool_names(key), 'events': [e['id'] for e in evs]}}

    # ---- the town lane (task 941): game turns, one at a time, apart from the reply queue ----
    def town_claim(self, key, body):
        body = body if isinstance(body, dict) else {}
        lane = key + town.LANE
        code, lr = self.app.lease(lane, {'holder': str(body.get('holder') or ''), 'ttl_s': 90})
        if code != 200:
            return code, lr
        st, now = self.state(lane), self.app.clock()
        idle = (200, {'ok': True, 'work': None})
        floor = self.state(key).get('town_from')
        can_lock = body.get('can_lock_tools') is True            # this executor switches its built-in tools off when told (tools_locked)
        if st.get('can_lock_tools', False) != can_lock:
            st['can_lock_tools'] = can_lock
            self.save(lane, st)
        if floor is None or (st.get('inflight') and now - st['inflight'].get('at', 0) < CLAIM_TTL_S):
            return idle
        if self.app.quiet_now(key, self.app.now()) or self.app.usage_out()[0]:
            return idle
        oldest = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - town.EVENT_MAX_AGE_S))
        evs = self.app.stores[key].read_inbox(max(st.get('cursor', 0), floor), 1000)
        ev = next((e for e in evs if town.game_turn(e) and str(e.get('ts', '')) >= oldest
                   and (e.get('prompt_id') != looks.SETUP_ID or town.dresser(self.app.opts, key))), None)
        wid = '%s-%d' % (lane, int(now * 1000))
        reading = None
        if not ev:
            reading = self.app.reading_due(key, can_lock)
            if not reading:
                return idle
        flight = {'at': now, 'id': wid, 'upto': ev['id'] if ev else None}
        work = {'id': wid, 'system': self.system_prompt(key) + '\n' + mcp_prompt.setup(key), 'sid': None, 'new_session': True, 'typing_msg': None,
                'model': MODEL, 'mcp': self.app.toolbox.mcp_path(key), 'events': [ev['id']] if ev else []}
        picture = bool(ev and ev.get('source') == 'parcel' and (ev.get('facts') or {}).get('picture'))
        if reading:
            flight.update(restrict=['send_message', 'book_note'], outside=True, reading={k: v for k, v in reading.items() if k != 'prompt'})
            prompt = reading['prompt']
        else:
            prompt = self.render(key, ev)
            if picture:
                flight.update(restrict=['send_message', 'parcel_picture'], outside=True, parcel=ev['facts'].get('parcel'))
        work['prompt'] = prompt + '\nbehaviour (follow it):\n' + self.behaviour_text(key, False)
        if flight.get('restrict'):          # a parcel's files are in this turn: its own small toolbox, and no built-in tools on the host
            work.update(mcp=self.app.toolbox.mcp_path(key + parcels.TOOL_KEY), tools_locked=True,
                        allowed_tools=['mcp__ih__%s' % n for n in flight['restrict']])
        elif ev.get('prompt_id') == looks.SETUP_ID:   # Hearth's choice of look: the drawing tools and nothing else (no notes, no brain)
            flight['look'] = True
            work.update(allowed_tools=['mcp__ih__%s' % n for n in town.LOOK_TOOLS], tools_locked=can_lock)
        else:
            work['allowed_tools'] = [n for n in self.app.toolbox.allowed_tool_names(key) if n.rsplit('__', 1)[-1] in town.GAME_TOOLS]
        st['inflight'] = flight
        self.save(lane, st)
        return 200, {'ok': True, 'work': work}

    def town_result(self, key, body):
        body = body if isinstance(body, dict) else {}
        lane = key + town.LANE
        st = self.state(lane); fl = st.get('inflight')
        if not fl or fl.get('id') != body.get('id'):
            return 409, {'ok': False, 'why': 'no such open claim'}
        st.pop('inflight')
        if fl.get('reading'):          # the bookmark is parcels.py's; the event cursor does not move
            self.app.reading_done(key, fl['reading'], bool(body.get('ok')))
            self.save(lane, st)
            return 200, {'ok': True, 'wait_s': 0 if body.get('ok') else RETRY_LONG_S}
        st['fails'] = 0 if body.get('ok') else int(st.get('fails', 0)) + 1
        if body.get('ok') or st['fails'] >= town.FAILS_MAX:      # a game turn is given up rather than retried for ever
            st['cursor'], st['fails'] = fl['upto'], 0
        self.save(lane, st)
        return 200, {'ok': True, 'wait_s': 0 if body.get('ok') else RETRY_LONG_S}

    # ---- result ----
    def result(self, key, body):
        body = body if isinstance(body, dict) else {}
        st = self.state(key); fl = st.get('inflight')
        if not fl or fl.get('id') != body.get('id'):
            return 409, {'ok': False, 'why': 'no such open claim'}
        now = self.app.clock()
        if body.get('sid') and re.fullmatch(r'[0-9a-fA-F-]{16,64}', str(body['sid'])):
            st['sid'] = str(body['sid'])
        if isinstance(body.get('context_tokens'), int):
            st['context_tokens'] = body['context_tokens']
        if body.get('ok'):
            st['cursor'] = fl['upto']; st['fails'] = 0; st['noticed'] = False; st['last_done'] = now
            for r in st.get('results') or []:
                if r['ref'] in fl.get('refs', []):
                    r['delivered'] = True
            st.pop('inflight', None); self.save(key, st)
            self.complete_handed_over(key, fl['upto'])
            return 200, {'ok': True, 'wait_s': 0}
        st['fails'] = int(st.get('fails', 0)) + 1
        if body.get('new_session_failed'):
            st.pop('sid', None)
        notice = False
        if st['fails'] >= FAILS_BEFORE_NOTICE and not st.get('noticed') and fl.get('had_message'):
            st['noticed'] = True; notice = True
        st.pop('inflight', None); self.save(key, st)
        sent = self.canned_notice(key) if notice else None
        return 200, {'ok': True, 'wait_s': RETRY_LONG_S if st['fails'] >= FAILS_BEFORE_LONG else RETRY_S, 'notice': sent}

    def compact_result(self, key, body):
        st = self.state(key)
        if (body or {}).get('ok'):
            st['compact_fails'] = 0; st['context_tokens'] = 0
        else:
            st['compact_fails'] = int(st.get('compact_fails', 0)) + 1
            if st['compact_fails'] >= 3:
                st['compact_off'] = True
        self.save(key, st)
        return 200, {'ok': True}

    def complete_handed_over(self, key, upto):
        n = 0
        for e in self.app.stores[key].read_inbox(max(0, upto - BATCH), BATCH):
            if e.get('type') == 'message' and isinstance(e.get('progress_seq'), int) and e['id'] <= upto:
                try:
                    c, r = self.app.complete_message(key, {'event_id': int(e['id'])}); n += 1 if c == 200 else 0
                except Exception:
                    pass
        return n

    def canned_notice(self, key):
        """Claude cannot answer (out of usage, outage): the person still gets a holding reply in the persona's own voice (13 Nov 2026)."""
        code, r = self.app.usage_texts_view(key)
        texts = (r or {}).get('notime') or [] if code == 200 else []
        text = self.app.rng_choice(texts) if texts else "I can't answer right now, but your message is saved and I'll reply as soon as I'm back."
        code, r = self.app.reply(key, {'text': text})
        return code == 200 and bool((r or {}).get('sent'))

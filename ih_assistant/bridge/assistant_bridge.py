#!/usr/bin/env python3
"""Host helper for the ih_assistant add-on (stage 1). Stdlib only. Never prints the token.
SOURCE OF TRUTH: this file (ih_assistant/bridge/ in the IH repo, task #576). On the host, host_scripts/assistant_bridge.py is a small loader that runs a synced copy of it
(see ih_assistant/bridge/README.md); the state files it uses (cursors, assistant_files, persona_sessions, persona_actions.log, persona_handoff.txt) stay next to the loader.
usage: assistant_bridge.py wait <key> [timeout_min=720]   poll the add-on inbox, print new events, exit (like dm_watch.py)
       assistant_bridge.py send <key> "text" [--reply-to <message id>]
       assistant_bridge.py send <key> "text" --correction       resend after a STALE hold, text must say what it corrects (4 Dec 2026)
       assistant_bridge.py send <key> "text" --gif "search words"   also sends ONE GIF link, only if the behaviour levels allow it (max one per chat)
       assistant_bridge.py setup <key> [owner=..] [bridge=..] [mailnote=..] [voicenote=..]   the persona's setup prompt (host runner only)
       assistant_bridge.py lease <key> <holder> [ttl_s]   runner only: take the inbox lease (exit 9 = another runner holds it)
       assistant_bridge.py note <key> read [head|tail|all] | append "text" | import <file> [replace]   the person's private chat note (kept in the add-on)
       assistant_bridge.py behaviour <key>                      the behaviour block to follow for this reply (also printed by wait)
       assistant_bridge.py levels <key> | setlevel <key> <setting> <0-10, or 11 = Spinal Tap one louder>   show / override levels (persona_levels.json); chat command 'set <persona> <setting> <n>' works in your own assistant's chat; the owner can set any persona
       assistant_bridge.py asked <key> <setting>               record that you asked the calibration question for <setting> (wait offers it, rarely)
       assistant_bridge.py typing <key> [msg id]               with a message id: keep typing until a reply or 5 min
       assistant_bridge.py ask <key> "text"                    question with tick / cross / question reactions (add --buttons for Yes / No / Not sure buttons; the tap arrives as a "button" event)
       assistant_bridge.py seed <key> <profile.json>
       assistant_bridge.py rename <key> "Name" [--nick "Nick"] [--avatar path.png]   change the persona's own name / server nickname / picture
       assistant_bridge.py agree <key> [today|tomorrow|YYYY-MM-DD] HH:MM     save an agreed catch-up time
       assistant_bridge.py plan <key>                          today's planned times and the agreed times (times only)
       assistant_bridge.py unagree <key> HH:MM [date]          remove an agreed time (date default today)
       assistant_bridge.py tell <from key> <to key> "text"      (allowed only if <to> is in <from>'s can_tell)
       assistant_bridge.py whereis <key> [person]            who is where, from ih_where: room + confidence for everyone (or one person); read only
       assistant_bridge.py where <key>                         where this person is (GPS, else home/away), who else is home, their calendar events around now
       assistant_bridge.py data <key>                          the data topics YOU may ask (and how); a topic not listed is not yours: say you cannot look it up
       assistant_bridge.py data <key> <topic> [name=value ...] [--json]  ask one topic of the house Data hub (read only; your own token), answer in plain words (--json = raw data). e.g. data clara flight_schedule flight=BA2037 date=2026-12-20 | data clara streaming "title=The Bear" | data clara rail from=PAD to=RDG. "not available yet" = the hub does not serve it yet
       assistant_bridge.py weather <key> [now|today|week|N]    the weather from the house Data hub (read only): now/today = 1 day, week = 7, N = 1..7 days (default 3); use it for "what's the weather?"
       assistant_bridge.py calendar <key> [days=14] [YYYY-MM-DD]   events in this person's calendars (read only)
       assistant_bridge.py calendar-add <key> <calendar entity> "title" "YYYY-MM-DD HH:MM" ["YYYY-MM-DD HH:MM"]   add ONE event (all day: "YYYY-MM-DD"); add only, no edit or delete
       assistant_bridge.py calendar-edit <key> <calendar entity> <uid> "current title" field=value ...   change ONE event (fields: summary, start, end, location, description; start and end together, "YYYY-MM-DD HH:MM" or "YYYY-MM-DD")
       assistant_bridge.py calendar-delete <key> <calendar entity> <uid> "current title"   delete ONE event (cannot be undone; only when the person clearly asked)
       assistant_bridge.py remind <key> "YYYY-MM-DD HH:MM" "text" [none|daily|weekly|monthly|yearly]   set a reminder (local time); when due it arrives as a reminder_due event (source reminders)
       assistant_bridge.py remind <key> --when-home [person] "text" [expires_hours]   remind when a person arrives home (presence switch off -> on); person = a name from presence_entities (default: this persona's own person); expires after 24 h unless given
       assistant_bridge.py reminders <key>                      list pending reminders (id, time, repeat, text)
       assistant_bridge.py unremind <key> <id>                  cancel a reminder
       assistant_bridge.py handoff <key> "one line"             pass a request to the house Claude (appends to persona_handoff.txt; no private details; max 300 chars, rate limited: 6 per 10 minutes, no daily cap)
       assistant_bridge.py handoff-done <key> "the request" "how it was resolved"   the chat ended in a resolution: closes the matching open handoff task (same topic, still To do/Planning)
       assistant_bridge.py shop-add <key> "item" ["item" ...]   add item(s) to the house shopping list ONLY (todo.shopping_list; max 15 per call, 40 a day, duplicates skipped; logged in persona_actions.log)
       assistant_bridge.py weather <key> [now|today|week]       the house weather (weather.forecast_home + Met Office sensor): now, today by hour, or the next 3 days (read only)
       assistant_bridge.py usage-texts <key>                    show your own out-of-usage notice texts now in use (lists + source: store, options or builtin)
       assistant_bridge.py set-usage-texts <key> <file.json|->  write your OWN out-of-usage notice variants (file or - for stdin). JSON: {"texts": ["... {time} ..."], "notime": ["..."]}
                                                              texts = reset time known ({time} becomes the time), notime = unknown. Max 10 each, 1..500 characters, only {time} as placeholder; empty lists clear them; 20 writes a day
       assistant_bridge.py files <key> <msg id> [count=1]      download a message's files (screenshots) into assistant_files/<key>/ and print the paths
`wait` downloads the files of each new message itself and prints a "file:" line per file; open them with the Read tool.
The token is read from secrets.yaml (ih_assistant_api_token). Add-on address: env IH_ASSISTANT_URL (default the Supervisor gateway, port 8830).
The last event id handed over is remembered in assistant_bridge_<key>.cursor next to this file."""
import json, os, re, subprocess, sys, time, urllib.request, urllib.error, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import persona_levels as PL   # host module (host_scripts/persona_levels.py); not present when the tests run in the repo
except ImportError:
    PL = None

D = os.path.dirname(os.path.abspath(__file__))
URL = os.environ.get('IH_ASSISTANT_URL', 'http://172.30.32.1:8830').rstrip('/')
SECRETS = os.environ.get('IH_SECRETS', '/homeassistant/secrets.yaml')   # privacy-scan: ignore LOCAL_TERM
KEY_RE = re.compile(r'^[a-z][a-z0-9_]{1,20}$')


def token():
    m = re.search(r'^ih_assistant_api_token:\s*"?([^"\n#]+?)"?\s*(?:#.*)?$', open(SECRETS).read(), re.M)
    if not m or not m.group(1).strip():
        sys.exit('assistant_bridge: ih_assistant_api_token is missing in secrets.yaml')
    return m.group(1).strip()


def call(method, path, body=None, timeout=15):
    req = urllib.request.Request(URL + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + token(), 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b'null')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b'null')
        except ValueError:
            return e.code, None


# person words a persona may wrongly type in the text slot; set IH_BRIDGE_PERSON_WORDS (comma list) on the host. 'clara' is always included.
PERSON_WORDS = tuple(sorted({'clara'} | {w.strip().lower() for w in os.environ.get('IH_BRIDGE_PERSON_WORDS', '').split(',') if w.strip()}))
OWNER_KEYS = ('clara', 'house', 'hearth')   # personas whose chat partner is the owner: only there a 'set ...' message is a command


def get_behaviour(key):
    """Merged behaviour (add-on + local override) or None. Never raises: any failure means old behaviour."""
    try:
        return PL.behaviour(key, lambda: call('GET', '/persona/%s/behaviour' % key, timeout=5)[1])
    except Exception:
        return None


USAGE_TEXTS_KEYS = ('texts', 'notime')


def parse_usage_texts(raw):
    """JSON text -> {'texts': [...], 'notime': [...]}; exits with a clear reason on bad input (the add-on checks the wording rules)."""
    try:
        d = json.loads(raw)
    except ValueError:
        sys.exit('set-usage-texts: not valid JSON. Shape: {"texts": [...], "notime": [...]}')
    if not isinstance(d, dict) or not set(d) <= set(USAGE_TEXTS_KEYS) or not d:
        sys.exit('set-usage-texts: JSON object with only the keys texts and notime')
    for k in USAGE_TEXTS_KEYS:
        if k in d and not isinstance(d[k], list):
            sys.exit('set-usage-texts: %s must be a list' % k)
    return {k: d.get(k, []) for k in USAGE_TEXTS_KEYS}


def print_usage_texts(code, r):
    if code != 200:
        print('failed %s: %s' % (code, (r or {}).get('why'))); return
    print('source: %s (texts: %s, notime: %s)' % (r['source'], r['source_texts'], r['source_notime']))
    for k in USAGE_TEXTS_KEYS:
        print('%s:' % k)
        for t in r[k]:
            print('  - ' + t)
        if not r[k]:
            print('  (none)')


PERSON_ARG_RE = re.compile(r'^[a-z][a-z0-9_]{0,23}$')


def parse_when_home(args):
    """args after --when-home: ["text" [hours]] (own person) or [person "text" [hours]] -> request body.
    The first word is a person only when a second text follows that is not a number."""
    def is_num(x):
        try:
            float(x)
            return True
        except ValueError:
            return False
    body = {'trigger': 'arrive_home'}
    if len(args) >= 2 and PERSON_ARG_RE.match(args[0].lower()) and not is_num(args[1]):
        body['person'] = args[0].lower()
        args = args[1:]
    body['text'] = args[0]
    if len(args) > 1:
        body['expires_h'] = float(args[1])
    return body


def key_arg(i):
    if len(sys.argv) <= i or not KEY_RE.match(sys.argv[i]):
        sys.exit(__doc__)
    return sys.argv[i]


FILES = os.path.join(D, 'assistant_files')   # git-ignored, private: files the person sent (Clara reads screenshots with the Read tool)


def fetch_files(key, msg_id, count):
    """Download the attachments of message msg_id through the add-on (fresh link each time) -> list of local paths or error notes."""
    out, folder = [], os.path.join(FILES, key)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for n in range(count):
        req = urllib.request.Request('%s/persona/%s/attachment/%s/%d' % (URL, key, msg_id, n), headers={'Authorization': 'Bearer ' + token()})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data, ct = r.read(), r.headers.get('Content-Type', '')
        except urllib.error.HTTPError as e:
            out.append('(file %d: HTTP %d)' % (n, e.code)); continue
        except (urllib.error.URLError, OSError) as e:
            out.append('(file %d: %s)' % (n, type(e).__name__)); continue
        ext = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/gif': '.gif', 'image/webp': '.webp', 'application/pdf': '.pdf'}.get(ct.split(';')[0].strip(), '')
        path = os.path.join(folder, '%s-%d%s' % (msg_id, n, ext))
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        out.append(path)
    return out


def show(ev, key=None):
    t = ev.get('type')
    if t == 'message':
        try:
            res = PL.run_command(ev.get('text') or '', key in OWNER_KEYS, chat_key=key)
        except Exception:
            res = None
        if res:
            try:
                code, receipt = call('POST', '/persona/%s/complete' % key, {'event_id': int(ev['id'])})
            except Exception:
                code, receipt = 0, {}
            suffix = ' (completion recorded)' if code == 200 and receipt.get('completed') else ' (completion receipt unavailable)'
            print('#%s COMMAND handled by the bridge%s, tell them in one line: %s' % (ev['id'], suffix, res)); return
        print('#%s message:' % ev['id'], ev.get('text') or '(attachment/sticker)', '[attachments: %s]' % ev.get('attachments', 0) if ev.get('attachments') else '', '[msg %s]' % ev.get('msg_id'))
        if key and ev.get('attachments'):
            for p in fetch_files(key, ev['msg_id'], min(int(ev['attachments']), 10)):
                print('   file:', p)
    elif t == 'button':
        print('#%s button %s on message %s' % (ev['id'], ev.get('value'), ev.get('msg_id')))
    elif t == 'reaction':
        print('#%s reaction %s on message %s' % (ev['id'], ev.get('emoji'), ev.get('msg_id')))
    elif t == 'still_waiting':
        print('#%s still waiting for a reply to message %s' % (ev['id'], ev.get('msg_id')))
    elif t == 'checkin_due':
        print('#%s checkin_due planned %s (%s)' % (ev['id'], ev.get('planned', ev.get('slot')), ev.get('reason', 'fixed')))
    elif t in ('reminder_due', 'game_session', 'game_reset'):
        f = ev.get('facts') or {}
        print('#%s %s from %s | facts: %s | suggested: %s' % (ev['id'], t, ev.get('source'), '; '.join('%s=%s' % (k, v) for k, v in f.items()), ev.get('suggested_text') or ''))
        if t == 'reminder_due' and ev.get('source') == 'owner_message':
            print('   -> this is the OWNER writing to you from the dashboard (not a reminder): reply as if he typed it in your chat, in your own voice, WITHOUT --reply-to.')
        elif t == 'reminder_due':
            print('   -> write ONE short message in your own voice from these facts (the suggested text is the gist) and send it WITHOUT --reply-to. KEEP EVERY CONCRETE DETAIL (what, when, where, numbers, links, who) exactly; only the wording is yours. If the text starts with a reminder label (e.g. a clock emoji and "Reminder you set"), keep that label. Respect quiet hours.')
    elif t == 'from_persona':
        print('#%s from persona %s:' % (ev['id'], ev.get('from')), ev.get('text'))
    else:
        print('#%s %s' % (ev['id'], t), ev.get('slot', ''))


def calibration(key, evs, b):
    """Style calibration (persona_levels.py): apply an answer to a pending question, and maybe offer ONE new question. Never raises."""
    try:
        msgs = [e for e in evs if e.get('type') == 'message']
        lv = (b or {}).get('levels')
        for e in msgs:
            note = PL.apply_answer(key, e.get('text') or '', lv)
            if note:
                print(note)
        if not msgs:
            return
        first = PL.note_activity(key)
        q = PL.next_question(key, first_of_chat=first, checkin=any(e.get('type') == 'checkin_due' for e in evs))
        if q:
            print('OPTIONAL calibration (at most one question per week; skip it if the moment is wrong, e.g. they are upset or busy): after your reply, '
                  'work this question in naturally, in your own voice: "%s". If you ask it, run: assistant_bridge.py asked %s %s' % (q[1], key, q[0]))
    except Exception:
        pass


def cmd_wait(key):
    # 6 Nov 2026: a person managed by persona_runner.py must have exactly ONE consumer. A second `wait` (e.g. the big Discord session
    # re-arming after its 04:30 restart) made Clara answer twice. The runner sets PERSONA_RUNNER=1 for its own wait.
    if os.path.exists(os.path.join(D, 'persona_sessions', key + '.managed')) and not os.environ.get('PERSONA_RUNNER'):
        sys.exit('assistant_bridge: %s is handled by persona_runner.py (tmux session personas). Do NOT wait on this inbox or reply to it from here.' % key)
    mins = float(sys.argv[3]) if len(sys.argv) > 3 else 720
    if os.path.samestat(os.fstat(1), os.stat(os.devnull)):
        sys.exit('assistant_bridge: stdout is /dev/null, so an event would be lost. Start it with the Bash tool run_in_background (no nohup, no redirect).')
    cur = os.path.join(D, 'assistant_bridge_%s.cursor' % key)
    after = int(open(cur).read().strip() or 0) if os.path.exists(cur) else None
    end = time.time() + mins * 60
    while time.time() < end:
        try:
            code, b = call('GET', '/persona/%s/inbox?after=%d&limit=50' % (key, after or 0))
        except Exception:
            time.sleep(30); continue
        if code != 200:
            sys.exit('assistant_bridge: inbox answered %s' % code)
        evs = b['events']
        if after is None:   # first run: start from the newest event, do not replay history
            after = max([e['id'] for e in evs] or [0]); open(cur, 'w').write(str(after))
            if len(evs) < 50:
                time.sleep(8); continue
            evs = []
        if evs:
            for e in evs:
                show(e, key)
            if any(e.get('type') == 'message' for e in evs):
                print('Progress receipt: when replying to a DM, use send --reply-to <msg id>; completion is recorded only after the bot send succeeds.')
            b = get_behaviour(key)
            if b:
                print('behaviour for your reply (follow it):\n' + PL.prompt_text(b))
            calibration(key, evs, b)
            open(cur, 'w').write(str(max(e['id'] for e in evs))); return
        time.sleep(8)
    print('no event')


def complete_handed_over(key):
    """After a successful live send: record an outcome for every message event that `wait` already
    handed over (id <= cursor). Why (4 Nov 2026): replies sent without --reply-to never recorded an
    outcome, so the Orchestrator showed Clara as 'stalled' for 30 h although every message was answered.
    Metadata only: the add-on endpoint never sends or replays. Messages not yet handed over stay pending."""
    cur = os.path.join(D, 'assistant_bridge_%s.cursor' % key)
    try:
        upto = int(open(cur).read().strip() or 0)
        code, b = call('GET', '/persona/%s/inbox?after=%d&limit=50' % (key, max(0, upto - 50)))
    except Exception:
        return 0
    if code != 200:
        return 0
    n = 0
    for e in b.get('events', []):
        if e.get('type') == 'message' and isinstance(e.get('progress_seq'), int) and e.get('id', 0) <= upto:
            try:
                c, rr = call('POST', '/persona/%s/complete' % key, {'event_id': int(e['id'])})
                n += 1 if c == 200 and rr.get('completed') else 0
            except Exception:
                pass
    return n


COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']


def _wl(d):
    return d.get('datetime', '')[:16].replace('T', ' ')


def weather_text(state, daily, hourly, met, mode='now', now_iso=None):
    """Plain lines from the house weather entity (state dict) and, if usable, the Met Office sensor attributes (met).
    Pure function: no network. daily/hourly come from weather.get_forecasts (lists, may be empty)."""
    a = (state or {}).get('attributes', {})
    out = []
    bear = a.get('wind_bearing')
    comp = COMPASS[int((bear % 360) / 45 + 0.5) % 8] if isinstance(bear, (int, float)) else ''
    out.append('Now (weather.forecast_home, met.no): %s, %s%s, humidity %s%%, wind %s %s %s' % (
        (state or {}).get('state', 'unknown'), a.get('temperature', '?'), a.get('temperature_unit', ''), a.get('humidity', '?'),
        a.get('wind_speed', '?'), a.get('wind_speed_unit', ''), comp))
    met = met or {}
    md, mh = met.get('daily') or [], met.get('hourly') or []
    fresh = bool(md) and (now_iso is None or md[-1].get('datetime', '') >= now_iso[:10])
    if met and not fresh:
        out.append('Met Office sensor has no usable forecast data: using weather.forecast_home only.')
    if mode == 'today':
        src, hrs = ('Met Office', mh) if (fresh and mh) else ('weather.forecast_home', hourly or [])
        out.append('Today by hour (%s, UTC times):' % src)
        for h in hrs[:12]:
            out.append('  %s %s %s\u00b0, rain chance %s%%, wind %s' % (_wl(h)[11:], h.get('condition', '?'), h.get('temperature', '?'),
                       h.get('precipitation_probability', 'n/a'), h.get('wind_speed', '?')))
        if not hrs:
            out.append('  no hourly data')
    elif mode == 'week':
        src, days = ('Met Office', md) if fresh else ('weather.forecast_home', daily or [])
        out.append('Next days (%s):' % src)
        for d in days[:4]:
            rain = d.get('precipitation_probability')
            out.append('  %s %s, high %s low %s, rain %s mm, rain chance %s, wind %s' % (
                d.get('datetime', '')[:10], d.get('condition', '?'), d.get('temperature', '?'), d.get('templow', '?'),
                d.get('precipitation', '?'), '%s%%' % rain if rain is not None else 'n/a', d.get('wind_speed', '?')))
        if not days:
            out.append('  no daily data')
    return '\n'.join(out)


def cmd_weather():
    mode = sys.argv[3] if len(sys.argv) > 3 else 'now'
    if mode not in ('now', 'today', 'week'):
        sys.exit('usage: assistant_bridge.py weather <key> [now|today|week]')
    hdr = {'Authorization': 'Bearer ' + (os.environ.get('SUPERVISOR_TOKEN') or ''), 'Content-Type': 'application/json'}
    base = 'http://supervisor/core/api/'

    def get(path):
        return json.load(urllib.request.urlopen(urllib.request.Request(base + path, headers=hdr), timeout=20))

    def fc(kind):
        try:
            r = urllib.request.Request(base + 'services/weather/get_forecasts?return_response', headers=hdr,
                                       data=json.dumps({'entity_id': 'weather.forecast_home', 'type': kind}).encode())
            return json.load(urllib.request.urlopen(r, timeout=20))['service_response']['weather.forecast_home']['forecast']
        except Exception:
            return []
    try:
        state = get('states/weather.forecast_home')
    except Exception as e:
        sys.exit('weather not available: %s' % str(e)[:80])
    try:
        met = get('states/sensor.met_office_forecast').get('attributes', {})
    except Exception:
        met = {}
    import datetime
    print(weather_text(state, fc('daily') if mode == 'week' else [], fc('hourly') if mode == 'today' else [], met, mode,
                       datetime.datetime.now(datetime.timezone.utc).isoformat()))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == 'wait':
        return cmd_wait(key_arg(2))
    if cmd == 'send':
        key = key_arg(2)
        # 2 Dec 2026: a persona session once typed `send clara <person> "text"` and only the person word went out (the DMs showed just a name).
        # A lone person word in the text slot, followed by the real text, is dropped.
        if len(sys.argv) > 4 and sys.argv[3].lower() in PERSON_WORDS and not sys.argv[4].startswith('--'):
            del sys.argv[3]
        if len(sys.argv) < 4:
            sys.exit(__doc__)
        # HOLD: persona_sessions/HOLD_<key> lists text fragments (one per line) that must NOT be sent now (e.g. a message scheduled at the wrong time of day)
        try:
            held = [h.strip() for h in open(os.path.join(D, 'persona_sessions', 'HOLD_' + key)).read().splitlines() if h.strip()]
        except OSError:
            held = []
        if any(h in sys.argv[3] for h in held):
            print('held (not sent): this message is on the HOLD list'); return
        body = {'text': sys.argv[3]}
        if '--reply-to' in sys.argv:
            body['reply_to'] = sys.argv[sys.argv.index('--reply-to') + 1]
        b = get_behaviour(key)
        body['text'] = PL.cap_emoji(body['text'], b)
        if '--gif' in sys.argv:
            body['gif'] = sys.argv[sys.argv.index('--gif') + 1]
            if '--gif-asked' in sys.argv:   # the person asked for a GIF: the add-on skips the dice roll and gap (0.9.11)
                body['gif_asked'] = True
        # 4 Dec 2026 (owner, after two conflicting replies): say which event this draft is based on (the last one handed over by `wait`).
        # If a newer message from the person has arrived, the add-on holds the reply as stale (409) and nothing is sent.
        try:
            body['based_on'] = int(open(os.path.join(D, 'assistant_bridge_%s.cursor' % key)).read().strip())
        except (OSError, ValueError):
            pass
        if '--correction' in sys.argv:   # resend after a stale hold: your text must say plainly what it corrects
            body['stale_ok'] = True
        code, r = call('POST', '/persona/%s/reply' % key, body)
        if code == 409 and (r or {}).get('stale'):
            print('STALE, NOT SENT: %d newer message(s) from the person arrived while you were drafting. Run `assistant_bridge.py wait %s` to read them, then redraft one reply that covers everything (or, if the first answer already went out and is now wrong, resend with --correction and a text that says what you are correcting).' % (len((r or {}).get('newer') or []), key))
            return
        if '--gif' in sys.argv and code == 200:   # 5 Nov 2026: the add-on (0.9.9) picks, gates and sends the GIF
            print('gif: ' + str((r or {}).get('gif') or 'not handled (old add-on?)'))
        if code == 200 and r.get('sent'):
            n = complete_handed_over(key)
            if n:
                print('completion recorded for %d handed-over message(s)' % n)
        print('dry (not sent)' if code == 200 and r.get('dry') else 'sent' if code == 200 and r.get('sent') else 'failed %s' % code)
    elif cmd == 'setup':   # task #732: the persona's setup prompt comes from the add-on; the host runner passes owner/bridge/mailnote/voicenote
        opts = {a.split('=', 1)[0]: a.split('=', 1)[1] for a in sys.argv[3:] if '=' in a}
        code, r = call('GET', '/persona/%s/setup?%s' % (key_arg(2), urllib.parse.urlencode(opts)))
        if code != 200 or not isinstance(r, dict) or not r.get('text'):
            sys.exit(3)
        print(r['text'])
    elif cmd == 'lease':   # task #735: the persona runner takes the inbox lease; exit 9 = another runner holds it (stop)
        code, r = call('POST', '/persona/%s/lease' % key_arg(2), {'holder': sys.argv[3] if len(sys.argv) > 3 else '', 'ttl_s': int(sys.argv[4]) if len(sys.argv) > 4 else 90}, timeout=10)
        print('ok' if code == 200 else (r or {}).get('why', 'failed %s' % code))
        sys.exit(0 if code == 200 else 9 if code == 409 else 3)
    elif cmd == 'note':   # task #737 P1: this persona's own private chat note, kept in the add-on: note <key> read [head|tail|all] | append "text" | import <file> [replace]
        k, sub = key_arg(2), (sys.argv[3] if len(sys.argv) > 3 else 'read')
        if sub == 'read':
            code, r = call('GET', '/persona/%s/note?part=%s' % (k, sys.argv[4] if len(sys.argv) > 4 else 'all'))
            print((r or {}).get('text', '') if code == 200 else 'no note (%s)' % code)
        elif sub == 'append' and len(sys.argv) > 4:
            code, r = call('POST', '/persona/%s/note' % k, {'text': sys.argv[4]})
            print('saved' if code == 200 else (r or {}).get('why', 'failed %s' % code))
        elif sub == 'import' and len(sys.argv) > 4:
            code, r = call('POST', '/persona/%s/note/import' % k, {'text': open(sys.argv[4]).read(), 'replace': 'replace' in sys.argv[5:]}, timeout=60)
            print('imported %s chars' % (r or {}).get('chars') if code == 200 else (r or {}).get('why', 'failed %s' % code))
        else:
            sys.exit(__doc__)
    elif cmd == 'behaviour':
        b = get_behaviour(key_arg(2))
        print(PL.prompt_text(b) if b else 'no behaviour data (carry on as before)')
    elif cmd == 'asked':
        if len(sys.argv) < 4:
            sys.exit(__doc__)
        print('noted' if PL.mark_asked(key_arg(2), sys.argv[3]) else 'unknown setting')
    elif cmd == 'levels':
        print(PL.run_command('levels ' + key_arg(2), True))
    elif cmd == 'setlevel':
        print(PL.run_command('set %s %s' % (key_arg(2), ' '.join(sys.argv[3:5])), True) or 'usage: setlevel <key> <setting> <0-10>')
    elif cmd == 'diary':   # 6 Dec 2026 (task 566, owner OK all assistants): diary <key> add|mark|read [--flags]
        key = key_arg(2)
        sub = sys.argv[3] if len(sys.argv) > 3 else ''
        def opt(name):
            return sys.argv[sys.argv.index(name) + 1] if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) else None
        body = {'op': sub}
        if '--private' in sys.argv: body['private'] = True
        if '--history' in sys.argv: body['history'] = True
        for f in ('kind', 'topic', 'related', 'date', 'time', 'replaces', 'id', 'status', 'reason', 'from', 'to'):
            if opt('--' + f): body[f] = opt('--' + f)
        if sub == 'add':
            if len(sys.argv) < 5 or sys.argv[4].startswith('--'):
                sys.exit('usage: diary <key> add "text" [--kind event|todo|note|fact] [--topic name] [--related note/path,note/path] [--date YYYY-MM-DD] [--time HH:MM] [--replaces ID] [--private]')
            body['text'] = sys.argv[4]
        elif sub not in ('mark', 'read'):
            sys.exit('usage: diary <key> add|mark|read ... (see persona instructions)')
        code, r = call('POST', '/persona/%s/diary' % key, body)
        print(json.dumps(r, ensure_ascii=False, indent=1) if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why') or r))
    elif cmd == 'typing':
        code, r = call('POST', '/persona/%s/typing' % key_arg(2), {'msg_id': sys.argv[3]} if len(sys.argv) > 3 else {})
        print('ok' if code == 200 else 'failed %s' % code)
    elif cmd == 'ask':
        key = key_arg(2)
        if len(sys.argv) < 4:
            sys.exit(__doc__)
        ask_body = {'text': sys.argv[3]}
        if '--buttons' in sys.argv:   # Yes / No / Not sure buttons instead of reactions (ih_assistant 0.33.0+; older versions ignore it)
            ask_body['buttons'] = True
        code, r = call('POST', '/persona/%s/ask' % key, ask_body)
        print('dry (not sent)' if code == 200 and r.get('dry') else 'asked msg %s' % r.get('msg_id') if code == 200 else 'failed %s' % code)
    elif cmd == 'seed':
        key = key_arg(2)
        if len(sys.argv) < 4:
            sys.exit(__doc__)
        code, r = call('POST', '/persona/%s/profile' % key, json.load(open(sys.argv[3])))
        print('seeded' if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why')), *(['ignored: ' + ','.join(r['ignored'])] if code == 200 and r.get('ignored') else []))
    elif cmd == 'rename':
        import base64
        key = key_arg(2)
        body = {}
        args = sys.argv[3:]
        if args and not args[0].startswith('--'):
            body['username'] = args[0]
        if '--nick' in args:
            body['nickname'] = args[args.index('--nick') + 1]
        if '--avatar' in args:
            body['avatar'] = base64.b64encode(open(args[args.index('--avatar') + 1], 'rb').read()).decode()
        if not body:
            sys.exit(__doc__)
        code, r = call('POST', '/persona/%s/identity' % key, body, timeout=60)
        print('dry (not changed)' if code == 200 and r.get('dry') else 'changed: ' + ', '.join(r.get('changed', [])) if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why')))
    elif cmd == 'agree':
        key, rest = key_arg(2), sys.argv[3:]
        tm = next((x for x in rest if re.fullmatch(r'\d{1,2}:\d{2}', x)), None)
        if not tm or len(rest) > 2:
            sys.exit(__doc__)
        d = next((x for x in rest if x != tm), 'today')
        code, r = call('POST', '/persona/%s/agree' % key, {'date': d, 'time': '%02d:%s' % (int(tm.split(':')[0]), tm.split(':')[1])})
        print('saved %s %s' % (r['date'], r['time']) if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why')))
    elif cmd == 'unagree':
        key, rest = key_arg(2), sys.argv[3:]
        if not rest or not re.fullmatch(r'\d{1,2}:\d{2}', rest[0]):
            sys.exit(__doc__)
        code, r = call('POST', '/persona/%s/agree/remove' % key, {'date': rest[1] if len(rest) > 1 else 'today', 'time': '%02d:%s' % (int(rest[0].split(':')[0]), rest[0].split(':')[1])})
        print('removed %s' % r['removed'] if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why')))
    elif cmd == 'weather':
        key = key_arg(2)
        arg = sys.argv[3] if len(sys.argv) > 3 else ''
        days = {'now': 1, 'today': 1, 'week': 7}.get(arg) or (int(arg) if arg.isdigit() else 3)
        code, r = call('GET', '/persona/%s/weather?days=%d' % (key, max(1, min(7, days))), timeout=15)
        if code != 200:
            print('failed %s: %s' % (code, (r or {}).get('why')))
        else:
            print(json.dumps(r['summary'], indent=1) if r.get('ok') else r.get('text'))
    elif cmd == 'data':
        key = key_arg(2)
        if len(sys.argv) == 3:
            code, r = call('GET', '/persona/%s/data' % key, timeout=15)
            if code != 200 or not r.get('ok'):
                print('failed %s: %s' % (code, (r or {}).get('text') or (r or {}).get('why')))
            else:
                for t in r['topics']:
                    print('%s: %s%s' % (t['topic'], t['how'] or 'no parameters needed', ' | ' + t['about'] if t['about'] else ''))
            return
        args = [a for a in sys.argv[4:] if a != '--json']
        raw_json = '--json' in sys.argv[4:]
        if not re.fullmatch(r'[a-z0-9_-]{1,32}(/[A-Za-z0-9_.-]{1,32}){0,2}', sys.argv[3]):
            sys.exit('usage: assistant_bridge.py data <key> <topic> [name=value ...] [--json]   e.g. data clara flight_schedule flight=BA2037 date=2026-12-20')
        pairs = [tuple(a.split('=', 1)) for a in args if re.fullmatch(r'[a-z_]{1,24}=[^&#=\x00-\x1f]{1,100}', a)]
        q = urllib.parse.urlencode(pairs + ([] if raw_json else [('format', 'text')]))
        code, r = call('GET', '/persona/%s/data/%s%s' % (key, sys.argv[3], '?' + q if q else ''), timeout=15)
        if code != 200:
            print('failed %s: %s' % (code, (r or {}).get('text') or (r or {}).get('why')))
        elif not r.get('ok'):
            print(r.get('text'))
        else:
            print(json.dumps(r['data'], indent=1) if raw_json else r['text'])
    elif cmd == 'whereis':
        key = key_arg(2)
        who = sys.argv[3] if len(sys.argv) > 3 else ''
        code, r = call('GET', '/persona/%s/whereis%s' % (key, '?person=' + who if who else ''), timeout=30)
        if code != 200:
            print('failed %s: %s' % (code, (r or {}).get('why') or (r or {}).get('text')))
        elif not r.get('ok'):
            print(r.get('text'))
        else:
            d = r['where']
            for p in ([d] if 'person' in d else list((d.get('people') or {}).values())):
                print('%s: %s | room %s | confidence %s | %ss old | %s' % (p.get('person'), 'home' if p.get('home') else 'away' if p.get('home') is False else 'cannot tell', p.get('room') or 'unknown', p.get('confidence'), p.get('age_s'), p.get('text')))
            print(r['note'])
    elif cmd == 'where':
        key = key_arg(2)
        code, r = call('GET', '/persona/%s/where' % key, timeout=60)
        if code != 200:
            print('failed %s: %s' % (code, (r or {}).get('why')))
        else:
            y = r['you']
            if not y.get('known'):
                print('you: location unknown (no usable signal)')
            else:
                print('you: %s via %s%s%s%s' % ('HOME' if y['home'] else 'AWAY', y['source'], ' at ' + y['place'] if y.get('place') else '', ', %s km from home' % y['distance_km'] if y.get('distance_km') is not None else '', ' | ' + y['conflict'] if y.get('conflict') else ''))
            print('household: ' + ', '.join('%s %s' % (h['who'], 'home' if h['home'] else 'away' if h['home'] is False else '?') for h in r['household']))
            for e in r['calendar_now']:
                print('calendar now: %s %s%s' % (e['start'][11:16], e['summary'], ' @ ' + e['location'] if e['location'] else ''))
            print(r['note'])
    elif cmd == 'calendar':
        key = key_arg(2)
        days = sys.argv[3] if len(sys.argv) > 3 else '14'
        path = '/persona/%s/calendar?days=%s' % (key, urllib.parse.quote(days)) + ('&start=' + sys.argv[4] if len(sys.argv) > 4 else '')
        code, r = call('GET', path, timeout=60)
        if code != 200:
            print('failed %s: %s' % (code, (r or {}).get('why')))
        else:
            print('calendar from %s for %s days; you may add events to: %s' % (r['from'], r['days'], ', '.join(r['writable']) or 'none (read only)'))
            for e in r['events']:
                print('%s -> %s | %s%s | %s | uid %s%s' % (e['start'][:16].replace('T', ' '), e['end'][:16].replace('T', ' '), e['summary'], ' (all day)' if e['all_day'] else '', e['calendar'].replace('calendar.', ''), e.get('uid', ''), ' | RECURRING (cannot change here)' if e.get('recurring') else ''))
            if r.get('unreadable'):
                print('could not read:', ', '.join(r['unreadable']))
            if r.get('truncated'):
                print('(more events than shown: ask for fewer days)')
    elif cmd == 'calendar-add':
        key = key_arg(2)
        if len(sys.argv) < 6:
            sys.exit(__doc__)
        body = {'calendar': sys.argv[3], 'summary': sys.argv[4], 'start': sys.argv[5]}
        if len(sys.argv) > 6:
            body['end'] = sys.argv[6]
        code, r = call('POST', '/persona/%s/calendar/add' % key, body, timeout=60)
        print(('dry (not added)' if r.get('dry') else 'added to %s at %s' % (r.get('calendar'), r.get('start'))) if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why')))
    elif cmd == 'usage-texts':
        print_usage_texts(*call('GET', '/persona/%s/usage_texts' % key_arg(2)))
    elif cmd == 'set-usage-texts':
        key = key_arg(2)
        if len(sys.argv) != 4:
            sys.exit(__doc__)
        raw = sys.stdin.read() if sys.argv[3] == '-' else open(sys.argv[3]).read()
        print_usage_texts(*call('POST', '/persona/%s/usage_texts' % key, parse_usage_texts(raw)))
    elif cmd == 'remind':
        key = key_arg(2)
        if len(sys.argv) < 5:
            sys.exit(__doc__)
        if sys.argv[3] == '--when-home':
            body = parse_when_home(sys.argv[4:])
        else:
            body = {'when': sys.argv[3], 'text': sys.argv[4]}
            if len(sys.argv) > 5:
                body['repeat'] = sys.argv[5]
        code, r = call('POST', '/persona/%s/remind' % key, body)
        print('reminder saved: id %s, due %s' % (r.get('id'), r.get('due')) if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why')))
    elif cmd == 'reminders':
        code, r = call('GET', '/persona/%s/reminders' % key_arg(2))
        if code != 200:
            print('failed %s: %s' % (code, (r or {}).get('why')))
        else:
            for x in r['reminders']:
                when = x['due'].replace('T', ' ') if x.get('due') else 'when %s gets home' % (x.get('person') or 'the person')
                if not x.get('due') and not x.get('expires_at'):
                    when += ' (until it fires)'
                print('%s | %s | %s | id %s' % (when, x['repeat'], x['text'], x['id']))
            if not r['reminders']:
                print('no pending reminders')
    elif cmd == 'unremind':
        key = key_arg(2)
        if len(sys.argv) < 4:
            sys.exit(__doc__)
        code, r = call('POST', '/persona/%s/remind/cancel' % key, {'id': sys.argv[3]})
        print('cancelled' if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why')))
    elif cmd in ('calendar-edit', 'calendar-delete'):
        key = key_arg(2)
        need = 7 if cmd == 'calendar-edit' else 6
        if len(sys.argv) < need:
            sys.exit(__doc__)
        body = {'calendar': sys.argv[3], 'uid': sys.argv[4], 'summary_was': sys.argv[5]}
        for kv in sys.argv[6:] if cmd == 'calendar-edit' else []:
            f, _, v = kv.partition('=')
            if f in ('summary', 'start', 'end', 'location', 'description'):
                body[f] = v
        code, r = call('POST', '/persona/%s/calendar/%s' % (key, 'edit' if cmd == 'calendar-edit' else 'delete'), body, timeout=60)
        if code == 200:
            print('dry (not changed)' if r.get('dry') else ('changed: ' + ','.join(r.get('fields', []))) if cmd == 'calendar-edit' else 'deleted')
        else:
            print('failed %s: %s%s' % (code, (r or {}).get('why'), ' (current title: %s)' % r['current'] if r and r.get('current') else ''))
    elif cmd == 'files':
        key = key_arg(2)
        if len(sys.argv) < 4 or not sys.argv[3].isdigit():
            sys.exit(__doc__)
        for p in fetch_files(key, sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4].isdigit() else 1):
            print('file:', p)
    elif cmd == 'plan':
        code, r = call('GET', '/persona/%s/plan' % key_arg(2))
        if code != 200:
            print('failed %s' % code)
        else:
            print('planner %s | today %s:' % ('ON' if r['enabled'] else 'OFF', r['date']), ', '.join('%s %s %s' % (x['time'], x['kind'], x['status']) for x in r['slots'] or []) or 'no plan yet')
            print('agreed:', ', '.join('%s %s' % (a['date'], a['time']) for a in r['agreed']) or 'none')
    elif cmd == 'tell':
        frm, to = key_arg(2), key_arg(3)
        if len(sys.argv) < 5:
            sys.exit(__doc__)
        code, r = call('POST', '/persona/%s/tell/%s' % (frm, to), {'text': sys.argv[4]})
        print('told' if code == 200 else 'failed %s: %s' % (code, (r or {}).get('why')))
    elif cmd == 'handoff-done':   # assistant_bridge.py handoff-done <key> "the request" "how it was resolved": closes the matching open handoff task (19 Nov 2026, owner)
        key = key_arg(2)
        if len(sys.argv) < 5: sys.exit(__doc__)
        try:
            sys.path.insert(0, D); sys.path.insert(0, os.path.join(os.path.dirname(D), 'work_queue'))
            import handoff_results, tasks_api
            r = handoff_results.resolve_task(tasks_api, key, sys.argv[3], sys.argv[4])
        except Exception as e:
            r = None; print('could not check tasks: %s' % str(e)[:100])
        print('task #%d %s' % r if r else 'no matching open task')
    elif cmd == 'weather':
        key_arg(2); cmd_weather()
    elif cmd in ('handoff', 'shop-add'):
        key = key_arg(2)
        items = [re.sub(r'\s+', ' ', a).strip() for a in sys.argv[3:] if a.strip()]
        if not items:
            sys.exit(__doc__)
        import datetime
        today = datetime.date.today().isoformat()
        alog = os.path.join(D, 'persona_actions.log')   # who, when, kind, text (shopping items and one-line requests only; git-ignored)
        used = 0
        if os.path.exists(alog):
            used = sum(1 for l in open(alog) if l.startswith(today) and (' %s %s ' % (key, cmd)) in l)
        limit = 40   # shopping: 40 a day. Handoffs have NO daily cap (owner 10 Dec 2026), only a rate limit below.
        if cmd == 'handoff':
            now = datetime.datetime.now()
            recent = 0
            if os.path.exists(alog):
                for l in open(alog):
                    parts = l.split(' ', 4)
                    if len(parts) > 3 and parts[0] == today and parts[1] == key and parts[2] == 'handoff':
                        try:
                            at = datetime.datetime.strptime(today + ' ' + parts[3], '%Y-%m-%d %H:%M')
                        except ValueError:
                            continue
                        if 0 <= (now - at).total_seconds() < 600:
                            recent += 1
            if recent >= 6:
                sys.exit('slow down: max 6 handoffs per 10 minutes, try again in a few minutes')
        if cmd == 'handoff':
            items = items[:1]
            if len(items[0]) > 300:
                sys.exit('too long: max 300 characters')
        else:
            if len(items) > 15:
                sys.exit('too many items: max 15 per call')
            if any(len(i) > 80 for i in items):
                sys.exit('item too long: max 80 characters')
        if cmd != 'handoff' and used + len(items) > limit:
            sys.exit('daily limit reached (%d)' % limit)
        if cmd == 'handoff':
            with open(os.path.join(D, 'persona_handoff.txt'), 'a') as f:
                f.write('%s %s: %s\n' % (today, key, items[0]))
            try:   # 24 Nov 2026: the hand-over goes to the Claude inbox directly (the doorbell rings the session); the file above stays as a log
                sys.path.insert(0, os.path.join(os.path.dirname(D), 'claude_inbox')); import inbox_client
                inbox_client.deliver('handoff', 'persona_handoff', '%s %s: %s' % (today, key, items[0]))
            except Exception:
                pass
            # 7 Nov nudge in #claude removed 27 Nov 2026 (Owner): the answer goes back to the persona, not #claude
            try:   # 8 Nov 2026 (owner chose option A): the handoff also becomes a work-queue item whose result comes back to the persona (brain projects/ih-claude-inbox/plan)
                sys.path.insert(0, D); import handoff_results
                hq = handoff_results.enqueue(key, items[0])
            except Exception:
                hq = None
            print('handed over' + (' (queued %s: the result comes back to you on your next message)' % hq if hq else ''))
        else:
            tok = os.environ.get('SUPERVISOR_TOKEN') or ''
            hdr = {'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'}
            api = 'http://supervisor/core/api/services/todo/'
            r = urllib.request.Request(api + 'get_items?return_response', data=json.dumps({'entity_id': 'todo.shopping_list', 'status': 'needs_action'}).encode(), headers=hdr)
            have = {i['summary'].strip().lower() for i in json.load(urllib.request.urlopen(r, timeout=20))['service_response']['todo.shopping_list']['items']}
            added, skipped = [], []
            for it in items:
                if it.lower() in have:
                    skipped.append(it); continue
                r = urllib.request.Request(api + 'add_item', data=json.dumps({'entity_id': 'todo.shopping_list', 'item': it}).encode(), headers=hdr)
                urllib.request.urlopen(r, timeout=20); added.append(it); have.add(it.lower())
            print('added: %s | already on the list: %s' % (', '.join(added) or 'none', ', '.join(skipped) or 'none'))
            items = added
        with open(alog, 'a') as f:
            for it in items:
                f.write('%s %s %s %s | %s\n' % (today, key, cmd, datetime.datetime.now().strftime('%H:%M'), it))
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()

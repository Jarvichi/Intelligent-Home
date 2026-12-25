
"""Orchestrator: reads feeds, decides messages, respects quiet hours, and emits HA events."""
import datetime, json, os, random, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

TEMPLATES = {
    "congrats": [
        "Nice work on {game}! {events_summary} 🏆",
        "Awesome progress in {game}! {events_summary}.",
        "Smashed it in {game}! {events_summary} 🎉"
    ],
    "ask": [
        "How are you finding {game}? Saw you bagged {events_summary}!",
        "Making moves in {game}! {events_summary}. Enjoying it?"
    ]
}

SESSION_TEMPLATES = [
    "Good session on {game}: {events_summary}. How was it?",
    "{events_summary}, nice long one. Enjoying {game}?",
]

PLAYFUL = [
    "Spotted you on {game}. {events_summary}. Go on then, how did it go?",
    "Right, {game}: {events_summary}. Not bad. Enjoying it?",
    "{game} again, eh? {events_summary}. Tell me about it.",
]


FRESH_MIN = 90   # reports older than this get an age phrase


def _dt(t):
    try:
        return datetime.datetime.fromisoformat(t)
    except Exception:
        return None


def _parse_time(t_str):
    h, m = map(int, t_str.split(":"))
    return datetime.time(h, m)

def _is_quiet(now_dt, q_start_str, q_end_str):
    qs = _parse_time(q_start_str)
    qe = _parse_time(q_end_str)
    t = now_dt.time()
    if qs <= qe:
        return qs <= t <= qe
    return t >= qs or t <= qe

def _when_phrase(event_dt, now_dt):
    """Plain phrase for how long ago an event was ('' when it is recent)."""
    age = (now_dt - event_dt).total_seconds() / 60.0
    if age < FRESH_MIN:
        return ""
    h = event_dt.hour
    if h >= 21 or h < 5:
        return "last night"
    if event_dt.date() < now_dt.date():
        return "yesterday"
    if h >= 17:
        return "earlier this evening"
    if h >= 12:
        return "this afternoon"
    return "earlier today"


def _session_cutoff_ok(now_dt, q_start_str, cutoff_str):
    """True when now is inside quiet hours but still before the late cut-off for finished sessions."""
    try:
        qs, co = _parse_time(q_start_str), _parse_time(cutoff_str)
    except Exception:
        return False
    return qs < co and qs <= now_dt.time() < co


def _flat(v):
    return v if isinstance(v, (int, float, bool)) else str(v if v is not None else "")[:300]


HOLD_FOR_NAME_MIN = 10


def _names_enabled(opts, player):
    return bool(player.get("psn_online_id")) and "psn_trophy_names" in (opts.get("providers_enabled") or [])


def _awaiting_name(opts, player, events, now_dt):
    """True while a plain trophy event is younger than HOLD_FOR_NAME_MIN and its name may still arrive."""
    if not _names_enabled(opts, player):
        return False
    for e in events:
        if e.get("kind") != "trophy":
            continue
        t = _dt(e.get("time"))
        if t is None:
            continue
        try:
            if now_dt - t < datetime.timedelta(minutes=HOLD_FOR_NAME_MIN):
                return True
        except TypeError:
            continue
    return False


def send_event(ctx, url, token, persona, payload):
    """POST one event to the persona's inbox in ih_assistant. -> True on success. Never raises; logs only the error type."""
    req = urllib.request.Request(url.rstrip("/") + "/persona/" + urllib.parse.quote(str(persona), safe="") + "/event", data=json.dumps(payload).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with ctx.open(req, timeout=10) as r:
            return 200 <= getattr(r, "status", 200) < 300
    except Exception as ex:
        ctx.log("assistant event failed (%s), using the outbox" % type(ex).__name__)
        return False


def run(ctx, now=None):
    opts = ctx.opts
    try:
        now_dt = now or datetime.datetime.now(ZoneInfo(opts.get("timezone") or "Europe/London"))
    except Exception:
        now_dt = now or datetime.datetime.now().astimezone()
    now_iso = now_dt.isoformat(timespec="seconds")
    
    q_start = opts.get("quiet_start", "22:00")
    q_end = opts.get("quiet_end", "08:00")
    in_quiet = _is_quiet(now_dt, q_start, q_end)

    data_dir = ctx.data_dir
    feeds_dir = os.path.join(data_dir, "feeds")
    msg_log_path = os.path.join(data_dir, "messages.jsonl")

    sent_messages = []
    if os.path.exists(msg_log_path):
        with open(msg_log_path, "r") as f:
            for line in f:
                if line.strip():
                    try:
                        sent_messages.append(json.loads(line))
                    except Exception:
                        pass

    for p in opts.get("players", []):
        pkey = p["key"]
        speaker = p.get("speaker", "bot")
        
        player_msgs = [m for m in sent_messages if m["player"] == pkey and m.get("sent") and not m.get("dry")]
        today_str = now_dt.strftime("%Y-%m-%d")
        msgs_today = [m for m in player_msgs if m["time"].startswith(today_str)]
        
        last_time = None
        if player_msgs:
            try:
                last_time = datetime.datetime.fromisoformat(player_msgs[-1]["time"])
            except Exception:
                pass

        # Load all provider feeds for this player
        events_to_process = []
        is_playing = False
        
        if os.path.exists(feeds_dir):
            for fn in os.listdir(feeds_dir):
                if fn.endswith(f"_{pkey}.json"):
                    try:
                        with open(os.path.join(feeds_dir, fn), "r") as f:
                            fdata = json.load(f)
                            if fdata.get("current", {}).get("now_playing"):
                                is_playing = True
                            events_to_process.extend(fdata.get("events", []))
                    except Exception:
                        pass

        # Named trophy events replace aggregate sensor events for the same
        # tier/game, preventing duplicate announcements when PSN details exist.
        named = [e for e in events_to_process if e.get("kind") == "trophy_named"]
        if named:
            def is_replaced(e):
                if e.get("kind") != "trophy":
                    return False
                try:
                    t = datetime.datetime.fromisoformat(e.get("time", ""))
                    return any(n.get("tier") == e.get("tier") and n.get("game") == e.get("game")
                               and abs((t - datetime.datetime.fromisoformat(n.get("time", ""))).total_seconds()) <= 300
                               for n in named)
                except (TypeError, ValueError):
                    return False
            events_to_process = [e for e in events_to_process if not is_replaced(e)]

        # Filter out events already sent
        handled = [_dt(m["event_time"]) for m in sent_messages if m["player"] == pkey and m.get("event_time")]
        handled_upto = max([h for h in handled if h] or [None])   # dry runs count as handled too (no log spam)
        unhandled = [e for e in events_to_process if _dt(e.get("time")) and (handled_upto is None or _dt(e["time"]) > handled_upto)]

        # Drop events older than 12 hours
        cutoff = now_dt - datetime.timedelta(hours=12)
        valid_events = []
        for e in unhandled:
            try:
                etime = datetime.datetime.fromisoformat(e["time"])
                if etime >= cutoff:
                    valid_events.append(e)
            except Exception:
                pass

        if not valid_events:
            continue

        # The plain sensor event arrives before the trophy name is looked up.
        # Hold it up to HOLD_FOR_NAME_MIN minutes so the message can carry the name.
        if _awaiting_name(opts, p, valid_events, now_dt):
            continue

        has_big = any(e.get("big") for e in valid_events)
        has_session = any(e.get("kind") == "session" for e in valid_events)   # a finished 20+ min session always gets its after-game message
        in_quiet = _is_quiet(now_dt, p.get("quiet_start") or q_start, p.get("quiet_end") or q_end)   # per-player override

        # Check constraints
        only_sessions = all(e.get("kind") == "session" for e in valid_events)
        if in_quiet and not (only_sessions and _session_cutoff_ok(
                now_dt, p.get("quiet_start") or q_start, opts.get("session_cutoff", "23:00"))):
            continue

        if is_playing and not has_big:
            continue

        if len(msgs_today) >= int(p.get("max_per_day", 1)) + (1 if (has_big or has_session) else 0):
            continue

        if last_time and (now_dt - last_time) < datetime.timedelta(hours=3):
            continue

        # Form message
        game = valid_events[-1].get("game") or "your game"
        summaries = [e.get("text", "") for e in valid_events]
        summary_str = ", ".join(summaries)

        rnd = random.Random(f"{pkey}_{valid_events[0]['time']}")
        kind = rnd.choice(["congrats", "ask"])
        if all(e.get("kind") == "session" for e in valid_events):   # play time only, no trophies: do not congratulate on a trophy
            tmpl = rnd.choice(SESSION_TEMPLATES)
        else:
            tmpl = rnd.choice(PLAYFUL if p.get("voice") == "playful" else TEMPLATES[kind])
        msg_text = tmpl.format(game=game, events_summary=summary_str)
        if all(e.get("kind") == "achievements_left" for e in valid_events):   # complete line already ("3 achievements left: ...")
            msg_text = valid_events[-1].get("text") or msg_text
        if all(e.get("kind") == "steam_update" for e in valid_events):   # news, not play: no congratulations
            msg_text = " ".join(e.get("text", "") for e in valid_events)
        last_ev_dt = _dt(valid_events[-1]["time"])
        age_min, when = None, ""
        try:
            age_min = int((now_dt - last_ev_dt).total_seconds() // 60)
            when = _when_phrase(last_ev_dt, now_dt)
        except Exception:
            pass
        if when:
            msg_text = "(%s) %s" % (when, msg_text)

        msg_payload = {
            "player": pkey,
            "speaker": speaker,
            "kind": kind,
            "text": msg_text
        }

        sent_ok = False
        if ctx.dry:
            ctx.log(f"[DRY] would fire ih_games_message: {msg_payload}")
            sent_ok = True
        else:
            try:
                ctx.ha("events/ih_games_message", msg_payload)
                sent_ok = True
            except Exception as ex:
                ctx.log(f"Failed to fire event: {ex}")

        log_entry = {
            "time": now_iso,
            "player": pkey,
            "kind": kind,
            "text": msg_text,
            "sent": sent_ok and not ctx.dry,
            "dry": bool(ctx.dry),
            "event_time": valid_events[-1]["time"]
        }

        with open(msg_log_path, "a") as f:
            f.write(json.dumps(log_entry) + "\n")
        a_url = str(opts.get("assistant_url") or "").strip()
        via_event = False
        if a_url and sent_ok and ctx.dry:
            ctx.log("[DRY] would send event to persona %s" % speaker)
        elif a_url and sent_ok:
            facts = {"player": pkey, "kind": kind, "game": game, "events": len(valid_events), "big": has_big,
                     "summary": summary_str, "sessions": sum(1 for e in valid_events if e.get("kind") == "session"), "event_time": valid_events[-1]["time"]}
            if age_min is not None:
                facts["age_minutes"] = max(age_min, 0)
                facts["when"] = when or "just now"
            names = [str(e.get("achievement")) for e in valid_events if e.get("kind") == "trophy_named" and e.get("achievement")]
            if names:
                facts["trophies"] = "; ".join(names)
            payload = {"type": "game_session", "source": "ih_games", "facts": {k: _flat(v) for k, v in facts.items()}, "suggested_text": msg_text[:1000]}
            via_event = send_event(ctx, a_url, str(opts.get("assistant_token") or ""), speaker, payload)
        if sent_ok and not ctx.dry and not via_event:   # outbox: a sender on the host collects these (GET /outbox, POST /ack) and delivers them
            with open(os.path.join(data_dir, "outbox.jsonl"), "a") as f:
                f.write(json.dumps(dict(msg_payload, id=f"{pkey}-{valid_events[-1]['time']}", time=now_iso)) + "\n")



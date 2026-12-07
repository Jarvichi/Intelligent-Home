"""Hearth's Picard welcome (task: Andrew 7 Dec 2026): a short personal line instead of a random canned one.
Facts about the moment (weather, the fire, who else is home, time of day, an upcoming calendar event) go to a model through the ih_ai_layer add-on with a
skeleton prompt; the model plays Captain Picard and writes ONE or two spoken sentences. If the model is off, slow or answers badly, the canned lines are used.
Everything outside is injectable (opener, clock) so the tests never touch the network. Nothing here logs prompt or answer text."""
import datetime
import json
import re
import urllib.request

ENTITY = re.compile(r'^[a-z_]+\.[a-z0-9_]+$')
# "Make it so" and "Engage" are NOT canned lines on their own. The model may use them only in context, as the captain's approval of something the line has just said
# (the fire is lit, the kettle is ready); never as the greeting itself (Andrew 7 Dec 2026).
DEFAULT_LINES = [
    'Welcome home, {name}. The bridge has been awaiting your return.',
    'Ah, {name}. Welcome aboard. Tea, Earl Grey, hot, is the only reasonable response to a day like this.',
    'Welcome home, {name}. O brave new world, that has such people in it.',
    'Ah, {name}. Be not afeard. The house is full of noises, and all of them are friendly.',
    '{name}, you are home. Our revels now are ended. The kettle, however, is only beginning.',
    'Welcome, {name}. We are such stuff as dreams are made on, and tonight, the sofa is waiting.',
]
ORDER = re.compile(r"(?i)\b(make it so|engage)\b")
FORBIDDEN = re.compile(r"(?i)https?://|www\.|[\[\]{}*_#`<>]|\(\s*(?:pause|smiles|laughs)")
SECRET_RE = re.compile(r'(?i)(\b(?:\d{1,3}\.){3}\d{1,3}\b|\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b|\b[A-Za-z0-9_\-]{32,}\b)')


def _ent(v):
    return v.strip() if isinstance(v, str) and ENTITY.match(v.strip()) else ''


def _pairs(v):
    out = []
    for x in (v or []) if isinstance(v, list) else []:
        if isinstance(x, str) and '=' in x:
            e, n = (t.strip() for t in x.split('=', 1))
            if ENTITY.match(e) and n:
                out.append((e, n[:40]))
    return out


def _num(v, lo, hi, d):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return d


def parse(pc):
    """The extra `hearth.picard` settings -> clean values (all optional; defaults keep today's behaviour except the delay)."""
    pc = pc if isinstance(pc, dict) else {}
    return {
        'delay_s': _num(pc.get('delay_s'), 0, 300, 30),
        'ai_enabled': pc.get('ai_enabled') is True,
        'ai_model': re.sub(r'[^A-Za-z0-9._:/-]', '', str(pc.get('ai_model') or ''))[:60],
        'ai_max_chars': _num(pc.get('ai_max_chars'), 60, 400, 260),
        'weather_entity': _ent(pc.get('weather_entity')),
        'outdoor_temp_entity': _ent(pc.get('outdoor_temp_entity')),
        'fire_entities': _pairs(pc.get('fire_entities')),      # 'input_boolean.snug_fire_lit=the snug'
        'others_home': _pairs(pc.get('others_home')),          # 'switch.andrew_home=Andrew' (the person arriving is not listed)
        'calendar_entity': _ent(pc.get('calendar_entity')),    # opt-in: the title of the next event goes to the AI provider
        'calendar_hours': _num(pc.get('calendar_hours'), 1, 72, 12),
    }


def _part_of_day(h):
    return 'morning' if 5 <= h < 12 else 'afternoon' if 12 <= h < 17 else 'evening' if 17 <= h < 22 else 'late at night'


def gather_facts(hearth, name):
    """-> list of short plain-English facts. Never raises; anything unreadable is simply left out."""
    p, facts = hearth.cfg['picard'], []
    n = hearth.now()
    facts.append('It is %s, %s.' % (_part_of_day(n.hour), n.strftime('%A')))
    try:
        if p['weather_entity']:
            st = hearth._st(p['weather_entity'])
            cond, t = st.get('state'), (st.get('attributes') or {}).get('temperature')
            if cond and cond not in ('unknown', 'unavailable'):
                facts.append('The weather outside: %s%s.' % (str(cond).replace('-', ' '), ', %s degrees' % round(float(t)) if t is not None else ''))
        elif p['outdoor_temp_entity']:
            t = float(hearth._state(p['outdoor_temp_entity']))
            facts.append('It is %d degrees outside.' % round(t))
    except (TypeError, ValueError):
        pass
    for ent, where in p['fire_entities']:
        if hearth._on(ent):
            facts.append('The fire is lit in %s.' % where)
    home = [nm for ent, nm in p['others_home'] if hearth._on(ent)]
    if home:
        facts.append('%s %s already at home.' % (', '.join(home[:3]), 'is' if len(home) == 1 else 'are'))
    elif p['others_home']:
        facts.append('Nobody else is home.')
    if p['calendar_entity']:
        try:
            soon = n + datetime.timedelta(hours=p['calendar_hours'])
            evs = hearth.ha.calendar_events(p['calendar_entity'], n, soon) or []
            for ev in sorted(evs, key=lambda e: str(e.get('start') if not isinstance(e.get('start'), dict) else e['start'].get('dateTime') or e['start'].get('date'))):
                title = ' '.join(str(ev.get('summary') or '').split())[:60]
                if title:
                    facts.append('%s has this coming up: %s.' % (name, title))
                    break
        except Exception:
            pass
    return [SECRET_RE.sub('', f) for f in facts]


def build_prompt(name, facts, max_chars):
    return ('You are Captain Jean-Luc Picard, performed as Patrick Stewart would perform him, welcoming %(name)s home through the house speakers. '
            'Write ONE or TWO spoken sentences, at most %(n)d characters in total. Weave in one or two of the facts below naturally, with warmth and a dry wit; '
            'a touch of Shakespeare is welcome. Do not list the facts, do not invent others, no stage directions, no quotation marks, no emoji, no markdown. '
            'Use "Make it so" or "Engage" ONLY when it makes sense in context: as the captain approving something your line has just said (for example the fire is lit '
            'and the kettle is on, so make it so). Never use them as the greeting or as a stand-alone line, and most welcomes should not use them at all. '
            'Reply with the spoken line only.\nFacts:\n%(facts)s\n'
            % {'name': name, 'n': max_chars, 'facts': '\n'.join('- ' + f for f in facts)})


def clean_line(text, max_chars):
    """-> the line, or '' if it is unusable (too long, empty, has links/markup, or opens with Make it so / Engage)."""
    t = ' '.join(str(text or '').replace('"', '').replace('“', '').replace('”', '').split())
    if not t or len(t) > max_chars or FORBIDDEN.search(t):
        return ''
    m = ORDER.search(t)
    if m and not t[:m.start()].strip(' .,;:!-'):
        return ''  # the order may not open the line or be the whole line: it has to answer something said first
    if m and len(ORDER.findall(t)) > 1:
        return ''
    return t


def make_ai_client(url, token, opener=None, timeout=25):
    """-> callable(prompt, model) -> answer text or ''. Talks to ih_ai_layer POST /request. Never raises, never logs text."""
    base = str(url or '').strip().rstrip('/')

    def ask(prompt, model=''):
        if not (base.startswith('http://') or base.startswith('https://')) or not token:
            return ''
        body = {'text': prompt, 'capability': 'general_qa', 'request_id': 'hearth-welcome-%d' % int(datetime.datetime.now().timestamp())}
        if model:
            body['model'] = model
        req = urllib.request.Request(base + '/request', data=json.dumps(body).encode(), method='POST',
                                     headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        try:
            with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
                obj = json.loads(r.read(200000) or b'{}')
            ans = obj.get('answer')
            return ans if obj.get('ok') and isinstance(ans, str) else ''
        except Exception:
            return ''
    return ask


def welcome_text(hearth, name, ts):
    """-> (text, source) where source is 'ai' or 'lines'."""
    p = hearth.cfg['picard']
    if p['ai_enabled'] and hearth.ai:
        line = clean_line(hearth.ai(build_prompt(name, gather_facts(hearth, name), p['ai_max_chars']), p['ai_model']), p['ai_max_chars'])
        if line:
            return line, 'ai'
    lines = p['lines'] or DEFAULT_LINES
    pick = lines[int(hearth.rng() * len(lines)) % len(lines)] if hearth.rng else lines[int(ts) % len(lines)]
    return pick.replace('{name}', name), 'lines'

"""train_watch: Discord DM when a train you list is late, cancelled or changes platform. Any journey, no code per trip.
Uses the Real Time Trains (RTT) free tier: GET <base>/gb-nr/location?code=<from>&filterTo=<to>, limits 10/min, 100/h, 1000/day.
It only calls RTT for a journey inside its window (default 120 min before the scheduled departure), every 2 minutes, one call per route per run.
Settings (JSON in plugins[].settings):
  user_id, token_option      Discord user id to DM; add-on option holding the bot token (default discord_token)
  rtt_option                 NAME of the add-on option holding the RTT refresh token (default rtt_token). Never logged.
  base_url                   RTT API base (default https://data.rtt.io)
  journeys                   list of {"from": "TAU", "to": "BRI", "date": "2026-12-17", "time": "07:44", "name": "optional", "window_min": 120, "delay_min": 3}
                             from/to = station codes; date/time = the SCHEDULED departure, local time. Entries outside the window or past departure are skipped,
                             so old entries do no harm.
Alerts: forecast moved by delay_min or more since the last alert (first alert is against the schedule), cancellation, platform change (against the
planned platform, then against the last alerted one). Each state is alerted once. One DM if RTT stays unreachable during the last 30 minutes before a train.
Back-off: a 429 answer waits for Retry-After (default 5 min); any other error waits 2 min.
State: 'state' = {journey key: {"delay", "cancelled", "platform", "fail_since", "unreach_sent", "backoff_until"}}. Dry: logs what it would DM, saves nothing."""
import datetime as dt
import urllib.error

NAME = 'train_watch'
SCHEDULE = {'kind': 'every', 'minutes': 2}
DEFAULTS = {'user_id': '', 'token_option': 'discord_token', 'rtt_option': 'rtt_token', 'base_url': 'https://data.rtt.io',
            'journeys': [], 'window_min': 120, 'delay_min': 3, 'user_agent': 'ih-jobs-train-watch/1.0 (personal use)'}
UNREACHABLE_MIN = 30      # last N minutes before a train in which a long outage is worth one DM
UNREACHABLE_AFTER_MIN = 6  # ... after this long without a good answer
TOKEN_TTL = 600           # seconds an access token is reused (module cache, memory only)
_tok = {}


def _parse(text, tz):
    d = dt.datetime.fromisoformat(str(text).replace('Z', '+00:00'))
    return d.replace(tzinfo=tz) if d.tzinfo is None else d.astimezone(tz)


def parse_journeys(s, tz):
    """-> [dict(key, from, to, name, dep, start, delay_min)] for valid entries; bad entries are dropped."""
    out = []
    for j in s.get('journeys') or []:
        try:
            a, b = str(j['from']).strip().upper(), str(j['to']).strip().upper()
            h, m = str(j['time']).split(':')
            dep = dt.datetime.combine(dt.date.fromisoformat(str(j['date'])), dt.time(int(h), int(m)), tz)
            win = int(j.get('window_min') or s['window_min'])
            out.append({'key': '%s-%s-%s-%s' % (a, b, j['date'], str(j['time'])), 'from': a, 'to': b, 'name': str(j.get('name') or '%s to %s' % (a, b)),
                        'dep': dep, 'start': dep - dt.timedelta(minutes=win), 'delay_min': int(j.get('delay_min') or s['delay_min'])})
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
    return out


def find_train(data, dep, tz):
    """The service in an RTT location answer whose scheduled departure equals dep. -> dict(delay, cancelled, platform, planned) or None."""
    for sv in (data or {}).get('services') or []:
        try:
            t = sv['temporalData']['departure']
            if _parse(t['scheduleAdvertised'], tz) != dep:
                continue
        except (KeyError, ValueError, TypeError):
            continue
        meta = sv.get('locationMetadata') or {}
        plat = meta.get('platform') or {}
        fc = t.get('realtimeForecast') or t.get('realtimeActual')
        delay = None
        if fc:
            try:
                delay = int(round((_parse(fc, tz) - dep).total_seconds() / 60))
            except (ValueError, TypeError):
                delay = None
        cancelled = bool(t.get('isCancelled') or sv.get('isCancelled') or (sv.get('scheduleMetadata') or {}).get('isCancelled')
                         or meta.get('isCancelled') or str(t.get('realtimeAdvertisedLateness') or '').upper() == 'CANCELLED')
        planned, fcp = plat.get('planned'), plat.get('forecast') or plat.get('actual')
        return {'delay': delay, 'cancelled': cancelled, 'platform': str(fcp) if fcp else None, 'planned': str(planned) if planned else None}
    return None


def decide(j, train, st):
    """Pure: -> (list of message lines, new per-journey state). st = what was alerted last ({} at first)."""
    name, hm = j['name'], j['dep'].strftime('%H:%M')
    new = dict(st)
    new.setdefault('delay', 0)
    new.setdefault('cancelled', False)
    new.setdefault('platform', train['planned'])
    msgs = []
    if train['cancelled']:
        if not st.get('cancelled'):
            msgs.append('\U0001f6ab The %s %s is CANCELLED.' % (hm, name))
            new['cancelled'] = True
        return msgs, new
    if st.get('cancelled'):   # it came back
        new['cancelled'] = False
        msgs.append('✅ The %s %s is no longer shown as cancelled.' % (hm, name))
    d = train['delay']
    if d is not None and abs(d - new['delay']) >= j['delay_min']:
        if d >= j['delay_min']:
            msgs.append('⏱️ The %s %s is now expected %d min late (about %s).' % (hm, name, d, (j['dep'] + dt.timedelta(minutes=d)).strftime('%H:%M')))
        elif new['delay'] > 0:
            msgs.append('\U0001f44d The %s %s is back on time (was %d min late).' % (hm, name, new['delay']))
        new['delay'] = d
    p = train['platform']
    if p and new['platform'] is not None and p != new['platform']:
        msgs.append('\U0001f689 The %s %s is now platform %s (was %s).' % (hm, name, p, new['platform']))
        new['platform'] = p
    return msgs, new


class Rtt:
    def __init__(self, ctx):
        self.ctx, s = ctx, ctx.settings
        self.base = s['base_url'].rstrip('/')
        self.hdr = {'User-Agent': s['user_agent']}
        self.refresh = ctx.option(s['rtt_option']).strip()

    def _get(self, path, bearer):
        h = dict(self.hdr)
        h['Authorization'] = 'Bearer ' + bearer
        return self.ctx.http.get_json(self.base + path, headers=h, timeout=20)

    def access(self, force=False):
        now = self.ctx.now.timestamp()
        if not force and _tok.get('v') and _tok.get('exp', 0) > now and _tok.get('src') == self.refresh:
            return _tok['v']
        d = self._get('/api/get_access_token', self.refresh)
        v = d.get('token') or d.get('accessToken') or d.get('access_token')
        if not v:
            raise ValueError('no access token in the answer')
        _tok.update(v=v, exp=now + TOKEN_TTL, src=self.refresh)
        return v

    def location(self, a, b):
        path = '/gb-nr/location?code=%s&filterTo=%s' % (a, b)
        try:
            return self._get(path, self.access())
        except urllib.error.HTTPError as e:
            if e.code not in (401, 403):
                raise
        return self._get(path, self.access(force=True))   # access token expired: exchange once more


def _retry_after(e):
    try:
        return max(60, min(900, int(e.headers.get('Retry-After')))) if e.headers and e.headers.get('Retry-After') else 300
    except (ValueError, TypeError):
        return 300


def run(ctx):
    s = ctx.settings
    if not s['user_id'] or not s['journeys']:
        ctx.log('not configured (needs user_id and journeys in settings)')
        return False
    now, tz = ctx.now, ctx.now.tzinfo
    js = [j for j in parse_journeys(s, tz) if j['start'] <= now <= j['dep']]
    allst = ctx.state.load('state')
    changed = False
    if not ctx.dry:   # forget journeys that left more than 2 days ago
        keep = (now - dt.timedelta(days=2)).date().isoformat()
        for k in [k for k in allst if len(k.split('-')) >= 5 and '-'.join(k.split('-')[2:5]) < keep]:
            del allst[k]
            changed = True
    if not js:
        if changed:
            ctx.state.save('state', allst)
        return True
    if not ctx.option(s['rtt_option']).strip():
        ctx.log('RTT token option %s is empty' % s['rtt_option'])
        return False
    rtt = Rtt(ctx)
    cache = {}   # one call per route per run
    ts = now.timestamp()
    for j in js:
        st = allst.get(j['key'], {})
        if st.get('backoff_until', 0) > ts:
            continue
        route = (j['from'], j['to'])
        try:
            if route not in cache:
                cache[route] = ('ok', rtt.location(*route))
        except urllib.error.HTTPError as e:
            cache[route] = ('err', 'HTTP %d' % e.code, _retry_after(e) if e.code == 429 else 120)
        except Exception as e:
            cache[route] = ('err', type(e).__name__, 120)
        r = cache[route]
        if r[0] == 'err':
            ctx.log('%s: RTT call failed (%s), waiting %d s' % (j['key'], r[1], r[2]))
            st['backoff_until'] = ts + r[2]
            st.setdefault('fail_since', ts)
            if now >= j['dep'] - dt.timedelta(minutes=UNREACHABLE_MIN) and ts - st['fail_since'] >= UNREACHABLE_AFTER_MIN * 60 and not st.get('unreach_sent'):
                ctx.discord.dm(s['user_id'], '⚠️ I cannot reach the train times for the %s %s. Check it yourself.' % (j['dep'].strftime('%H:%M'), j['name']), token_option=s['token_option'])
                if not ctx.dry:
                    st['unreach_sent'] = True
        else:
            st.pop('fail_since', None)
            st.pop('backoff_until', None)
            train = find_train(r[1], j['dep'], tz)
            if train is None:
                ctx.log('%s: train not in the RTT answer' % j['key'])
            else:
                msgs, st2 = decide(j, train, st)
                ctx.log('%s: delay %s, cancelled %s, platform %s' % (j['key'], train['delay'], train['cancelled'], train['platform']))
                if msgs:
                    ctx.discord.dm(s['user_id'], '\n'.join(msgs), token_option=s['token_option'])
                if not ctx.dry:
                    st = st2
        if not ctx.dry:
            allst[j['key']] = st
            changed = True
    if changed and not ctx.dry:
        ctx.state.save('state', allst)
    return True

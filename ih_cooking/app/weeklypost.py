"""Sunday post: the week's meal-vs-calendar clashes, sent to the house channel through the Discord add-on, and
the plan sensor (the add-on's own copy of the old ih_plan.py command_line sensor).

Both are OFF unless their options are set. The post is DRY (logs only) unless clash_post_live is true.
Window: Sunday 09:00 to 11:59 local time, at most once per Sunday (state file in /data), so a restart at 09:05 still posts.
A failed compute or a failed send is retried on the next tick; no clashes -> one short line."""
import json, os, re, threading, time
from datetime import datetime, timedelta
from ihlib import log as ihlog

DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
SHORT = {'mon': 'Mon', 'tue': 'Tue', 'wed': 'Wed', 'thu': 'Thu', 'fri': 'Fri', 'sat': 'Sat', 'sun': 'Sun'}


def _t(x):
    """Tidy an event text: drop order numbers, '12:00-13:00' -> '12:00 to 13:00'."""
    x = re.sub(r'\s+order\s+\d+', '', str(x))
    x = re.sub(r'(\d\d:\d\d)-(\d\d:\d\d)', r'\1 to \2', x)
    return re.sub(r'\s+', ' ', x).strip()


def day_line(d, owner=''):
    """One day of GET /clashes -> one short plain bullet. owner: the name written as 'You' (empty = nobody)."""
    parts = []
    for who, what in (d.get('away') or {}).items():
        parts.append(('You are' if owner and who == owner else who + ' is') + ' out: ' + '; '.join(_t(w) for w in what) + '.')
    for u in d.get('unassigned') or []:
        parts.append(_t(u) + '.')
    meal, eating = d.get('meal') or '', d.get('eating')
    if not meal:
        parts.append('No meal planned.')
    elif d.get('all_out'):
        parts.append('Planned: %s. Nobody is home. Skip it or move it.' % meal)
    else:
        parts.append('Planned: %s. %s eating (%s). Scale it or move it to a day everyone is in.' % (meal, eating, ', '.join(d.get('home') or [])))
    try:
        dt = datetime.fromisoformat(d['date'])
        label = '%s %d %s' % (SHORT[DAYS[dt.weekday()]], dt.day, dt.strftime('%b'))
    except Exception:
        label = str(d.get('date') or d.get('weekday') or '?')
    return '\u2022 **%s:** %s' % (label, ' '.join(parts))


def message(result, owner=''):
    rows = (result or {}).get('clashes') or []
    if not rows:
        return 'No meal clashes this week.'
    return '**Meals this week**\n' + '\n'.join(day_line(d, owner) for d in rows)


def due(now, last_done):
    """now: aware or naive local datetime. -> the ISO date to post for, or None."""
    if now.weekday() != 6 or not (9 <= now.hour < 12):
        return None
    return None if last_done == now.date().isoformat() else now.date().isoformat()


class ClashPoster:
    """store: cooking.Store (needs .opts, .data, .clashes(days, today), .log). send(text) -> (ok, text); default uses the Discord add-on."""
    def __init__(self, store, send=None, now=datetime.now, log=None):
        self.st, self.now, self.log = store, now, log or store.log
        self.send = send or self._send_http
        self.state = os.path.join(store.data, 'clash_post.state')

    def _secrets(self):
        return getattr(self.st, 'secrets', ())

    def enabled(self):
        return bool(self.st.opts.get('clash_post_enabled'))

    def _last(self):
        try:
            return open(self.state).read().strip()
        except OSError:
            return ''

    def _send_http(self, text):
        import urllib.request
        o = self.st.opts
        if not (o.get('clash_post_url') and o.get('clash_post_token')):
            return False, 'clash_post_url or clash_post_token not set'
        body = json.dumps({'persona': o.get('clash_post_persona') or 'house', 'channel': o.get('clash_post_channel') or 'house', 'text': text}).encode()
        req = urllib.request.Request(o['clash_post_url'].rstrip('/') + '/identity/say', data=body, method='POST',
                                     headers={'Authorization': 'Bearer ' + o['clash_post_token'], 'Content-Type': 'application/json'})
        try:
            with self.st.opener(req, timeout=20) as r:
                js = json.loads(r.read() or b'{}')
            return js.get('ok') is True and not js.get('dry'), 'discord add-on dry' if js.get('dry') else 'sent'
        except Exception as e:
            ihlog.report(self.log, 'clash post send', e, secrets=self._secrets())
            return False, 'send failed: ' + type(e).__name__    # never the url or token

    def tick(self):
        """-> 'off' | 'not due' | 'dry' | 'sent' | 'failed'. At most one post per Sunday; dry runs do not mark the day done."""
        if not self.enabled():
            return 'off'
        n = self.now()
        day = due(n, self._last())
        if not day:
            return 'not due'
        try:
            res = self.st.clashes(7, n.date())
        except Exception as e:
            ihlog.report(self.log, 'clash post compute', e, secrets=self._secrets())
            return 'failed'
        if res.get('errors') and not (res.get('days') or []):
            self.log('clash post: no data (%s)' % '; '.join(map(str, res['errors'])))
            return 'failed'
        missing = [str(x) for x in res.get('errors') or [] if not str(x).startswith('timezone ')]
        if missing and not res.get('clashes'):
            self.log('clash post: calendar data missing (%s), no all-clear sent' % '; '.join(missing))
            return 'failed'
        text = message(res, self.st.opts.get('clash_post_owner') or '')
        if not self.st.opts.get('clash_post_live'):
            self.log('clash post DRY, would send %d chars' % len(text))
            return 'dry'
        ok, why = self.send(text)
        self.log('clash post: ' + why)
        if ok:
            open(self.state, 'w').write(day)
            return 'sent'
        return 'failed'

    def start(self, interval=300):
        def loop():
            while True:
                try:
                    self.tick()
                except Exception as e:
                    ihlog.report(self.log, 'clash post', e, secrets=self._secrets())
                time.sleep(interval)
        t = threading.Thread(target=loop, daemon=True)
        t.start()
        return t


class PlanPublisher:
    """Publishes the week plan as an HA sensor (state ok/down, attributes mon..sun and source), like the old ih_plan.py sensor.
    Off when option plan_publish_entity is empty. NEVER set it to the id the command_line sensor still uses: retire that one first."""
    REFRESH_S = 600    # a state set over REST is lost when HA Core restarts, so post it again now and then

    def __init__(self, store, now=time.time, log=None):
        self.st, self.now, self.log, self.last, self.sent_at = store, now, log or store.log, None, 0

    def _secrets(self):
        return getattr(self.st, 'secrets', ())

    def entity(self):
        return str(self.st.opts.get('plan_publish_entity') or '').strip()

    def payload(self):
        try:
            plan, src = self.st.plan()
            attrs = {d: str(plan.get(d) or '') for d in DAYS}
            attrs['source'] = src
            return {'state': 'ok', 'attributes': attrs}
        except Exception:
            return {'state': 'down', 'attributes': {}}

    def tick(self):
        ent = self.entity()
        if not ent or not self.st.opts.get('ha_token'):
            return 'off'
        p = self.payload()
        if p == self.last and self.now() - self.sent_at < self.REFRESH_S:
            return 'same'
        from ihlib.ha import HA
        try:
            HA(token=self.st.opts['ha_token'], opener=self.st.opener, rest_base=self.st.opts['ha_url'] + '/api/').post('states/' + ent, p, timeout=15)
        except Exception as e:
            ihlog.report(self.log, 'plan sensor publish', e, secrets=self._secrets())
            return 'failed'
        self.last, self.sent_at = p, self.now()
        return 'published'

    def start(self, interval=60):
        def loop():
            while True:
                try:
                    self.tick()
                except Exception as e:
                    ihlog.report(self.log, 'plan sensor', e, secrets=self._secrets())
                time.sleep(interval)
        t = threading.Thread(target=loop, daemon=True)
        t.start()
        return t

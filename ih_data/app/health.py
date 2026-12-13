"""Topic health: last good time, age, stale flag and provider errors for every topic; optional quiet stale alerts.

The topic list is read from hub.PROVIDERS each time, so a new provider shows up here with no change.
A topic is STALE when it has had a good answer before, its newest outcome is a failure, and the last good answer is older than its limit.
A topic nobody has asked for is never stale (the hub only calls out on demand), it shows 'no data yet'.
Only the exception TYPE name is kept as the error text: no URLs, tokens or response bodies.
Alerts are OFF unless option stale_alerts is true AND a bot token and channel are set. One message per topic per stale episode;
a reminder at most every ALERT_REPEAT_S; nothing is sent when a topic recovers.
"""
import time

from ihlib import discord
from ihlib import log as ihlog

MIGRATION = 'CREATE TABLE health(topic TEXT PRIMARY KEY, last_ok REAL, last_error REAL, last_error_kind TEXT, errors_total INTEGER NOT NULL DEFAULT 0, alerted_at REAL)'
DEFAULT_LIMIT_S = 6 * 3600
ALERT_REPEAT_S = 24 * 3600


def parse_limits(raw):
    """option lines 'topic:hours' -> {topic: seconds}. Bad lines are ignored."""
    out = {}
    for line in raw or []:
        name, _, h = str(line).partition(':')
        try:
            v = float(h)
        except ValueError:
            continue
        if name.strip() and 0 < v <= 720:
            out[name.strip().lower()] = int(v * 3600)
    return out


class Health:
    def __init__(self, db, opts, topics, clock=time.time, log=lambda *a: None, opener=None):
        self.db, self.clock, self.log, self.opener = db, clock, log, opener
        self.topics = topics                  # callable -> list of topic names
        self.limits = parse_limits(opts.get('stale_limits'))
        try:
            self.default_limit = int(float(opts.get('stale_limit_h') or 6) * 3600)
        except (TypeError, ValueError):
            self.default_limit = DEFAULT_LIMIT_S
        self.on = bool(opts.get('stale_alerts'))
        self.token, self.channel = str(opts.get('alert_bot_token') or ''), str(opts.get('alert_channel_id') or '').strip()

    def ok(self, topic):
        self._write(topic, 'INSERT INTO health(topic,last_ok) VALUES(?,?) ON CONFLICT(topic) DO UPDATE SET last_ok=excluded.last_ok,alerted_at=NULL', (topic, self.clock()))

    def error(self, topic, exc):
        kind = type(exc).__name__ if isinstance(exc, BaseException) else str(exc)[:40]
        self._write(topic, 'INSERT INTO health(topic,last_error,last_error_kind,errors_total) VALUES(?,?,?,1) ON CONFLICT(topic) DO UPDATE SET '
                           'last_error=excluded.last_error,last_error_kind=excluded.last_error_kind,errors_total=errors_total+1', (topic, self.clock(), kind))

    def _write(self, topic, sql, args):
        try:
            self.db.execute(sql, args)
        except Exception as e:
            ihlog.report(self.log, 'health save', e)

    def limit(self, topic):
        return self.limits.get(topic, self.default_limit)

    def report(self):
        """-> one dict per topic (sorted)."""
        now = self.clock()
        rows = {}
        try:
            for t, ok, er, kind, n, al in self.db.query('SELECT topic,last_ok,last_error,last_error_kind,errors_total,alerted_at FROM health'):
                rows[t] = (ok, er, kind, n, al)
        except Exception:
            pass
        out = []
        for t in sorted(self.topics()):
            ok, er, kind, n, al = rows.get(t, (None, None, None, 0, None))
            age = int(now - ok) if ok else None
            failing = bool(er and (not ok or er > ok))
            stale = bool(ok and failing and age > self.limit(t))
            out.append({'topic': t, 'last_good': ok, 'age_s': age, 'limit_s': self.limit(t), 'failing': failing, 'stale': stale,
                        'status': 'stale' if stale else 'failing' if failing else 'ok' if ok else 'no data yet',
                        'last_error': er, 'last_error_kind': kind if er else None, 'errors_total': n, 'alerted_at': al})
        return out

    def summary(self):
        r = self.report()
        return {'ok': not any(x['stale'] for x in r), 'stale': [x['topic'] for x in r if x['stale']], 'alerts_on': self.alerts_ready(), 'topics': r}

    def alerts_ready(self):
        return bool(self.on and self.token and self.channel)

    def check_alerts(self):
        """Send at most one message per stale topic per ALERT_REPEAT_S. Returns the topics alerted. Does nothing while alerts are off."""
        if not self.alerts_ready():
            return []
        now, sent = self.clock(), []
        for x in self.report():
            if not x['stale'] or (x['alerted_at'] and now - x['alerted_at'] < ALERT_REPEAT_S):
                continue
            text = 'IH Data: "%s" is stale. Last good answer %.1f h ago (limit %.1f h); last problem: %s.' % (
                x['topic'], x['age_s'] / 3600.0, x['limit_s'] / 3600.0, x['last_error_kind'] or 'unknown')
            try:
                discord.post(self.token, self.channel, text, self.opener)
            except Exception as e:
                ihlog.report(self.log, 'stale alert', e)
                continue
            self._write(x['topic'], 'UPDATE health SET alerted_at=? WHERE topic=?', (now, x['topic']))
            sent.append(x['topic'])
        return sent

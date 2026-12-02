"""Client for the Intelligent Home broker (ih_orchestrator, option enable_broker_api). stdlib only.

    from ihlib import broker
    b = broker.Broker('http://<orchestrator host>:8790', module='ih_work_runner', key=MODULE_KEY)
    token = b.get_secret('usage_trace_api_token')     # str or None
    url = b.get_setting('some_setting')               # str or None
    row = b.find_addon('ih_usage_trace')              # dict {name, slug, up, port, url, ...} or None

Fail-safe: no call ever raises into the caller. On any failure (broker off, wrong key, not allowed, network down) the answer is None and
`last_error` holds a short kind. A value that was fetched once is kept in memory and used again if the broker is briefly unreachable
(`stale_ok`). Failures are remembered for `retry_after` seconds so a main loop that asks every second does not hammer the broker or hit its rate limit.
Values are never logged or written to disk by this client. opener / clock are injectable for tests."""
import hashlib, hmac, json, re, time, urllib.error, urllib.parse, urllib.request

NAME_RE = re.compile(r'^[A-Za-z0-9_.\-]{1,64}$')


def token_for(module, key):
    """The bearer token the broker expects: HMAC-SHA256(module key, 'ih-broker|<module>'). The module key itself is never sent."""
    return hmac.new(str(key).encode(), ('ih-broker|%s' % module).encode(), hashlib.sha256).hexdigest()


class Broker:
    def __init__(self, base_url, module, key, timeout=3.0, ttl=60.0, retry_after=30.0, stale_ok=True, opener=None, clock=time.time):
        self.base = str(base_url or '').rstrip('/')
        self.module, self.key = str(module or ''), str(key or '')
        self.timeout, self.ttl, self.retry_after, self.stale_ok = timeout, ttl, retry_after, stale_ok
        self.opener, self.clock = opener, clock
        self.last_error = None
        self._ok = {}     # (kind, name) -> (time, value)
        self._bad = {}    # (kind, name) -> time of the last failure

    def _get(self, kind, name):
        """-> the decoded answer (dict) or None. Never raises."""
        k = (kind, name)
        try:
            now = self.clock()
            hit = self._ok.get(k)
            if hit and now - hit[0] < self.ttl:
                return hit[1]
            if now - self._bad.get(k, -1e18) < self.retry_after:
                return hit[1] if hit and self.stale_ok else None
            self.last_error = None
            try:
                body = self._fetch(kind, name)
            except Exception as e:
                self.last_error = e.__class__.__name__ if not isinstance(e, urllib.error.HTTPError) else 'http_%d' % e.code
                body = None
            if body is None:
                self._bad[k] = now
                return hit[1] if hit and self.stale_ok else None
            self._ok[k] = (now, body)
            self._bad.pop(k, None)
            return body
        except Exception:
            self.last_error = 'client_error'
            return None

    def _fetch(self, kind, name):
        if not (self.base.startswith(('http://', 'https://')) and self.module and self.key and isinstance(name, str) and NAME_RE.match(name)):
            raise ValueError('bad_config')
        req = urllib.request.Request('%s/broker/%s/%s' % (self.base, kind, urllib.parse.quote(name, safe='')),
                                     headers={'X-IH-Module': self.module, 'Authorization': 'Bearer ' + token_for(self.module, self.key),
                                              'User-Agent': 'ihlib-broker/1.0'})
        with (self.opener or urllib.request.urlopen)(req, timeout=self.timeout) as r:
            d = json.loads(r.read(65536))
        if not isinstance(d, dict):
            raise ValueError('bad_answer')
        return d

    def get_secret(self, name):
        d = self._get('secret', name)
        v = d.get('value') if d else None
        return v if isinstance(v, str) and v else None

    def get_setting(self, name):
        d = self._get('setting', name)
        v = d.get('value') if d else None
        return v if isinstance(v, str) else None

    def find_addon(self, name):
        return self._get('addon', name)

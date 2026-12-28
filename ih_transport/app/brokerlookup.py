"""Ask the Orchestrator broker for the shared peer tokens and addresses; fall back to the add-on's own options (broker migration 5/5).
Compare first: a broker token is used only when it equals the option, or the option is empty. If it differs, the option stays.
An address comes from the broker only when the address option is empty AND the token is the broker's one, so the two stay a pair.
Nothing here raises, and no value is ever logged: one line per name, 'broker', 'option' or 'differs'.
Not configured (no broker_url / broker_key), broker off, wrong key or down -> the options are used, exactly as before."""
import hmac
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402

MODULE = 'ih_transport'
REFRESH_S = 60
# (secret option, broker secret name, log label, address option or None, add-on that owns the address or None)
PAIRS = [('bods_api_key', 'bods_api_key', 'BODS key', None, None),
         ('ai_layer_token', 'ai_layer_api_token', 'AI Layer token', 'ai_layer_url', 'ih_ai_layer')]


class Lookup:
    """Updates `opts` (the add-on's options dict) in place on every refresh(); what the owner typed is remembered, so a fallback restores it.
    With broker_url or broker_key empty, `opts` is never touched."""

    def __init__(self, opts, log=print, client=None):
        self.opts, self.log, self.client = opts, log, client
        self.own = {k: opts.get(k) for p in PAIRS for k in (p[0], p[3]) if k}
        url, key = (str(opts.get(k) or '').strip() for k in ('broker_url', 'broker_key'))
        self.configured = bool(url and key)
        self.source, self._seen, self._first = {}, {}, True
        if client is None and self.configured:
            self.client = _broker.Broker(url, MODULE, key)

    def _say(self, label, text):
        if self._seen.get(label) != text:      # one line, and again only when it changes
            self._seen[label] = text
            self.log('%s: %s' % (label, text))

    def _ask(self, fn, name):
        try:
            return fn(name)
        except Exception:
            return None

    def _unreachable(self):
        """No HTTP answer at all (not a refusal): only then does the start-up pass stop asking, so a broker that is down costs one timeout."""
        error = str(getattr(self.client, 'last_error', None) or '')
        return bool(error) and not error.startswith('http_') and error != 'ValueError'

    def _put(self, key, value):
        if value is None:
            self.opts.pop(key, None)
        else:
            self.opts[key] = value

    def refresh(self):
        """-> {option: 'broker' | 'option' | 'differs'}. Never raises."""
        if not self.configured:
            return {}
        down = False
        for key, secret, label, url_key, addon in PAIRS:
            value, source = self.own.get(key), 'option'
            typed = str(value or '').strip()
            if not down:
                got = self._ask(self.client.get_secret, secret)
                if isinstance(got, str) and got:
                    if typed and not hmac.compare_digest(typed.encode(), got.encode()):
                        source = 'differs'
                    else:
                        value, source = got, 'broker'
                else:
                    down = self._first and self._unreachable()
            self._put(key, value)
            self.source[key] = source
            self._say(label, source)
            if not url_key:
                continue
            url, usrc = self.own.get(url_key), 'option'
            if source == 'broker' and not str(url or '').strip():
                row = self._ask(self.client.find_addon, addon)
                got = row.get('url') if isinstance(row, dict) else None
                if isinstance(got, str) and got.startswith(('http://', 'https://')):
                    url, usrc = got.rstrip('/'), 'broker'
            self._put(url_key, url)
            self.source[url_key] = usrc
            self._say(label.rsplit(' ', 1)[0] + ' address', usrc)
        self._first = False
        return dict(self.source)

    def follow(self, every=REFRESH_S, sleep=time.sleep):
        """Keep the broker answers current. The bus job reads opts at call time, so nothing has to be rebuilt."""
        while True:
            sleep(every)
            try:
                self.refresh()
            except Exception as e:
                self.log('broker refresh failed (%s)' % type(e).__name__)

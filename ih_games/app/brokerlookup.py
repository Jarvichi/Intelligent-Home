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

MODULE = 'ih_games'
REFRESH_S = 60
# (secret option, broker secret name, log label, address option, add-on that owns the address)
PAIRS = [('assistant_token', 'ih_assistant_token', 'Assistant token', 'assistant_url', 'ih_assistant'),
         ('ai_layer_art_token', 'games_art_token', 'AI Layer art token', 'ai_layer_url', 'ih_ai_layer'),
         ('tasks_api_token', 'ih_tasks_api_token', 'Tasks token', 'tasks_api_url', 'ih_tasks')]
ADDRESS_OPTIONS = tuple(p[3] for p in PAIRS)


class Lookup:
    """Updates `opts` in place on every refresh(); the values the owner typed are remembered, so a fallback restores them.
    `opts['address_unset']` names the address options the owner left empty (opts itself may hold a built-in default there)."""

    def __init__(self, opts, log=print, client=None):
        self.opts, self.log, self.client = opts, log, client
        self.own = {k: opts.get(k) for p in PAIRS for k in (p[0], p[3])}
        self.unset = set(opts.get('address_unset') or ())
        self.configured = bool(opts.get('broker_url') and opts.get('broker_key'))
        self.source, self._seen, self._first = {}, {}, True
        if client is None and self.configured:
            self.client = _broker.Broker(opts['broker_url'], MODULE, opts['broker_key'])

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

    def refresh(self):
        """-> {option: 'broker' | 'option' | 'differs'}. Never raises."""
        down = False
        for key, secret, label, url_key, addon in PAIRS:
            value, source = self.own.get(key), 'option'
            if self.configured and not down:
                got = self._ask(self.client.get_secret, secret)
                if isinstance(got, str) and got:
                    if value and not hmac.compare_digest(str(value).encode(), got.encode()):
                        source = 'differs'
                    else:
                        value, source = got, 'broker'
                else:
                    down = self._first and self._unreachable()
            url, usrc = self.own.get(url_key), 'option'
            if source == 'broker' and url_key in self.unset:
                row = self._ask(self.client.find_addon, addon)
                got = row.get('url') if isinstance(row, dict) else None
                if isinstance(got, str) and got.startswith(('http://', 'https://')):
                    url, usrc = got.rstrip('/'), 'broker'
            self.opts[key], self.source[key] = value, source
            self.opts[url_key], self.source[url_key] = url, usrc
            self._say(label, source)
            self._say(label.rsplit(' ', 1)[0] + ' address', usrc)
        self._first = False
        return dict(self.source)

    def follow(self, every=REFRESH_S, sleep=time.sleep):
        """Keep the broker answers current. Jobs read opts at call time, so nothing has to be rebuilt."""
        while True:
            sleep(every)
            try:
                self.refresh()
            except Exception as e:
                self.log('broker refresh failed (%s)' % type(e).__name__)

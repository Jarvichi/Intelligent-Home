"""Ask the Orchestrator broker for the Jobs register key and the AI Layer token and address; fall back to the add-on's own options (broker migration 4/5).
Compare first: the broker's key is used only when it equals the option, or the option is empty. If it differs, the option stays.
The address comes from the broker only when the key does, so the two stay a pair. Nothing here raises, and no value is ever logged.
Not configured (no broker_url / broker_key), broker off, wrong key or down -> the options are used, exactly as before."""
import hmac
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402

MODULE = 'ih_jobs_trust'
# (secret option, broker secret name, log label, address option or None, add-on that owns the address)
PAIRS = [('register_key', 'jobs_register_key', 'register key', 'parent_url', 'ih_jobs'),
         ('ai_layer_token', 'ai_layer_api_token', 'AI Layer token', 'ai_layer_url', 'ih_ai_layer')]


class Lookup:
    """Updates `opts` in place on every refresh(); the values the owner typed are remembered, so a fallback restores them."""

    def __init__(self, opts, log=print, client=None):
        self.opts, self.log, self.own, self.client = opts, log, dict(opts), client
        self.source, self._seen = {}, {}
        if client is None and self.own.get('broker_url') and self.own.get('broker_key'):
            self.client = _broker.Broker(self.own['broker_url'], MODULE, self.own['broker_key'])

    def _say(self, label, text):
        if self._seen.get(label) != text:      # one line, and again only when it changes
            self._seen[label] = text
            self.log('%s: %s' % (label, text))

    def _ask(self, fn, name):
        try:
            return fn(name), str(getattr(self.client, 'last_error', None) or 'no answer')[:40]
        except Exception as e:
            return None, e.__class__.__name__

    def refresh(self):
        """-> {option: 'broker' | 'option' | 'differs'}. Never raises."""
        configured = bool(self.own.get('broker_url') and self.own.get('broker_key'))
        for key, secret, label, url_key, addon in PAIRS:
            value, source, why = self.own.get(key), 'option', 'broker not set up'
            if configured:
                got, why = self._ask(self.client.get_secret, secret)
                if got:
                    if value and not hmac.compare_digest(str(value).encode(), got.encode()):
                        source = 'differs'
                    else:
                        value, source = got, 'broker'
            self.opts[key], self.source[key] = value, source
            self._say(label, 'option (broker: %s)' % why if source == 'option' else source)
            if url_key:
                url, usrc, uwhy = self.own.get(url_key), 'option', 'key not from broker'
                if source == 'broker':
                    row, uwhy = self._ask(self.client.find_addon, addon)
                    got = row.get('url') if isinstance(row, dict) else None
                    if isinstance(got, str) and got.startswith(('http://', 'https://')):
                        url, usrc = got.rstrip('/'), 'broker'
                self.opts[url_key], self.source[url_key] = url, usrc
                self._say(label + ' address', 'option (broker: %s)' % uwhy if usrc == 'option' else usrc)
        return dict(self.source)

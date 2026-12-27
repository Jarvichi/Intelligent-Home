"""Ask the Orchestrator broker for the Assistant token and address; fall back to the add-on's own options (broker migration 2/5).
Compare first: the broker's token is used only when it equals the option, or the option is empty. If it differs, the option stays.
The address comes from the broker only when the token does, so the two stay a pair. Nothing here raises, and only the words
'broker', 'option' or 'differs' are logged, never a value.
Not configured (no broker_url / broker_key), broker off, wrong key or down -> the options are used, exactly as before."""
import hmac
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402

MODULE = 'ih_lifestyle_money'
SECRET_NAME = 'ih_assistant_token'
ADDRESS_ADDON = 'ih_assistant'


class Lookup:
    """Updates `opts` in place on every refresh(); the values the owner typed are remembered, so a fallback restores them."""

    def __init__(self, opts, log=print, client=None):
        self.opts, self.log, self.own, self.client = opts, log, dict(opts), client
        self._seen = {}
        self.configured = bool(self.own.get('broker_url') and self.own.get('broker_key'))
        if client is None and self.configured:
            # no stale values: when the broker gives no answer, the options are used
            self.client = _broker.Broker(self.own['broker_url'], MODULE, self.own['broker_key'], stale_ok=False)

    def _say(self, label, source):
        if self._seen.get(label) != source:      # one line, and again only when it changes
            self._seen[label] = source
            self.log('%s: %s' % (label, source))

    def _ask(self, fn, name):
        try:
            return fn(name)
        except Exception:
            return None

    def refresh(self):
        """-> {'assistant_token': ..., 'assistant_url': ...}, each 'broker' | 'option' | 'differs'. Never raises."""
        token, source = self.own.get('assistant_token'), 'option'
        url, url_source = self.own.get('assistant_url'), 'option'
        if self.configured:
            got = self._ask(self.client.get_secret, SECRET_NAME)
            if isinstance(got, str) and got:
                if token and not hmac.compare_digest(str(token).encode(), got.encode()):
                    source = 'differs'
                else:
                    token, source = got, 'broker'
        if source == 'broker':
            row = self._ask(self.client.find_addon, ADDRESS_ADDON)
            found = row.get('url') if isinstance(row, dict) else None
            if isinstance(found, str) and found.startswith(('http://', 'https://')):
                url, url_source = found.rstrip('/'), 'broker'
        self.opts['assistant_token'], self.opts['assistant_url'] = token, url
        self._say('assistant token', source)
        self._say('assistant address', url_source)
        return {'assistant_token': source, 'assistant_url': url_source}

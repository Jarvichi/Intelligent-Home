"""Ask the Orchestrator broker for the Cooking and Groceries tokens and addresses; fall back to the add-on's own options (broker migration 2/5).
Compare first: the broker's token is used only when it equals the option, or the option is empty. If it differs, the option stays.
The address comes from the broker only when the token does, and only when it is on the peer's API port: without a registration the broker
can answer with the port of the peer's web page. Nothing here raises, and only the words 'broker', 'option' or 'differs' are logged,
never a value. Not configured (no broker_url / broker_key), broker off, wrong key or down -> the options are used, exactly as before."""
import hmac
import os
import sys
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402

MODULE = 'ih_lifestyle_shopping'
# peer: (secret name, add-on, API port, token option, address option)
PEERS = {'cooking': ('ih_cooking_token', 'ih_cooking', 8809, 'cooking_api_token', 'cooking_url'),
         'groceries': ('ih_groceries_token', 'ih_lifestyle_groceries', 8801, 'groceries_api_token', 'groceries_url')}


class Lookup:
    """pair(peer) gives the address and token to use now. The options are never changed, so a fallback always has them."""

    def __init__(self, opts, log=print, client=None):
        self.opts, self.log, self.client = dict(opts), log, client
        self._seen = {}
        self.configured = bool(self.opts.get('broker_url') and self.opts.get('broker_key'))
        if client is None and self.configured:
            # no stale values: when the broker gives no answer, the options are used
            self.client = _broker.Broker(self.opts['broker_url'], MODULE, self.opts['broker_key'], stale_ok=False)

    def _say(self, label, source):
        if self._seen.get(label) != source:      # one line, and again only when it changes
            self._seen[label] = source
            self.log('%s: %s' % (label, source))

    def _ask(self, fn, name):
        try:
            return fn(name)
        except Exception:
            return None

    def _address(self, addon, port):
        row = self._ask(self.client.find_addon, addon)
        found = row.get('url') if isinstance(row, dict) else None
        try:
            parts = urlsplit(found)
            if parts.scheme in ('http', 'https') and parts.port == port:
                return found.rstrip('/')
        except (TypeError, ValueError, AttributeError):
            pass
        return None

    def pair(self, peer):
        """-> (address, token) for 'cooking' or 'groceries'. Never raises."""
        secret, addon, port, token_option, url_option = PEERS[peer]
        token, source = self.opts.get(token_option) or '', 'option'
        url, url_source = self.opts.get(url_option) or '', 'option'
        if self.configured:
            got = self._ask(self.client.get_secret, secret)
            if isinstance(got, str) and got:
                if token and not hmac.compare_digest(str(token).encode(), got.encode()):
                    source = 'differs'
                else:
                    token, source = got, 'broker'
        if source == 'broker':
            found = self._address(addon, port)
            if found:
                url, url_source = found, 'broker'
        self._say(peer + ' token', source)
        self._say(peer + ' address', url_source)
        return url, token

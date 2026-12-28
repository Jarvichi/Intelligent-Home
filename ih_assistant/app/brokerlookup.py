"""Ask the Orchestrator broker for the shared peer tokens and addresses; fall back to the add-on's own options (broker migration 5/5).
Compare first: a broker token is used only when it equals the option, or the option is empty. If it differs, the option stays.
An address comes from the broker only when the address option is empty AND the token is the broker's one, so the two stay a pair.
Nothing here raises, and no value is ever logged: one line per name, 'broker', 'option' or 'differs'.
Not configured (no broker_url / broker_key), broker off, wrong key or down -> the options are used, exactly as before."""
import hmac
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402

MODULE = 'ih_assistant'
# (secret option, broker secret name, log label, address option or None, add-on that owns the address)
PAIRS = [('ai_layer_token', 'ai_layer_api_token', 'AI Layer token', 'ai_layer_url', 'ih_ai_layer'),
         ('brain_token', 'ih_brain_api_token', 'Brain token', 'brain_url', 'ih_brain'),
         ('inbox_token', 'ih_tasks_inbox_token', 'inbox token', 'inbox_url', 'ih_orchestration_inbox'),
         ('tasks_token', 'ih_tasks_clara_token', 'Tasks token', 'tasks_url', 'ih_tasks'),
         ('speaker_token', 'ih_speaker_api_token', 'Speaker token', 'speaker_url', 'ih_speaker'),
         ('news_token', 'ih_news_api_token', 'News token', 'news_url', 'ih_news'),
         ('where_token', 'ih_where_api_token', 'Where token', 'where_url', 'ih_where'),
         ('email_token', 'ih_email_token', 'Email token', 'email_url', 'ih_email'),
         ('giphy_api_key', 'giphy_api_key', 'GIPHY key', None, None)]     # holder: ih_discord
ADDRESS_OPTIONS = tuple(p[3] for p in PAIRS if p[3])


class Lookup:
    """Updates `opts` in place on every refresh(); the values the owner typed are remembered, so a fallback restores them.
    `opts['address_unset']` names the address options the owner left empty (opts itself holds the built-in default there).
    `remember` is called with every value the broker hands out, so the caller can scrub it from its log."""

    def __init__(self, opts, log=print, client=None, remember=None):
        self.opts, self.log, self.client = opts, log, client
        self.own = {k: opts.get(k) for p in PAIRS for k in (p[0], p[3]) if k}
        self.unset = set(opts.get('address_unset') or ())
        self.remember = remember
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
                    if self.remember:
                        self.remember(got)
                    if value and not hmac.compare_digest(str(value).encode(), got.encode()):
                        source = 'differs'
                    else:
                        value, source = got, 'broker'
                else:
                    down = self._first and self._unreachable()
            self.opts[key], self.source[key] = value, source
            self._say(label, source)
            if url_key:
                url, usrc = self.own.get(url_key), 'option'
                if source == 'broker' and url_key in self.unset:
                    row = self._ask(self.client.find_addon, addon)
                    got = row.get('url') if isinstance(row, dict) else None
                    if isinstance(got, str) and got.startswith(('http://', 'https://')):
                        url, usrc = got.rstrip('/'), 'broker'
                self.opts[url_key], self.source[url_key] = url, usrc
                self._say(label.rsplit(' ', 1)[0] + ' address', usrc)
        self._first = False
        return dict(self.source)

"""Ask the Orchestrator broker for the IH Tasks token and address; fall back to the add-on's own options (broker migration 2/5).
Compare first: the broker's token is used only when it equals the option, or the option is empty. If it differs, the option stays.
The address comes from the broker only when the token does, so the two stay a pair. Nothing here raises, and only the words
'broker', 'option' or 'differs' are logged, never a value.
Not configured (no broker_url / broker_key), broker off, wrong key or down -> the options are used, exactly as before."""
import hmac
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402
import tasks_client  # noqa: E402

MODULE = 'ih_work'
SECRET_NAME = 'ih_tasks_api_token'
ADDRESS_ADDON = 'ih_tasks'


class LinkedTasksClient(tasks_client.TasksClient):
    """A TasksClient that asks the broker again before every request, so a broker that starts after this add-on is picked up.
    The broker client keeps answers for 60 s and failures for 30 s. `secrets` (the log scrub list) gets every broker token used."""

    def __init__(self, opts, log=print, client=None, opener=None, secrets=None):
        self.own_url, self.own_token = opts.get('tasks_api_url'), opts.get('tasks_api_token')
        super().__init__(self.own_url, self.own_token, opener)
        self.log, self.secrets, self.broker = log, secrets, client
        self._seen = {}
        self.linked = bool(opts.get('broker_url') and opts.get('broker_key'))
        if client is None and self.linked:
            # no stale values: when the broker gives no answer, the options are used
            self.broker = _broker.Broker(opts['broker_url'], MODULE, opts['broker_key'], stale_ok=False)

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
        """Set url and token for the next request. -> {'token': ..., 'url': ...}, each 'broker' | 'option' | 'differs'. Never raises."""
        token, source = (self.own_token or '').strip(), 'option'
        url, url_source = (self.own_url or '').strip().rstrip('/'), 'option'
        if self.linked:
            got = self._ask(self.broker.get_secret, SECRET_NAME)
            got = got.strip() if isinstance(got, str) else ''
            if got:
                if token and not hmac.compare_digest(token.encode(), got.encode()):
                    source = 'differs'
                else:
                    token, source = got, 'broker'
                    if self.secrets is not None and got not in self.secrets:
                        self.secrets.append(got)
        if source == 'broker':
            row = self._ask(self.broker.find_addon, ADDRESS_ADDON)
            found = row.get('url') if isinstance(row, dict) else None
            if isinstance(found, str) and found.startswith(('http://', 'https://')):
                url, url_source = found.rstrip('/'), 'broker'
        self.url, self.token = url, token
        self._say('tasks token', source)
        self._say('tasks address', url_source)
        return {'token': source, 'url': url_source}

    def _call(self, method, path, body=None):
        self.refresh()
        return super()._call(method, path, body)

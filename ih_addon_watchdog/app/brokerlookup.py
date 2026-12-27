"""Ask the Orchestrator broker for the IH Tasks token/address and the Discord bot token; fall back to the add-on's own options
(broker migration 2/5). Compare first: a broker token is used only when it equals the option, or the option is empty. If it differs,
the option stays. The Tasks address comes from the broker only when the Tasks token does, so the two stay a pair. The dm_bots tokens
are never looked up. Nothing here raises, and only the words 'broker', 'option' or 'differs' are logged, never a value.
Not configured (no broker_url / broker_key), broker off, wrong key or down -> the options are used, exactly as before."""
import hmac
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402

MODULE = 'ih_addon_watchdog'
TASKS_SECRET = 'ih_tasks_api_token'
DISCORD_SECRET = 'discord_bot_token'
ADDRESS_ADDON = 'ih_tasks'


class Lookup:
    """apply(opts) is called on every freshly read options dict. The broker client keeps answers for 60 s and failures for 30 s."""

    def __init__(self, log=print, client=None):
        self.log, self.client = log, client
        self._key, self._seen = None, {}

    def _get_client(self, url, key):
        if self.client is not None:
            return self.client
        if self._key != (url, key):
            # no stale values: when the broker gives no answer, the options are used
            self._key, self._made = (url, key), _broker.Broker(url, MODULE, key, stale_ok=False)
        return self._made

    def _say(self, label, source):
        if self._seen.get(label) != source:      # one line, and again only when it changes
            self._seen[label] = source
            self.log('%s: %s' % (label, source))

    def _ask(self, fn, name):
        try:
            return fn(name)
        except Exception:
            return None

    def _pick(self, client, name, own):
        """-> (token, 'broker' | 'option' | 'differs')."""
        got = self._ask(client.get_secret, name) if client is not None else None
        got = got.strip() if isinstance(got, str) else ''
        if not got:
            return own, 'option'
        mine = own.strip() if isinstance(own, str) else ''
        if mine and not hmac.compare_digest(mine.encode(), got.encode()):
            return own, 'differs'
        return got, 'broker'

    def apply(self, opts):
        """Updates opts in place and returns it. Never raises."""
        url, key = opts.get('broker_url'), opts.get('broker_key')
        client = None
        if url and key:
            try:
                client = self._get_client(url, key)
            except Exception:
                client = None
        opts['tasks_token'], tasks = self._pick(client, TASKS_SECRET, opts.get('tasks_token', ''))
        address = 'option'
        if tasks == 'broker':
            row = self._ask(client.find_addon, ADDRESS_ADDON)
            found = row.get('url') if isinstance(row, dict) else None
            if isinstance(found, str) and found.startswith(('http://', 'https://')):
                opts['tasks_url'], address = found.rstrip('/'), 'broker'
        opts['discord_bot_token'], discord = self._pick(client, DISCORD_SECRET, opts.get('discord_bot_token', ''))
        self._say('tasks token', tasks)
        self._say('tasks address', address)
        self._say('discord token', discord)
        return opts

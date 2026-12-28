"""Ask the Orchestrator broker for the shared Discord bot token; fall back to the add-on's own option (broker migration 3/5).
Compare first: the broker's token is used only when it equals the option, or the option is empty. If it differs, the option stays,
so the wrong bot is never used. Nothing here raises, and only the words 'broker', 'option' or 'differs' are logged, never a value.
Not configured (no broker_url / broker_key), broker off, wrong key or down -> the option is used, exactly as before."""
import hmac
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402

MODULE = 'ih_jobs'
SECRET_NAME = 'discord_bot_token'
REFRESH_S = 60


class Lookup:
    """refresh() sets opts['discord_token'] (plugins read it from the same dict); the owner's own value is remembered, so a fallback restores it.
    `secrets` is the plugin host's scrub list: set it so that a token which arrives later is scrubbed from plugin logs and errors too."""

    def __init__(self, opts, log=print, client=None):
        self.opts, self.log, self.client = opts, log, client
        self.own = opts.get('discord_token') or ''
        self.secrets = None
        url, key = opts.get('broker_url'), opts.get('broker_key')
        self.configured = bool(url and key)
        self._seen = None
        if client is None and self.configured:
            # no stale values: when the broker gives no answer, the option is used
            self.client = _broker.Broker(url, MODULE, key, stale_ok=False)

    def refresh(self):
        """-> 'broker' | 'option' | 'differs'. Never raises."""
        token, source = self.own, 'option'
        if self.configured:
            try:
                got = self.client.get_secret(SECRET_NAME)
            except Exception:
                got = None
            if isinstance(got, str) and got:
                if self.own and not hmac.compare_digest(self.own.encode(), got.encode()):
                    source = 'differs'
                else:
                    token, source = got, 'broker'
        if token and self.secrets is not None and token not in self.secrets:
            self.secrets.append(token)      # before the plugins can see it
        self.opts['discord_token'] = token
        if source != self._seen:      # one line, and again only when it changes
            self._seen = source
            self.log('discord token: %s' % source)
        return source

    def start(self, every=REFRESH_S, sleep=time.sleep):
        """Keep the value current in a background thread (only when the broker is configured). Call refresh() once first."""
        if not self.configured:
            return None

        def loop():
            while True:
                sleep(every)
                self.refresh()
        t = threading.Thread(target=loop, daemon=True, name='broker')
        t.start()
        return t

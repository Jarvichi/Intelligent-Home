"""Ask the Orchestrator broker first for the Claude-inbox token and address; fall back to the add-on's own options.
Pilot of the broker pattern (task #621). Nothing here raises, and no secret value is ever logged.
Not configured (no broker_url / broker_key), broker off, wrong key or down -> the old options are used, exactly as before."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ihlib import broker as _broker  # noqa: E402

MODULE = 'ih_tasks'
SECRET_NAME = 'ih_tasks_inbox_token'
INBOX_ADDON = 'ih_orchestration_inbox'

_client = {'key': None, 'obj': None}


def _get_client(opts):
    """One Broker per (url, key), so its 60 s cache and failure memory survive between passes."""
    k = (opts.get('broker_url') or '', opts.get('broker_key') or '')
    if _client['key'] != k:
        _client['key'], _client['obj'] = k, _broker.Broker(k[0], MODULE, k[1])
    return _client['obj']


def effective(opts, log=print, client=None, seen=None):
    """-> a copy of opts with inbox_url / inbox_token taken from the broker when it answers, else left as the options. Adds 'inbox_source'
    ({'token': 'broker'|'option', 'url': ...}). Logs one line per source, and again only when the source changes."""
    out = dict(opts)
    src = {'token': 'option', 'url': 'option'}
    why = ''
    if not (opts.get('broker_url') and opts.get('broker_key')):
        why = 'broker not set up'
    else:
        try:
            b = client or _get_client(opts)
            tok = b.get_secret(SECRET_NAME)
            row = b.find_addon(INBOX_ADDON)
            url = row.get('url') if isinstance(row, dict) and isinstance(row.get('url'), str) and row.get('url') else None
            if tok:
                out['inbox_token'], src['token'] = tok, 'broker'
            if url:
                out['inbox_url'], src['url'] = url, 'broker'
            if not tok or not url:
                why = str(getattr(b, 'last_error', None) or 'no answer')[:40]
        except Exception as e:
            why = e.__class__.__name__
    out['inbox_source'] = src
    state = (src['token'], src['url'], why)
    if seen is None:
        seen = _SEEN
    if seen.get('state') != state:
        seen['state'] = state
        for what in ('token', 'url'):
            log('inbox %s: %s' % (what, 'broker' if src[what] == 'broker' else 'option (broker: %s)' % (why or 'no answer')))
    return out


_SEEN = {}

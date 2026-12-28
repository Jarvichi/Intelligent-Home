"""Standard failure lines for the Discord transport (ihlib.log), with the add-on's secrets removed. stdlib only.

Secrets sit at several depths in the options (modules[].signing_key, personas as "name=token,..." or a list), so they are collected from the whole tree."""
import json
import os

from ihlib import log as ihlog

_SECRETS = []


def _walk(v, secret, out):
    if isinstance(v, dict):
        for k, x in v.items():
            # an exact "key" is a channel key (extra_channels), not a secret
            _walk(x, secret or (str(k) != 'key' and (ihlog.is_secret_name(k) or k == 'brain_webhook_id')), out)
    elif isinstance(v, list):
        for x in v:
            _walk(x, secret, out)
    elif secret and isinstance(v, str) and len(v.strip()) >= ihlog.MIN_SECRET_LEN:
        out.append(v.strip())


def _persona_tokens(v):
    """The string form of `personas`: "name=token,name2=token2"."""
    if not isinstance(v, str):
        return []
    found = [part.partition('=')[2].strip() for part in v.split(',')]
    return [t for t in found if len(t) >= ihlog.MIN_SECRET_LEN]


def set_secrets(opts, env=None):
    opts, out = opts or {}, []
    _walk(opts, False, out)
    out += _persona_tokens(opts.get('personas'))
    _walk({'supervisor_token': (os.environ if env is None else env).get('SUPERVISOR_TOKEN', '')}, False, out)
    _SECRETS[:] = out


def load_secrets(path):
    """Read the raw options file. An unreadable file leaves no option secrets: load_options then has none to use either."""
    try:
        with open(path) as f:
            opts = json.load(f)
    except (OSError, ValueError):
        opts = {}
    set_secrets(opts if isinstance(opts, dict) else {})


def secrets():
    return list(_SECRETS)


def report(log, what, exc):
    """'<what> failed: <Type>: <reason>', once a minute per `what`. Never raises."""
    return ihlog.report(log, what, exc, secrets=_SECRETS)


def startup(log, name, version, **facts):
    return ihlog.startup(log, name, version, secrets=_SECRETS, **facts)

"""Standard failure lines for the orchestrator (ihlib.log), with the add-on's secrets removed. stdlib only.

Secrets sit at several depths in the options (ingest_token, mqtt_password, module_keys[].key, shared values), so they are collected from the whole tree."""
import os

from ihlib import log as ihlog

_SECRETS = []


def _walk(v, secret, out):
    if isinstance(v, dict):
        for k, x in v.items():
            _walk(x, secret or ihlog.is_secret_name(k) or str(k) == 'value', out)
    elif isinstance(v, list):
        for x in v:
            _walk(x, secret, out)
    elif secret and isinstance(v, str) and len(v) >= ihlog.MIN_SECRET_LEN:
        out.append(v)


def set_secrets(opts, env=None):
    out = []
    _walk(opts or {}, False, out)
    _walk({'supervisor_token': (os.environ if env is None else env).get('SUPERVISOR_TOKEN', '')}, False, out)
    _SECRETS[:] = out


def secrets():
    return list(_SECRETS)


def report(log, what, exc):
    """'<what> failed: <Type>: <reason>', once a minute per `what`. Never raises."""
    return ihlog.report(log, what, exc, secrets=_SECRETS)


def emit(msg):
    """The default log sink: one print, secrets removed."""
    print(ihlog.scrub(msg, _SECRETS), flush=True)

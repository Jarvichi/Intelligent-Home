"""The standard failure line for jobs and plugins: 'what failed: Type: reason'."""
import os
import urllib.error

from ihlib import log as ihlog

NETWORK_ERRORS = (urllib.error.URLError, ConnectionError, TimeoutError)   # HTTPError is a URLError


def fail(log, what, exc):
    """ihlog.report with the logger's own secrets, so they are removed before the line is cut to length."""
    return ihlog.report(log, what, exc, secrets=getattr(log, 'secrets', ()))


def fail_private(log, what, exc):
    """For plugins whose log must never hold names, subjects or file names: a network error keeps its reason
    ('HTTP Error 403: Forbidden'); any other error keeps its type and the code line where it happened."""
    if isinstance(exc, NETWORK_ERRORS):
        return fail(log, what, exc)
    tb = exc.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    where = ' at %s:%d' % (os.path.basename(tb.tb_frame.f_code.co_filename), tb.tb_lineno) if tb else ''
    stand_in = type(type(exc).__name__, (Exception,), {})   # same type name, without the message
    return fail(log, what, stand_in('(reason not logged)' + where))

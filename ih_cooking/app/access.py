"""Who may do what on the Cooking page. The sidebar page is open to every household user, so the add-on itself checks.

The Supervisor adds X-Remote-User-Id to every ingress request; Home Assistant says which users are administrators. Anything unclear
(no header, lookup failed) counts as family. Family get only the routes in FAMILY_ROUTES; every other route, including new ones, is admin only."""
import re, time

USER_HEADER = 'X-Remote-User-Id'
ADMIN_TTL = 60
FAMILY_ROUTES = (
    ('GET', r'/me'),
    ('GET', r'/recipes'),
    ('GET', r'/recipes/[a-z0-9-]+'),
    ('GET', r'/plan'),
    ('PUT', r'/plan'),
    ('GET', r'/usual-week'),        # read only: "Fill usual week". Saving it is admin only.
    ('GET', r'/staples'),
    ('PUT', r'/staples/state'),
    ('POST', r'/shopping/preview'),
    ('POST', r'/shopping/apply'),
)
_admins = {'t': 0.0, 'ids': frozenset()}


def get_ha():
    from ihlib.ha import HA
    return HA()   # the add-on's own Supervisor token


def admin_ids_from(users):
    """User ids that are administrators (owner or the system-admin group) from the config/auth/list result. Disabled users are left out."""
    return frozenset(str(u['id']) for u in users or []
                     if isinstance(u, dict) and u.get('id') and u.get('is_active', True) and (u.get('is_owner') or 'system-admin' in (u.get('group_ids') or [])))


def is_admin(headers, ha=None, now=None):
    """True only when Home Assistant says the signed-in user is an administrator."""
    uid = (headers.get(USER_HEADER) or '').strip()
    if not uid or len(uid) > 64:
        return False
    now = time.time() if now is None else now
    if now - _admins['t'] > ADMIN_TTL:
        try:
            _admins['ids'] = admin_ids_from((ha or get_ha()).ws({'type': 'config/auth/list'}))
            _admins['t'] = now
        except Exception:
            return uid in _admins['ids']   # keep the last good answer for a failed refresh; never grant on a first failure
    return uid in _admins['ids']


def family_allowed(method, path):
    return any(method == m and re.fullmatch(pattern, path) for m, pattern in FAMILY_ROUTES)

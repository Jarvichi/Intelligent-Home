"""Meal-plan -> shopping list action (task #354): preview, then apply through the Shopping add-on. stdlib only.

Preview never writes. Apply is DRY unless option shopping_apply_live is true, is held for 2 hours after the shopping list last
changed (the shopping freeze: ticks happen while shopping), and is NEVER retried: when the Shopping add-on's answer is unclear
the page says so and the list must be checked by hand. The Discord notice is the same text the old script.meal_shopping_list sent.
Item text and plan contents are never logged."""
import json
import threading
import time
import urllib.error
import urllib.request

import cookengine
import recipeadmin
import staples

FREEZE_SECONDS = 2 * 3600
DAYS = recipeadmin.DAYS if hasattr(recipeadmin, 'DAYS') else ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
SPECIAL = {'', '-', 'freestyle', 'eating out', 'takeaway', 'leftovers'}
NOTE = '\n\n_Also on the Home Assistant Shopping list._'
_LOCK = threading.Lock()
_UNCLEAR = {'on': False}   # set after an unclear apply; cleared by the next preview (a person has looked at the list)


class Shopping:
    """Minimal authenticated client for the Shopping add-on's /meal/* API."""
    def __init__(self, url, token, opener=None):
        self.url, self.token, self.opener = url.rstrip('/'), token, opener or urllib.request.urlopen

    def post(self, path, body):
        """-> (http code, parsed json or {}). Raises only on network failure or a timeout."""
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), method='POST',
                                     headers={'Authorization': 'Bearer ' + self.token, 'Content-Type': 'application/json'})
        try:
            with self.opener(req, timeout=60) as r:
                return r.status if hasattr(r, 'status') else 200, json.loads(r.read() or b'{}')
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b'{}')
            except ValueError:
                return e.code, {}


def _picks(data, plan):
    """Recipe ids for the planned days (ids or titles in the plan; special values skipped)."""
    by = {}
    for r in recipeadmin.listing(data):
        for k in (r.get('id'), r.get('title')):
            if isinstance(k, str) and k.strip():
                by.setdefault(k.strip().casefold(), set()).add(r['id'])
    out = []
    for d in DAYS:
        v = plan.get(d, '')
        v = v.strip().casefold() if isinstance(v, str) else ''
        if v in SPECIAL:
            continue
        hit = by.get(v, set())
        if len(hit) == 1:
            i = next(iter(hit))
            if i not in out:
                out.append(i)
    return out


def _frozen(st, now):
    """-> (frozen, text). The Home Assistant list entity changes whenever an item is added or ticked; within 2 h we hold."""
    o = st.opts
    entity = o.get('shopping_list_entity') or 'todo.shopping_list'
    if not o.get('ha_token'):
        return True, 'Cannot read the shopping list time, so list changes are held.'
    try:
        row = cookengine.HAClient(o['ha_url'], o['ha_token'], st.opener).call('states/' + entity)
        ts = cookengine.parse_ts((row or {}).get('last_changed'))
    except Exception:
        ts = None
    if ts is None:
        return True, 'Cannot read the shopping list time, so list changes are held.'
    left = FREEZE_SECONDS - (now - ts)
    if left > 0:
        return True, 'The shopping list changed less than 2 hours ago (someone may be shopping). Try again in %d minutes.' % (left // 60 + 1)
    return False, ''


def _client(st):
    o = st.opts
    if not o.get('shopping_url') or not o.get('shopping_token'):
        return None
    return Shopping(o['shopping_url'], o['shopping_token'], st.opener)


def _groups(st):
    cur = staples.state(st.data)['groups']
    return [g for g, v in cur.items() if v['on']]


def _fail(code, text, **extra):
    return code, dict({'ok': False, 'errors': [text]}, **extra)


def preview(st, now=time.time):
    """-> (code, obj). Never writes anything."""
    client = _client(st)
    if client is None:
        return _fail(503, 'The shopping list connection is not set up yet.')
    groups = _groups(st)
    plan = st.plan()[0]
    if not isinstance(plan, dict):
        return _fail(502, 'The meal plan is not available.')
    try:
        code, res = client.post('/meal/preview', {'groups': groups, 'include_completed': False})
    except Exception:
        return _fail(502, 'The shopping add-on did not answer. Try again.')
    if code != 200 or not isinstance(res.get('add'), list):
        return _fail(409 if code == 409 else 502, res.get('error') or 'The shopping preview is not available. Reload and try again.')
    msg = recipeadmin.merge(st.data, _picks(st.data, plan), groups, [], commit=False)
    frozen, why = _frozen(st, now())
    _UNCLEAR['on'] = False
    return 200, {'ok': True, 'add': res['add'], 'skipped': res.get('skipped', []), 'revision': res.get('revision'),
                 'groups': msg['groups'], 'recipes': msg['recipes'], 'frozen': frozen, 'frozen_reason': why,
                 'live': st.opts.get('shopping_apply_live') is True}


def notice(msg):
    return '🛒 ' + msg + NOTE


def apply(st, body, now=time.time):
    """-> (code, obj). One attempt only; an unclear answer is reported, never retried."""
    revision = body.get('revision') if isinstance(body, dict) else None
    if not isinstance(revision, str) or not revision:
        return _fail(422, 'Preview the list first.')
    client = _client(st)
    if client is None:
        return _fail(503, 'The shopping list connection is not set up yet.')
    if not _LOCK.acquire(blocking=False):
        return _fail(409, 'A shopping list change is already running.')
    try:
        if _UNCLEAR['on']:
            return _fail(409, 'The last attempt had an unclear result. Check the shopping list, then preview again.', uncertain=True)
        frozen, why = _frozen(st, now())
        if frozen:
            return _fail(409, why, frozen=True)
        if st.opts.get('shopping_apply_live') is not True:
            return 200, {'ok': True, 'dry_run': True, 'added': 0, 'message': 'Dry run: nothing was added and no message was sent.'}
        groups = _groups(st)
        try:
            code, res = client.post('/meal/apply', {'groups': groups, 'include_completed': False, 'revision': revision})
        except Exception:   # timeout or dropped connection: the list may or may not have changed
            _UNCLEAR['on'] = True
            return _fail(502, 'The result is unclear. Check the shopping list before trying again.', uncertain=True)
        if code == 200 and res.get('ok') is True:
            sent = False
            try:
                plan = st.plan()[0]
                m = recipeadmin.merge(st.data, _picks(st.data, plan), groups, [], commit=False)
                c = st.opts['cook']
                if m['message'] and c.get('discord_token') and c.get('owner_dm'):
                    cookengine.DiscordClient(c['discord_token'], st.opener).dm(c['owner_dm'], notice(m['message']))
                    sent = True
            except Exception:
                sent = False
            return 200, {'ok': True, 'added': res.get('added', 0), 'notice_sent': sent}
        if res.get('uncertain') is True or code >= 500 and not res:
            _UNCLEAR['on'] = True
            return _fail(502, 'The result is unclear. Check the shopping list before trying again.', uncertain=True, added=res.get('added', 0))
        if code == 403:
            return _fail(409, 'The shopping add-on has list changes switched off.')
        return _fail(409, res.get('error') or 'The plan or list changed. Preview again.', added=res.get('added', 0))
    finally:
        _LOCK.release()

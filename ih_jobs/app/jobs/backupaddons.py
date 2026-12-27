"""Job backupaddons: keep the Home Assistant backup add-on list in step with the installed add-ons.
Home Assistant can only back up "all add-ons" or a fixed list, so a new add-on would be silently left out of the nightly backup.
This job reads the installed add-ons (Supervisor GET /addons), drops the skip list (option skip_addons), compares with the HA backup settings
(websocket backup/config/info) and publishes sensor.backup_addons_list, logging what it would add or remove.
It WRITES the list (websocket backup/config/update) only when the job is live (backupaddons in live_jobs, plus the usual gates) and the list differs.
Dry (the default): read only."""
import datetime

from ihlib.ha import HA

ENTITY = 'sensor.backup_addons_list'
DEFAULT_SKIP = 'playwright-browser,ytuner'


def ws_call(ctx, msg):
    return HA(token=ctx.token).ws(msg)


def skip_list(ctx):
    raw = str(ctx.opts.get('skip_addons') or '').strip() or DEFAULT_SKIP
    return [s.strip() for s in raw.split(',') if s.strip()]


def is_skipped(slug, skips):
    """A skip entry matches the full slug or the part after the repository prefix (abc123_name -> name)."""
    short = slug.split('_', 1)[1] if '_' in slug else slug
    return any(s == slug or s == short for s in skips)


def installed(ctx):
    return sorted(a['slug'] for a in ctx.supervisor('addons')['data']['addons'])


def plan(slugs, skips, cb):
    """-> (want, have, added, removed, same). cb = the HA create_backup settings. 'Include all add-ons' counts as different (a fixed list is wanted)."""
    want = sorted(s for s in slugs if not is_skipped(s, skips))
    all_on = bool(cb.get('include_all_addons'))
    have = [] if all_on else sorted(cb.get('include_addons') or [])
    return want, have, [s for s in want if s not in have], [s for s in have if s not in want], (not all_on and have == want)


def publish(ctx, state, want, have, added, removed, skips):
    attrs = dict(friendly_name='Backup add-on list', icon='mdi:backup-restore', want_count=len(want), have_count=len(have), skipped=skips,
                 added=added, removed=removed, updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
    ctx.set_state(ENTITY, state, attrs)


def run(ctx, installed_fn=None, ws_fn=None):
    """One run. Returns True; raises on failure (a Supervisor or websocket error), so the scheduler retries."""
    ws_fn = ws_fn or ws_call
    skips = skip_list(ctx)
    slugs = (installed_fn or installed)(ctx)
    if not slugs:
        raise RuntimeError('Supervisor listed no add-ons; nothing changed')   # never write an empty backup list
    cb = ws_fn(ctx, {'type': 'backup/config/info'})['config']['create_backup']
    want, have, added, removed, same = plan(slugs, skips, cb)
    if same:
        ctx.log('backupaddons: backup add-on list up to date (%d add-ons)' % len(want))
        publish(ctx, 'ok', want, have, [], [], skips)
        return True
    ctx.log('backupaddons: %d add-ons wanted (now %s); add %s, remove %s' % (
        len(want), 'ALL add-ons' if cb.get('include_all_addons') else '%d listed' % len(have), added, removed))
    if ctx.dry:
        ctx.log('[DRY] would write the backup add-on list (%d add-ons)' % len(want))
        publish(ctx, 'would_change', want, have, added, removed, skips)
        return True
    ws_fn(ctx, {'type': 'backup/config/update', 'create_backup': {'include_all_addons': False, 'include_addons': want}})
    ctx.log('backupaddons: written (%d add-ons)' % len(want))
    publish(ctx, 'changed', want, want, added, removed, skips)
    return True

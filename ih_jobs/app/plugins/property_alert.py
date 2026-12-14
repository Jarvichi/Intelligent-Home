"""property_alert: a Discord DM for each NEW home for sale in the saved Rightmove search (ih_data topic `property_search`). Polls about twice a day.
The search itself (area, max price, min bedrooms, radius) and the RapidAPI key and quota live in the ih_data add-on options, not here: this plugin only reads
the hub (add-on options data_url + data_token; the hub client needs the topic) and remembers which listing ids it has already seen.
Rules:
  * The FIRST run (and the first run after the saved search changes: the hub's search_id differs) records what is there as seen and sends NOTHING (no flood).
  * While the hub says `paused: true` (the toggle on the ih_data Property page) nothing is sent: new and pending listings are recorded as seen, so resuming does not flood.
  * A listing id is alerted at most once, ever. Its row is marked sent BEFORE the DM goes out and put back to pending only if the send fails (a crash loses an
    alert, it never repeats one). A pending listing is retried on the next run while it is still in the hub answer.
  * One short DM per new listing (price, bedrooms, type, address, Rightmove link). More than max_per_run new at once: the newest max_per_run are sent and one
    line says how many more there were (they are marked seen).
Settings (JSON in plugins[].settings):
  user_id, token_option   Discord user id to DM; add-on option holding the bot token (default discord_token)
  minutes                 poll interval, default 720 (twice a day). A restart polls once at once; the hub keeps its own cache, so that costs no quota.
  max_per_run             default 5
  sample                  dry run only: how many of the newest listings to show as sample messages while the baseline is not recorded yet (default 1)
Table (own database /data/property_alert/property_alert.db): seen(id, first_seen, state baseline|pending|sent, price), meta(key, value). No secrets, no addresses.
Dry: reads the hub (read only), logs what it would record or send, writes nothing, sends nothing. Logs counts only, never addresses."""
import os

from ihlib import db as ihdb

NAME = 'property_alert'
SCHEDULE = {'kind': 'every', 'minutes': 720}
DEFAULTS = {'user_id': '', 'token_option': 'discord_token', 'minutes': 720, 'max_per_run': 5, 'sample': 1}
DB_NAME = 'property_alert.db'
HUB_TIMEOUT = 30
LINK_PREFIX = 'https://www.rightmove.co.uk/properties/'
MIGRATIONS = [
    (1, 'CREATE TABLE seen(id TEXT PRIMARY KEY, first_seen REAL NOT NULL, state TEXT NOT NULL, price INTEGER)'),
    (2, 'CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)'),
]
_DBS = {}


def _db(folder):
    if folder not in _DBS:
        os.makedirs(folder, exist_ok=True)
        _DBS[folder] = ihdb.DB(os.path.join(folder, DB_NAME), MIGRATIONS, accept_fresh=True)
    return _DBS[folder]


def fetch(ctx):
    """-> the hub's data dict, or None (reason logged, no private values). Never raises."""
    url = str(ctx.option('data_url') or '').strip().rstrip('/')
    tok = str(ctx.option('data_token') or '').strip()
    if not tok or not url.startswith(('http://', 'https://')):
        ctx.log('skipped: add-on options data_url and data_token are not set')
        return None
    try:
        doc = ctx.http.get_json('%s/data/property_search' % url, headers={'Authorization': 'Bearer ' + tok}, timeout=HUB_TIMEOUT)
    except Exception as e:
        ctx.log('data hub failed: ' + type(e).__name__)
        return None
    data = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
    if not isinstance(data, dict) or not isinstance(data.get('listings'), list):
        ctx.log('data hub gave no usable answer')
        return None
    if not data.get('configured', True):
        ctx.log('property_search is not set up in ih_data: ' + str(data.get('notice') or '')[:120])
        return None
    if data.get('stale') or doc.get('stale'):
        ctx.log('hub answer is stale (' + str(data.get('notice') or 'no notice')[:100] + ')')
    return data


def clean_listings(data):
    """Listings with a numeric id and a rightmove.co.uk link only, duplicates dropped, oldest first (so DMs go out in the order they appeared)."""
    out, seen = [], set()
    for r in data.get('listings') or []:
        if not isinstance(r, dict):
            continue
        i = str(r.get('id') or '')
        if not i.isdigit() or i in seen or not str(r.get('url') or '').startswith(LINK_PREFIX):
            continue
        seen.add(i)
        out.append(r)
    out.sort(key=lambda r: (str(r.get('added') or ''), int(r['id'])))
    return out


def message(r):
    """One short DM, one emoji."""
    beds = '%s bed ' % r['beds'] if isinstance(r.get('beds'), int) else ''
    kind = (r.get('type') or 'home').lower()
    head = ('\U0001f3e0 %s: %s, %s%s' % ('Price cut' if r.get('update') == 'price_reduced' else 'New', r.get('price_text') or 'price not shown', beds, kind)).rstrip(', ')
    return head + '\n' + str(r.get('address') or 'address not shown') + '\n' + r['url']


def run(ctx):
    s = ctx.settings
    if not s['user_id']:
        ctx.log('not configured (needs user_id in settings)')
        return False
    data = fetch(ctx)
    if data is None:
        return False
    rows = clean_listings(data)
    sid = str((data.get('search') or {}).get('search_id') or '')
    now = ctx.now.timestamp()
    db = None if ctx.dry and not os.path.exists(os.path.join(ctx.state.folder, DB_NAME)) else _db(ctx.state.folder)
    known = {r[0]: r[1] for r in db.con.execute('SELECT id, state FROM seen')} if db else {}
    meta = dict(db.con.execute('SELECT key, value FROM meta').fetchall()) if db else {}
    baseline = meta.get('search_id') != sid or meta.get('initialised') != '1'
    if baseline:
        if ctx.dry:
            ctx.log('[DRY] first run for this search: would record %d listings as already seen and send nothing' % len(rows))
            for r in rows[::-1][:max(0, int(s['sample']))]:
                ctx.discord.dm(s['user_id'], message(r), token_option=s['token_option'])   # logged only (dry): shows what a new listing would look like
            return True
        db = db or _db(ctx.state.folder)
        with db.tx() as c:
            c.execute('DELETE FROM seen')
            c.executemany('INSERT INTO seen(id, first_seen, state, price) VALUES (?,?,?,?)', [(r['id'], now, 'baseline', r.get('price')) for r in rows])
            c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('search_id', ?)", (sid,))
            c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('initialised', '1')")
        ctx.log('first run for this search: recorded %d listings as seen, no DMs' % len(rows))
        return True
    todo = [r for r in rows if known.get(r['id']) in (None, 'pending')]
    new = [r for r in todo if r['id'] not in known]
    ctx.log('%d listings, %d new, %d to retry' % (len(rows), len(new), len(todo) - len(new)))
    if not todo:
        return True
    if data.get('paused') is True:               # paused on the ih_data Property page: record as seen, send nothing, so resuming never floods
        if ctx.dry:
            ctx.log('[DRY] paused: would record %d listings as seen and send nothing' % len(todo))
            return True
        with db.tx() as c:
            c.executemany('INSERT OR REPLACE INTO seen(id, first_seen, state, price) VALUES (?,?,?,?)', [(r['id'], now, 'baseline', r.get('price')) for r in todo])
        ctx.log('paused: recorded %d listings as seen, no DMs' % len(todo))
        return True
    cap = max(1, int(s['max_per_run']))
    send, extra = todo[-cap:], todo[:-cap]      # rows are oldest first: keep the newest `cap`
    if ctx.dry:
        for r in send:
            ctx.discord.dm(s['user_id'], message(r), token_option=s['token_option'])
        if extra:
            ctx.discord.dm(s['user_id'], '\U0001f3e0 and %d more new homes in the saved search' % len(extra), token_option=s['token_option'])
        return True
    with db.tx() as c:                          # the extras are marked seen without a DM
        c.executemany('INSERT OR REPLACE INTO seen(id, first_seen, state, price) VALUES (?,?,?,?)', [(r['id'], now, 'sent', r.get('price')) for r in extra])
    failed = 0
    for r in send:
        with db.tx() as c:                      # marked sent BEFORE the DM: a crash can lose an alert but never repeat one
            c.execute('INSERT OR REPLACE INTO seen(id, first_seen, state, price) VALUES (?,?,?,?)', (r['id'], now, 'sent', r.get('price')))
        try:
            ctx.discord.dm(s['user_id'], message(r), token_option=s['token_option'])
        except Exception as e:
            failed += 1
            with db.tx() as c:
                c.execute("UPDATE seen SET state = 'pending' WHERE id = ?", (r['id'],))
            ctx.log('DM failed (%s), will retry next run' % type(e).__name__)
    if extra and failed < len(send):
        try:
            ctx.discord.dm(s['user_id'], '\U0001f3e0 and %d more new homes in the saved search' % len(extra), token_option=s['token_option'])
        except Exception as e:
            ctx.log('summary DM failed (%s)' % type(e).__name__)
    ctx.log('sent %d DMs%s' % (len(send) - failed, ', %d more summarised' % len(extra) if extra else ''))
    return failed == 0

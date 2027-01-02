"""property_alert: a Discord DM for each NEW home for sale in the saved Rightmove search (ih_data topic `property_search`). Polls about twice a day.
The saved search (area, prices, bedrooms, radius, days) and the pause switch are owned ONLY by THIS plugin (edited on the Jobs property_alert page, stored in meta);
ih_data is only the data adapter and the RapidAPI key and quota stay in its options. The plugin sends the saved search to the hub as query parameters
(add-on options data_url + data_token) and remembers which listing ids it has already seen. With no saved search here it logs 'not set up' and does nothing.
Rules:
  * The FIRST run (and the first run after the saved search changes: our own search_id differs) records what is there as seen and sends NOTHING (no flood).
  * While paused (the plugin's own switch, default not paused) nothing is sent: new and pending listings are recorded as seen, so resuming does not flood.
  * A listing id is alerted at most once, ever. Its row is marked sent BEFORE the DM goes out and put back to pending only if the send fails (a crash loses an
    alert, it never repeats one). A pending listing is retried on the next run while it is still in the hub answer.
  * One short DM per new listing (price, bedrooms, type, address, Rightmove link). More than max_per_run new at once: the newest max_per_run are sent and one
    line says how many more there were (they are marked seen).
  * Two sources: Rightmove and Zoopla (the same hub topic with source=zoopla), fetched separately; one failing leaves the other working and its seen rows untouched.
    Zoopla ids are stored with a 'z' prefix. Each source has its own silent first run, so switching Zoopla on sends nothing.
  * The same home on both sites is alerted once: same price, bedrooms and street (seen.key); one row pairs with one row (seen.twin).
Settings (JSON in plugins[].settings):
  channel_id              optional Discord channel id: when set, each alert is ONE post in that channel, starting with an @-mention of every id in user_id (empty = DM each id)
  user_id, token_option   Discord user id(s) to DM: one id, or several separated by commas and/or spaces ("111, 222"; a JSON list also works); add-on option holding the bot token (default discord_token)
                          Every alert goes to every recipient. The listing is marked sent first; it goes back to pending only if the DM failed for ALL recipients. If some got it and some
                          did not, it stays sent (nobody is sent it twice) and a count-only line is logged.
  minutes                 poll interval, default 720 (twice a day). A restart polls once at once; the hub keeps its own cache, so that costs no quota.
  max_per_run             default 5
  zoopla                  1 (default) = also search Zoopla, 0 = Rightmove only
  sample                  dry run only: how many of the newest listings to show as sample messages while the baseline is not recorded yet (default 1)
Tables (own database /data/property_alert/property_alert.db): seen(id, first_seen, state baseline|pending|sent, price), meta(key, value; search = JSON, paused = 0|1, search_id,
initialised, fetched_at, cached), listings(id, json, price, added, state) = the last fetched snapshot, shown on the Jobs page without calling the hub. No secrets.
Dry: reads the hub (read only), logs what it would record or send, writes nothing, sends nothing. Logs counts only, never addresses."""
from logfail import fail_private
import hashlib
import json
import os
import re
import urllib.parse

from ihlib import db as ihdb

NAME = 'property_alert'
SCHEDULE = {'kind': 'every', 'minutes': 720}
DEFAULTS = {'user_id': '', 'channel_id': '', 'token_option': 'discord_token', 'minutes': 720, 'max_per_run': 5, 'sample': 1, 'zoopla': 1}
DB_NAME = 'property_alert.db'
HUB_TIMEOUT = 30
LINK_PREFIX = 'https://www.rightmove.co.uk/properties/'
ZOOPLA_PREFIX = 'https://www.zoopla.co.uk/for-sale/details/'
SOURCES = ('rightmove', 'zoopla')
MIGRATIONS = [
    (1, 'CREATE TABLE seen(id TEXT PRIMARY KEY, first_seen REAL NOT NULL, state TEXT NOT NULL, price INTEGER)'),
    (2, 'CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)'),
    (3, 'CREATE TABLE listings(id TEXT PRIMARY KEY, json TEXT NOT NULL, price INTEGER, added TEXT, state TEXT NOT NULL)'),
    (4, 'ALTER TABLE seen ADD COLUMN key TEXT'),
    (5, 'ALTER TABLE seen ADD COLUMN twin TEXT'),
]
RADII = (0.0, 0.25, 0.5, 1.0, 3.0, 5.0, 10.0, 15.0, 20.0, 30.0, 40.0)
ADDED_DAYS = (1, 3, 7, 14)
_CTRL = re.compile(r'[\x00-\x1f\x7f-\x9f]')
SEARCH_KEYS = ('area', 'min_price', 'max_price', 'min_beds', 'radius', 'added_days')
_DBS = {}


def _db(folder):
    if folder not in _DBS:
        os.makedirs(folder, exist_ok=True)
        _DBS[folder] = ihdb.DB(os.path.join(folder, DB_NAME), MIGRATIONS, accept_fresh=True)
    return _DBS[folder]


def recipients(value):
    """user_id setting -> list of distinct id strings (digits only), order kept. Accepts '1', '1, 2', '1 2', a list or an int; junk entries are dropped."""
    if isinstance(value, (list, tuple)):
        parts = [str(v) for v in value]
    else:
        parts = re.split(r'[,\s;]+', str(value or ''))
    out = []
    for p in parts:
        p = p.strip()
        if p.isdigit() and p not in out:
            out.append(p)
    return out


def send_all(ctx, ids, text):
    """Deliver text. With setting channel_id: ONE channel post prefixed with a <@id> mention for every id (no ids at all: no prefix). Otherwise a DM to every id.
    -> number of deliveries that worked (1 or 0 for a channel post; exceptions are counted, never logged with ids)."""
    chan = str(ctx.settings.get('channel_id') or '').strip()
    if chan:
        try:
            ctx.discord.post(chan, ' '.join('<@%s>' % i for i in ids) + ('\n' if ids else '') + text, token_option=ctx.settings['token_option'])
            return 1
        except Exception:
            return 0
    ok = 0
    for uid in ids:
        try:
            ctx.discord.dm(uid, text, token_option=ctx.settings['token_option'])
            ok += 1
        except Exception:
            pass
    return ok


def clean_override(d, strict=False):
    """Edited search form -> {area, min_price, max_price, min_beds, radius, added_days}. strict: a bad value raises ValueError(plain reason); otherwise it is dropped (empty dict).
    Same rules as ih_data's provider, so the hub accepts what is saved here."""
    def bad(why):
        if strict:
            raise ValueError(why)
        return None
    if not isinstance(d, dict):
        return bad('Send the search as a form.') or {}
    area = d.get('area')
    area = ' '.join(_CTRL.sub(' ', area).split())[:60] if isinstance(area, str) else ''
    if not area:
        return bad('Give an area or a Rightmove identifier.') or {}
    out = {'area': area}
    for key, lo, hi, cast, label in (('min_price', 0, 100_000_000, int, 'Min price'), ('max_price', 0, 100_000_000, int, 'Max price'), ('min_beds', 0, 20, int, 'Min bedrooms'),
                                     ('radius', 0.0, 40.0, float, 'Radius'), ('added_days', 1, 14, int, 'Days added')):
        v = d.get(key, 0 if cast is int and key != 'added_days' else None)
        if key == 'radius' and v is None:
            v = 3.0
        if key == 'added_days' and v is None:
            v = 7
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            return bad(label + ' must be a number.') or {}
        try:
            n = cast(float(v))
        except ValueError:
            return bad(label + ' must be a number.') or {}
        if not lo <= n <= hi:
            return bad('%s must be between %s and %s.' % (label, lo, hi)) or {}
        out[key] = n
    if out['radius'] not in RADII:
        return bad('Radius must be one of: ' + ', '.join('%g' % r for r in RADII) + ' miles.') or {}
    if out['added_days'] not in ADDED_DAYS:
        return bad('Days added must be 1, 3, 7 or 14.') or {}
    return out


def search_id(search, ident=None):
    """Same formula as ih_data's saved-search signature: sha1 of [ident or area, min_price, max_price, min_beds, radius, added_days], first 10 hex characters."""
    sig = json.dumps([ident or search['area'].lower(), search['min_price'], search['max_price'], search['min_beds'], search['radius'], search['added_days']], sort_keys=True)
    return hashlib.sha1(sig.encode()).hexdigest()[:10]


def get_meta(db):
    return dict(db.con.execute('SELECT key, value FROM meta').fetchall())


def read_search(meta):
    """The saved search from a meta dict -> dict, or None (never saved or damaged)."""
    try:
        d = json.loads(meta.get('search') or '')
    except ValueError:
        return None
    o = clean_override(d)
    return o or None


def local_paused(meta):
    """The plugin's own pause switch; not paused until it is set."""
    return meta.get('paused') == '1'


def save_search(folder, body):
    """Validate and store the search. Raises ValueError(plain reason). -> the cleaned search."""
    o = clean_override(body, strict=True)
    with _db(folder).tx() as c:
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('search', ?)", (json.dumps(o, sort_keys=True),))
    return o


def set_paused(folder, value):
    with _db(folder).tx() as c:
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('paused', ?)", ('1' if value else '0',))


def read_snapshot(folder):
    """What the Jobs page shows, from the plugin's own database only: the saved search, the pause switch and the last fetched listings."""
    if not os.path.exists(os.path.join(folder, DB_NAME)):
        return {'search': None, 'paused': False, 'rows': [], 'fetched_at': None, 'cached': None}
    db = _db(folder)
    meta = get_meta(db)
    rows = []
    for jid, js, state in db.con.execute('SELECT id, json, state FROM listings'):
        try:
            r = json.loads(js)
        except ValueError:
            continue
        if isinstance(r, dict):
            r['state'] = state
            rows.append(r)
    try:
        fetched = float(meta['fetched_at'])
    except (KeyError, ValueError):
        fetched = None
    return {'search': read_search(meta), 'paused': local_paused(meta), 'rows': rows, 'fetched_at': fetched,
            'cached': None if 'cached' not in meta else meta['cached'] == '1'}


def _status(r, seen_state):
    if seen_state == 'sent':
        return 'alerted'
    if r.get('update') == 'price_reduced':
        return 'price_cut'
    return 'new' if seen_state == 'pending' else 'listed'


def record_snapshot(db, rows, data, now):
    """Replace the listings table with the rows just fetched, each with its alert status. Call after the seen table is up to date."""
    st = dict(db.con.execute('SELECT id, state FROM seen').fetchall())
    with db.tx() as c:
        c.execute('DELETE FROM listings')
        c.executemany('INSERT INTO listings(id, json, price, added, state) VALUES (?,?,?,?,?)',
                      [(r['id'], json.dumps(r, sort_keys=True), r.get('price') if isinstance(r.get('price'), int) else None, str(r.get('added') or ''), _status(r, st.get(r['id']))) for r in rows])
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('fetched_at', ?)", (str(now),))
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('cached', ?)", ('1' if data.get('cached') is True else '0',))


def fetch(ctx, search=None, source='rightmove'):
    """-> the hub's data dict, or None (reason logged, no private values). Never raises. search (the saved search, required) goes to the hub as query parameters."""
    if not search:
        ctx.log('not set up: no search saved on the Jobs page')
        return None
    url = str(ctx.option('data_url') or '').strip().rstrip('/')
    tok = str(ctx.option('data_token') or '').strip()
    if not tok or not url.startswith(('http://', 'https://')):
        ctx.log('skipped: add-on options data_url and data_token are not set')
        return None
    try:
        query = '?' + urllib.parse.urlencode(dict({k: search[k] for k in SEARCH_KEYS}, **({} if source == 'rightmove' else {'source': source})))
        doc = ctx.http.get_json('%s/data/property_search%s' % (url, query), headers={'Authorization': 'Bearer ' + tok}, timeout=HUB_TIMEOUT)
    except Exception as e:
        fail_private(ctx.log, 'data hub', e)
        return None
    data = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
    if source != 'rightmove' and isinstance(data, dict) and data.get('source') != source:
        ctx.log('data hub has no %s source yet' % source)
        return None
    if not isinstance(data, dict) or not isinstance(data.get('listings'), list):
        ctx.log('data hub gave no usable answer')
        return None
    if not data.get('configured', True):
        ctx.log('property_search is not set up in ih_data: ' + str(data.get('notice') or '')[:120])
        return None
    if data.get('stale') or doc.get('stale'):
        ctx.log('hub answer is stale (' + str(data.get('notice') or 'no notice')[:100] + ')')
    return data


def clean_listings(data, source='rightmove'):
    """Listings with a numeric id and a link to their own site only, duplicates dropped, oldest first (so DMs go out in the order they appeared).
    Zoopla ids get a 'z' prefix so the two sites cannot clash."""
    out, seen = [], set()
    for r in data.get('listings') or []:
        if not isinstance(r, dict):
            continue
        i = str(r.get('id') or '')
        if not i.isdigit() or i in seen or not str(r.get('url') or '').startswith(LINK_PREFIX if source == 'rightmove' else ZOOPLA_PREFIX):
            continue
        seen.add(i)
        out.append(dict(r, id=i if source == 'rightmove' else 'z' + i, source=source))
    out.sort(key=_order)
    return out


def _order(r):
    return str(r.get('added') or ''), int(r['id'].lstrip('z'))


def source_of(listing_id):
    return 'zoopla' if listing_id.startswith('z') else 'rightmove'


def home_key(r):
    """What marks the same home on both sites: price, bedrooms and the street (first part of the address). None when any is missing (never paired)."""
    street = re.sub(r'[^a-z ]', ' ', str(r.get('address') or '').split(',')[0].lower())
    words = [{'rd': 'road', 'st': 'street', 'ave': 'avenue', 'cl': 'close', 'dr': 'drive', 'ln': 'lane'}.get(w, w) for w in street.split() if len(w) > 1]
    if not words or not isinstance(r.get('price'), int) or not isinstance(r.get('beds'), int):
        return None
    return '%d|%d|%s' % (r['price'], r['beds'], ' '.join(words))


def fetch_all(ctx, search):
    """-> {source: (data, rows)} for each source that answered. Each failure is logged and leaves the other alone."""
    out = {}
    for source in SOURCES if str(getattr(ctx, 'settings', {}).get('zoopla', 1)) not in ('0', 'False', 'false') else SOURCES[:1]:
        data = fetch(ctx, search, source)
        if data is not None:
            out[source] = (data, clean_listings(data, source))
    return out


def message(r):
    """One short DM, one emoji."""
    beds = '%s bed ' % r['beds'] if isinstance(r.get('beds'), int) else ''
    kind = (r.get('type') or 'home').lower()
    head = ('\U0001f3e0 %s: %s, %s%s' % ('Price cut' if r.get('update') == 'price_reduced' else 'New', r.get('price_text') or 'price not shown', beds, kind)).rstrip(', ')
    return head + '\n' + str(r.get('address') or 'address not shown') + '\n' + r['url']


def our_search_id(mine, data):
    """The plugin's own id for the saved search (the hub's resolved identifier, when it gives one, replaces the area text in the formula)."""
    ident = (data.get('search') or {}).get('identifier')
    return search_id(mine, ident if isinstance(ident, str) and ident else None)


def _meta_key(source, name):
    return name if source == 'rightmove' else '%s_%s' % (name, source)       # Rightmove keeps the old keys: an upgrade does not re-baseline it


def needs_baseline(meta, source, sid):
    return meta.get(_meta_key(source, 'search_id')) != sid or meta.get(_meta_key(source, 'initialised')) != '1'


def mark_seen(c, r, state, now, twin=None):
    c.execute('INSERT OR REPLACE INTO seen(id, first_seen, state, price, key, twin) VALUES (?,?,?,?,?,COALESCE(?, (SELECT twin FROM seen WHERE id = ?)))',
              (r['id'], now, state, r.get('price'), home_key(r), twin, r['id']))


def find_twin(c, r, taken=()):
    """The id of a seen listing on the OTHER site that is this home and not already paired, or None."""
    key = home_key(r)
    if not key:
        return None
    mine = r['id'].startswith('z')
    for (other,) in c.execute('SELECT id FROM seen WHERE key = ? AND id NOT IN (SELECT twin FROM seen WHERE twin IS NOT NULL) ORDER BY id', (key,)).fetchall():
        if other.startswith('z') != mine and other not in taken:
            return other
    return None


def write_baseline(db, rows, sid, now, source='rightmove'):
    with db.tx() as c:
        c.execute("DELETE FROM seen WHERE id %s 'z%%'" % ('LIKE' if source == 'zoopla' else 'NOT LIKE'))
        for r in rows:
            mark_seen(c, r, 'baseline', now, find_twin(c, r))
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (_meta_key(source, 'search_id'), sid))
        c.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, '1')", (_meta_key(source, 'initialised'),))


def save_snapshot(db, got, now):
    """Snapshot of every source that answered; a source that did not keeps its rows from last time."""
    rows = [r for _, rs in got.values() for r in rs]
    for jid, js in db.con.execute('SELECT id, json FROM listings').fetchall():
        if source_of(jid) not in got:
            try:
                rows.append(json.loads(js))
            except ValueError:
                pass
    record_snapshot(db, rows, {'cached': all(d.get('cached') is True for d, _ in got.values())}, now)


def fill_keys(db, rows):
    """Rows seen before the pairing existed get their key from this fetch."""
    with db.tx() as c:
        c.executemany('UPDATE seen SET key = ? WHERE id = ? AND key IS NULL', [(home_key(r), r['id']) for r in rows])


def refresh(ctx):
    """Jobs page "Refresh": fetch once, store the snapshot, send NO DMs. Only re-baselines (silently) a source whose search changed. -> (ok, listing count)."""
    db = _db(ctx.state.folder)
    mine = read_search(get_meta(db))
    got = fetch_all(ctx, mine)
    if not got:
        return False, 0
    now = ctx.now.timestamp()
    for source, (data, rows) in got.items():
        sid = our_search_id(mine, data)
        if needs_baseline(get_meta(db), source, sid):
            write_baseline(db, rows, sid, now, source)
    save_snapshot(db, got, now)
    return True, sum(len(rows) for _, rows in got.values())


def run(ctx):
    s = ctx.settings
    ids = recipients(s['user_id'])
    chan = str(s.get('channel_id') or '').strip()
    if chan and not chan.isdigit():
        ctx.log('channel_id must be a number; ignored')
        s['channel_id'] = chan = ''
    if not ids and not chan:
        ctx.log('not configured (needs user_id in settings)')
        return False
    db = _db(ctx.state.folder) if os.path.exists(os.path.join(ctx.state.folder, DB_NAME)) else None   # a failed hub call never creates the file
    meta = get_meta(db) if db else {}
    mine = read_search(meta)
    if not mine:
        ctx.log('not set up: no search saved on the Jobs page, nothing to do')
        return True
    got = fetch_all(ctx, mine)
    if not got:
        return False
    if db is None and not ctx.dry:
        db = _db(ctx.state.folder)
    now = ctx.now.timestamp()
    rows = []                                   # rows of the sources that already have their silent first run
    for source, (data, found) in got.items():
        sid = our_search_id(mine, data)
        if not needs_baseline(meta, source, sid):
            rows += found
            continue
        if ctx.dry:
            ctx.log('[DRY] first %s run for this search: would record %d listings as already seen and send nothing' % (source, len(found)))
            for r in found[::-1][:max(0, int(s['sample']))]:
                send_all(ctx, ids, message(r))   # logged only (dry): shows what a new listing would look like
        else:
            write_baseline(db, found, sid, now, source)
            ctx.log('first %s run for this search: recorded %d listings as seen, no DMs' % (source, len(found)))
    rows.sort(key=_order)
    if db and not ctx.dry:
        fill_keys(db, rows)
    known = {r[0]: r[1] for r in db.con.execute('SELECT id, state FROM seen')} if db else {}
    todo = [r for r in rows if known.get(r['id']) in (None, 'pending')]
    twins, paired, taken, keep = [], {}, set(), []      # the same home on the other site: record, do not send
    batch = {}
    for r in sorted(todo, key=lambda x: x['source'] != 'rightmove'):   # of a pair, the Rightmove one is sent
        other = None
        if r['id'] not in known:
            key = home_key(r)
            other = find_twin(db.con, r, taken) if db else None
            if other is None and key:
                for i, o in enumerate(batch.get(key, [])):
                    if o['source'] != r['source']:
                        other = batch[key].pop(i)['id']
                        break
        if other:
            taken.add(other)
            twins.append((r, other))
        else:
            keep.append(r)
            if home_key(r) and r['id'] not in known:
                batch.setdefault(home_key(r), []).append(r)
    todo = sorted(keep, key=_order)
    new = [r for r in todo if r['id'] not in known]
    ctx.log('%d listings, %d new, %d to retry, %d already known from the other site' % (len(rows), len(new), len(todo) - len(new), len(twins)))
    if twins and not ctx.dry:
        with db.tx() as c:
            for r, other in twins:
                mark_seen(c, r, 'baseline', now, other)
    if not todo:
        if not ctx.dry:
            save_snapshot(db, got, now)
        return True
    if local_paused(meta):   # paused (the switch on the Jobs page): record as seen, send nothing, so resuming never floods
        if ctx.dry:
            ctx.log('[DRY] paused: would record %d listings as seen and send nothing' % len(todo))
            return True
        with db.tx() as c:
            for r in todo:
                mark_seen(c, r, 'baseline', now)
        save_snapshot(db, got, now)
        ctx.log('paused: recorded %d listings as seen, no DMs' % len(todo))
        return True
    cap = max(1, int(s['max_per_run']))
    send, extra = todo[-cap:], todo[:-cap]      # rows are oldest first: keep the newest `cap`
    if ctx.dry:
        for r in send:
            send_all(ctx, ids, message(r))
        if extra:
            send_all(ctx, ids, '\U0001f3e0 and %d more new homes in the saved search' % len(extra))
        return True
    with db.tx() as c:                          # the extras are marked seen without a DM
        for r in extra:
            mark_seen(c, r, 'sent', now)
    failed = 0
    for r in send:
        with db.tx() as c:                      # marked sent BEFORE the DM: a crash can lose an alert but never repeat one
            mark_seen(c, r, 'sent', now)
        reached = send_all(ctx, ids, message(r))
        if reached == 0:
            failed += 1
            with db.tx() as c:
                c.execute("UPDATE seen SET state = 'pending' WHERE id = ?", (r['id'],))
            ctx.log('send failed for all recipients, will retry next run')
        elif not chan and reached < len(ids):
            ctx.log('DM reached %d of %d recipients; kept as sent (not resent)' % (reached, len(ids)))
    if extra and failed < len(send):
        if send_all(ctx, ids, '\U0001f3e0 and %d more new homes in the saved search' % len(extra)) == 0:
            ctx.log('summary DM failed for all recipients')
    save_snapshot(db, got, now)
    ctx.log('sent %d DMs%s' % (len(send) - failed, ', %d more summarised' % len(extra) if extra else ''))
    return failed == 0

"""Games provider: Steam, IGDB, Bungie (Destiny 2) and PSN, behind one topic `games` with the item after it: /data/games/<steam|igdb|bungie|psn>.

Moved out of ih_games (task #640, part of #579). The keys live in THIS add-on's options and never leave it:
steam_api_key, igdb_client_id + igdb_client_secret (a Twitch app), bungie_api_key, psn_npsso. None of them is written in the repository, returned or logged;
errors are generic (the class name only: an HTTP error text can contain the request URL and the key).
Players are the option `games_players`, lines `<key>|<steam id or empty>|<bungie type>|<bungie id>|<psn online id>` (all ids are public ids; leave a part empty to skip it).
Served only to the clients named in `games_clients` (default: nobody; the ingress page can always look).
params: player=<key> (steam, bungie, psn; default the first player), q=<game name> (igdb, required), limit=<1..20> (igdb, default 5).
Every answer says where it came from (`source`). The hub keeps the last good answer and serves it flagged stale when an upstream is down.
"""
import json
import re
import time
import urllib.parse
import urllib.request

TOPIC = 'games'
DESCRIPTION = ('Game data: /data/games/steam (owned games and playtime), /data/games/igdb (game facts, q=<name>), '
               '/data/games/bungie (Destiny 2 characters and recent activities), /data/games/psn (PSN games with earned trophies). params: player, q, limit.')
SUBTOPICS = ('steam', 'igdb', 'bungie', 'psn')
STALE_KEEP_S = 48 * 3600
INGRESS_CLIENT = 'ingress page'
MAX_BODY = 8_000_000
STEAM_ID = re.compile(r'^\d{17}$')
DIGITS = re.compile(r'^\d{1,20}$')
CLASSES = {0: 'Titan', 1: 'Hunter', 2: 'Warlock'}
BUNGIE = 'https://www.bungie.net/Platform'
STEAM = 'https://api.steampowered.com/'
TWITCH_TOKEN = 'https://id.twitch.tv/oauth2/token'
IGDB = 'https://api.igdb.com/v4/games'
TIERS = ('bronze', 'silver', 'gold', 'platinum')


def parse_players(raw):
    """option lines -> {key: {steam_id, bungie_type, bungie_id, psn_id}}. Lines without a key are ignored; ids that do not look right are dropped."""
    out = {}
    for line in raw or []:
        parts = [x.strip() for x in str(line).split('|')]
        parts += [''] * (5 - len(parts))
        key = parts[0].lower()
        if not key:
            continue
        out[key] = {'steam_id': parts[1] if STEAM_ID.match(parts[1]) else '',
                    'bungie_type': parts[2] if DIGITS.match(parts[2]) else '', 'bungie_id': parts[3] if DIGITS.match(parts[3]) else '',
                    'psn_id': parts[4] if re.match(r'^[A-Za-z0-9_\-]{3,16}$', parts[4]) else ''}
    return out


def _lim(v, lo, hi, default):
    if v in (None, ''):
        return default
    try:
        n = int(str(v))
    except ValueError:
        raise ValueError('bad number')
    if not lo <= n <= hi:
        raise ValueError('number out of range')
    return n


def _iso(epoch):
    try:
        n = int(epoch or 0)
        return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(n)) if n > 0 else None
    except (OverflowError, OSError, TypeError, ValueError):
        return None


class Games:
    def __init__(self, opts, clock=time.time, opener=None, psn_titles=None):
        self.opts, self.clock = opts, clock
        self.players = parse_players(opts.get('games_players'))
        self.allowed = {str(c).strip().lower() for c in (opts.get('games_clients') or []) if str(c).strip()}
        self.opener = opener or urllib.request.build_opener().open
        self.psn_titles = psn_titles or _psn_titles      # (npsso, online_id) -> list of plain dicts; replaced in tests
        self._twitch = None                              # (token, expires_at), kept in memory only
        self._names = {}                                 # Bungie activity hash -> name

    def allows(self, client):
        return client == INGRESS_CLIENT or str(client).lower() in self.allowed

    def _opt(self, name):
        return str(self.opts.get(name) or '').strip()

    def ready(self, sub=None):
        o = self._opt
        have = {'steam': bool(o('steam_api_key')), 'igdb': bool(o('igdb_client_id') and o('igdb_client_secret')),
                'bungie': bool(o('bungie_api_key')), 'psn': bool(o('psn_npsso'))}
        return have.get(sub, any(have.values())) and bool(self.players or sub == 'igdb')

    def player(self, params, field):
        if not self.players:
            raise ValueError('games not set up')
        key = str(params.get('player') or next(iter(self.players))).lower()
        p = self.players.get(key)
        if p is None:
            raise ValueError('unknown player')
        if not p.get(field):
            raise ValueError('player has no %s' % field.split('_')[0])
        return p

    def _json(self, req, what):
        with self.opener(req, timeout=20) as r:
            raw = r.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise RuntimeError('too big')
        try:
            return json.loads(raw)
        except ValueError:
            raise RuntimeError('bad reply from ' + what)

    # ---- Steam
    def steam(self, params, now):
        key = self._opt('steam_api_key')
        if not key:
            raise ValueError('steam not set up')
        p = self.player(params, 'steam_id')
        q = urllib.parse.urlencode({'key': key, 'input_json': json.dumps({'steamid': p['steam_id'], 'include_appinfo': 1, 'include_played_free_games': 1}, separators=(',', ':'))})
        req = urllib.request.Request(STEAM + 'IPlayerService/GetOwnedGames/v1/?' + q, headers={'Accept': 'application/json', 'User-Agent': 'ih_data'})
        res = (self._json(req, 'steam') or {}).get('response') or {}
        games = res.get('games')
        if 'game_count' not in res or not isinstance(games, list):
            raise RuntimeError('steam gave no public owned-game data')     # a private profile
        out = []
        for g in games:
            if not isinstance(g, dict):
                continue
            title, app = str(g.get('name') or '').strip(), str(g.get('appid') or '').strip()
            if not title or not app.isdigit():
                continue
            try:
                mins = max(0, int(g.get('playtime_forever') or 0))
            except (TypeError, ValueError):
                mins = 0
            out.append({'game': title, 'app_id': app, 'time': _iso(g.get('rtime_last_played')), 'playtime_min': mins})
        return {'source': 'steam', 'game_count': len(out), 'owned_games': out}

    # ---- IGDB
    def _twitch_token(self, now):
        if self._twitch and now < self._twitch[1] - 60:
            return self._twitch[0]
        body = urllib.parse.urlencode({'client_id': self._opt('igdb_client_id'), 'client_secret': self._opt('igdb_client_secret'), 'grant_type': 'client_credentials'}).encode()
        r = self._json(urllib.request.Request(TWITCH_TOKEN, data=body, method='POST'), 'twitch')
        tok = r.get('access_token') if isinstance(r, dict) else None
        if not isinstance(tok, str) or not tok:
            raise RuntimeError('no twitch token')
        self._twitch = (tok, now + float(r.get('expires_in') or 3600))
        return tok

    def igdb(self, params, now):
        if not (self._opt('igdb_client_id') and self._opt('igdb_client_secret')):
            raise ValueError('igdb not set up')
        q = str(params.get('q') or '').strip()
        if not q or len(q) > 100:
            raise ValueError('q required (1 to 100 characters)')
        n = _lim(params.get('limit'), 1, 20, 5)
        tok = self._twitch_token(now)
        query = 'search "%s"; fields name,summary,first_release_date,total_rating,genres.name,platforms.name,url; limit %d;' % (q.replace('\\', ' ').replace('"', ' '), n)
        req = urllib.request.Request(IGDB, data=query.encode(), method='POST', headers={'Client-ID': self._opt('igdb_client_id'), 'Authorization': 'Bearer ' + tok, 'Accept': 'application/json'})
        rows = self._json(req, 'igdb')
        if not isinstance(rows, list):
            raise RuntimeError('bad shape')
        out = []
        for g in rows:
            if not isinstance(g, dict) or not g.get('name'):
                continue
            out.append({'name': g['name'], 'summary': str(g.get('summary') or '')[:600], 'released': (_iso(g.get('first_release_date')) or '')[:10] or None,
                        'rating': round(g['total_rating'], 1) if isinstance(g.get('total_rating'), (int, float)) else None,
                        'genres': [x.get('name') for x in g.get('genres') or [] if isinstance(x, dict) and x.get('name')],
                        'platforms': [x.get('name') for x in g.get('platforms') or [] if isinstance(x, dict) and x.get('name')],
                        'url': g.get('url') if str(g.get('url') or '').startswith('https://') else None})
        return {'source': 'igdb', 'query': q, 'games': out}

    # ---- Bungie
    def _bungie(self, path):
        req = urllib.request.Request(BUNGIE + path, headers={'X-API-Key': self._opt('bungie_api_key'), 'User-Agent': 'ih_data'})
        r = self._json(req, 'bungie')
        if not isinstance(r, dict) or 'Response' not in r:
            raise RuntimeError('bad shape')
        return r['Response']

    def _activity_name(self, h):
        if not DIGITS.match(str(h)):
            return 'an activity'
        if h not in self._names:
            try:
                self._names[h] = self._bungie('/Destiny2/Manifest/DestinyActivityDefinition/%s/' % h)['displayProperties']['name'] or 'an activity'
            except Exception:
                return 'an activity'     # not remembered: tried again next time
        return self._names[h]

    def bungie(self, params, now):
        if not self._opt('bungie_api_key'):
            raise ValueError('bungie not set up')
        p = self.player(params, 'bungie_id')
        if not p['bungie_type']:
            raise ValueError('player has no bungie type')
        t, i = p['bungie_type'], p['bungie_id']
        prof = self._bungie('/Destiny2/%s/Profile/%s/?components=200' % (t, i))
        chars, acts = [], []
        for cid, c in ((prof.get('characters') or {}).get('data') or {}).items():
            if not DIGITS.match(str(cid)):
                continue
            cls = CLASSES.get(c.get('classType'), 'Guardian')
            chars.append({'class': cls, 'power': c.get('light'), 'hours': int(c.get('minutesPlayedTotal') or 0) // 60, 'last': c.get('dateLastPlayed')})
            for a in self._bungie('/Destiny2/%s/Account/%s/Character/%s/Stats/Activities/?count=10' % (t, i, cid)).get('activities') or []:
                v, d = a['values'], a['activityDetails']
                acts.append({'t': a['period'], 'class': cls, 'mode': d.get('mode', 0), 'name': self._activity_name(d.get('directorActivityHash')),
                             'kills': int(v['kills']['basic']['value']), 'deaths': int(v['deaths']['basic']['value']),
                             'secs': int(v['activityDurationSeconds']['basic']['value'])})
        acts.sort(key=lambda a: a['t'])
        chars.sort(key=lambda c: str(c['last']), reverse=True)
        return {'source': 'bungie', 'characters': chars, 'activities': acts}

    # ---- PSN
    def psn(self, params, now):
        npsso = self._opt('psn_npsso')
        if not npsso:
            raise ValueError('psn not set up')
        p = self.player(params, 'psn_id')
        titles = self.psn_titles(npsso, p['psn_id'])
        return {'source': 'psn', 'count': len(titles), 'titles': titles}


def _psn_titles(npsso, online_id):
    """Titles with at least one earned trophy, as plain dicts (psnawp, one call; imported only when asked)."""
    from psnawp_api import PSNAWP

    def val(o, name, default=None):
        return o.get(name, default) if isinstance(o, dict) else getattr(o, name, default)

    def counts(o):
        return {t: int(val(o, t, 0) or 0) for t in TIERS}
    client = PSNAWP(npsso_cookie=npsso)
    me = client.me()
    try:
        own = str(me.online_id).casefold() == online_id.casefold()
    except Exception:
        own = False
    user = me if own else client.user(online_id=online_id)
    out = []
    for t in user.trophy_titles(limit=None):
        title = str(val(t, 'title_name', '') or '').strip()
        earned = counts(val(t, 'earned_trophies', {}))
        if not title or not sum(earned.values()):
            continue
        plats = sorted(str(getattr(x, 'value', x)).rsplit('.', 1)[-1] for x in (val(t, 'title_platform', ()) or ()))
        lu = val(t, 'last_updated_date_time')
        out.append({'title': title, 'platform': '/'.join(plats), 'progress': int(val(t, 'progress', 0) or 0), 'earned': earned,
                    'defined': counts(val(t, 'defined_trophies', {})), 'last_updated': lu.isoformat() if hasattr(lu, 'isoformat') else (str(lu) if lu else None)})
    return out


def get(g, params, now):
    sub = params.get('id') or ''
    if sub not in SUBTOPICS:
        raise ValueError('unknown games topic (use ' + ', '.join(SUBTOPICS) + ')')
    return getattr(g, sub)(params, now)


def text(d):
    s = d.get('source')
    if s == 'steam':
        top = sorted(d['owned_games'], key=lambda x: -x['playtime_min'])[:5]
        return '%d Steam games. Most played: %s' % (d['game_count'], ', '.join('%s (%d h)' % (x['game'], x['playtime_min'] // 60) for x in top))
    if s == 'igdb':
        return '\n'.join('%s (%s)%s' % (x['name'], x['released'] or 'no date', ': ' + x['summary'][:160] if x['summary'] else '') for x in d['games']) or 'No match.'
    if s == 'bungie':
        return '\n'.join('%s: power %s, about %s h' % (c['class'], c['power'], c['hours']) for c in d['characters']) or 'No characters.'
    return '%d PSN games with trophies' % d.get('count', 0)

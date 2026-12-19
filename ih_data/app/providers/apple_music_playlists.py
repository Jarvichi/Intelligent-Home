"""Apple Music playlists provider (task 720, part of 664): reads the playlists the iPhone Shortcut already sends to the ih_jobs `apple_music` plugin.
Not apple_music_search, which looks artists up on RapidAPI. Read only, over the home network, no Apple account.

Options: `apple_playlists_url` (the plugin address, for example http://<host>:<port>/plugin/apple_music; empty = topic off) and `apple_playlists_token`
(the ih_jobs files_token). Neither is written in the repository. The token is sent only to that address (redirects are refused) and is never returned or logged;
errors are generic; playlist and song names are never logged.
Needs ih_jobs 0.50.0 or newer (GET /playlists and /playlists/<name>).
params: name=<playlist> optional. Without it: a SHORT summary (playlist names with song counts and updated time, the top 10 artists across the playlists,
Heavy Rotation counted 3 times). With it: up to 50 songs (title, artist) of that one playlist. No full song dumps.
"""
import json, re, threading, time, urllib.error, urllib.parse, urllib.request

TOPIC = 'apple_music_playlists'
DESCRIPTION = "The owner's Apple Music playlists from the iPhone Shortcut: playlist names with song counts and the top artists (Heavy Rotation first). params: name=<playlist> for up to 50 songs of one playlist."
MAX_BODY = 1_000_000
MAX_PLAYLISTS = 20          # playlists read for the artist summary
LISTED = 30                 # playlists named in the answer
TRACKS_PER_PLAYLIST = 500
NAME_SONGS = 50
TOP_ARTISTS = 10
HEAVY = 'heavy rotation'
HEAVY_WEIGHT = 3
TTL_S = 600
URL = re.compile(r'^https?://[A-Za-z0-9._:\-\[\]]+(/[A-Za-z0-9._~/\-]*)?$')
NOTE_NOT_CONFIGURED = 'Apple Music playlists are not set up: add apple_playlists_url and apple_playlists_token to the ih_data options.'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def normalise_name(raw):
    s = str(raw or '')
    n = ' '.join(s.split())
    if not n or len(n) > 200 or any(ord(c) < 32 or 0x7f <= ord(c) < 0xa0 for c in s.replace('\t', ' ')):
        raise ValueError('Enter a playlist name of 1 to 200 characters.')
    return n


def _s(v, n=120):
    return str(v).strip()[:n] if isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v).strip() else None


class Playlists:
    def __init__(self, opts, clock=time.time, opener=None):
        self.url = str(opts.get('apple_playlists_url') or '').strip().rstrip('/')
        self.token = str(opts.get('apple_playlists_token') or '').strip()
        self.clock = clock
        self.opener = opener or urllib.request.build_opener(NoRedirect()).open
        self.lock = threading.Lock()
        self.kept = None                       # (time, summary) for the no-name answer

    def configured(self):
        return bool(self.url and self.token and URL.match(self.url))

    def _call(self, path):
        """One GET to ih_jobs -> decoded JSON. 404 raises ValueError('unknown playlist'); anything else RuntimeError (generic text)."""
        req = urllib.request.Request(self.url + path, headers={'Authorization': 'Bearer ' + self.token, 'Accept': 'application/json'})
        try:
            with self.opener(req, timeout=12) as r:
                raw = r.read(MAX_BODY + 1)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ValueError('unknown playlist') from None
            raise RuntimeError('playlist service answered HTTP %d' % e.code) from None
        except (OSError, ValueError):
            raise RuntimeError('playlist service unavailable') from None
        if len(raw) > MAX_BODY:
            raise RuntimeError('too big')
        try:
            doc = json.loads(raw)
        except ValueError:
            raise RuntimeError('bad answer') from None
        if not isinstance(doc, dict):
            raise RuntimeError('bad shape')
        return doc

    def _list(self):
        rows = self._call('/playlists').get('playlists')
        if not isinstance(rows, list):
            raise RuntimeError('bad shape')
        out = []
        for o in rows:
            if isinstance(o, dict) and _s(o.get('name'), 200):
                n = o.get('songs')
                out.append({'name': _s(o.get('name'), 200), 'songs': n if isinstance(n, int) and not isinstance(n, bool) else 0, 'updated': _s(o.get('updated'), 40)})
        return out

    def _tracks(self, name, limit):
        doc = self._call('/playlists/' + urllib.parse.quote(name, safe='') + '?limit=%d' % limit)
        rows = doc.get('tracks')
        if not isinstance(rows, list):
            raise RuntimeError('bad shape')
        out = []
        for t in rows:
            if isinstance(t, (list, tuple)) and len(t) >= 2 and _s(t[0]):
                out.append((_s(t[0]), _s(t[1], 80) or ''))
        total = doc.get('total')
        return (total if isinstance(total, int) and not isinstance(total, bool) else len(out)), out

    def summary(self, now):
        with self.lock:
            if self.kept and now - self.kept[0] < TTL_S:
                return self.kept[1]
            lists = self._list()
            lists.sort(key=lambda p: (p['name'].lower() != HEAVY, -p['songs'], p['name']))     # Heavy Rotation first
            score, count = {}, {}
            for p in lists[:MAX_PLAYLISTS]:
                if not p['songs']:
                    continue
                w = HEAVY_WEIGHT if p['name'].lower() == HEAVY else 1
                try:
                    _, tracks = self._tracks(p['name'], TRACKS_PER_PLAYLIST)
                except ValueError:
                    continue
                for _title, artist in tracks:
                    if artist:
                        k = artist.lower()
                        score[k] = score.get(k, 0) + w
                        count.setdefault(k, [artist, 0])[1] += 1
            top = sorted(score, key=lambda k: (-score[k], k))[:TOP_ARTISTS]
            out = {'configured': True, 'playlist_count': len(lists), 'playlists': lists[:LISTED], 'top_artists': [{'artist': count[k][0], 'songs': count[k][1]} for k in top],
                   'note': 'Top artists: Heavy Rotation counts 3 times.', 'notice': ''}
            self.kept = (now, out)
            return out

    def one(self, name):
        total, tracks = self._tracks(name, NAME_SONGS)
        return {'configured': True, 'name': name, 'total': total, 'songs': [{'title': t, 'artist': a} for t, a in tracks[:NAME_SONGS]], 'notice': ''}


def get(pl, params, now):
    """Provider entry point -> dict. ValueError (bad or unknown name) gives 400; other errors let the hub serve its last good answer."""
    if not pl.configured():
        return {'configured': False, 'playlists': [], 'top_artists': [], 'notice': NOTE_NOT_CONFIGURED}
    if params.get('name') not in (None, ''):
        return pl.one(normalise_name(params.get('name')))
    return pl.summary(now)


def text(d):
    if not d.get('configured', True):
        return d.get('notice') or ''
    if 'songs' in d and 'name' in d:
        return '%s (%d songs): %s\n' % (d['name'], d['total'], '; '.join('%s - %s' % (s['title'], s['artist']) if s['artist'] else s['title'] for s in d['songs']))
    lines = ['Playlists: ' + ', '.join('%s (%d)' % (p['name'], p['songs']) for p in d['playlists'])]
    if d['top_artists']:
        lines.append('Top artists: ' + ', '.join(a['artist'] for a in d['top_artists']))
    return '\n'.join(lines) + '\n'

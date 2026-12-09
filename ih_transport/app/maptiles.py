"""Map tiles for the car tab (task #615, Andrew OK 9 Dec 2026).
The Pi fetches the tiles, not the phone: the tile service sees only the Pi, never who is looking, and tiles are cached on disk so a parked car costs no
requests. Only a tile number (a ~1 km square) is ever requested, never the exact coordinates. Standard OpenStreetMap tile policy: a descriptive
User-Agent, a cache of 30 days, no bulk download (at most 9 tiles per car view, a small delay between fetches). Stdlib only."""
import os, threading, time, urllib.request

DEFAULT_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
UA = 'IH-Transport-add-on/0.10 (Home Assistant; map tiles cached locally)'
MIN_Z, MAX_Z = 10, 17
TTL = 30 * 86400
MAX_TILES = 3000
MAX_BYTES = 200 * 1024
PNG = b'\x89PNG\r\n\x1a\n'


class Tiles:
    def __init__(self, folder, url=DEFAULT_URL, opener=None, now=time.time, pause=0.15):
        self.dir = os.path.join(str(folder), 'maptiles'); self.url = url or DEFAULT_URL
        self.opener = opener or urllib.request.urlopen; self.now = now; self.pause = pause
        self.lock = threading.Lock(); self.last = 0.0
        if not self.url.startswith('https://') or '{z}' not in self.url or '{x}' not in self.url or '{y}' not in self.url: self.url = DEFAULT_URL

    @staticmethod
    def valid(z, x, y):
        return MIN_Z <= z <= MAX_Z and 0 <= x < 2 ** z and 0 <= y < 2 ** z

    def path(self, z, x, y): return os.path.join(self.dir, str(z), str(x), str(y) + '.png')

    def get(self, z, x, y):
        """PNG bytes, or None when the tile is not cached and cannot be fetched. A stale cached tile is served when the fetch fails."""
        if not self.valid(z, x, y): raise ValueError('Bad tile.')
        p = self.path(z, x, y); cached = None
        try:
            with open(p, 'rb') as f: cached = f.read()
            if self.now() - os.path.getmtime(p) < TTL: return cached
        except OSError: pass
        with self.lock:   # one fetch at a time, spaced out
            wait = self.pause - (time.time() - self.last)
            if wait > 0: time.sleep(wait)
            try:
                req = urllib.request.Request(self.url.format(z=z, x=x, y=y), headers={'User-Agent': UA})
                with self.opener(req, timeout=6) as r:
                    data = r.read(MAX_BYTES + 1)
                self.last = time.time()
                if not data.startswith(PNG) or len(data) > MAX_BYTES: return cached
            except Exception:
                self.last = time.time(); return cached
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p + '.tmp', 'wb') as f: f.write(data)
            os.replace(p + '.tmp', p); self.trim()
        except OSError: pass
        return data

    def trim(self):
        files = []
        for d, _, names in os.walk(self.dir):
            files += [os.path.join(d, n) for n in names if n.endswith('.png')]
        if len(files) <= MAX_TILES: return
        files.sort(key=lambda f: os.path.getmtime(f))
        for f in files[:len(files) - MAX_TILES]:
            try: os.remove(f)
            except OSError: pass

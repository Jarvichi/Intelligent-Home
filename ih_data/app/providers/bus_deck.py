"""Single or double deck for a bus, looked up from its fleet number (ported from an earlier bus helper).

bustimes.org HTML pages only (robots.txt allows /vehicles/ and the operator fleet list, forbids /api/): at most one request a
second, in a background thread, so a bus answer never waits for it. Unknown = None until the lookup finishes; failures retry
after 6 hours. Types are kept in a JSON file in /data. Option lines `<fleet no>:<double|single|type text>` seed or pin a type."""
import json
import os
import re
import threading
import time
import urllib.request

DOUBLE_RE = re.compile(r'DD\b|Enviro ?400|Enviro ?500|Streetdeck|Olympian|Gemini|B9TL|Trident|Dart ?\w*DD|Routemaster|Double|Titan|Scania N\d+UD|Volvo B5TL|Citaro? ?DD', re.I)
RETRY_S = 6 * 3600
MAX_PAGE = 2 * 1024 * 1024
UA = {'User-Agent': 'IH-Data/0.13 (+home bus deck lookup, 1 request/s)'}


def kind_of(text):
    t = str(text or '').strip()
    if not t:
        return None
    if t.lower() in ('single', 'double'):
        return t.lower()
    return 'double' if DOUBLE_RE.search(t) else 'single'


def number(veh):
    return str(veh or '').split('-')[-1].strip().lower()


def page_type(html):
    m = re.search(r'og:description" content="([^"]+)"', html)
    return m.group(1).strip() if m else None


def fleet_row(html, num):
    """(slug, type text or None) for the fleet number in the operator fleet list page."""
    m = re.search(r'<tr id="([a-z0-9]+-%s(?:-[a-z0-9]+)?)">(.*?)</tr>' % re.escape(num), html, re.S | re.I)
    if not m:
        return None, None
    c = re.search(r'<td>\s*([^<>\s][^<>]*?)\s*</td>', m.group(2))
    return m.group(1).lower(), (c.group(1).strip() if c else None)


class Decks:
    def __init__(self, lines=None, fleet_url='', path=None, getter=None, clock=time.time, sleep=time.sleep, background=True):
        self.lock = threading.Lock()
        self.types = {}                 # fleet no -> type text (looked up)
        self.pinned = {}                # fleet no -> 'single'|'double'|type text (options)
        for line in lines or []:
            num, _, val = str(line).partition(':')
            num, val = num.strip().lower(), val.strip()
            if re.fullmatch(r'[a-z0-9]{1,12}', num) and kind_of(val):
                self.pinned[num] = val[:60]
        self.fleet_url = fleet_url if isinstance(fleet_url, str) and fleet_url.startswith('https://bustimes.org/') else ''
        self.path, self.get, self.clock, self.sleep = path, getter or self._get, clock, sleep
        self.failed = {}                # fleet no -> time of last failed lookup
        self.queue = []
        self.vehs = {}
        self.fleet_cache = (0.0, '')
        self.background, self.worker = background, None
        if path and os.path.exists(path):
            try:
                d = json.load(open(path))
                self.types = {k: str(v)[:60] for k, v in d.items() if isinstance(d, dict) and re.fullmatch(r'[a-z0-9]{1,12}', str(k))}
            except (OSError, ValueError):
                pass

    @staticmethod
    def _get(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
            return r.read(MAX_PAGE).decode('utf8', 'ignore')

    def deck(self, veh):
        """'single', 'double' or None (not known yet; a lookup is queued)."""
        num = number(veh)
        if not num:
            return None
        with self.lock:
            t = self.pinned.get(num) or self.types.get(num)
            if t:
                return kind_of(t)
            if num in self.queue or self.clock() - self.failed.get(num, -RETRY_S) < RETRY_S:
                return None
            self.queue.append(num)
            self.vehs[num] = str(veh).lower()
            start = self.background and not (self.worker and self.worker.is_alive())
            if start:
                self.worker = threading.Thread(target=self.run, daemon=True)
                self.worker.start()
        return None

    def _fleet(self):
        now = self.clock()
        if self.fleet_cache[1] and now - self.fleet_cache[0] < 86400:
            return self.fleet_cache[1]
        self.sleep(1)
        html = self.get(self.fleet_url)
        self.fleet_cache = (now, html)
        return html

    def lookup(self, num, veh):
        t = None
        try:
            self.sleep(1)
            t = page_type(self.get('https://bustimes.org/vehicles/' + veh))
        except (OSError, ValueError):
            t = None
        if not t and self.fleet_url:
            try:
                slug, t = fleet_row(self._fleet(), num)
                if not t and slug:
                    self.sleep(1)
                    t = page_type(self.get('https://bustimes.org/vehicles/' + slug))
            except (OSError, ValueError):
                t = None
        return t

    def run(self):
        while True:
            with self.lock:
                if not self.queue:
                    return
                num = self.queue.pop(0)
                veh = self.vehs.get(num, num)
            t = self.lookup(num, veh)
            with self.lock:
                if t:
                    self.types[num] = t[:60]
                    self.save()
                else:
                    self.failed[num] = self.clock()

    def save(self):
        if not self.path:
            return
        try:
            tmp = self.path + '.tmp'
            json.dump(self.types, open(tmp, 'w'))
            os.replace(tmp, self.path)
        except OSError:
            pass

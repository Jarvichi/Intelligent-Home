"""Floor plans on the Kindle: the Alarm, Doors and Heat tiles open one floor of the ih_house plan, drawn for e-ink.

ih_house serves `/kindle?mode=heat|doors|alarm&floor=<slug>&t=<token>` on its token port and `/api/house` (floor plan overlay) on the same port.
This module reads the floor list, takes a Chromium picture of the page and draws the bottom button bar on it (floor buttons and BACK).
Screen ids are `floor_<mode>_<slug>`. Everything here fails quietly: no url or token, an unreachable add-on, a failed picture all mean
`floors()` is empty or `picture()` is None and the caller leaves the tile doing nothing. Nothing here raises.
"""
import io
import json
import re
import sys
import threading
import time
import urllib.request
from urllib.parse import quote, urlsplit

import frames

MODES = ('alarm', 'doors', 'heat')
MAX_FLOORS = 3
SLUG = re.compile(r'^[a-z0-9]{1,16}$')
SCREEN = re.compile(r'^floor_(alarm|doors|heat)_([a-z0-9]{1,16})$')
FLOORS_TTL = 300     # the floor list hardly ever changes
FAIL_WAIT = 60       # after a failed read the add-on is left alone for a minute
PICTURE_TTL = 55     # pictures are redrawn about once a minute, like the other cached popups
LIMIT = 262144
# The bar: four fixed slots on one row (three floors, then BACK). Same row as the BACK / PREV / NEXT row of the news screens.
BAR_TOP, BAR_BOTTOM = 1328, 1432
SLOT_W, SLOT_GAP, BAR_LEFT = 232, 16, 48
TITLES = {'ground': 'Ground', 'first': '1st', 'second': '2nd', 'third': '3rd', 'top': '2nd'}
BY_TITLE = (('ground', 'Ground'), ('first', '1st'), ('second', '2nd'), ('third', '3rd'), ('basement', 'Base'), ('loft', 'Loft'), ('attic', 'Attic'))
FONTS = ('/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Bold.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
         '/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf')


def screen_id(mode, slug):
    return 'floor_%s_%s' % (mode, slug)


def parse(screen):
    """'floor_heat_ground' -> ('heat', 'ground'); anything else None."""
    found = SCREEN.match(screen) if isinstance(screen, str) else None
    return found.groups() if found else None


def slot_box(index):
    """Slots 0..2 are the floors, slot 3 is BACK. [x0, y0, x1, y1]: the tap zones use exactly these numbers."""
    x0 = BAR_LEFT + index * (SLOT_W + SLOT_GAP)
    return [x0, BAR_TOP, x0 + SLOT_W, BAR_BOTTOM]


def label(slug, title=''):
    t = str(title or '').lower()
    return TITLES.get(slug) or next((v for k, v in BY_TITLE if t.startswith(k)), None) or str(title or slug)[:6]


class HouseFloors:
    def __init__(self, url, token, opener=None, clock=time.time, log=None):
        self.url = url.strip().rstrip('/') if isinstance(url, str) else ''
        self.token = token if isinstance(token, str) else ''
        self.opener = opener or urllib.request.build_opener(frames.NoRedirect())
        self.clock = clock
        self.log = log or (lambda text: print(text, file=sys.stderr, flush=True))
        self.lock = threading.Lock()
        self.cached = None      # (time, [(slug, title), ...])
        self.failed = 0         # time of the last failed read
        self.noted = ''
        self.pictures = {}      # (mode, slug) -> (time, png bytes)

    def enabled(self):
        return frames.valid_url(self.url) and not urlsplit(self.url).query and bool(self.token)

    def note(self, text):
        if text != self.noted:
            self.noted = text
            self.log('house floors: ' + text)   # never the url or the token

    def floors(self):
        """[(slug, title)] of the plan, at most three; [] when not configured or the add-on does not answer."""
        if not self.enabled():
            return []
        now = self.clock()
        with self.lock:
            if self.cached and now - self.cached[0] < FLOORS_TTL:
                return list(self.cached[1])
            if self.failed and now - self.failed < FAIL_WAIT:
                return list(self.cached[1]) if self.cached else []
        try:
            request = urllib.request.Request(self.url + '/api/house', headers={'Authorization': 'Bearer ' + self.token})
            with self.opener.open(request, timeout=4) as response:
                body = response.read(LIMIT + 1)
            if len(body) > LIMIT:
                raise ValueError('answer too large')
            plan = (((json.loads(body).get('data') or {}).get('floor') or {}).get('plan') or {}).get('floors')
            found = []
            for item in plan if isinstance(plan, list) else []:
                slug = item.get('slug') if isinstance(item, dict) else None
                if isinstance(slug, str) and SLUG.match(slug) and slug not in [s for s, _ in found]:
                    found.append((slug, str(item.get('title') or slug)))
            if not found:
                raise ValueError('no floors in the plan')
            found = found[:MAX_FLOORS]
        except Exception as exc:
            with self.lock:
                self.failed = now
            self.note('floor list unavailable (%s)' % type(exc).__name__)
            return list(self.cached[1]) if self.cached else []
        with self.lock:
            self.cached, self.failed = (now, found), 0
        self.noted = ''
        return list(found)

    def page_url(self, mode, slug):
        return '%s/kindle?mode=%s&floor=%s&t=%s' % (self.url, mode, slug, quote(self.token, safe=''))

    def picture(self, mode, slug, renderer):
        """The raw Chromium picture of one floor page (greyscale PNG, 1072 wide), kept 55 s; an older one is kept if a new one fails. None = none."""
        if not self.enabled() or renderer is None or mode not in MODES or not SLUG.match(str(slug)):
            return None
        now = self.clock()
        key = (mode, slug)
        with self.lock:
            hit = self.pictures.get(key)
            if hit and now - hit[0] < PICTURE_TTL:
                return hit[1]
        try:
            value = renderer.shoot_url(self.page_url(mode, slug))
        except Exception as exc:
            value = None
            self.note('picture failed (%s)' % type(exc).__name__)
        if value:
            with self.lock:
                self.pictures[key] = (now, value)
            return value
        self.note('picture unavailable for %s %s' % (mode, slug))
        return hit[1] if hit and now - hit[0] < 3600 else None


def font(size):
    from PIL import ImageFont
    for path in FONTS:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def compose(png, floors, mode, current):
    """The page picture with the bar drawn on it: [Ground][1st][2nd][BACK]; the current floor is inverted. -> greyscale PNG bytes, or None."""
    try:
        from PIL import Image, ImageDraw
        with Image.open(io.BytesIO(png)) as source:
            image = source.convert('L')
        if image.size != (1072, 1448):
            return None
        draw = ImageDraw.Draw(image)
        draw.rectangle([0, BAR_TOP - 16, 1071, 1447], fill=255)   # clear the strip: the page's last room rows must not show through the buttons
        big = font(40)
        buttons = [(slot_box(i), label(slug, title), slug == current) for i, (slug, title) in enumerate(floors[:MAX_FLOORS])] + [(slot_box(3), 'BACK', False)]
        for box, text, on in buttons:
            draw.rounded_rectangle(box, radius=52, fill=0 if on else 255, outline=0, width=3)
            draw.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, font=big, fill=255 if on else 0, anchor='mm')
        out = io.BytesIO()
        image.save(out, 'PNG', optimize=True)
        return out.getvalue()
    except Exception:
        return None

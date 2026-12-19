"""Floor plan editor back end: check a draft plan, save it safely, and list the Home Assistant things the editor can pick.
Nothing here touches Home Assistant; the only write is the plan file (with a dated backup first)."""
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime

import house

MAX_BYTES = 512 * 1024
KEEP_BACKUPS = 5
KEY_RE = re.compile(r'^[a-z0-9][a-z0-9_]{0,40}$')
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,40}$')
DOORWAY_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,40}$')
SVG_NS = '{http://www.w3.org/2000/svg}'
# markup the drawing may contain; anything else (script, style, foreignObject, image, links) makes the draft invalid
SVG_TAGS = {'svg', 'g', 'polygon', 'rect', 'line', 'path', 'polyline', 'circle', 'text'}


def _local(tag):
    return tag.split('}', 1)[-1] if isinstance(tag, str) else ''


def check_plan(plan):
    """(ok, message). Same rules the loader uses, plus stricter ones for a file the editor writes: parseable svg of plain shapes,
    unique valid room keys, and every polygon room present in `rooms`."""
    if house.valid_plan(plan) is None:
        return False, 'The plan needs floors (each with a slug, title and svg) and a rooms map.'
    try:
        if len(json.dumps(plan)) > MAX_BYTES:
            return False, 'The plan is too big.'
    except (TypeError, ValueError):
        return False, 'The plan is not plain data.'
    seen_slugs, seen_rooms = set(), set()
    for f in plan['floors']:
        if not SLUG_RE.match(str(f['slug'])) or f['slug'] in seen_slugs:
            return False, 'Floor "%s": the short name must be unique, lower case letters, digits, - or _.' % f.get('title')
        seen_slugs.add(f['slug'])
        try:
            root = ET.fromstring(f['svg'])
        except ET.ParseError:
            return False, 'Floor "%s": the drawing is not valid SVG.' % f['title']
        for node in root.iter():
            if _local(node.tag) not in SVG_TAGS:
                return False, 'Floor "%s": the drawing contains <%s>, which is not allowed.' % (f['title'], _local(node.tag))
            for a in node.attrib:
                if _local(a).lower().startswith('on') or _local(a) == 'href':
                    return False, 'Floor "%s": the drawing contains an attribute that is not allowed.' % f['title']
        ways = set()
        for ln in root.iter(SVG_NS + 'line'):
            w = ln.get('data-doorway')   # a doorway: a gap in the wall, no door, no sensor
            if w is None:
                continue
            if not DOORWAY_RE.match(w) or w in ways:
                return False, 'Floor "%s": the doorway name "%s" is not valid or is used twice.' % (f['title'], w)
            ways.add(w)
            try:
                x1, y1, x2, y2 = [float(ln.get(k)) for k in ('x1', 'y1', 'x2', 'y2')]
            except (TypeError, ValueError):
                return False, 'Floor "%s": doorway "%s" needs numbers for both ends.' % (f['title'], w)
            if any(abs(v) > 100000 or v != v for v in (x1, y1, x2, y2)) or (x1 == x2 and y1 == y2):
                return False, 'Floor "%s": doorway "%s" has a bad length or position.' % (f['title'], w)
        for p in root.iter(SVG_NS + 'polygon'):
            k = p.get('data-room')
            if k is None:
                continue
            if not KEY_RE.match(k) or k in seen_rooms:
                return False, 'Room key "%s" is not valid or is used twice.' % k
            seen_rooms.add(k)
            pts = re.findall(r'-?\d+(?:\.\d+)?', p.get('points') or '')
            if len(pts) < 6 or len(pts) % 2:
                return False, 'Room "%s" needs at least three corners.' % k
    for k in plan['rooms']:
        if not KEY_RE.match(str(k)):
            return False, 'Room key "%s" is not valid.' % k
        if not isinstance(plan['rooms'][k], dict):
            return False, 'Room "%s" is not an object.' % k
    missing = sorted(seen_rooms - set(plan['rooms']))
    if missing:
        return False, 'Drawn room without a name entry: %s.' % ', '.join(missing)
    return True, 'ok'


def prune_backups(path, keep=KEEP_BACKUPS):
    d, base = os.path.dirname(path), os.path.basename(path)
    old = sorted(n for n in os.listdir(d) if n.startswith(base + '.bak-'))
    for n in old[:-keep] if keep else old:
        try:
            os.remove(os.path.join(d, n))
        except OSError:
            pass


def save_plan(plan, path, now=None):
    """Check, copy the old file to <path>.bak-<date-time>, write the new one in one step. Returns (ok, message)."""
    ok, msg = check_plan(plan)
    if not ok:
        return False, msg
    now = now or datetime.now()
    d = os.path.dirname(path)
    try:
        os.makedirs(d, exist_ok=True)
        if os.path.exists(path):
            with open(path, 'rb') as src:
                old = src.read()
            with open('%s.bak-%s' % (path, now.strftime('%Y%m%d-%H%M%S')), 'wb') as dst:
                dst.write(old)
        fd, tmp = tempfile.mkstemp(dir=d, prefix='.floorplan-')
        with os.fdopen(fd, 'w') as fh:
            json.dump(plan, fh, indent=1, ensure_ascii=False)
            fh.write('\n')
        os.replace(tmp, path)
        prune_backups(path)
    except OSError:
        return False, 'The file could not be written (is the share read-write?).'
    return True, 'Saved.'


# ---------------------------------------------------------------- what the editor can pick
def entity_lists(by_id):
    """Entities by kind for the pickers: {motion, door, window, lock, fire, temperature, climate}: [{id, name}]."""
    out = {k: [] for k in ('motion', 'door', 'window', 'lock', 'fire', 'temperature', 'climate')}
    for eid, st in sorted((by_id or {}).items()):
        if not isinstance(st, dict) or any(w in eid for w in house.FLOOR_SKIP):
            continue
        a = st.get('attributes') or {}
        dc, dom = a.get('device_class'), eid.split('.', 1)[0]
        kind = None
        if dom == 'climate':
            kind = 'climate'
        elif dom == 'lock':
            kind = 'lock'
        elif dom == 'binary_sensor':
            kind = {'motion': 'motion', 'occupancy': 'motion', 'presence': 'motion', 'door': 'door', 'garage_door': 'door', 'opening': 'door',
                    'window': 'window', 'smoke': 'fire', 'heat': 'fire'}.get(dc)
        elif dom == 'sensor' and dc == 'temperature':
            kind = 'temperature'
        if kind:
            out[kind].append({'id': eid, 'name': str(a.get('friendly_name') or eid)[:80]})
    return out


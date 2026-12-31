"""A persona's layered character (task 861, step 2): the parts it is drawn from, the chosen combination and profile pictures made from it.

The art itself is NOT in this repository. It is add-on data: kept in ih.db (document `character` of the persona), loaded once by the owner
(POST /persona/<key>/character/import) and added to by the persona itself. Every piece of SVG, from either side, goes through sanitise().

Model. Each slot is a library of named parts.
    head       main
    eye_left   main        (left and right as the viewer sees them, so one eye can wink)
    eye_right  main
    brows      main
    mouth      main        (may carry viseme = closed, small, wide or round: the talking set)
    face       an expression: names an eye_left, eye_right, mouth and brows part; optional layer `extra` (tears, blush) and a head pose
    hair       back, front (behind and in front of the face)
    neck       main
    torso      under (below the neck), main, front (collar)      (clothes)
    accessory  back, main  anchor = head (moves with the head) or body
A combination picks one part per slot. eye_left, eye_right, brows and mouth, when given, win over what the face names.
The head group (head, eyes, brows, mouth, hair, head accessories) moves as one around `neck_pivot`; neck, torso and body accessories stay still.
compose() takes a pose {tilt, lift}; a face may carry its own. A screen can animate the groups head-behind and head, and swap mouth and eyes.
"""
import base64, json, math, os, re, secrets, threading, time
import xml.etree.ElementTree as ET

import town

PERSONAS = {'clara', 'hearth'}           # residents who have a character; a hearth_* chat works on Hearth's (town.resident_of)
FEATURES = ('eye_left', 'eye_right', 'brows', 'mouth')       # what a face names, in drawing order
SLOTS = {'head': ('main',), 'eye_left': ('main',), 'eye_right': ('main',), 'brows': ('main',), 'mouth': ('main',), 'face': ('extra',),
         'hair': ('back', 'front'), 'neck': ('main',), 'torso': ('under', 'main', 'front'), 'accessory': ('back', 'main')}
FACE_NEEDS = ('eye_left', 'eye_right', 'mouth')
SINGLE = ('head', 'face', 'hair', 'neck', 'torso')
VISEMES = ('closed', 'small', 'wide', 'round')
ANCHORS = ('head', 'body')
DEFAULT_VIEWBOX = [-20, -40, 552, 552]   # square, head and torso
DEFAULT_PIVOT = [260, 300]
POSE_LIMITS = {'tilt': 15, 'lift': 30}
SIZE = 512
NAME_RE = re.compile(r'^[a-z0-9][a-z0-9 _-]{0,39}$')
LAYER_MAX = 20000                        # characters of SVG in one layer
ELEMENTS_MAX = 200                       # elements in one layer
DEPTH_MAX = 8
ITEMS_MAX = 80                           # parts in one slot
ACCESSORIES_MAX = 8                      # worn at the same time
WARDROBE_SLOTS = ('torso', 'accessory')
WARDROBE_MAX = 80                        # outfits and accessories together: a new one is refused above this
BAG_MAX = 8                                # outfits she may pack
SEASON_TAGS = ('spring', 'summer', 'autumn', 'winter', 'christmas', 'halloween')
PICTURES_KEEP = 6

NS = 'http://www.w3.org/2000/svg'
TAGS = ('g', 'path', 'circle', 'ellipse', 'rect', 'line', 'polyline', 'polygon')     # no text, image, use, style, script, defs, filters
NUM = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
NUM_RE = re.compile('^%s$' % NUM)
NUM_ATTRS = ('cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'width', 'height', 'x1', 'y1', 'x2', 'y2', 'stroke-width', 'opacity', 'fill-opacity', 'stroke-opacity')
ENUM_ATTRS = {'stroke-linecap': ('butt', 'round', 'square'), 'stroke-linejoin': ('miter', 'round', 'bevel'), 'fill-rule': ('nonzero', 'evenodd')}
COLOUR_RE = re.compile(r'^(?:#[0-9a-fA-F]{3}|#[0-9a-fA-F]{6}|#[0-9a-fA-F]{8}|[a-zA-Z]{3,24})$')      # no url(), so no references
PATH_RE = re.compile(r'^[MmLlHhVvCcSsQqTtAaZz0-9eE\s,.+-]*$')
POINTS_RE = re.compile(r'^[0-9eE\s,.+-]*$')
TRANSFORM_RE = re.compile(r'^(?:\s*(?:translate|rotate|scale|matrix|skewX|skewY)\(\s*(?:%s(?:\s*,\s*|\s+|(?=[-+)]))){1,6}\)\s*,?)+$' % NUM)


class CharacterError(ValueError):
    """The text is safe to show to the persona."""


def _number(value):
    if not NUM_RE.match(value):
        return False
    f = float(value)
    return math.isfinite(f) and abs(f) <= 10000


def _attr_ok(name, value):
    if name in NUM_ATTRS:
        return _number(value)
    if name in ('fill', 'stroke'):
        return bool(COLOUR_RE.match(value))
    if name in ENUM_ATTRS:
        return value in ENUM_ATTRS[name]
    if name == 'd':
        return bool(PATH_RE.match(value))
    if name == 'points':
        return bool(POINTS_RE.match(value))
    if name == 'transform':
        return len(value) <= 300 and bool(TRANSFORM_RE.match(value))
    return False


def sanitise(text):
    """SVG elements (no outer <svg>) -> the same drawing rebuilt from allowed elements and attributes only. Anything else raises
    CharacterError: nothing is silently dropped except `id`."""
    if not isinstance(text, str) or not text.strip():
        raise CharacterError('a layer is SVG elements as text')
    if len(text) > LAYER_MAX:
        raise CharacterError('a layer is at most %d characters' % LAYER_MAX)
    if '<!' in text or '<?' in text:
        raise CharacterError('no comments, DOCTYPE, CDATA or processing instructions')
    try:
        root = ET.fromstring('<svg xmlns="%s">%s</svg>' % (NS, text))
    except (ET.ParseError, ValueError):
        raise CharacterError('not well-formed SVG (give the elements only, without <svg>)')
    count = [0]

    def clean(el, depth):
        tag = el.tag[len(NS) + 2:] if el.tag.startswith('{%s}' % NS) else ''
        if tag not in TAGS:
            raise CharacterError('element not allowed: %s (allowed: %s)' % (el.tag.split('}')[-1][:30], ', '.join(TAGS)))
        count[0] += 1
        if count[0] > ELEMENTS_MAX or depth > DEPTH_MAX:
            raise CharacterError('too many or too deeply nested elements')
        if (el.text or '').strip() or (el.tail or '').strip():
            raise CharacterError('no text inside a layer')
        out = ET.Element(tag)
        for name, value in el.attrib.items():
            if name == 'id':
                continue
            value = value.strip()
            if not _attr_ok(name, value):
                raise CharacterError('attribute not allowed: %s on %s' % (name.split('}')[-1][:30], tag))
            out.set(name, value)
        for child in el:
            out.append(clean(child, depth + 1))
        return out

    if (root.text or '').strip() or not len(root):
        raise CharacterError('a layer is SVG elements, with no text')
    return ''.join(ET.tostring(clean(c, 1), encoding='unicode') for c in root)


def empty():
    return {'version': 1, 'viewbox': list(DEFAULT_VIEWBOX), 'neck_pivot': list(DEFAULT_PIVOT), 'slots': {s: {} for s in SLOTS},
            'default': {}, 'current': {}, 'pending': None}


def valid_name(name):
    n = re.sub(r'\s+', ' ', str(name or '')).strip().lower()
    if not NAME_RE.match(n):
        raise CharacterError('a name is 1 to 40 letters, digits, spaces, - or _')
    return n


def _pose(pose):
    out = {}
    for k, lim in POSE_LIMITS.items():
        v = (pose or {}).get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v:
            out[k] = max(-lim, min(lim, v))
    return out


def make_item(doc, slot, part):
    """part = {layers, parts (face), anchor (accessory), viseme (mouth), pose (face)} -> a checked library item. Raises CharacterError."""
    if slot not in SLOTS:
        raise CharacterError('slot is one of: %s' % ', '.join(SLOTS))
    if not isinstance(part, dict):
        raise CharacterError('a part is an object')
    layers = part.get('layers') or {}
    if not isinstance(layers, dict) or (not layers and slot != 'face'):
        raise CharacterError('layers is an object; %s takes: %s' % (slot, ', '.join(SLOTS[slot])))
    bad = [k for k in layers if k not in SLOTS[slot]]
    if bad:
        raise CharacterError('%s has no layer "%s" (it takes: %s)' % (slot, str(bad[0])[:30], ', '.join(SLOTS[slot])))
    if slot in ('head', 'neck', 'mouth', 'eye_left', 'eye_right', 'brows') and 'main' not in layers:
        raise CharacterError('a new %s needs the layer main' % slot)
    item = {'layers': {k: sanitise(v) for k, v in layers.items()}}
    if slot == 'accessory':
        if part.get('anchor') not in ANCHORS:
            raise CharacterError('an accessory needs anchor = head (moves with the head) or body')
        item['anchor'] = part['anchor']
    if slot in WARDROBE_SLOTS and part.get('seasons'):
        tags = part['seasons']
        if not isinstance(tags, list) or any(t not in SEASON_TAGS for t in tags):
            raise CharacterError('seasons is a list from: %s' % ', '.join(SEASON_TAGS))
        item['seasons'] = [t for t in SEASON_TAGS if t in tags]
    if slot == 'mouth' and part.get('viseme'):
        if part['viseme'] not in VISEMES:
            raise CharacterError('viseme is one of: %s' % ', '.join(VISEMES))
        item['viseme'] = part['viseme']
    if slot == 'face':
        names = part.get('parts')
        if not isinstance(names, dict) or any(k not in FEATURES for k in names) or any(not names.get(k) for k in FACE_NEEDS):
            raise CharacterError('a face needs parts = {eye_left, eye_right, mouth, brows (optional)}: names of existing parts')
        item['parts'] = {}
        for k, v in names.items():
            if not v:
                continue
            n = valid_name(v)
            if n not in doc['slots'][k]:
                raise CharacterError('no %s called "%s" (draw it first)' % (k, n))
            item['parts'][k] = n
        if _pose(part.get('pose')):
            item['pose'] = _pose(part['pose'])
    return item


def check_combo(doc, combo):
    """-> a clean combination, every name known. Raises CharacterError."""
    if not isinstance(combo, dict):
        raise CharacterError('a combination is an object')
    out = {}
    for k, v in combo.items():
        if v is None or v == '':
            continue
        if k == 'accessories':
            if not isinstance(v, list) or len(v) > ACCESSORIES_MAX:
                raise CharacterError('accessories is a list of at most %d names' % ACCESSORIES_MAX)
            out[k] = []
            for name in v:
                n = valid_name(name)
                if n not in doc['slots']['accessory']:
                    raise CharacterError('no accessory called "%s"' % n)
                if n not in out[k]:
                    out[k].append(n)
        elif k in SINGLE or k in FEATURES:
            n = valid_name(v)
            if n not in doc['slots'][k]:
                raise CharacterError('no %s called "%s"' % (k, n))
            out[k] = n
        else:
            raise CharacterError('unknown part: %s' % str(k)[:30])
    return out


def merged(doc, base, changes):
    """base combination + changes. A new face drops the eyes, brows and mouth chosen over the old one. 'face' as an eyes/mouth value
    (the word `face`) means: back to what the face names."""
    out = dict(base)
    if changes.get('face'):
        for k in FEATURES:
            out.pop(k, None)
    for k, v in changes.items():
        if k in FEATURES and v == 'face':
            out.pop(k, None)
        elif v is not None and v != '':
            out[k] = v
    return check_combo(doc, out)


def current(doc):
    """The chosen combination, else the default, else the first part of each slot."""
    for c in (doc.get('current'), doc.get('default')):
        if c:
            return check_combo(doc, c)
    return {s: sorted(doc['slots'][s])[0] for s in SINGLE if doc['slots'][s]}


def compose(doc, combo, pose=None):
    """-> one SVG document. Groups: head-behind and head (move together around neck_pivot), body (still); in head: eye_left, eye_right,
    brows, mouth."""
    slots = doc['slots']
    part = {s: slots[s].get(combo.get(s), {}).get('layers', {}) for s in SINGLE}
    face = slots['face'].get(combo.get('face'), {})
    features = ''
    for k in FEATURES:
        name = combo.get(k) or face.get('parts', {}).get(k)
        features += '<g id="%s">%s</g>' % (k, slots[k].get(name, {}).get('layers', {}).get('main', ''))
    worn = [slots['accessory'][n] for n in combo.get('accessories') or []]
    acc = lambda anchor, layer: ''.join(a['layers'].get(layer, '') for a in worn if a['anchor'] == anchor)
    move = _pose(pose if pose is not None else face.get('pose'))
    px, py = doc['neck_pivot']
    transform = ' transform="translate(0 %g) rotate(%g %g %g)"' % (move.get('lift', 0), move.get('tilt', 0), px, py) if move else ''
    behind = part['hair'].get('back', '') + acc('head', 'back')
    body = (acc('body', 'back') + part['torso'].get('under', '') + part['neck'].get('main', '') + part['torso'].get('main', '')
            + part['torso'].get('front', '') + acc('body', 'main'))
    head = part['head'].get('main', '') + part['face'].get('extra', '') + features + part['hair'].get('front', '') + acc('head', 'main')
    return ('<svg xmlns="%s" viewBox="%g %g %g %g" width="%d" height="%d"><g id="head-behind"%s>%s</g><g id="body">%s</g><g id="head"%s>%s</g></svg>'
            % ((NS,) + tuple(doc['viewbox']) + (SIZE, SIZE, transform, behind, body, transform, head)))


def render(svg, background=None, renderer=None, size=SIZE):
    """-> PNG bytes (size x size, transparent unless a background colour is given)."""
    if background and not COLOUR_RE.match(background):
        raise CharacterError('background is a colour such as #dce9f5, or empty for transparent')
    try:
        if renderer is None:
            import resvg_py                  # in the add-on image (Dockerfile)
            renderer = resvg_py.svg_to_bytes
        png = bytes(renderer(svg_string=svg, width=size, height=size, background=background or None, skip_system_fonts=True))
    except ImportError:
        raise CharacterError('the picture renderer is not installed')
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException:                    # a Rust panic is not an Exception
        raise CharacterError('the drawing could not be rendered')
    if png[:8] != b'\x89PNG\r\n\x1a\n':
        raise CharacterError('the drawing could not be rendered')
    return png


class Character:
    """Reads and changes the stored character of the personas in PERSONAS."""

    def __init__(self, app):
        self.app, self.lock, self.renderer = app, threading.RLock(), None

    def load(self, key):
        who = town.resident_of(key)
        if who not in PERSONAS or who not in self.app.stores or key not in self.app.stores:
            raise CharacterError('there is no character for this persona')
        return self.app.adb.read_doc(who, 'character') or empty()

    def save(self, key, doc):
        self.app.adb.write_doc(town.resident_of(key), 'character', doc)

    def picture(self, doc, combo, background=None):
        return render(compose(doc, combo), background, self.renderer)

    def library(self, key):
        self.sync(key)
        doc = self.load(key)
        out = {'parts': {s: sorted(doc['slots'][s]) for s in SLOTS}, 'wearing': current(doc), 'pending': (doc.get('pending') or {}).get('name')}
        out.update({n: doc[k] for k, n in (('bag', 'outfits_with_you'), ('later', 'put_on_when_home')) if doc.get(k)})
        return out

    def look(self, key, changes, background=None):
        """-> (png, combination). Nothing is saved."""
        doc = self.load(key)
        if not any(doc['slots'].values()):
            raise CharacterError('no character art is loaded yet (the owner loads it once after installing)')
        combo = merged(doc, current(doc), changes)
        return self.picture(doc, combo, background), combo

    # ---- where her outfits are: in the wardrobe at home, except those with her (bag: worn or taken off since she left, packed, bought)
    def at_home(self, key='clara'):
        if town.resident_of(key) != 'clara':      # only Clara goes anywhere yet
            return True
        home = getattr(self.app, 'world_home', None)
        return home is None or home()

    def _carry(self, doc, home):
        """Bring the bag up to date with where she is (in place). Home again: the outfit she was waiting for goes on. -> changed."""
        state = lambda: [doc.get(k) for k in ('current', 'bag', 'out', 'later')]
        before = state()
        if not home:
            torso, bag = current(doc).get('torso'), doc.get('bag') or []
            doc['out'] = True
            if torso and torso not in bag:
                doc['bag'] = bag + [torso]
        else:
            later = doc.pop('later', None)
            if later in doc['slots']['torso']:
                doc['current'] = dict(current(doc), torso=later)
                doc['worn_day'] = self.app._day()
            if doc.pop('out', None):
                doc.pop('bag', None)
        return state() != before

    def sync(self, key):
        home = self.at_home(key)                    # asked outside the lock: it reads her world
        with self.lock:
            doc = self.load(key)
            if self._carry(doc, home):
                self.save(key, doc)

    def wear(self, key, changes):
        """-> (png, combination, the outfit left at home for later or None)."""
        home, waiting = self.at_home(key), None
        with self.lock:
            doc = self.load(key)
            if self._carry(doc, home):
                self.save(key, doc)
            png, combo = self.look(key, changes)
            if changes.get('torso'):
                if not home and combo['torso'] not in doc.get('bag', []):
                    waiting = doc['later'] = combo['torso']
                    changes = {k: v for k, v in changes.items() if k != 'torso'}
                    png, combo = self.look(key, changes)
                else:
                    doc.pop('later', None)
            if changes or not waiting:
                doc['current'] = combo
                doc['worn_day'] = self.app._day()    # task 879: a choice made today is not replaced by the daily outfit
            self.save(key, doc)
        return png, combo, waiting

    def pack(self, key, name):
        """Put an outfit from the wardrobe in her bag, to take with her. -> a sentence."""
        home = self.at_home(key)
        with self.lock:
            doc, n = self.load(key), valid_name(name)
            self._carry(doc, home)
            if n not in doc['slots']['torso']:
                raise CharacterError('no torso called "%s"' % n)
            bag = doc.get('bag') or []
            if n not in bag:
                if not home:
                    raise CharacterError('the "%s" is at home in your wardrobe: you can only pack while you are at home' % n)
                if len(bag) >= BAG_MAX:
                    raise CharacterError('your bag is full (%d outfits)' % BAG_MAX)
                doc['bag'] = bag + [n]
            self.save(key, doc)
        return 'the "%s" is with you. Outfits with you: %s' % (n, ', '.join(doc['bag']))

    def propose(self, key, slot, name, part):
        """Draw a new part on the current combination and hold it as the one pending part. -> (png, pending id)."""
        with self.lock:
            doc, n = self.load(key), valid_name(name)
            item = make_item(doc, slot, part)
            if n in doc['slots'][slot] or (slot in FEATURES and n == 'face'):
                raise CharacterError('the name "%s" is taken for %s: pick another' % (n, slot))
            if len(doc['slots'][slot]) >= ITEMS_MAX:
                raise CharacterError('that slot is full')
            if slot in WARDROBE_SLOTS and sum(len(doc['slots'][s]) for s in WARDROBE_SLOTS) >= WARDROBE_MAX:
                raise CharacterError('the wardrobe is full (%d): take one of your own out first (character_remove)' % WARDROBE_MAX)
            trial = json.loads(json.dumps(doc))
            trial['slots'][slot][n] = item
            base = current(doc)
            worn = (base.get('accessories') or [])[-(ACCESSORIES_MAX - 1):] + [n]
            png = self.picture(trial, merged(trial, base, {'accessories': worn} if slot == 'accessory' else {slot: n}))
            pid = secrets.token_hex(4)
            doc['pending'] = {'id': pid, 'slot': slot, 'name': n, 'item': item}
            self.save(key, doc)
        return png, pid

    def decide(self, key, pid, keep):
        """Keep or drop the pending part. -> a sentence."""
        home = self.at_home(key)
        with self.lock:
            doc = self.load(key)
            p = doc.get('pending')
            if not p or p['id'] != pid:
                raise CharacterError('no part with that id is waiting (only the newest preview can be kept)')
            doc['pending'] = None
            if keep:
                doc['slots'][p['slot']][p['name']] = dict(p['item'], made=int(self.app.clock()))      # made = she drew it: she may remove it
                self._carry(doc, home)
                if p['slot'] == 'torso' and not home:        # bought where she is, so it is with her
                    doc['bag'] = (doc.get('bag') or []) + [p['name']]
            self.save(key, doc)
        return ('kept the %s "%s" (not worn yet: use character_wear)' if keep else 'dropped the %s "%s"') % (p['slot'], p['name'])

    def pending_part(self, key, pid):
        """-> (slot, name) of the pending part with this id, or None."""
        p = self.load(key).get('pending') or {}
        return (p['slot'], p['name']) if p.get('id') == pid else None

    def remove(self, key, slot, name):
        """Take out an outfit or accessory the persona drew herself (never one the owner loaded). -> a sentence."""
        with self.lock:
            doc, n = self.load(key), valid_name(name)
            if slot not in WARDROBE_SLOTS:
                raise CharacterError('only a torso (outfit) or an accessory can be removed')
            item = doc['slots'][slot].get(n)
            if not item:
                raise CharacterError('no %s called "%s"' % (slot, n))
            if not item.get('made'):
                raise CharacterError('"%s" came with your character: only things you drew yourself can be removed' % n)
            del doc['slots'][slot][n]
            for field in ('current', 'default'):
                c = doc.get(field) or {}
                if slot == 'accessory' and c.get('accessories'):
                    c['accessories'] = [a for a in c['accessories'] if a != n]
                elif c.get(slot) == n:
                    others = [t for t in sorted(doc['slots'][slot]) if t != n]
                    c[slot] = (doc.get('default') or {}).get(slot) if field == 'current' else (others[0] if others else None)
                    if c[slot] not in doc['slots'][slot]:
                        c[slot] = others[0] if others else None
                    if not c[slot]:
                        del c[slot]
            self.save(key, doc)
        return 'removed the %s "%s"' % (slot, n)

    def import_bundle(self, key, bundle):
        """The owner's one-off load: {slots: {slot: {name: part}}, default?, viewbox?, neck_pivot?} (part: see make_item). All or nothing.
        Parts with the same name are replaced; other parts (the persona's own additions) and the current choice stay."""
        if not isinstance(bundle, dict) or not isinstance(bundle.get('slots'), dict):
            raise CharacterError('slots is needed')
        if any(s not in SLOTS or not isinstance(p, dict) for s, p in bundle['slots'].items()):
            raise CharacterError('unknown slot, or a slot that is not an object')
        with self.lock:
            doc, count = self.load(key), 0
            for slot in SLOTS:               # SLOTS order: eyes, brows and mouths are there before the faces that name them
                for name, part in bundle['slots'].get(slot, {}).items():
                    n = valid_name(name)
                    try:
                        doc['slots'].setdefault(slot, {})[n] = make_item(doc, slot, part)
                    except CharacterError as e:
                        raise CharacterError('%s "%s": %s' % (slot, n, e))
                    count += 1
                if len(doc['slots'][slot]) > ITEMS_MAX:
                    raise CharacterError('too many parts in %s' % slot)
            for field, size in (('viewbox', 4), ('neck_pivot', 2)):
                v = bundle.get(field)
                if v is not None:
                    if not (isinstance(v, list) and len(v) == size and all(type(x) in (int, float) and abs(x) <= 10000 for x in v)):
                        raise CharacterError('%s is %d numbers' % (field, size))
                    doc[field] = v
            if bundle.get('default') is not None:
                doc['default'] = check_combo(doc, bundle['default'])
            self.save(key, doc)
        return count

    def save_picture(self, key, folder, background=None, stamp=None):
        """Render the current combination into the approved picture folder. -> file name. Never sets it anywhere."""
        png, _ = self.look(key, {}, background)
        name = 'character-%s-%s.png' % (key, time.strftime('%Y%m%d%H%M%S', time.gmtime(stamp)))
        try:
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, name), 'wb') as f:
                f.write(png)
        except OSError:
            raise CharacterError('the picture could not be saved')
        keep = self.app.stores[key].state().get('avatar_chosen')
        old = sorted(f for f in os.listdir(folder) if f.startswith('character-%s-' % key) and f != keep and f != name)
        for f in old[:max(0, len(old) - (PICTURES_KEEP - 1))]:
            try:
                os.remove(os.path.join(folder, f))
            except OSError:
                pass
        return name


def image_content(png, text):
    return {'content': [{'type': 'image', 'data': base64.b64encode(png).decode(), 'mimeType': 'image/png'}, {'type': 'text', 'text': text}], 'isError': False}

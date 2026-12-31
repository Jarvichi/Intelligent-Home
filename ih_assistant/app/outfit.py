"""Clara's outfits (task 879). Three things, all from her layered character (character.py):
- the saved outfit as transparent layers for her screen (read only, in the screen's 300 px coordinates);
- a new outfit each morning, chosen by fixed season rules (no model call), and a profile picture that follows every saved change;
- a weekly shopping trip, where she draws one or two new things herself.
No art is here: it is add-on data. Item names are only used to guess a season when an item has no `seasons` of its own."""
import hashlib, io, json, os, re, tempfile, time

import character as charmod
import selfprompts as selfmod

KEY = 'clara'
SIDE = 300                                  # the character's square on the screen (px)
SCALE = 0.575                               # art units -> screen px (the screen's build script uses the same numbers)
VIEW = (260 - SIDE / 2 / SCALE, -22.0, SIDE / SCALE, SIDE / SCALE)
SLEEVE_AT = ((75, 283), (225, 283))         # where her arms start, screen px: the outfit's colour there is the sleeve colour
LAYERS = ('body', 'head', 'back', 'hair', 'hair_back', 'mouth')   # the last three stand in for the screen's built-in hair and mouth
DAILY_AT = '06:00'
DATE_HATS = ('santa hat', 'witch hat')      # the screen puts these on by date itself
NOT_DAILY = DATE_HATS + ('book', 'cup of tea', 'balloon', 'headphones', 'pyjamas')   # props, night wear, or it looks muted
HAT_WORDS = frozenset(('hat', 'beanie', 'crown', 'cap', 'beret', 'antlers', 'ears', 'tiara', 'helmet', 'hood', 'bandana'))
NAME_TAGS = (                               # first match wins
    (('festive', 'christmas', 'santa', 'reindeer', 'xmas'), ('christmas',)),
    (('witch', 'pumpkin', 'spooky', 'halloween'), ('halloween',)),
    (('winter', 'snowflake', 'mittens', 'earmuffs', 'bobble'), ('winter',)),
    (('beanie', 'turtleneck', 'wool', 'scarf'), ('autumn', 'winter')),
    (('hoodie', 'cardigan', 'jumper', 'jacket'), ('autumn', 'winter', 'spring')),
    (('raincoat',), ('spring', 'autumn')),
    (('summer', 'sun', 'sunglasses', 'vest'), ('summer',)),
    (('t-shirt', 'flower', 'floral', 'dungarees', 'blouse'), ('spring', 'summer')),
)
SHOP_ID = 'shopping_trip'
SHOP_ITEMS = 2                              # new things kept in one trip
SHOP_HOUR = 11                              # Saturday or Sunday, from this hour
PICTURE_CHECK_S = 30                        # how often the saved look is compared with the picture
PICTURE_SETTLE_S = 90                       # several edits in a row make one picture: the look must have stood this long

SHOP_TEXT = ('INTERNAL, NOT FROM {user}. Time for your weekly shopping trip (pretend shopping: no money, no web, nothing is bought). Draw one or two NEW, '
             'original things for your wardrobe that you would really like, in the same flat style as the rest: slot torso (an outfit; layer main) or '
             'accessory (anchor head or body). Use character_new with seasons for the time of year it suits, look at the preview, fix it if it looks wrong, '
             'then character_keep with keep=true. You do not need to ask anyone. Never copy a brand, a logo or a real person\'s look. The add-on shows '
             '{user} the picture itself and says it can be taken back out. You already have: outfits {torso}; accessories {accessories}.')


def look_version(doc):
    """Changes when her saved look does (never with the weather: that only dresses the screen's copy)."""
    return hashlib.sha1(charmod.compose(doc, charmod.current(doc)).encode()).hexdigest()[:12]


def is_hat(name):
    return bool(HAT_WORDS & set(re.split(r'[^a-z]+', name)))


def season_of(day):
    """-> the tags that fit this date."""
    out = {('winter', 'spring', 'summer', 'autumn')[(day.month % 12) // 3]}
    if day.month == 12 and day.day <= 26:
        out.add('christmas')
    if day.month == 10 and day.day >= 25:
        out.add('halloween')
    return out


def date_hat(day):
    return (day.month == 12 and day.day <= 26) or (day.month == 10 and day.day >= 25)


def tags_of(name, item):
    if item.get('seasons'):
        return tuple(item['seasons'])
    words = set(re.split(r'[^a-z-]+', name))
    return next((tags for keys, tags in NAME_TAGS if words & set(keys)), ())


def suits(name, item, day):
    """No tags = any time. Christmas and Halloween things only on their days."""
    tags, now = set(tags_of(name, item)), season_of(day)
    return not tags or bool(tags & now)


def daily(doc, day, rng):
    """-> today's combination: another outfit than the one on now, maybe one accessory, earrings mostly. Head, hair and face stay."""
    base = charmod.current(doc)
    pick = lambda seq: seq[int(rng() * len(seq)) % len(seq)]
    torsos = [n for n, i in sorted(doc['slots']['torso'].items()) if n not in NOT_DAILY and suits(n, i, day)]
    others = [n for n in torsos if n != base.get('torso')]
    out = {k: v for k, v in base.items() if k != 'accessories'}
    if others or torsos:
        seasonal = [n for n in others if set(tags_of(n, doc['slots']['torso'][n])) & season_of(day)]
        out['torso'] = pick(seasonal) if seasonal and rng() < 0.6 else pick(others or torsos)
    acc = []
    if 'earrings' in doc['slots']['accessory'] and rng() < 0.7:
        acc.append('earrings')
    worn = set(base.get('accessories') or [])
    extra = [n for n, i in sorted(doc['slots']['accessory'].items()) if n != 'earrings' and n not in NOT_DAILY and n not in worn
             and suits(n, i, day) and not (date_hat(day) and is_hat(n))]
    if extra and rng() < 0.65:
        acc.append(pick(extra))
    out['accessories'] = acc
    return charmod.check_combo(doc, out)


# ---- the screen's layers
def _wrap(content):
    return '<svg xmlns="%s" viewBox="%g %g %g %g" width="%d" height="%d">%s</svg>' % ((charmod.NS,) + VIEW + (SIDE, SIDE, content))


def layers(doc, combo, uniform=None):
    """-> ({a name in LAYERS: SVG elements ('' = nothing)}, torso only, wears a hat). The date hats are left to the screen.
    `mouth` is filled only when a mouth was chosen by name: otherwise the screen keeps its own resting face.
    uniform (task 928): the torso layers of her work clothes, shown instead of her outfit; dress code: no hat and nothing on the body."""
    slots = doc['slots']
    torso = slots['torso'].get(combo.get('torso'), {}).get('layers', {})
    names = [n for n in combo.get('accessories') or [] if n not in DATE_HATS]
    if uniform:
        torso = uniform
        names = [n for n in names if slots['accessory'][n]['anchor'] == 'head' and not is_hat(n)]
    worn = [slots['accessory'][n] for n in names]
    acc = lambda anchor, layer: ''.join(a['layers'].get(layer, '') for a in worn if a['anchor'] == anchor)
    cloth = torso.get('under', '') + slots['neck'].get(combo.get('neck'), {}).get('layers', {}).get('main', '') + torso.get('main', '') + torso.get('front', '')
    hair = slots['hair'].get(combo.get('hair'), {}).get('layers', {})
    out = {'body': acc('body', 'back') + cloth + acc('body', 'main'), 'head': acc('head', 'main'), 'back': acc('head', 'back'),
           'hair': hair.get('front', ''), 'hair_back': hair.get('back', ''),
           'mouth': slots['mouth'].get(combo.get('mouth'), {}).get('layers', {}).get('main', '')}
    hat = any(slots['accessory'][n]['anchor'] == 'head' and is_hat(n) for n in names)
    return out, torso.get('under', '') + torso.get('main', '') + torso.get('front', ''), hat


# What the scene pictures can show (place_picture.py): by the words in the names of what she has on
JEANS = (66, 90, 140)
COLOURS = {'skirt': (150, 70, 100), 'shorts': (96, 120, 160), 'dress': (120, 60, 130), 'pyjamas': (169, 196, 230), 'dungarees': (63, 111, 168)}
FOOTWEAR = (('heels', 'heels'), ('wellies', 'wellies'), ('slippers', 'slippers'), ('trainers', 'trainers'), ('boots', 'boots'))


def scene_wear(torso, worn_torso, accessories, owned, walking):
    """-> (top, bottom, shoes, the garment whose colour the top takes, the one for the bottom, pattern).
    torso: the outfit she chose (its bottom half stays under a coat); worn_torso: with the weather's coat. owned: things in her
    game (shoes she bought). walking: a hike or walk, where bought boots come first. No practical overrides: a party dress
    keeps its heels on a hike."""
    words = lambda name: set(re.split(r'[^a-z]+', str(name or '').lower()))
    own, on = words(torso), words(worn_torso)
    kind = ('dress' if 'dress' in own else 'skirt' if 'skirt' in own else 'shorts' if 'shorts' in own
            else 'pyjamas' if own & {'pyjamas', 'pyjama'} else 'dungarees' if 'dungarees' in own else 'jeans')
    top = 'bare' if on & {'dress', 'vest'} else 'bib' if 'dungarees' in on else 'sleeved'
    bottom = 'skirt' if kind in ('dress', 'skirt') else 'shorts' if kind == 'shorts' else 'trousers'
    on_feet = words(' '.join(accessories or []))
    shoes = next((s for w, s in FOOTWEAR if w in on_feet or w in own), None)
    if not shoes:
        if kind == 'dress' and own & {'party', 'sequin', 'sequins', 'sequinned'}:
            shoes = 'heels'
        elif kind == 'pyjamas':
            shoes = 'slippers'
        else:
            order = ('walking boots', 'trainers', 'wellies') if walking else ('trainers', 'walking boots', 'wellies')
            have = next((s for s in order if s in (owned or ())), 'trainers')
            shoes = 'boots' if have == 'walking boots' else have
    pattern = 'sequins' if own & {'party', 'sequin', 'sequins', 'sequinned'} and kind in ('dress', 'skirt') else 'spots' if kind == 'pyjamas' else ''
    return top, bottom, shoes, worn_torso if top == 'bare' else None, torso if kind != 'jeans' else None, pattern


def garment_colour(png):
    """-> (r, g, b) most of an outfit's lower part has, skin not counted, or None."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(png)).convert('RGBA').crop((0, SIDE - 45, SIDE, SIDE))
        seen = [(n, c[:3]) for n, c in img.getcolors(img.width * img.height)
                if c[3] >= 250 and not (c[0] > 225 and 170 < c[1] < 232 and 140 < c[2] < 215)]
        return tuple(max(seen)[1]) if seen else None
    except Exception:
        return None


def sleeve_colour(png):
    """-> '#rrggbb' of the outfit where the arms start, or ''."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(png)).convert('RGBA')
        for x, y in SLEEVE_AT:
            r, g, b, a = img.getpixel((x, y))
            if a >= 200:
                return '#%02x%02x%02x' % (r, g, b)
    except Exception:
        pass
    return ''


def lip_colour(png):
    """-> '#rrggbb' most of the mouth has (teeth do not count), or ''."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(png)).convert('RGBA')
        seen = [(n, c) for n, c in img.getcolors(img.width * img.height) if c[3] >= 250 and min(c[:3]) < 200]
        return '#%02x%02x%02x' % max(seen)[1][:3] if seen else ''
    except Exception:
        return ''


class Screen:
    """The read-only answers for the screen, for Clara only. None = there is no character art (the screen keeps its own jumper)."""

    def __init__(self, character, dress=None, uniform=None):
        self.character, self.colours, self.garments, self.dress = character, {}, {}, dress   # dress(doc, combo) -> combo: the weather (task 909)
        self.uniform = uniform   # () -> torso layers of her work clothes while she is on shift, else None (task 928)

    def _now(self):
        doc = self.character.load(KEY)
        if not doc['slots'].get('torso') or not doc['slots'].get('head'):
            return None
        combo = charmod.current(doc)
        return layers(doc, self.dress(doc, combo) if self.dress else combo, self.uniform() if self.uniform else None)

    def look(self):
        """Her saved outfit without the weather: the screen says it is going to change only when this differs (task 902)."""
        doc = self.character.load(KEY)
        parts, _, hat = layers(doc, charmod.current(doc))
        return hashlib.sha1(json.dumps([parts, hat], sort_keys=True).encode()).hexdigest()[:12]

    def info(self):
        try:
            got = self._now()
            if not got:
                return None
            parts, torso, hat = got
            version = hashlib.sha1(json.dumps([parts, hat], sort_keys=True).encode()).hexdigest()[:12]
            if version not in self.colours:
                draw = lambda svg: charmod.render(_wrap(svg), None, self.character.renderer, SIDE)
                self.colours = {version: (sleeve_colour(draw(torso)) if torso else '', lip_colour(draw(parts['mouth'])) if parts['mouth'] else '')}
            sleeve, lips = self.colours[version]
            return dict({n: bool(parts[n]) for n in LAYERS if n != 'body'}, version=version, look=self.look(), sleeve=sleeve, lips=lips, hat=hat)
        except charmod.CharacterError:
            return None

    def wear(self, owned, walking):
        """For the scene pictures -> (top, bottom, shoes, top colour, bottom colour, pattern), or None for the shipped jumper,
        jeans and boots (also with no character art, and in her work clothes)."""
        try:
            doc = self.character.load(KEY)
            if not doc['slots'].get('torso') or (self.uniform and self.uniform()):
                return None
            combo = charmod.current(doc)
            dressed = self.dress(doc, combo) if self.dress else combo
            top, bottom, shoes, top_of, bottom_of, pattern = scene_wear(combo.get('torso'), dressed.get('torso'),
                                                                        dressed.get('accessories'), owned, walking)

            def colour(name, fallback):
                torso = doc['slots']['torso'].get(name, {}).get('layers', {})
                svg = torso.get('under', '') + torso.get('main', '') + torso.get('front', '')
                return (svg and self._colour(svg)) or fallback

            kind = lambda name: next((k for k in COLOURS if k in str(name or '')), 'dress')
            top_colour = colour(top_of, COLOURS[kind(top_of)]) if top_of else JEANS
            bottom_colour = colour(bottom_of, COLOURS[kind(bottom_of)]) if bottom_of else JEANS
            got = (top, bottom, shoes, top_colour, bottom_colour, pattern)
            return None if got == ('sleeved', 'trousers', 'boots', JEANS, JEANS, '') else got
        except (charmod.CharacterError, OSError):
            return None

    def _colour(self, svg):
        key = hashlib.sha1(svg.encode()).hexdigest()
        if key not in self.garments:
            try:
                self.garments[key] = garment_colour(charmod.render(_wrap(svg), None, self.character.renderer, SIDE))
            except charmod.CharacterError:
                return None
        return self.garments[key]

    def png(self, layer):
        try:
            got = self._now()
            if not got or layer not in LAYERS or not got[0][layer]:
                return None
            return charmod.render(_wrap(got[0][layer]), None, self.character.renderer, SIDE)
        except charmod.CharacterError:
            return None


class Wardrobe:
    """Methods mixed into the Assistant: the daily outfit, the profile picture that follows it, and the shopping trip."""

    def tick_outfit(self, key):
        if key != KEY or not self.is_live(key):
            return
        try:
            self.character.sync(key)          # home again: the outfit she was waiting for goes on
        except charmod.CharacterError as e:
            self.log('persona %s: wardrobe not checked (%s)' % (key, e))
        if self.opts.get('daily_outfit', True):
            self.outfit_daily(key)
        self.outfit_picture(key)
        if self.opts.get('shopping_trip', True):
            self.shop_weekly(key)

    def outfit_daily(self, key):
        """Once a day from 06:00. -> the new combination, or None. Something she (or her person, through her) put on today stays."""
        now, st, day = self.now(), self.stores[key], self._day()
        if '%02d:%02d' % (now.hour, now.minute) < DAILY_AT or st.state().get('outfit_day') == day:
            return None
        self.character.sync(key)
        with self.character.lock:
            doc = self.character.load(key)
            if not doc['slots']['torso']:
                return None
            st.update_state(lambda s: s.__setitem__('outfit_day', day))
            if doc.get('worn_day') == day:
                return None
            pool = doc['slots']['torso']
            if doc.get('out'):        # away from home she can only choose from what is with her
                pool = {n: i for n, i in pool.items() if n in doc.get('bag', [])}
            try:
                combo = daily(dict(doc, slots=dict(doc['slots'], torso=pool)), now.date(), self.rng)
            except charmod.CharacterError as e:
                self.log('persona %s: no daily outfit (%s)' % (key, e))
                return None
            doc['current'] = combo
            self.character.save(key, doc)
            auto = look_version(doc)
        st.update_state(lambda s: s.__setitem__('outfit_auto', auto))   # the rules chose this one, not a person
        self.log('persona %s: daily outfit chosen' % key)
        return combo

    def usual_picture(self, key):
        """Whether the profile picture may be replaced: none yet, the configured everyday one, her drawn character, or a season picture the
        add-on put on by itself. A picture somebody chose on purpose (made, uploaded, another saved one) is left alone."""
        s, c = self.stores[key].state(), self.cfg[key]
        name = s.get('avatar_current') or s.get('avatar_applied') or ''
        if name in ('', c.get('avatar_normal', '')) or name.startswith('character-%s-' % key):
            return True
        return name in (c.get('avatar_seasons') or {}).values() and s.get('avatar_chosen') != name

    def outfit_picture(self, key):
        """Set the profile picture to a transparent cut-out of her saved look when that has changed. -> the file name, or None.
        A change somebody made replaces whatever picture is on (the newest choice wins); the automatic daily outfit only replaces
        a usual one. Discord's limit is kept: a refused change is tried again later, with the look as it is then."""
        st, now = self.stores[key], self.clock()
        if key not in self.discord or now - self.outfit_at.get(key, 0) < PICTURE_CHECK_S:
            return None
        self.outfit_at[key] = now
        try:
            doc = self.character.load(key)
            if not doc['slots']['torso']:
                return None
            version = look_version(doc)
            s = st.state()
            done = s.get('outfit_picture')
            if done == version:
                self.outfit_seen.pop(key, None)
                return None
            seen = self.outfit_seen.get(key)
            if not seen or seen[0] != version:
                self.outfit_seen[key] = (version, now)
                return None
            if now - seen[1] < PICTURE_SETTLE_S:
                return None
            chosen_change = bool(done) and version != s.get('outfit_auto')
            if not chosen_change and not self.usual_picture(key):
                st.update_state(lambda s: s.__setitem__('outfit_picture', version))   # not tried again for this outfit
                return None
            if self.avatar_limited(key):
                return None
            name = self.character.save_picture(key, os.environ.get('IHP_AVATARS', '/data/avatars'), None, now)
        except charmod.CharacterError as e:
            self.log('persona %s: outfit picture not made (%s)' % (key, e))
            return None
        code, r = self.identity(key, {'avatar_file': name, 'picture_source': 'chat'})     # 'chat': not one of the monthly private changes
        if code != 200 or (r or {}).get('dry'):
            self.log('persona %s: outfit picture not set (%s), tried again later' % (key, code))
            return None
        st.update_state(lambda s: s.__setitem__('outfit_picture', version))
        return name

    def outfit_picture_chosen(self, key):
        """A picture was just set: the look as it is now is dealt with, so only a LATER change replaces that picture."""
        try:
            doc = self.character.load(key)
            if not doc['slots']['torso']:
                return
            version = look_version(doc)
        except charmod.CharacterError:
            return
        self.stores[key].update_state(lambda s: s.__setitem__('outfit_picture', version))

    # ---- shopping
    def shop_open(self, key):
        t = self.stores[key].state().get('shop') or {}
        return t if self.clock() - t.get('at', 0) < selfmod.SELF_WINDOW_S else None

    def shop_text(self, key):
        doc = self.character.load(key)
        user = self.stores[key].profile().get('person_name') or 'the person you chat with'
        text = SHOP_TEXT.replace('{user}', user).replace('{torso}', ', '.join(sorted(doc['slots']['torso'])) or 'none')
        text = text.replace('{accessories}', ', '.join(sorted(doc['slots']['accessory'])) or 'none')
        return text + self.shop_money() + self.shop_where(key)

    def shop_where(self, key):
        """Task 937: keeping happens in the clothes shop. The trip itself never fails for being somewhere else."""
        why = self.clothes_blocked('accessory')
        return ' In your world game %s. If you cannot go now, keep nothing: that is fine, finish as usual.' % why if why else ''

    def shop_money(self):
        """Task 916: what new things cost in her world game ('' when clothes are free)."""
        cost = self.clothes_cost('accessory')
        if not cost:
            return ''
        price, coins = cost
        outfit_price = self.clothes_cost('torso')[0]
        if coins < price:
            return (' In your world game new clothes cost buttons (accessory %d, outfit %d) and you have %d: not enough, so draw nothing this time. '
                    'What you have stays yours; you can earn buttons with a shift (clara_world work) if you like.' % (price, outfit_price, coins))
        return ' In your world game new clothes cost buttons (accessory %d, outfit %d); you have %d, so keep only what you can pay for.' % (price, outfit_price, coins)

    def shop_blocked(self, key, quiet=True):
        """Why no trip may start now (None = it may)."""
        c, now = self.cfg[key], self.now()
        if not self.is_live(key):
            return 'not live'
        if not self.character.load(key)['slots']['torso']:
            return 'no character art is loaded'
        if quiet and self.quiet_now(key, now):
            return 'quiet hours'
        if self.usage_out()[0]:
            return 'out of model usage'
        if self.shop_open(key):
            return 'a shopping trip is already open'
        return None

    def shop_start(self, key):
        st, t, day = self.stores[key], self.clock(), self._day()
        st.update_state(lambda s: s.__setitem__('shop', {'at': t, 'day': day, 'added': []}))

    def shop_queue(self, key):
        """Start a trip and hand her the silent private prompt. -> True."""
        self.shop_start(key)
        t = self.clock()

        def add(x):
            lg = [e for e in (x.get('self_log') or []) if isinstance(e, dict)]
            lg.append({'at': t, 'prompt_id': SHOP_ID, 'status': 'asked'})
            x['self_log'] = lg[-selfmod.LOG_KEEP:]
            x['self_open'] = {'id': SHOP_ID, 'at': t}
        st = self.stores[key]
        st.update_state(add)
        text = self.shop_text(key) + ' When done, call selfdone with prompt id %s.' % SHOP_ID
        st.append_event({'type': 'self_prompt', 'silent': True, 'source': 'self', 'prompt_id': SHOP_ID, 'text': text[:2000], 'facts': {'group': 'wardrobe'}})
        self.log('persona %s: shopping trip queued' % key)
        return True

    def shop_weekly(self, key):
        """Once a week, at a weekend from 11:00, under the same switch as the private prompts (autonomy_level 0 = never)."""
        now, st = self.now(), self.stores[key]
        week = '%d-%02d' % tuple(now.isocalendar())[:2]
        if self.cfg[key]['autonomy_level'] <= 0 or now.weekday() < 5 or now.hour < SHOP_HOUR or st.state().get('shop_week') == week:
            return False
        if self.self_open(key) or self.shop_blocked(key):
            return False   # tried again on a later tick this weekend
        st.update_state(lambda s: s.__setitem__('shop_week', week))
        return self.shop_queue(key)

    def shop_now(self, key):
        """The owner asks for a trip (POST /persona/clara/character/shop). One a day. -> (code, body)."""
        if key != KEY or key not in self.stores:
            return 404, {'ok': False, 'why': 'there is no wardrobe for this persona'}
        if (self.stores[key].state().get('shop') or {}).get('day') == self._day():
            return 429, {'ok': False, 'why': 'she has been shopping today'}
        why = self.shop_blocked(key)
        if why:
            return 409, {'ok': False, 'why': why}
        self.shop_queue(key)
        return 200, {'ok': True, 'queued': True}

    def shop_full(self, key):
        t = self.shop_open(key)
        return bool(t) and len(t.get('added') or []) >= SHOP_ITEMS

    def shop_kept(self, key, slot, name):
        """Something was kept: during a trip, note it and show the person the picture. -> a sentence for the tool answer ('' outside a trip)."""
        if slot not in charmod.WARDROBE_SLOTS or not self.shop_open(key):
            return ''
        self.stores[key].update_state(lambda s: s['shop'].setdefault('added', []).append([slot, name]))
        return ' Your person has been sent the picture.' if self.shop_show(key, slot, name) else ' The picture could not be sent: tell them yourself.'

    def shop_show(self, key, slot, name):
        if key not in self.discord or not self.is_live(key):
            return False
        try:
            doc = self.character.load(key)
            base = charmod.current(doc)
            worn = (base.get('accessories') or [])[-(charmod.ACCESSORIES_MAX - 1):] + [name]
            png = self.character.picture(doc, charmod.merged(doc, base, {'accessories': worn} if slot == 'accessory' else {slot: name}))
            with tempfile.NamedTemporaryFile(suffix='.png') as f:
                f.write(png)
                f.flush()
                text = 'New in my wardrobe: %s. If you do not like it, tell me and I will take it out again.' % name
                with self._send_lock(key):
                    return bool(self.discord[key].send_file(self._channel(key), f.name, 'new-outfit.png', 'image/png', text))
        except Exception as e:
            self.log('persona %s: new item picture not sent (%s)' % (key, type(e).__name__))
            return False

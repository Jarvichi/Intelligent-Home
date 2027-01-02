"""Clara's camera (her world game). She buys it with buttons (by mail order or at the electronics shop), takes a photo of where she is, keeps a small album and, if she
likes, sends one to her own person. A photo is composed here from the pictures already made for her screen (at home: the room she is in) and her own drawing:
no AI, no network but the send, nothing on the screen, no timers. Never to anyone but her person, a few a day at most."""
import base64, copy, os, random, re, time

import activities
import character as charmod
import houserooms
import outfit
import party
import phones
import place_picture
import poses
import routine
import sky_picture
import world

KEY = 'clara'
ITEM = 'camera'
PHOTOBOMB = 1 / 20          # the chance the tortoise gets into a photo taken at home that is not of him
W, H = place_picture.W, place_picture.H
ALBUM_KEEP, SENT_A_DAY, CAPTION_MAX = 20, 10, 200
ASK_RE = re.compile(r'\b(selfies?|photos?|photographs?|pictures?|pics?|snaps?)\b', re.I)
ROOM_FOLDER = os.path.join(place_picture.FOLDER, 'rooms')   # her rooms: <key>-<time>.png, <key>.mask.png = where the sky is
USUAL_ROOM = 'snug'                                     # when her screen has never said where she is
QUARTERS = ('winter', 'spring', 'summer', 'autumn')     # the garden's look, from December
SLEEVE = ('#46608c', False)                            # the sleeve when the outfit's colour is not known (as in sleeved())
SMALL_BOX = 110                                        # her live head in a small scene (place_picture.SMALL)
PLACE_ENTITY = 'select.clara_screen_clara_place'       # the room she chose for her screen ('auto' = none)


def data(png):
    return 'data:image/png;base64,' + base64.b64encode(png).decode()


def _image(png):
    return '<image x="0" y="0" width="%d" height="%d" href="%s"/>' % (W, H, data(png))


def room_key(seen, step, now, chosen=None):
    """Which room of her house: the one she has chosen for her screen (it always wins there, but the screen moves and reports
    only once she has stopped talking), else what her screen said in the last minutes (seen: feelings {'place', 'at'}), else
    the room of what she is doing (step: routine.step), else the last one the screen said."""
    keys = {name: key for key, name, _, _ in houserooms.ROOMS}
    keys.update({key: key for key, _, _, _ in houserooms.ROOMS})
    keys.update({'bed': 'bedroom', 'bed reading': 'bedroom'})
    if chosen in keys:
        return keys[chosen]
    said = keys.get(seen.get('place'))
    if said and now - (seen.get('at') or 0) < houserooms.FRESH_S:
        return said
    doing = keys.get('bedroom' if step == 'bed' else routine.ROOMS.get(step))
    return doing or said or USUAL_ROOM


def room(key, sky, month):
    """The picture of that room under this sky ((time, kind)). Only what is seen of the sky changes with the weather."""
    if key == 'garden':
        key += '-' + QUARTERS[month % 12 // 3]
    still = os.path.join(ROOM_FOLDER, '%s-%d.png' % (key, sky[0]))
    mask = os.path.join(ROOM_FOLDER, key + '.mask.png')
    if sky[1] == sky_picture.FAIR[1] or not os.path.exists(mask):
        return place_picture._read(still)
    return place_picture._png(place_picture._under('', '', sky, picture=still, mask=mask))


def keepsakes(picture, names):
    """The room with what she made in it (activities.keepsakes)."""
    if not names:
        return picture
    rows = place_picture.rows(picture, place_picture.W, place_picture.H, 3)
    for name in names:
        layer = place_picture._read(os.path.join(place_picture.FOLDER, 'keepsakes', name + '.png'))
        for target, row in zip(rows, place_picture.rows(layer, place_picture.W, place_picture.H, 4)):
            place_picture._blend(target, 0, row)
    return place_picture._png(rows)


def gerald(close=False):
    """The tortoise. close: the photo is of him, big and in the middle. Else bottom left, twice his size on the screen."""
    x, y, w, h = (88, 180, 272, 184) if close else (6, 264, 136, 92)
    href = data(place_picture._read(os.path.join(place_picture.FOLDER, 'gerald.png')))
    return '<image x="%d" y="%d" width="%d" height="%d" href="%s"/>' % (x, y, w, h, href)


def sleeve_for(doc, combo, sleeve):
    """-> (the colour of her sleeves, whether her arms are bare). In work clothes the colour is that of the uniform."""
    torso = combo.get('torso')
    if torso == '__uniform':
        found = re.search('fill="(#[0-9a-fA-F]{6})"', doc['slots']['torso'][torso]['layers'].get('main', ''))
        sleeve = found.group(1) if found else ''
    bare = torso != '__uniform' and outfit.scene_wear(torso, torso, [], [], False)[0] == 'bare'
    return (sleeve if re.fullmatch('#[0-9a-fA-F]{6}', sleeve or '') else SLEEVE[0]), bare


def her(doc, combo, x, y, size, view=None, clip=''):
    """Her own layers (character.compose), placed in the photo: the same drawing as her screen and profile picture."""
    svg = charmod.compose(doc, combo)
    inner = svg[svg.index('>') + 1:svg.rindex('</svg>')]
    box = view or doc['viewbox']
    out = ('<svg x="%g" y="%g" width="%g" height="%g" viewBox="%g %g %g %g">%s</svg>' % ((x, y, size, size) + tuple(box) + (inner,)))
    return '<g clip-path="url(#%s)">%s</g>' % (clip, out) if clip else out


def dressed(doc, combo, uniform):
    """Her work clothes over a copy of the drawing while she is on shift (no hat, nothing on the body), as on the screen."""
    if not uniform:
        return doc, combo
    doc = copy.deepcopy(doc)
    doc['slots']['torso']['__uniform'] = {'layers': dict(uniform)}
    names = [n for n in combo.get('accessories') or [] if doc['slots']['accessory'][n]['anchor'] == 'head' and not outfit.is_hat(n)]
    return doc, dict(combo, torso='__uniform', accessories=names)


def sleeved(png, colour):
    """The scene's sleeves are magenta (the screen paints them): paint them in her outfit's colour."""
    if not re.fullmatch('#[0-9a-fA-F]{6}', colour or ''):
        colour = '#46608c'
    rgb = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
    picture = place_picture.rows(png, W, H, 4 if png[25] == 6 else 3)
    step = 4 if png[25] == 6 else 3
    for row in picture:
        for i in range(0, len(row), step):
            r, g, b = row[i:i + 3]
            if g < 60 and r > 90 and b > 90 and abs(r - b) < 40:
                row[i:i + 3] = bytes(c * r // 255 for c in rgb)
    return place_picture._png(picture, step)


def _bust(x, y):
    """Only her head and shoulders of the drawing, as the screen shows it over a small body."""
    return ('<clipPath id="bust"><path d="M%d %d h110 v72 l-30 8 l-14 30 h-22 l-14 -30 l-30 -8 Z"/></clipPath>' % (x, y))


def svg(name, sky, doc, combo, selfie, wear=None, sleeve='', tortoise='', at_home=b'', pose='', sleeve_of=None, among=None):
    """The photo as one SVG. tortoise (at home only): 'of' = a photo of him, 'in' = he is in it too. name: world_place() ('' = at home, and at_home is the picture of the room). sky: (time, kind). doc None: no drawing of her is loaded.
    pose: a name in poses.POSES for a selfie ('' = none); sleeve_of: (sleeve colour, bare arms) for its arms.
    among (at home with guests in the room): (her body as a see-through picture, x, y of her head): at_home already holds them."""
    body, defs = '', ''
    scene = name in place_picture.SCENES
    if scene:
        told = place_picture.answer(place_picture.under_sky(name, *sky), True).split('|')
        picture, side = told[0], told[-1] == 's'
        at = place_picture.SMALL[name]
        back = place_picture.png(picture + '.png', wear)
        front = place_picture.png(picture + '-front.png', wear)
        body = _image(sleeved(back, sleeve))
        if doc:
            head = poses.with_face(doc, combo, pose) if pose else combo
            if side:                                       # turned body: head and hair only
                head = dict(head, torso=None, neck=None, accessories=[n for n in head.get('accessories') or []
                                                                      if doc['slots']['accessory'][n]['anchor'] == 'head'])
            x, y = at
            defs = _bust(x, y)
            body += her(doc, head, x, y, SMALL_BOX, outfit.VIEW, 'bust')
        body += _image(sleeved(front, sleeve))
    else:
        if name:                                           # out: the place, never a room of her house
            shown = place_picture.under_sky(name, *sky)
            body = _image(place_picture.png(shown + '.png') or place_picture.png(name + '.png') or place_picture.png('town-centre.png'))
        else:
            body = _image(at_home)
        if among and not selfie and tortoise != 'of':      # with guests she stands among them, as on her screen
            front, x, y = among
            if doc:
                defs = _bust(x, y)
                body += her(doc, poses.with_face(doc, combo, pose) if pose else combo, x, y, SMALL_BOX, outfit.VIEW, 'bust')
            body += _image(sleeved(front, sleeve))
        elif doc and (selfie or not (name or tortoise == 'of')):
            size = 290 if selfie else 250
            x, y = (W - size) / 2 + (0 if selfie else 20), H - size
            body += her(doc, poses.with_face(doc, combo, pose) if pose else combo, x, y, size)
            if pose and selfie:                            # her arms reach outside her own square, so they are not clipped to it
                left, top, wide, _ = doc['viewbox']
                k = size / wide
                body += '<g transform="translate(%g %g) scale(%g)">%s</g>' % (x - left * k, y - top * k, k, poses.arms(pose, *(sleeve_of or SLEEVE)))
    if not name and tortoise:                          # he lives at home
        body += gerald(tortoise == 'of' and not selfie)
    return ('<svg xmlns="%s" viewBox="0 0 %d %d" width="%d" height="%d">%s%s</svg>'
            % (charmod.NS, W, H, W, H, '<defs>%s</defs>' % defs if defs else '', body))


def render(svg_, renderer=None):
    try:
        if renderer is None:
            import resvg_py
            renderer = resvg_py.svg_to_bytes
        png = bytes(renderer(svg_string=svg_, width=W, height=H, background=None, skip_system_fonts=True))
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException:
        raise world.WorldError('the photo did not come out: try again later')
    if png[:8] != b'\x89PNG\r\n\x1a\n':
        raise world.WorldError('the photo did not come out: try again later')
    return png


def folder():
    return os.path.join(os.environ.get('IHP_PHOTOS', '/data/photos'), KEY)


class Camera:
    """Methods mixed into the Assistant."""

    def _chosen_room(self):
        try:
            return self.ha.state(PLACE_ENTITY)
        except Exception:
            return None

    def _camera_owned(self):
        def check(w, now):
            if ITEM not in w.get('things', {}) and not phones.smart(w):      # a smart phone has one
                raise world.WorldError('you have no camera: clara_world buy item=camera or a smartphone (both over the counter at the electronics shop when you are in town and it is open, else by mail order, which takes 2 days)')
            return w, now
        return self._world(check, save=False)

    def world_take_photo(self, selfie=False, caption='', of_gerald=False, pose=''):
        pose = ' '.join(str(pose or '').split()).lower()
        if pose and pose not in poses.POSES:
            raise world.WorldError('there is no such pose: %s' % ', '.join(poses.POSES))
        selfie = selfie or bool(pose)                      # a pose is for the camera in her own hand
        w, now = self._camera_owned()
        name = self.world_place()
        step = routine.step(w.get('routine'), now)[0] if w.get('place') == 'home' and not w.get('trip') else 'up'
        if step == 'wash':
            raise world.WorldError('not while you are in the bath or shower')
        if of_gerald and name:
            raise world.WorldError('Gerald is at home: photograph him when you are there')
        tortoise = 'of' if of_gerald else 'in' if not name and random.random() < PHOTOBOMB else ''
        sky = sky_picture.now(getattr(self, 'ha', None))
        try:
            doc = self.character.load(KEY)
            combo = charmod.current(doc)
            if not doc['slots'].get('head') or not doc['slots'].get('torso'):
                doc = None
        except charmod.CharacterError:
            doc, combo = None, None
        wear, sleeve = None, ''
        if doc:
            info = self.screen_outfit.info() or {}
            sleeve = info.get('sleeve', '')
            doc, combo = dressed(doc, self.screen_dress(doc, combo), self.screen_uniform())
            if name in place_picture.SCENES:
                wear = self.screen_wear(place_picture.answer(name, True).split('|')[0] + '.png')
        here, at_home, among, guests = '', b'', None, []
        if not name:
            here = room_key(self.stores[KEY].state().get('feelings') or {}, step, now, self._chosen_room())
            called = next(n for k, n, _, _ in houserooms.ROOMS if k == here)
            shown = None if of_gerald else party.photo(self.guests_folder(), self.clock(), called)
            if shown:                                      # guests in this room are in the photo
                at_home, front, x, y, guests = shown
                wear = self.screen_wear(front) if doc else None
                among = (party.png(self.guests_folder(), self.clock(), front, wear), x, y)
                among = among if among[0] else None
            else:
                at_home = keepsakes(room(here, sky, self.now().month), activities.keepsakes(w, here))
        sleeve_of = None
        if doc and selfie:
            if not pose:
                when = poses.occasion(self.world_cold(), self.world_on_shift(), step, self.now().hour, bool(name), here, w.get('spot'))
                pose = poses.pick(when, combo.get('face'), name in place_picture.SCENES,
                                  self.stores[KEY].state().get('last_pose'), random)
            sleeve_of = sleeve_for(doc, combo, sleeve)
        else:
            pose = ''
        picture = render(svg(name, sky, doc, combo, bool(selfie), wear, sleeve, tortoise, at_home, pose, sleeve_of, among), self.character.renderer)
        where = self._world_where(w, now).split(',')[0] if not w.get('spot') else 'at the %s' % w['spot']
        caption = ' '.join(str(caption or '').split())[:CAPTION_MAX]
        pid = time.strftime('%Y%m%d%H%M%S', time.gmtime(now))
        os.makedirs(folder(), exist_ok=True)
        with open(os.path.join(folder(), pid + '.png'), 'wb') as f:
            f.write(picture)
        row = {'id': pid, 'at': now, 'where': where, 'selfie': bool(selfie), 'caption': caption}
        if pose:
            row['pose'] = pose
        gone = []

        def add(s):
            album = [p for p in s.get('album', []) if p['id'] != pid] + [row]
            gone.extend(album[:-ALBUM_KEEP])
            s['album'] = album[-ALBUM_KEEP:]
            if pose:
                s['last_pose'] = pose
        self.stores[KEY].update_state(add)
        for old in gone:
            try:
                os.remove(os.path.join(folder(), old['id'] + '.png'))
            except OSError:
                pass
        if pose:
            where += ', with %s%s' % (poses.POSES[pose][0], ': only your face shows there' if name in place_picture.SCENES else '')
        if here:
            where += ', in the picture: your %s' % next(n for k, n, _, _ in houserooms.ROOMS if k == here)
        if guests:
            where += ', with %s in it too' % ' and '.join(n for n in guests if n)
        if tortoise == 'in':
            where += ', and Gerald has wandered into it'
        return ('You took a photo (%s), id %s. It is in your album. Only if you would like your person to see it: clara_world send_photo '
                '(photo = %s).' % (where, pid, pid))

    def world_album(self):
        rows = self.stores[KEY].state().get('album', [])
        if not rows:
            return 'your album is empty'
        return 'your album, newest first: ' + '; '.join('%s: %s%s%s' % (p['id'], p['where'], ' (%s)' % p['caption'] if p['caption'] else '',
                                                                      ', sent' if p.get('sent') else '') for p in reversed(rows))

    def world_send_photo(self, pid='', caption=''):
        """To her own person's chat, and nowhere else."""
        self._camera_owned()
        rows = self.stores[KEY].state().get('album', [])
        row = next((p for p in reversed(rows) if p['id'] == pid or not pid), None)
        if not row:
            raise world.WorldError('there is no such photo in your album (clara_world album)')
        day = self.now().date().isoformat()
        if row.get('sent'):
            raise world.WorldError('you have sent that one already')
        work = getattr(self, 'work', None)                  # her person asked in this very turn: not counted, not held by the hour
        asked = bool(work and work.photo_asked(KEY))
        count = self.stores[KEY].state().get('photos_sent') or {}
        sent = count.get('n', 0) if count.get('day') == day else 0
        if not asked and sent >= SENT_A_DAY:
            raise world.WorldError('%d photos sent today is plenty: keep this one for tomorrow' % SENT_A_DAY)
        if not asked and self.quiet_now(KEY, self.now()):
            raise world.WorldError('it is quiet hours: send it in the daytime')
        if KEY not in self.discord or not self.is_live(KEY):
            raise world.WorldError('it cannot be sent just now')
        text = ' '.join(str(caption or '').split())[:CAPTION_MAX] or row['caption'] or 'A photo from %s.' % world.WORLD_NAME
        try:
            ok = self.discord[KEY].send_file(self._channel(KEY), os.path.join(folder(), row['id'] + '.png'), 'photo.png', 'image/png', text)
        except Exception as e:
            self.log('persona %s: photo not sent (%s)' % (KEY, type(e).__name__))
            ok = False
        if not ok:
            raise world.WorldError('it could not be sent: try again later')

        def mark(s):
            for p in s.get('album', []):
                if p['id'] == row['id']:
                    p['sent'] = day
            if not asked:
                s['photos_sent'] = {'day': day, 'n': sent + 1}
        self.stores[KEY].update_state(mark)
        return 'Sent to your person.'

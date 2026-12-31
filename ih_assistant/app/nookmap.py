"""The map of The Nook: which places are linked, and the owner's own places and links (saved in the add-on database, never in code).

Links only describe the map and what she is told is next door. They never gate travel: the game's own rules (world.py) decide how
she gets anywhere, and every place the owner makes is in the town, reached like any other town place (clara_world visit). So no
link, added or removed, can strand her. The game's own places and routes cannot be changed here."""
import re, threading

import world

OWNER, DOC = 'clara', 'nook_map'
PLACES_MAX, LINKS_MAX = 20, 60
NAME_MAX, WHAT_MAX = 30, 80
NAME_RE = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9 '&-]{0,%d}[A-Za-z0-9'])" % (NAME_MAX - 2))
WHAT_RE = re.compile(r"[A-Za-z0-9 .,:;'&!?()-]{1,%d}" % WHAT_MAX)
TIME_RE = re.compile(r'([01]?\d|2[0-3]):([0-5]\d)')
OPENS, SHUTS = '09:00', '18:00'
CLOSES_LIKE = 'clothes shop'              # the owner's places are shut on the same days as an ordinary shop
HOME, AIRPORT, STATION = 'home', 'airport', 'train station'
_LOCK = threading.Lock()


class MapError(ValueError):
    pass


def builtin_nodes():
    """-> [(id, kind, what)] for every place the game itself has."""
    out = [(HOME, 'home', 'Where she lives'), (world.TOWN_NAME, 'town', 'The town')]
    out += [(n, 'shop', t) for n, t in world.TOWN.items()]
    out += [(s, 'hike', 'A stop on the countryside loop') for s, _, _ in world.HIKE]
    out.append((AIRPORT, 'away', 'For the holidays abroad'))
    out += [(n, 'away', 'A holiday by %s, %d buttons return' % ('plane' if n in world.ABROAD else 'train', p))
            for n, p in world.HOLIDAYS.items()]
    return out


def builtin_links():
    """-> [(a, b, how)]: how you get from one place to another in the game today."""
    stops = [HOME] + [s for s, _, _ in world.HIKE] + [HOME]
    out = [(HOME, world.TOWN_NAME, 'by bus, bike or car')]
    out += [(world.TOWN_NAME, n, 'on foot') for n in world.TOWN]
    out += [(a, b, 'on the hike') for a, b in zip(stops, stops[1:])]
    out += [(STATION, AIRPORT, 'by train')]
    out += [(AIRPORT if n in world.ABROAD else STATION, n, 'by plane' if n in world.ABROAD else 'by train') for n in world.HOLIDAYS]
    return out


def saved(adb):
    """-> {'places': [...], 'links': [[a, b]]}, only the rows that are well formed."""
    doc = adb.read_doc(OWNER, DOC) or {}
    places = [p for p in doc.get('places') or [] if isinstance(p, dict) and isinstance(p.get('name'), str)
              and NAME_RE.fullmatch(p['name']) and isinstance(p.get('what'), str) and WHAT_RE.fullmatch(p['what'])
              and type(p.get('opens')) is int and type(p.get('shuts')) is int]
    known = {n for n, _, _ in builtin_nodes()} | {p['name'] for p in places}
    links = [x for x in doc.get('links') or [] if isinstance(x, list) and len(x) == 2 and all(isinstance(n, str) and n in known for n in x)]
    return {'places': places, 'links': links}


def place(doc, name):
    want = str(name or '').strip().casefold()
    return next((p for p in doc['places'] if p['name'].casefold() == want), None)


def next_to(doc, name):
    """The places linked to this one, the game's own links and the owner's."""
    pairs = [(a, b) for a, b, _ in builtin_links()] + [tuple(x) for x in doc['links']]
    return [b if a == name else a for a, b in pairs if name in (a, b)]


def hours_words(p):
    return '%s to %s' % tuple('%d:%02d' % divmod(p[k], 60) for k in ('opens', 'shuts'))


def why_shut(p, at, tz=None):
    """'' when the owner's place is open at this moment."""
    d = world.local(at, tz)
    why = world.workrules.closed(CLOSES_LIKE, d.date())
    if why:
        return 'the %s is shut today, it is %s' % (p['name'], why)
    if not p['opens'] <= d.hour * 60 + d.minute < p['shuts']:
        return 'the %s is shut: it is open %s' % (p['name'], hours_words(p))
    return ''


def _text(v):
    return ' '.join(v.split()) if isinstance(v, str) else ''


def _minutes(v, default):
    m = TIME_RE.fullmatch(_text(v) or default)
    if not m:
        raise MapError('a time is written like 09:30')
    return int(m.group(1)) * 60 + int(m.group(2))


def _node(doc, name):
    want = _text(name).casefold()
    got = next((n for n in [n for n, _, _ in builtin_nodes()] + [p['name'] for p in doc['places']] if n.casefold() == want), None)
    if not got:
        raise MapError('there is no such place on the map')
    return got


def _link(doc, a, b):
    a, b = _node(doc, a), _node(doc, b)
    if a == b:
        raise MapError('a place cannot be linked to itself')
    if a in next_to(doc, b):
        raise MapError('those two are linked already')
    if len(doc['links']) >= LINKS_MAX:
        raise MapError('there are %d links already: remove one first' % LINKS_MAX)
    doc['links'].append([a, b])


def _add_place(doc, b):
    name, what = _text(b.get('name')), _text(b.get('what'))
    if len(name) < 2 or len(name) > NAME_MAX or not NAME_RE.fullmatch(name):
        raise MapError("a name is 2 to %d letters, numbers, spaces, ' & or -" % NAME_MAX)
    if not WHAT_RE.fullmatch(what):
        raise MapError('a short description is needed, at most %d plain characters' % WHAT_MAX)
    taken = [n for n, _, _ in builtin_nodes()] + [p['name'] for p in doc['places']] + list(world.PLACES)
    if name.casefold() in {n.casefold() for n in taken}:
        raise MapError('there is a place of that name already')
    if len(doc['places']) >= PLACES_MAX:
        raise MapError('there are %d places of your own already: remove one first' % PLACES_MAX)
    opens, shuts = _minutes(b.get('opens'), OPENS), _minutes(b.get('shuts'), SHUTS)
    if opens >= shuts:
        raise MapError('it has to open before it shuts')
    doc['places'].append({'name': name, 'what': what, 'opens': opens, 'shuts': shuts})
    beside = _text(b.get('next_to')) or world.TOWN_NAME
    if beside.casefold() != 'none':
        _link(doc, name, beside)


def change(adb, body):
    """One write from the add-on page. -> (the removed place's name or '', None). MapError says why not; nothing is saved then."""
    if not isinstance(body, dict):
        raise MapError('a JSON object is needed')
    with _LOCK:
        doc, op, gone = saved(adb), body.get('op'), ''
        if op == 'add_place':
            _add_place(doc, body)
        elif op == 'remove_place':
            p = place(doc, body.get('name'))
            if not p:
                raise MapError('only places you added can be removed')
            gone = p['name']
            doc['places'].remove(p)
            doc['links'] = [x for x in doc['links'] if gone not in x]
        elif op == 'add_link':
            _link(doc, body.get('a'), body.get('b'))
        elif op == 'remove_link':
            pair = {_text(body.get('a')).casefold(), _text(body.get('b')).casefold()}
            row = next((x for x in doc['links'] if {n.casefold() for n in x} == pair), None)
            if not row:
                raise MapError('only links you added can be removed')
            doc['links'].remove(row)
        else:
            raise MapError('unknown change')
        adb.write_doc(OWNER, DOC, doc)
    return gone


def graph(doc):
    """The map as the page draws it."""
    nodes = [{'id': n, 'kind': k, 'what': t, 'custom': False, 'hours': world.hours_words(n) if n in world.HOURS else ''}
             for n, k, t in builtin_nodes()]
    nodes += [{'id': p['name'], 'kind': 'custom', 'what': p['what'], 'custom': True, 'hours': hours_words(p)} for p in doc['places']]
    links = [{'a': a, 'b': b, 'how': how, 'custom': False} for a, b, how in builtin_links()]
    links += [{'a': a, 'b': b, 'how': '', 'custom': True} for a, b in doc['links']]
    return {'nodes': nodes, 'links': links}

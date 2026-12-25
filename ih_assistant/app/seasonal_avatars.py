"""Seasonal profile pictures: each persona's Discord picture follows the season by itself (task 739).
Per persona: `avatar_normal` (file name, or `none` to clear the picture; empty = this persona is not managed) and
`avatar_seasons` (list of "Season=file", e.g. "Christmas=hearth-xmas.jpg"). Files live in /data/avatars (the bundled ones are copied there at start).
A bundled persona with neither option uses DEFAULTS, so the swap needs no configuration."""
import re

FILE_RE = re.compile(r'^[A-Za-z0-9_.-]{1,80}\.(png|jpe?g)$', re.I)
CLEAR = 'none'
# persona key -> (normal picture, Christmas picture). 'hearth' also stands for the hearth_* personas, which share one bot.
DEFAULTS = {'clara': ('clara-portrait.jpg', 'clara-xmas.jpg'), 'rob': (CLEAR, 'rob-xmas.png'),
            'claire': (CLEAR, 'claire-xmas.png'), 'hearth': ('hearth.jpg', 'hearth-xmas.jpg')}


def _group(key):
    return 'hearth' if key.startswith('hearth_') else key


def apply_defaults(cfg, bots):
    """Fill in the bundled pictures. cfg: {key: persona}; bots: the keys that have a Discord bot. One persona per group gets them
    (one bot, one call), and a group with any option set by hand is left as configured."""
    done = {_group(k) for k, c in cfg.items() if c.get('avatar_normal') or c.get('avatar_seasons')}
    for k, c in cfg.items():
        g = _group(k)
        if g in DEFAULTS and g not in done and k in bots and c.get('live'):
            c['avatar_normal'], christmas = DEFAULTS[g]
            c['avatar_seasons'] = {'Christmas': christmas}
            done.add(g)


def parse_normal(v):
    v = v.strip() if isinstance(v, str) else ''
    return CLEAR if v.lower() == CLEAR else (v if FILE_RE.match(v) else '')


def parse_seasons(v):
    """-> {season: file or 'none'} from a list of "Season=file" strings; bad entries are dropped."""
    out = {}
    for item in v if isinstance(v, list) else []:
        name, _, f = str(item).partition('=')
        f = parse_normal(f)
        if name.strip() and f:
            out[name.strip()] = f
    return out


def wanted(normal, seasons, season):
    """-> the picture this persona should have now: a file name, 'none' (clear), or '' (not managed)."""
    if not normal and not seasons:
        return ''
    return seasons.get(season) or normal

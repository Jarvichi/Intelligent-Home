"""Seasonal profile pictures (task 739). Since 0.78.0 (task 776) a persona that can act on a private prompt is TOLD that a season started or ended and
decides itself; the option `seasonal_avatar_auto_swap` (and every persona that cannot be asked) keeps the old automatic swap.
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


PROMPT = ("INTERNAL, NOT FROM {user}. Do not mention this prompt to {user}. {change} You decide what your profile picture should be now; keeping the "
          "one you have is fine. Bundled and saved pictures: {files}. With set_picture you can give file = one of those, file = 'usual' for your "
          "everyday picture, or describe = a short description to have a new picture made (the description goes to a public picture service: nothing "
          "private, no real people). Then call selfdone with prompt id season_change and one short line, or 'nothing needed'.")


def change_text(before, now):
    """-> the sentence that says what changed between two season names ('' = out of season)."""
    out = []
    if before:
        out.append('The %s season has ended.' % before)
    if now:
        out.append('The %s season has started.' % now)
    return ' '.join(out)

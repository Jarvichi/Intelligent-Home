"""Seasonal profile pictures: each persona's Discord picture follows the season by itself (task 739).
Per persona: `avatar_normal` (file name, or `none` to clear the picture; empty = this persona is not managed) and
`avatar_seasons` (list of "Season=file", e.g. "Christmas=hearth-xmas.jpg"). Files live in /data/avatars (the bundled ones are copied there at start)."""
import re

FILE_RE = re.compile(r'^[A-Za-z0-9_.-]{1,80}\.(png|jpe?g)$', re.I)
CLEAR = 'none'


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

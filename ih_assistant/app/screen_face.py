"""Clara's screen follows her profile picture (task 776). Two read-only answers for the screen's own token:
info() says which picture is current and whether the screen's own face already shows it; png() is that picture, for Clara only."""
import io

import seasonal_avatars

KEY = 'clara'
SIDE = 300        # the size of the face on the screen


def info(app):
    """-> {'name', 'usual'}. usual = her portrait or her drawn character (the screen draws both itself), or no picture at all."""
    s = app.stores[KEY].state()
    name = s.get('avatar_current') or s.get('avatar_applied') or ''
    if name == seasonal_avatars.CLEAR or app.approved_avatar(name)[0] is None:
        name = ''
    usual = name in ('', app.cfg[KEY].get('avatar_normal', '')) or name.startswith('character-%s-' % KEY)
    return {'name': name, 'usual': usual}


def shrink(raw):
    """-> a PNG of at most SIDE x SIDE, transparency kept (the screen decodes one format only)."""
    from PIL import Image
    img = Image.open(io.BytesIO(raw)).convert('RGBA')
    img.thumbnail((SIDE, SIDE), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, 'PNG')
    return out.getvalue()


def png(app, max_bytes, convert=shrink):
    """-> the current picture as PNG bytes, or None (no picture, too big, or it cannot be read as a picture)."""
    name = info(app)['name']
    raw = app.approved_avatar(name)[0] if name else None
    if raw is None or len(raw) > max_bytes:
        return None
    try:
        return convert(raw)
    except Exception:
        return None

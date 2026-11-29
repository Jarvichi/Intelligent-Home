"""Kindle pictures: grey, contrast stretch, fit to the screen box, Floyd-Steinberg dither, 1-bit PNG.
Only decoding and resizing need Pillow (imported lazily). The dither and the PNG writer are plain Python."""
import struct, zlib

MAX_DOWNLOAD = 4 * 1024 * 1024
MAX_PIXELS = 40_000_000     # refuse decompression bombs before decoding


def pillow_ok():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


def stretch(gray):
    """Spread the used grey range over 0..255 so flat photos still dither into something readable."""
    lo, hi = min(gray), max(gray)
    if hi - lo < 8:
        return list(gray)
    span = hi - lo
    return [(v - lo) * 255 // span for v in gray]


def dither(gray, w, h):
    """Floyd-Steinberg on a flat list of 0..255 greys. Returns a flat list of 0 (black) and 255 (white)."""
    buf = [float(v) for v in gray]
    out = [0] * (w * h)
    for y in range(h):
        row = y * w
        for x in range(w):
            i = row + x
            old = buf[i]
            new = 255 if old >= 128 else 0
            out[i] = new
            err = old - new
            if err:
                if x + 1 < w:
                    buf[i + 1] += err * 7 / 16
                if y + 1 < h:
                    below = i + w
                    if x > 0:
                        buf[below - 1] += err * 3 / 16
                    buf[below] += err * 5 / 16
                    if x + 1 < w:
                        buf[below + 1] += err * 1 / 16
    return out


def _chunk(tag, data):
    c = struct.pack('>I', len(data)) + tag + data
    return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)


def png_1bit(pixels, w, h):
    """1-bit greyscale PNG from a flat list where non-zero = white."""
    stride = (w + 7) // 8
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        row = pixels[y * w:(y + 1) * w]
        for bx in range(stride):
            b = 0
            for k in range(8):
                x = bx * 8 + k
                b = (b << 1) | (1 if x < w and row[x] else (1 if x >= w else 0))
            raw.append(b)
    return (b'\x89PNG\r\n\x1a\n' + _chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 1, 0, 0, 0, 0))
            + _chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + _chunk(b'IEND', b''))


def kindle_png(raw, width, height):
    """Raw image bytes (JPEG/PNG/WebP) -> (png bytes, w, h). Fills the box (centre crop) so every picture is the same size.
    Raises ValueError for bad input, RuntimeError when Pillow is missing."""
    if not raw or len(raw) > MAX_DOWNLOAD:
        raise ValueError('image missing or too large')
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise RuntimeError('Pillow is not installed')
    try:
        im = Image.open(__import__('io').BytesIO(raw))
        if im.width * im.height > MAX_PIXELS:
            raise ValueError('image too many pixels')
        im.draft('L', (width * 2, height * 2))
        im = ImageOps.fit(im.convert('L'), (width, height), Image.LANCZOS)
    except ValueError:
        raise
    except Exception as e:
        raise ValueError('cannot decode image (%s)' % type(e).__name__)
    gray = stretch(list(im.getdata()))
    return png_1bit(dither(gray, width, height), width, height), width, height

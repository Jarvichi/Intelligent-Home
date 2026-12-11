"""Frame builders for the tree. Pure functions: same input, same frames (twinkle uses a fixed seed)."""
import colorsys, random

PATTERNS = ("twinkle", "chase", "rainbow", "fade")
MAX_COLOURS = 3
MAX_FRAMES = 240
SPEEDS = (1, 10)


def parse_colour(c):
    """'#rrggbb' or 'rrggbb' -> (r, g, b). Raises ValueError."""
    c = str(c).strip().lstrip("#")
    if len(c) != 6:
        raise ValueError("colour must be 6 hex digits")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def clean(spec):
    """Check and normalise an effect spec. Raises ValueError with a plain message."""
    name = str(spec.get("name", "")).strip()[:40]
    pattern = spec.get("pattern")
    if pattern not in PATTERNS:
        raise ValueError("pattern must be one of " + ", ".join(PATTERNS))
    cols = spec.get("colours") or []
    if not isinstance(cols, list):
        raise ValueError("colours must be a list")
    cols = ["#%02x%02x%02x" % parse_colour(c) for c in cols][:MAX_COLOURS]
    if pattern != "rainbow" and not cols:
        raise ValueError("pick at least one colour")
    try:
        speed = int(spec.get("speed", 5))
    except (TypeError, ValueError):
        raise ValueError("speed must be a number 1 to 10") from None
    if not SPEEDS[0] <= speed <= SPEEDS[1]:
        raise ValueError("speed must be 1 (slow) to 10 (fast)")
    return {"name": name, "pattern": pattern, "colours": cols, "speed": speed}


def delay_ms(speed):
    """Speed 1 (slow) .. 10 (fast) -> milliseconds per frame (500 .. 50)."""
    return int(round(500 - (speed - 1) * 50))


def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _scale(c, k):
    return tuple(int(round(v * k)) for v in c)


def build_frames(spec, leds):
    """-> list of frames; each frame is bytes of leds*3 (R,G,B)."""
    s = clean(spec)
    cols = [parse_colour(c) for c in s["colours"]]
    p = s["pattern"]
    frames = []
    if p == "rainbow":
        n = 60
        for f in range(n):
            frames.append(b"".join(bytes(int(v * 255) for v in colorsys.hsv_to_rgb(((i / leds) + f / n) % 1.0, 1.0, 1.0))
                                   for i in range(leds)))
    elif p == "chase":
        band = 8
        period = band * len(cols)
        for f in range(period):
            frames.append(b"".join(bytes(cols[((i + f) // band) % len(cols)]) for i in range(leds)))
    elif p == "fade":
        step = 24
        for k in range(len(cols)):
            a, b = cols[k], cols[(k + 1) % len(cols)]
            for j in range(step):
                frames.append(bytes(_mix(a, b, j / step)) * leds)
    else:  # twinkle: every LED has its own pace and colour; loops cleanly over n frames
        n = 48
        rnd = random.Random(7)
        leds_cfg = [(rnd.choice((1, 2, 3)), rnd.random(), cols[rnd.randrange(len(cols))]) for _ in range(leds)]
        for f in range(n):
            row = bytearray()
            for rate, phase, col in leds_cfg:
                x = (f * rate / n + phase) % 1.0
                k = 1 - abs(2 * x - 1)          # triangle 0..1..0
                row += bytes(_scale(col, 0.08 + 0.92 * k * k))
            frames.append(bytes(row))
    if len(frames) > MAX_FRAMES:
        raise ValueError("too many frames")
    return frames

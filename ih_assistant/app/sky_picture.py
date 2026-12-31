"""Tasks 915/920 pictures under the real sun and weather: the outdoor places, the travel scenes and the garden shop window.
The pictures in places/ are day with a fair sky. For any other sky the picture name gets '-w<time><kind>' (time 0 day, 1 dusk,
2 night; kind 0 clear, 1 partly, 2 cloudy, 3 rain, 4 storm, 5 snow, 6 fog) and it is put together here from the day picture,
places/sky/<name>.mask.png (R = how much is sky, G = how much keeps its own colour: her body, lamps, indoor things) and a sky.
The masks and skies are made by build_scene_weather.py outside this add-on. Pictures that move (the 'own-' ones) have a second
mask for their moving parts, and the owner's imported ones may bring their own two (nookmap.py)."""
import os

# the same words and limits as her own window on the screen (clara_room.h kind_of and time_of)
KINDS = {'sunny': 0, 'clear-night': 0, 'partlycloudy': 1, 'windy': 1, 'windy-variant': 1, 'cloudy': 2, 'exceptional': 2,
         'rainy': 3, 'pouring': 3, 'hail': 3, 'lightning': 4, 'lightning-rainy': 4, 'snowy': 5, 'snowy-rainy': 5, 'fog': 6}
FAIR = (0, 1)                                  # day, partly: the picture as shipped
GREY = (0, 0, 1, 2, 2, 1, 1)                   # by kind
LIGHT = (((255, 255, 255), (222, 226, 234), (188, 196, 212)),      # by time, then grey: the light on the scenery
         ((232, 190, 178), (196, 170, 176), (160, 146, 166)),
         ((112, 122, 164), (100, 110, 150), (90, 98, 134)))
ABOVE_THE_WEATHER = ('flying',)                # no rain up there: only the hour
PREFIX = {'garden-shop': 'win-'}               # seen through its own window


def now(ha):
    """(time, kind) from Home Assistant; what is not known counts as day and a fair sky, as on the screen."""
    def get(entity):
        try:
            return ha.get('states/' + entity) or {}
        except Exception:
            return {}
    try:
        sun = float(get('sun.sun')['attributes']['elevation'])
    except Exception:
        sun = None
    time = 0 if sun is None or sun >= 6 else 2 if sun < -4 else 1
    return time, KINDS.get(get('weather.forecast_home').get('state'), 1)


def compose(under, mask, sky, time, kind, channels=3):
    """Rows of the day picture (RGB or RGBA) with the light of this hour and, where the mask says so, this sky."""
    light = LIGHT[time][GREY[kind]]
    tables = [bytes(v * m // 255 for v in range(256)) for m in light]
    out = []
    for y, (row, marks) in enumerate(zip(under, mask)):
        lit = bytearray(row)
        for c in range(3):
            lit[c::channels] = row[c::channels].translate(tables[c])
        share, own = marks[0::3], marks[1::3]
        if own.count(0) != len(own):
            for x, k in enumerate(own):
                if k:
                    for i in range(channels * x, channels * x + 3):
                        lit[i] = (row[i] * k + lit[i] * (255 - k)) // 255
        if share.count(0) != len(share):
            above = sky[y]
            if share.count(255) == len(share) and channels == 3:
                lit = bytearray(above)
            else:
                for x, a in enumerate(share):
                    if a:
                        i = channels * x
                        for c in range(3):
                            lit[i + c] = (above[3 * x + c] * a + lit[i + c] * (255 - a)) // 255
        out.append(lit)
    return out


def has_sky(folder, name):
    return os.path.exists(os.path.join(folder, 'sky', name + '.mask.png'))

"""Tasks 915, 920: pictures of places that Clara's screen downloads instead of keeping them in its flash."""
import os

import world

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'places')
# Scenes where she is small inside the picture: name -> (x, y) of the screen's half-size box for her own head and shoulders
# (her neck is 75, 92 inside it). Two files each: <name>.png behind her and <name>-front.png (see-through) in front of her.
# Sweater parts are pure magenta: the screen paints them in the colour of her outfit.
SCENES = {
    'old-stile': (137, 106), 'bluebell-wood': (161, 106), 'stepping-stones': (163, 106), 'water-mill': (95, 106),
    'sheep-meadow': (139, 106), 'hilltop': (147, 94), 'waterfall': (111, 106), 'old-oak': (225, 124),
    'bus': (149, 112), 'bike': (133, 66), 'car': (135, 94), 'train-ride': (149, 112), 'flying': (149, 112),
    'lantern-bay': (141, 106), 'snowcap-peak': (145, 100), 'sunny-sprocket-land': (129, 106),
}
# 'town' is the task 915 test picture; then one per place in town (without her: the screen draws her large on top), then the scenes
NAMES = (('town',) + tuple(world.slug(n) for n in world.TOWN) + tuple(SCENES) + tuple(n + '-front' for n in SCENES))


def answer(name):
    """What the screen is told: the picture name, and for a scene where her head goes ('bike|133|66')."""
    return '%s|%d|%d' % ((name,) + SCENES[name]) if name in SCENES else name


def png(filename):
    """'town.png' -> its bytes, or None. Only the listed names are read, so a path cannot be asked for."""
    if filename not in [n + '.png' for n in NAMES]:
        return None
    with open(os.path.join(FOLDER, filename), 'rb') as f:
        return f.read()

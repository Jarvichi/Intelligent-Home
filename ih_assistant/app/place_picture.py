"""Task 915: pictures of places that Clara's screen downloads instead of keeping them in its flash."""
import os

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'places')
NAMES = ('town',)


def png(filename):
    """'town.png' -> its bytes, or None. Only the listed names are read, so a path cannot be asked for."""
    if filename not in [n + '.png' for n in NAMES]:
        return None
    with open(os.path.join(FOLDER, filename), 'rb') as f:
        return f.read()

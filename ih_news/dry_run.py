"""Dry run: fetch the feed, make the pictures, print what would be stored. Stores nothing. Run: python3 dry_run.py [--images N]"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app'))
import engine as E, imaging as I
from ihlib import db as ihdb
import main as M

n = int(sys.argv[sys.argv.index('--images') + 1]) if '--images' in sys.argv else 3
opts = M.clean_options({'mode': 'dry', 'max_stories': 10 + n})
print('Pillow available:', I.pillow_ok())
with tempfile.TemporaryDirectory() as t:
    eng = E.Engine(ihdb.open(os.path.join(t, 'ih.db'), E.MIGRATIONS), opts, log=print)
    name, stories, errs = eng.get_stories()
    print('feed used:', name, '| stories:', len(stories), '| errors:', errs)
    for s in stories[:5]:
        print(' -', s['published'], s['title'][:70], '| image:', s['image_url'][-50:] or 'none')
    for s in [x for x in stories if x['image_url']][:n]:
        try:
            png, w, h = eng.make_picture(s['image_url'])
            print('picture ok: %dx%d, %d bytes: %s' % (w, h, len(png), s['title'][:40]))
        except Exception as e:
            print('picture failed:', type(e).__name__, str(e)[:80])

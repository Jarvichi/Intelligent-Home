"""ih_news engine: poll feeds, store stories and Kindle pictures in the add-on's own database."""
import json, time, threading
from datetime import datetime, timezone, timedelta
import feed as F, imaging as I, article as A, datahub

VERSION = '0.3.0'
ARTICLES_PER_POLL = 10
ARTICLE_TRIES = 3
ARTICLE_DELAY = 0.5
MIGRATIONS = [
    (1, 'CREATE TABLE stories(id INTEGER PRIMARY KEY, guid TEXT NOT NULL UNIQUE, source TEXT NOT NULL, title TEXT NOT NULL, '
        'summary TEXT NOT NULL DEFAULT \'\', link TEXT NOT NULL, image_url TEXT NOT NULL DEFAULT \'\', published TEXT NOT NULL DEFAULT \'\', '
        'fetched_at TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0, seen_at TEXT)'),
    (2, 'CREATE TABLE images(story_id INTEGER PRIMARY KEY REFERENCES stories(id) ON DELETE CASCADE, png BLOB NOT NULL, w INTEGER NOT NULL, h INTEGER NOT NULL)'),
    (3, 'CREATE INDEX stories_pub ON stories(published DESC, id DESC)'),
    # v0.2.0: full article text. Additive: existing stories stay; they are back-filled a few per poll.
    (4, 'CREATE TABLE articles(story_id INTEGER PRIMARY KEY REFERENCES stories(id) ON DELETE CASCADE, body TEXT NOT NULL DEFAULT \'[]\', '
        'chars INTEGER NOT NULL DEFAULT 0, full INTEGER NOT NULL DEFAULT 0, tries INTEGER NOT NULL DEFAULT 1, fetched_at TEXT NOT NULL)'),
]


def now_iso(clock=time.time):
    return datetime.fromtimestamp(clock(), timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


class Engine:
    def __init__(self, db, opts, log=print, clock=time.time, opener=None, sleep=time.sleep):
        self.db, self.opts, self.log, self.clock, self.opener, self.sleep = db, opts, log, clock, opener, sleep
        self.live = opts.get('mode') == 'live'
        self.last = {'at': None, 'source': None, 'fetched': 0, 'new': 0, 'images_ok': 0, 'images_failed': 0, 'articles_ok': 0, 'articles_failed': 0, 'error': None, 'dry': not self.live}
        self.lock = threading.Lock()
        self.hub = datahub.Hub(opts.get('data_url'), opts.get('data_token'))   # headlines from ih_data when both options are set

    def _feeds(self):
        o = self.opts
        return [(n, o.get(k)) for n, k in (('primary', 'primary_url'), ('fallback', 'fallback_url')) if o.get(k)]

    def get_stories(self):
        """Try the BBC first; if it fails or is empty use the Guardian. -> (source name, stories)."""
        errs = []
        for name, url in self._feeds():
            try:
                stories = self.hub.stories(url, 30)
                if stories:
                    return name, stories, errs
            except Exception as e:
                errs.append('%s hub: %s' % (name, type(e).__name__))
            try:
                stories = F.parse(F.fetch(url, self.opener), 'bbc' if 'bbc' in url else 'guardian' if 'guardian' in url else name)
                if stories:
                    return name, stories, errs
                errs.append('%s: no stories' % name)
            except Exception as e:
                errs.append('%s: %s' % (name, type(e).__name__))
        return None, [], errs

    def make_picture(self, url):
        raw = F.fetch_image(url, I.MAX_DOWNLOAD, self.opener)
        return I.kindle_png(raw, int(self.opts.get('image_width', 600)), int(self.opts.get('image_height', 400)))

    def poll(self):
        with self.lock:
            name, stories, errs = self.get_stories()
            res = {'at': now_iso(self.clock), 'source': name, 'fetched': len(stories), 'new': 0, 'images_ok': 0, 'images_failed': 0, 'articles_ok': 0, 'articles_failed': 0,
                   'error': '; '.join(errs) or None, 'dry': not self.live, 'sample': []}
            if not stories:
                self.last = res
                self.log('poll: no stories (%s)' % res['error'])
                return res
            known = {r[0] for r in self.db.query('SELECT guid FROM stories')} if self.live else set()
            for s in stories[:int(self.opts.get('max_stories', 60))]:
                if s['guid'] in known:
                    continue
                png = None
                if s['image_url']:
                    try:
                        png = self.make_picture(s['image_url'])
                        res['images_ok'] += 1
                    except Exception as e:
                        res['images_failed'] += 1
                        self.log('image failed: %s (%s)' % (type(e).__name__, str(e)[:60]))
                res['new'] += 1
                if len(res['sample']) < 5:
                    res['sample'].append({'title': s['title'], 'image': bool(png), 'png_bytes': len(png[0]) if png else 0})
                if self.live:
                    self.store(s, png)
            if self.opts.get('fetch_articles', True):
                self.fetch_articles(res, stories)
            if self.live:
                self.prune()
            self.last = res
            self.log('poll %s: %d stories, %d new, images %d ok / %d failed%s' % (
                name, len(stories), res['new'], res['images_ok'], res['images_failed'], '' if self.live else ' (DRY: nothing stored)'))
            return res

    def get_article(self, link):
        """-> (paragraphs, full). Raises on network or host errors."""
        page = F.fetch_article(link, self.opener)
        return A.extract(page, int(self.opts.get('max_article_chars', 20000)))

    def fetch_articles(self, res, stories):
        """Polite: at most ARTICLES_PER_POLL pages per poll, only stories without text, a short pause between pages.
        Live: back-fills stored stories (newest first). Dry: tries the newest feed stories, stores nothing."""
        if self.live:
            todo = [(r[0], r[1]) for r in self.db.query(
                'SELECT s.id, s.link FROM stories s LEFT JOIN articles a ON a.story_id=s.id '
                'WHERE a.story_id IS NULL OR (a.chars=0 AND a.tries<?) ORDER BY s.published DESC, s.id DESC LIMIT ?',
                (ARTICLE_TRIES, ARTICLES_PER_POLL))]
        else:
            todo = [(None, s['link']) for s in stories[:ARTICLES_PER_POLL]]
        for n, (sid, link) in enumerate(todo):
            if n:
                self.sleep(ARTICLE_DELAY)
            try:
                paras, full = self.get_article(link)
            except Exception as e:
                paras, full = [], False
                self.log('article failed: %s' % type(e).__name__)
            res['articles_ok' if paras else 'articles_failed'] += 1
            if self.live and sid is not None:
                self.store_article(sid, paras, full)

    def store_article(self, sid, paras, full):
        body = json.dumps(paras)
        with self.db.tx() as con:
            con.execute('INSERT INTO articles(story_id,body,chars,full,tries,fetched_at) VALUES(?,?,?,?,1,?) '
                        'ON CONFLICT(story_id) DO UPDATE SET body=excluded.body, chars=excluded.chars, full=excluded.full, '
                        'tries=articles.tries+1, fetched_at=excluded.fetched_at',
                        (sid, body, sum(len(p) for p in paras), int(full), now_iso(self.clock)))

    def story(self, sid):
        r = self.db.query('SELECT s.id,s.source,s.title,s.summary,s.link,s.published,a.body,a.chars,a.full FROM stories s '
                          'LEFT JOIN articles a ON a.story_id=s.id WHERE s.id=?', (sid,))
        if not r:
            return None
        r = r[0]
        return {'id': r[0], 'source': r[1], 'title': r[2], 'summary': r[3], 'link': r[4], 'published': r[5],
                'paragraphs': json.loads(r[6]) if r[6] else [], 'chars': r[7] or 0, 'full': bool(r[8])}

    def store(self, s, png):
        with self.db.tx() as con:
            cur = con.execute('INSERT OR IGNORE INTO stories(guid,source,title,summary,link,image_url,published,fetched_at) VALUES(?,?,?,?,?,?,?,?)',
                              (s['guid'], s['source'], s['title'], s['summary'], s['link'], s['image_url'], s['published'], now_iso(self.clock)))
            if png and cur.rowcount:
                con.execute('INSERT INTO images(story_id,png,w,h) VALUES(?,?,?,?)', (cur.lastrowid, png[0], png[1], png[2]))

    def prune(self):
        cut = now_iso(lambda: self.clock() - int(self.opts.get('keep_days', 7)) * 86400)
        keep = int(self.opts.get('max_stories', 60))
        with self.db.tx() as con:
            con.execute('DELETE FROM stories WHERE fetched_at < ?', (cut,))
            con.execute('DELETE FROM stories WHERE id NOT IN (SELECT id FROM stories ORDER BY published DESC, id DESC LIMIT ?)', (keep,))

    # ---- reads and the seen flag (used by the API and the page) ----
    def stories(self, unseen=False, limit=30):
        limit = max(1, min(200, limit))
        rows = self.db.query('SELECT s.id,s.source,s.title,s.summary,s.link,s.published,s.seen,'
                             '(SELECT 1 FROM images i WHERE i.story_id=s.id) AS has_image, '
                             '(SELECT 1 FROM articles a WHERE a.story_id=s.id AND a.chars>0) AS has_text FROM stories s '
                             + ('WHERE s.seen=0 ' if unseen else '') + 'ORDER BY s.published DESC, s.id DESC LIMIT ?', (limit,))
        return [{'id': r[0], 'source': r[1], 'title': r[2], 'summary': r[3], 'link': r[4], 'published': r[5], 'seen': bool(r[6]), 'has_image': bool(r[7]), 'has_text': bool(r[8]),
                 'image': '/image/%d.png' % r[0] if r[7] else None} for r in rows]

    def unseen_count(self):
        return self.db.query('SELECT COUNT(*) FROM stories WHERE seen=0')[0][0]

    def image(self, sid):
        r = self.db.query('SELECT png FROM images WHERE story_id=?', (sid,))
        return bytes(r[0][0]) if r else None

    def mark_seen(self, ids=None):
        """ids = list of story ids, or None for every story. -> number changed."""
        now = now_iso(self.clock)
        with self.db.tx() as con:
            if ids is None:
                return con.execute('UPDATE stories SET seen=1, seen_at=? WHERE seen=0', (now,)).rowcount
            n = 0
            for i in ids:
                n += con.execute('UPDATE stories SET seen=1, seen_at=? WHERE id=? AND seen=0', (now, int(i))).rowcount
            return n

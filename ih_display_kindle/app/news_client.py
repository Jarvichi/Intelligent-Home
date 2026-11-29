"""Read the news stories of the ih_news add-on for the Kindle NEWS screens. Never raises: any failure is an empty answer.

GET /stories, /image/<id>.png and /unseen_count are read-only. The one write is POST /seen, called only when a person taps a story on the Kindle.
An empty url or token switches the feature off (enabled() is False and every call answers empty without touching the network).
Answers are cached for a short time so a picture build, a prefetch and a tap do not each ask the add-on again.
"""
import http.client
import json
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import frames

LIMIT = 65536
IMAGE_LIMIT = 1024 * 1024
STORIES_TTL = 60
COUNT_TTL = 30
FAIL_WAIT = 15
IMAGE_KEEP = 12   # dithered pictures are small (tens of KB); more than this many are dropped, oldest first
STORY_TTL = 600     # an article's text is kept 10 minutes (it does not change, and a page turn must not fetch it again)
STORY_LIMIT = 262144
TEXT_KEEP = 12
MAX_STORIES = 9   # three pages of three
PNG = b'\x89PNG\r\n\x1a\n'


def clip(value, size):
    text = ' '.join(str(value or '').split())
    return text if len(text) <= size else text[:size - 1].rstrip() + '…'


class NewsClient:
    def __init__(self, url, token, opener=None, clock=time.time):
        self.url = url.strip().rstrip('/') if isinstance(url, str) else ''
        self.token = token if isinstance(token, str) else ''
        self.opener = opener or urllib.request.build_opener(frames.NoRedirect())
        self.clock = clock
        self.lock = threading.Lock()
        self.cache = {}    # 'stories' / 'count' -> (time, value)
        self.failed = {}   # key -> time of the last failed call
        self.texts = {}    # story id -> (time, paragraphs), oldest first
        self.images = {}   # story id -> png bytes (kept in insertion order)

    def enabled(self):
        return frames.valid_url(self.url) and not urlsplit(self.url).query and bool(self.token)

    def _call(self, path, limit, body=None):
        """-> the answer bytes, or None on any failure."""
        if not self.enabled():
            return None
        try:
            headers = {'Authorization': 'Bearer ' + self.token}
            if body is not None:
                headers['Content-Type'] = 'application/json'
            request = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body is not None else None,
                                             headers=headers, method='POST' if body is not None else 'GET')
            with self.opener.open(request, timeout=5) as response:
                data = response.read(limit + 1)
                if response.status != 200 or len(data) > limit:
                    return None
            return data
        except (OSError, ValueError, TypeError, urllib.error.URLError, http.client.HTTPException):
            return None

    def _json(self, path, body=None, limit=LIMIT):
        data = self._call(path, limit, body)
        try:
            value = json.loads(data) if data is not None else None
        except (ValueError, UnicodeError):
            return None
        return value if isinstance(value, dict) else None

    def _cached(self, key, ttl, make):
        with self.lock:
            hit = self.cache.get(key)
            now = self.clock()
            if hit and 0 <= now - hit[0] < ttl:
                return hit[1]
            if 0 <= now - self.failed.get(key, -FAIL_WAIT) < FAIL_WAIT:   # it just failed: do not make every picture wait for the timeout again
                return hit[1] if hit else None
        value = make()
        with self.lock:
            if value is not None:
                self.cache[key] = (self.clock(), value)
                self.failed.pop(key, None)
                return value
            self.failed[key] = self.clock()
            # The add-on is unreachable: keep showing the last good answer rather than an empty screen.
            return hit[1] if hit else None

    def stories(self):
        """-> list of {id, title, summary, source, has_image, seen} (newest first, at most 9). [] when off or unreachable."""
        def make():
            value = self._json('/stories?limit=' + str(MAX_STORIES))
            rows = value.get('stories') if isinstance(value, dict) else None
            if not isinstance(rows, list):
                return None
            out = []
            for row in rows:
                if isinstance(row, dict) and type(row.get('id')) is int and row['id'] > 0 and row.get('title'):
                    out.append({'id': row['id'], 'title': clip(row.get('title'), 140), 'summary': clip(row.get('summary'), 2500),
                                'source': clip(row.get('source'), 30), 'has_image': row.get('has_image') is True, 'seen': row.get('seen') is True})
            return out[:MAX_STORIES]
        return self._cached('stories', STORIES_TTL, make) or []

    def story_text(self, story_id):
        """-> the article as a list of paragraphs (GET /story/<id>, cached 10 minutes). Never raises. When the add-on has no article text yet
        (or cannot be reached) the story's summary from the list is the one paragraph; [] when there is nothing at all."""
        if type(story_id) is not int or story_id <= 0 or not self.enabled():
            return []
        with self.lock:
            hit = self.texts.get(story_id)
            now = self.clock()
            if hit and 0 <= now - hit[0] < STORY_TTL:
                return list(hit[1])
            recently_failed = 0 <= now - self.failed.get('story%d' % story_id, -FAIL_WAIT) < FAIL_WAIT
        value = None if recently_failed else self._json('/story/' + str(story_id), limit=STORY_LIMIT)
        rows = value.get('paragraphs') if isinstance(value, dict) else None
        paragraphs = [clip(x, 4000) for x in rows if isinstance(x, str) and x.strip()][:200] if isinstance(rows, list) else []
        with self.lock:
            if paragraphs:
                self.texts.pop(story_id, None)
                self.texts[story_id] = (self.clock(), paragraphs)
                while len(self.texts) > TEXT_KEEP:
                    del self.texts[next(iter(self.texts))]
                self.failed.pop('story%d' % story_id, None)
                return list(paragraphs)
            if value is None:
                self.failed['story%d' % story_id] = self.clock()
            if hit:   # unreachable (or an empty answer): the older text beats the summary
                return list(hit[1])
        summary = clip(value.get('summary') if isinstance(value, dict) else None, 2500)
        if not summary:
            summary = next((x['summary'] for x in self.stories() if x['id'] == story_id), '')
        return [summary] if summary else []

    def unseen(self):
        """-> number of unseen stories, or None when the feature is off or the add-on cannot be reached."""
        def make():
            value = self._json('/unseen_count')
            count = value.get('unseen') if isinstance(value, dict) else None
            return count if type(count) is int and count >= 0 else None
        return self._cached('count', COUNT_TTL, make)

    def image(self, story_id):
        """-> PNG bytes of the dithered picture, or None."""
        if type(story_id) is not int or story_id <= 0:
            return None
        with self.lock:
            if story_id in self.images:
                return self.images[story_id]
        data = self._call('/image/' + str(story_id) + '.png', IMAGE_LIMIT)
        if not data or not data.startswith(PNG):
            return None
        with self.lock:
            self.images[story_id] = data
            while len(self.images) > IMAGE_KEEP:
                del self.images[next(iter(self.images))]
        return data

    def mark_seen(self, ids):
        """Mark stories as seen (only called from a tap). -> True when the add-on accepted it. The cached lists are dropped either way."""
        ids = [i for i in ids if type(i) is int and i > 0][:30] if isinstance(ids, (list, tuple)) else []
        if not ids:
            return False
        value = self._json('/seen', {'ids': ids})
        with self.lock:
            self.cache.clear()
            self.failed.clear()
        return isinstance(value, dict)

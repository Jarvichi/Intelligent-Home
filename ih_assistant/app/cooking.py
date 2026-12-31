"""IH Cooking, STRICTLY read only: GET /recipes and GET /recipes/<slug>, nothing else, ever - no plan, no shopping list, no writing.
Two users: dinners() for Clara's game (option cooking_recipes, off by default; only titles and plain ingredient names are kept) and
Reader for Clara's chat tools (recipe_search, recipe_read; needs only cooking_token). Everything is kept in memory; nothing logs a value."""
import json, re, threading, time, urllib.error, urllib.request

LIMIT = 40
CACHE_S, CACHE_MAX, PER_MINUTE = 600, 100, 12     # the chat tools: IH Cooking allows 60 requests a minute, shared with everyone else
FOUND_MAX = 40
_SLUG = re.compile(r'[a-z0-9-]{1,80}')
_UNIT = r'(?:g|kg|ml|l|tbsp|tsp|cloves?|cans?|tins?|packs?|packets?|bunch|handful|pinch|squeeze|splash|slices?|large|small|medium|x)'
_LEAD = re.compile(r'^(?:(?:[\d./½¼¾-]+\s*|a\s+|an\s+)?(?:%s\b\s*)?(?:of\s+)?)+' % _UNIT)
_CUPBOARD = {'salt', 'pepper', 'oil', 'olive oil', 'water', 'salt and pepper'}      # not worth a shopping line


def ingredient(line):
    """'600 g potatoes (peeled)' -> 'potatoes'; '' for nothing worth buying."""
    text = re.sub(r'\([^)]*\)', ' ', str(line)).split(',')[0]
    text = re.split(r'\s+(?:for|or)\s+', ' '.join(text.split()).lower())[0]
    text = _LEAD.sub('', text).strip(' .')
    return text[:40] if text and text not in _CUPBOARD else ''


def _get(url, token, timeout):
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token}, method='GET')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(200000))


def dinners(url, token, get=_get, timeout=5):
    """-> {title: (ingredients)}. Raises when the list cannot be read; a recipe that cannot be read is left out."""
    base = url.rstrip('/')
    out = {}
    for row in get(base + '/recipes', token, timeout)['recipes'][:LIMIT]:
        slug = str(row.get('slug') or '')
        if not _SLUG.fullmatch(slug):
            continue
        try:
            r = get('%s/recipes/%s' % (base, slug), token, timeout)
            need = tuple(dict.fromkeys(x for x in map(ingredient, r.get('shopping') or []) if x))
            title = str(r.get('title') or r.get('name') or '').strip()[:60]
        except Exception:
            continue
        if title and need:
            out[title] = need
    return out


class Busy(Exception):
    pass


class Reader:
    """The chat tools' cached GETs. An answer is reused for CACHE_S; an older one is served when IH Cooking cannot be asked."""

    def __init__(self, clock=time.time, get=_get):
        self.clock, self.get, self.cache, self.hits, self.lock = clock, get, {}, [], threading.Lock()

    def _fetch(self, url, token, path):
        key, now = url.rstrip('/') + path, self.clock()
        with self.lock:
            old = self.cache.get(key)
            if old and now - old[0] < CACHE_S:
                return old[1]
            self.hits = [t for t in self.hits if now - t < 60]
            if len(self.hits) >= PER_MINUTE:
                if old:
                    return old[1]
                raise Busy()
            self.hits.append(now)
        try:
            doc = self.get(key, token, 5)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                if old:
                    return old[1]
                raise Busy()
            if old and e.code >= 500:
                return old[1]
            raise
        except (OSError, ValueError):
            if old:
                return old[1]
            raise
        with self.lock:
            self.cache.pop(key, None)
            while len(self.cache) >= CACHE_MAX:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = (now, doc)
        return doc

    def search(self, url, token, words=''):
        """-> (the first FOUND_MAX matching (slug, title, meal_time, serves), how many match). Every word must be in the name."""
        rows = []
        for r in self._fetch(url, token, '/recipes')['recipes']:
            slug = str(r.get('slug') or '')
            title, meal = _line(r.get('title'), 120), _line(r.get('meal_time'), 40)
            hay = ('%s %s %s' % (slug.replace('-', ' '), title, meal)).lower()
            if _SLUG.fullmatch(slug) and all(w in hay for w in str(words or '').lower().split()):
                rows.append((slug, title or slug, meal, _line(r.get('serves'), 40)))
        return rows[:FOUND_MAX], len(rows)

    def recipe(self, url, token, slug):
        """-> the recipe as plain text, or None when the slug is not one."""
        if not _SLUG.fullmatch(slug):
            return None
        r = self._fetch(url, token, '/recipes/' + slug)
        out = [_line(r.get('title') or r.get('name'), 120) or slug]
        facts = [(label, _line(r.get(k), 40)) for k, label in (('serves', 'serves'), ('meal_time', 'meal time'), ('oven', 'oven'))]
        out += ['%s: %s' % f for f in facts if f[1]]
        for head, rows in (('Ingredients', r.get('ingredients') or r.get('shopping')), ('Equipment', r.get('equipment')), ('Prep', r.get('prep'))):
            if isinstance(rows, list) and rows:
                out += ['', head + ':'] + ['- ' + _line(x, 300) for x in rows[:60]]
        steps = [s for s in r.get('steps') or [] if isinstance(s, dict) and s.get('text')]
        if steps:
            out += ['', 'Method:'] + ['%d. %s' % (i + 1, _line(s['text'], 600)) for i, s in enumerate(steps[:60])]
        return '\n'.join(out)


def _line(value, limit):
    """One bounded line from whatever the service sent."""
    return ' '.join(str(value).split())[:limit] if isinstance(value, (str, int, float)) else ''

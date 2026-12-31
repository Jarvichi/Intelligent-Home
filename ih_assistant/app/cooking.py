"""The optional IH Cooking source for Clara's recipes (option cooking_recipes, off by default). STRICTLY read only: GET /recipes and
GET /recipes/<slug>, nothing else, ever - no plan, no shopping list, no writing. Only the title and the plain ingredient names are
kept, in memory; amounts and notes in brackets are dropped. Nothing here raises to its caller or logs a value."""
import json, re, urllib.request

LIMIT = 40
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

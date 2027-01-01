"""Clara's food (her world game): a cupboard of ingredients, simple recipes, her own shopping list, breakfast, a packed lunch for
work and dinner at home. Data and pure functions on the saved world only; the game itself is world.py. All ready written: no AI, no
timers. Forgiving: with nothing in the cupboard there is always toast, free, so food never blocks her or costs her anything real.

Saved keys (all optional, an older version ignores them): 'pantry' {ingredient: portions}, 'meals' {'date', 'breakfast', 'box' (the
packed lunch, not yet eaten), 'lunch', 'dinner'}, 'shop_days', 'errand', 'errand_day'.

The recipes are the built-in ones below. With the cooking_recipes option the dinners of IH Cooking are added as well (cooking.py
reads them, read only, and hands them to add_recipes); they are kept in memory only."""
import datetime

import skills
import workrules

SHOP = 'grocery shop'
PACK = 4                       # portions in one pack
DEFAULT_PRICE = 2              # a pack of an ingredient that is not in the list below (an IH Cooking one)
PRICES = {'oats': 2, 'milk': 2, 'bread': 2, 'eggs': 2, 'cheese': 2, 'apples': 2, 'bananas': 2, 'yoghurt': 2, 'hummus': 2, 'wraps': 2,
          'pasta': 2, 'tomatoes': 2, 'onions': 1, 'carrots': 1, 'potatoes': 2, 'baked beans': 2, 'rice': 2, 'peas': 2}
BUILT_IN = {
    'breakfast': {'porridge': ('oats', 'milk'), 'eggs on toast': ('eggs', 'bread'), 'yoghurt with banana': ('yoghurt', 'bananas'),
                  'cheese on toast': ('cheese', 'bread')},
    'lunch': {'a cheese sandwich and an apple': ('bread', 'cheese', 'apples'), 'an egg sandwich and a banana': ('bread', 'eggs', 'bananas'),
              'a hummus and carrot wrap': ('wraps', 'hummus', 'carrots')},
    'dinner': {'tomato pasta': ('pasta', 'tomatoes', 'onions'), 'a jacket potato with beans and cheese': ('potatoes', 'baked beans', 'cheese'),
               'vegetable soup': ('potatoes', 'carrots', 'onions'), 'vegetable rice': ('rice', 'peas', 'carrots'),
               'a cheese omelette': ('eggs', 'cheese', 'tomatoes')},
}
TOAST = {'breakfast': 'a slice of toast from the back of the cupboard', 'lunch': 'a round of plain toast wrapped in a napkin',
         'dinner': 'toast for tea'}
STARTER = {'oats': 4, 'milk': 4, 'bread': 4, 'cheese': 4, 'apples': 4, 'pasta': 4, 'tomatoes': 4, 'onions': 4}
SHOP_DAYS = 2                  # what she shops for until she chooses: today and tomorrow
MORNING_FROM, DINNER_FROM = 5, 18
ERRAND = (10, 16)              # the hours she goes to the shop by herself from home
ERRAND_MINUTES = 20

_extra = {}                    # IH Cooking dinners: {title: (ingredients)}; empty = built-in only


def add_recipes(dinners):
    global _extra
    _extra = dict(dinners)


def recipes(slot):
    """-> {dish: ingredients}; IH Cooking dinners come first."""
    return dict(_extra, **BUILT_IN[slot]) if slot == 'dinner' else BUILT_IN[slot]


def extra_count():
    return len(_extra)


def price(item):
    return PRICES.get(item, DEFAULT_PRICE)


def pantry(w):
    return w.setdefault('pantry', dict(STARTER))


def today_meals(w, date):
    m = w.get('meals')
    if not m or m.get('date') != date.isoformat():
        m = w['meals'] = {'date': date.isoformat()}
    return m


def _order(slot, date):
    """The dishes of this meal, the one planned for this date first. With IH Cooking on, dinners are planned from it."""
    names = list(_extra) if slot == 'dinner' and _extra else list(BUILT_IN[slot])
    n = date.toordinal() % len(names)
    first = names[n:] + names[:n]
    return first + [d for d in recipes(slot) if d not in first]


def _have(stock, ingredients):
    return all(stock.get(i, 0) > 0 for i in ingredients)


def _use(stock, ingredients):
    for i in ingredients:
        stock[i] -= 1
        if not stock[i]:
            del stock[i]


def _book(w, slot):
    """recipes(), and the dinners her cooking has taught her (skills.py): made only when asked for, never planned."""
    return dict(recipes(slot), **skills.dishes(w)) if slot == 'dinner' else recipes(slot)


def take(w, slot, date, dish=None):
    """Make this meal from the cupboard. -> its name; toast (free, uses nothing) when the cupboard cannot do it."""
    stock, book = pantry(w), _book(w, slot)
    for name in ([dish] if dish else _order(slot, date)):
        if name in book and _have(stock, book[name]):
            _use(stock, book[name])
            return name
    return TOAST[slot]


def works(w, date):
    job = w.get('job')
    iso = date.isoformat()
    return job in workrules.JOBS and workrules.works_on(job, date) and iso not in w.get('sick', [])


def plan(w, date, days):
    """Her shopping list for `days` days from this date: what the cupboard cannot cover. -> (meals [(date, slot, dish)],
    {ingredient: packs to buy} in the order the meals need them). Buying the list leaves nothing on it. Nothing is changed."""
    eaten = w.get('meals') if (w.get('meals') or {}).get('date') == date.isoformat() else {}
    wanted = []
    for n in range(days):
        day = date + datetime.timedelta(days=n)
        for slot in ('breakfast', 'lunch', 'dinner'):
            if not n and (slot in eaten or (slot == 'lunch' and 'box' in eaten)):
                continue
            if slot != 'lunch' or works(w, day):
                wanted.append((day, slot))
    buy = {}
    while True:        # with more in the cupboard an earlier meal may choose differently, so go round until nothing is missing
        stock = dict(w.get('pantry', STARTER))
        for i, packs in buy.items():
            stock[i] = stock.get(i, 0) + packs * PACK
        out, more = [], False
        for day, slot in wanted:
            book, order = recipes(slot), _order(slot, day)
            if slot == 'dinner' and _extra:
                order = [d for d in order if d in _extra]        # with IH Cooking on, dinners are planned from it
            dish = next((d for d in order if _have(stock, book[d])), order[0])
            for i in book[dish]:
                if stock.get(i, 0) < 1:
                    buy[i], more = buy.get(i, 0) + 1, True
                    stock[i] = stock.get(i, 0) + PACK
            _use(stock, book[dish])
            out.append((day, slot, dish))
        if not more:
            return out, buy


def cost(buy):
    return sum(price(i) * n for i, n in buy.items())


def can_cook(w, slot='dinner'):
    stock = w.get('pantry', STARTER)
    return [d for d, need in _book(w, slot).items() if _have(stock, need)]


def list_words(buy):
    return ', '.join('%s x%d (%d)' % (i, n * PACK, price(i) * n) for i, n in buy.items())

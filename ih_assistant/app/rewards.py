"""Good moods and treats (owner, 1 Jan 2027: the world roadmap, stages 1 and 2). Rewards are code, not prompt: the same every time,
with no AI calls.

A mood is a good state that wears off by itself: it shows as a movement on her screen now and then and she knows it in chat. Things
she does grant one (a spa hour, the salon, finishing the hike, coming home from a holiday, a delighted customer), and so do treats.
Treats cost buttons and are used up: eaten as bought, carried in her pocket, or taken home and used there, which takes a little
while. Nothing here ever costs her anything for not going: a mood that ends leaves her as she was, treats do not go off, and one
she is called away from goes back where it was.

Saved in the world as the optional keys 'moods' {mood: until}, 'mood_from' {mood: when it last started}, 'treats' {item: how many}, 'treat' {item, until} (one being used at
home) and 'beans_at' (the last time she became full of beans: it ends tiredness, feelings.night_look)."""

HOUR = 3600
# mood -> (what she is, hours it lasts, how it shows in what she says)
MOODS = {
    'beans': ('full of beans', 3, 'you are bouncy, quick and chatty, and any tiredness is gone'),
    'inspired': ('inspired', 4, 'ideas keep coming: you are a little more playful and inventive, and may enjoy a picture or a poem'),
    'relaxed': ('relaxed', 3, 'you are calm, unhurried and warm'),
    'proud': ('proud', 4, 'you are pleased with yourself, and may like to show or mention why'),
}
MOVES = {m: 'mood_%s' % m for m in MOODS}          # her screen movement for each (screen_moves.SHIPPED)
SHOW_EVERY_S = 6 * 60
POCKET_MAX = 9                                      # of one treat, so nothing piles up

# how: 'now' = enjoyed as bought; 'pocket' = kept and enjoyed anywhere; 'home' = taken home and used there
# item -> (shop, price, mood, how, how many in one purchase, minutes it takes at home, screen room, what she is doing)
TREATS = {
    'popcorn': ('cinema', 3, 'beans', 'pocket', 1, 0, None, ''),
    'iced bun': ('bakery', 3, 'beans', 'now', 1, 0, None, ''),
    'cinnamon swirl': ('bakery', 4, 'relaxed', 'now', 1, 0, None, ''),
    'rocket lolly': ('ice-cream van', 2, 'beans', 'now', 1, 0, None, ''),
    'flake cone': ('ice-cream van', 4, 'relaxed', 'now', 1, 0, None, ''),
    'rainbow sundae': ('ice-cream van', 7, 'inspired', 'now', 1, 0, None, ''),
    'sherbet lemons': ('sweet shop', 5, 'beans', 'pocket', 3, 0, None, ''),
    'chocolate truffles': ('sweet shop', 9, 'relaxed', 'pocket', 3, 0, None, ''),
    'bath bomb': ('pharmacy', 6, 'relaxed', 'home', 1, 20, 'bathroom', 'in a fizzing bubble bath'),
    'glitter bath bomb': ('pharmacy', 9, 'proud', 'home', 1, 20, 'bathroom', 'in a glittery bath'),
    'dreamy tea blend': ('cafe', 6, 'relaxed', 'home', 3, 10, 'kitchen', 'brewing your dreamy tea'),
    'zingy tea blend': ('cafe', 6, 'beans', 'home', 3, 10, 'kitchen', 'brewing your zingy tea'),
    'bunch of tulips': ('flower stall', 5, 'inspired', 'home', 1, 10, 'conservatory', 'arranging your tulips'),
    'rosy posy': ('flower stall', 4, 'proud', 'home', 1, 10, 'conservatory', 'putting your posy in water'),
    'packet of seeds': ('garden shop', 3, 'proud', 'home', 1, 15, 'conservatory', 'sowing your seeds in little pots'),
}
# places that sell them: item -> price, added to world.MENU
MENU = {}
for _item, _t in TREATS.items():
    MENU.setdefault(_t[0], {})[_item] = _t[1]
# things she already did that now leave her in a good mood
BOUGHT = {'spa hour': 'relaxed', 'haircut': 'proud', 'manicure': 'proud'}


class NotNow(ValueError):
    pass


def grant(w, mood, at, hours=None):
    """From `at` she is in this mood, for its own time or `hours` (a big day out). Again while it lasts: it lasts until the later
    end, nothing piles up."""
    until = int(at) + (hours or MOODS[mood][1]) * HOUR
    started = w.setdefault('mood_from', {})
    started[mood] = max(int(at), started.get(mood, 0))
    moods = w.setdefault('moods', {})
    moods[mood] = max(until, moods.get(mood, 0))
    if mood == 'beans':
        w['beans_at'] = max(int(at), w.get('beans_at', 0))


def active(w, now):
    """-> {mood: until} for the ones still on."""
    return {m: u for m, u in (w.get('moods') or {}).items() if m in MOODS and now < u}


def newest(w, now):
    """-> the mood that started last ('' with none): the one her screen shows."""
    on = active(w, now)
    started = w.get('mood_from') or {}
    return max(on, key=lambda m: started.get(m, on[m] - MOODS[m][1] * HOUR)) if on else ''


def held(w):
    return w.setdefault('treats', {})


def effect(item):
    """'full of beans for 3 hours'"""
    mood = TREATS[item][2]
    return '%s for %d hours' % (MOODS[mood][0], MOODS[mood][1])


def keep(w, item):
    """Room for another purchase of a treat she carries? NotNow says why not (nothing is paid)."""
    _, _, _, how, n = TREATS[item][:5]
    if how != 'now' and held(w).get(item, 0) + n > POCKET_MAX:
        raise NotNow('you have plenty of %s already: enjoy some first (clara_world treat)' % item)


def bought(w, item, now):
    """She has paid. -> words for her."""
    _, _, mood, how, n = TREATS[item][:5]
    if how == 'now':
        grant(w, mood, now)
        return 'You enjoy your %s: you are %s.' % (item, effect(item))
    held(w)[item] = held(w).get(item, 0) + n
    where = 'anywhere' if how == 'pocket' else 'at home'
    return 'You have %s (%d). Enjoy it %s with clara_world treat: it makes you %s.' % (item, held(w)[item], where, effect(item))


def take(w, item, now):
    """One out of her pocket or cupboard (world.treat has checked that she can). -> minutes it takes, 0 = done at once."""
    mood, minutes = TREATS[item][2], TREATS[item][5]
    held(w)[item] -= 1
    if not held(w)[item]:
        del held(w)[item]
    if minutes:
        w['treat'] = {'item': item, 'until': int(now) + minutes * 60}
    else:
        grant(w, mood, now)
    return minutes


def settle(w, now):
    """Called as the world is brought up to now: a treat at home that has had its time is done; one she left for an outing goes back."""
    doing = w.get('treat')
    if doing:
        item = doing['item']
        if now >= doing['until']:
            w.pop('treat')
            grant(w, TREATS[item][2], doing['until'])
        elif w.get('trip') or w.get('hike') or w.get('holiday') or w.get('place') != 'home':
            w.pop('treat')
            held(w)[item] = held(w).get(item, 0) + 1

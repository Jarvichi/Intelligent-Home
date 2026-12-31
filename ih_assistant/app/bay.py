"""Lantern Bay: the places she can visit while she is there (a day trip or a holiday). Data only; world.py has the rules.

Their pictures are app/places/<slug>.png with moving parts beside them (<slug>-loop.txt and -loop.png); place_picture.py gives the
screen each of those under an 'own-<hash>' name, which is what it already knows how to move."""

TOWN = 'Lantern Bay'
LOOK_SECONDS = 120          # she is shown outside a place for this long, then inside


def _hm(*spans):
    """'9:00-17:30' -> (540, 1050)"""
    return tuple(tuple(int(t.split(':')[0]) * 60 + int(t.split(':')[1]) for t in s.split('-')) for s in spans)


def _place(what, hours, menu, outside, inside):
    return {'what': what, 'hours': _hm(*hours), 'menu': menu, 'outside': outside, 'inside': inside}


PLACES = {
    'lantern arcade': _place('A penny arcade at the end of the pier', ['10:00-21:00'],
                             {'claw machine': 2, 'penny pusher': 1, 'star gazer': 1}, 'lantern-arcade', 'lantern-arcade-inside'),
    'fudge shop': _place('Bubbling Pan Fudge Co: fudge stirred in a copper pan', ['9:00-17:30'],
                         {'watch the fudge poured': 0, 'vanilla fudge': 3, 'box of fudge': 7}, 'fudge-shop', 'fudge-shop-inside'),
    'fossil museum': _place('The Curly Stone Museum: fossils from the striped cliffs', ['10:00-17:00'],
                            {'sea lizard ticket': 4, 'crack a pebble': 2, 'replica ammonite': 6}, 'fossil-museum', 'fossil-museum-inside'),
    'shell shop': _place('The Whispering Shell: a crammed little shell shop', ['9:30-17:30'],
                         {'listen to the conch': 0, 'shell necklace': 8, 'shell box': 10}, 'shell-shop', 'shell-shop-inside'),
    'kittiwake hotel': _place('The lobby of the Grand Kittiwake Hotel', ['0:00-24:00'],
                              {'write at the postcard desk': 0, 'sit in the rocking chair': 0}, 'kittiwake-hotel', 'kittiwake-hotel-inside'),
    'kittiwake restaurant': _place('The restaurant of the Grand Kittiwake Hotel', ['8:00-10:00', '18:00-21:00'],
                                   {'hotel breakfast': 8, 'hotel supper': 18}, None, 'kittiwake-restaurant-inside'),
    'kittiwake bar': _place('The bar of the Grand Kittiwake Hotel', ['12:00-23:00'],
                            {'sunset fizz': 6, 'lemonade': 3}, None, 'kittiwake-bar-inside'),
    'lantern station': _place('Lantern Bay station, where the train sets her down', ['0:00-24:00'],
                              {'tide table': 0, 'photo booth': 2, 'platform tea': 2}, 'lantern-station', 'train-station'),
    'lantern workshop': _place("Paper Moon Workshop: where the town's lanterns are made", ['11:00-18:00'],
                               {'paint a lantern': 9}, 'lantern-workshop', 'lantern-workshop-inside'),
    'trinket shop': _place('Gull & Trinket: postcards, rock and buckets', ['9:00-19:00'],
                           {'stick of rock': 2, 'postcard': 3, 'bucket and spade': 5, 'sun hat': 9}, 'trinket-shop', 'trinket-shop-inside'),
    'fish bar': _place("Barnacle Betty's: fish and chips by the harbour", ['11:30-20:00'],
                       {'fish and chips': 9, 'mushy peas': 2, 'ginger beer': 4}, 'fish-bar', 'fish-bar-inside'),
    'winkle light': _place('The Winkle Light: a red and cream lighthouse', ['10:00-17:00', '19:00-21:00'],
                           {'climb the steps': 0, 'telescope': 1}, 'winkle-light', 'winkle-light-inside'),
}
ITEMS = [i for p in PLACES.values() for i in p['menu']]
ITEM_HOURS = {'hotel breakfast': _hm('8:00-10:00'), 'hotel supper': _hm('18:00-21:00')}
KEPT = {'replica ammonite': 'replica ammonite', 'shell necklace': 'shell necklace', 'shell box': 'shell box',
        'bucket and spade': 'bucket and spade', 'sun hat': 'sun hat', 'paint a lantern': 'painted lantern'}   # item -> what she keeps
PRIZE = 'soft toy seal'     # the claw machine's; the games never pay buttons
OUTSIDES = tuple(p['outside'] for p in PLACES.values() if p['outside'])


def within(spans, d):
    """Is the local time `d` in one of these spans?"""
    return any(a <= d.hour * 60 + d.minute < b for a, b in spans)


def span_words(spans):
    return ' and '.join('%d:%02d to %d:%02d' % (divmod(a, 60) + divmod(b, 60)) for a, b in spans)


def slug(name, since):
    """The picture of a place this many seconds after she got there."""
    p = PLACES[name]
    return p['outside'] if p['outside'] and since < LOOK_SECONDS else p['inside']

"""Task 940: serving the customers on her shift. All ready written: no AI calls, no timers, nothing is sent, nothing is bought.

On a shop shift she may greet someone who is in (customers.py), who says what they need; she suggests one of three things or
puts it in her own words, and they answer: delighted, happy, so-so, grumpy or cross, by how well it fits and their mood that day.
How it went colours how they greet her next time, and a good visit mends it. Only their attitude here: gold stars
are goldstars.py, and watch() below is the complaint of someone left waiting.
Saved in the world as the optional keys 'people' (who she has served), 'serving' (the need not yet answered) and 'asked' (needs
used lately, so they do not come round fast)."""
import random

import customers
import goldstars

ASKED_KEEP = 7                       # per shop: this many needs are not asked again

# the faces who are not regulars, told to her when she first serves them (in the order of their numbers)
STRANGER_NAMES = ('Edith Marl', 'Tobias Fenn', 'Pip Nettleton', 'Ottilie Crane', 'Bram Sedge', 'Mira Dovetail')
GRUMBLER = 'Mayor Jenkins'           # usually in a mood before she has said a word

# shop -> (what they need, the best idea, a fair one, a poor one, words that mean the best idea in her own words)
NEEDS = {
    'garden shop': (
        ('"Something for a windowsill that gets no sun at all."', 'a fern', 'a spider plant', 'a sunflower', 'fern ivy'),
        ('"The slugs have had every lettuce. What would you do?"', 'a ring of crushed shells', 'a taller pot', 'more lettuces', 'shell copper grit beer'),
        ('"A present for someone who forgets to water."', 'a little cactus', 'a jade plant', 'a tray of seedlings', 'cactus succulent'),
        ('"I want flowers in spring but it is nearly too late, isn\'t it?"', 'daffodil bulbs', 'potted primroses', 'a pumpkin seed', 'daffodil bulb primrose'),
        ('"What brings the bees in? My garden is very quiet."', 'lavender', 'a sunflower', 'a plastic flower', 'lavender borage'),
        ('"Something my grandson can grow and actually see grow."', 'sunflower seeds', 'cress on a saucer', 'an oak sapling', 'sunflower cress bean'),
        ('"My pot has no hole in the bottom and everything drowns."', 'a layer of stones, or a new pot with a hole', 'water much less', 'a bigger saucer', 'hole stone drain gravel'),
        ('"I would like to make soup from something I grew."', 'pumpkin seeds', 'a herb pot', 'tulips', 'pumpkin leek tomato'),
        ('"The cat sits in my seed tray. Every day."', 'a cover of netting', 'a second tray for the cat', 'shouting', 'net cover mesh'),
        ('"Something that smells nice by the front door."', 'a rosemary bush', 'sweet peas', 'a marrow', 'rosemary lavender mint jasmine honeysuckle'),
    ),
    'cafe': (
        ('"I have been up since five. What will wake me?"', 'a strong coffee', 'a pot of tea', 'warm milk', 'coffee espresso'),
        ('"Something for a cold walk home."', 'a hot chocolate', 'a coffee to take', 'a glass of iced water', 'chocolate soup cocoa'),
        ('"It is my birthday and nobody has noticed yet."', 'a slice of cake with a candle', 'a free biscuit', 'the usual, quietly', 'cake candle birthday happy'),
        ('"I missed lunch and I am fading."', 'a sandwich', 'a slice of cake', 'a small mint', 'sandwich toast soup'),
        ('"Something for a small person who will not sit still."', 'a warm milk and a biscuit', 'a slice of cake', 'a black coffee', 'milk biscuit juice colour'),
        ('"I cannot decide. You pick."', 'today\'s cake and a pot of tea', 'whatever is nearest', 'come back when you know', 'cake tea special favourite'),
        ('"I have a long letter to write. Where should I sit?"', 'the quiet table by the window', 'the stool at the counter', 'next to the coffee grinder', 'window quiet corner'),
        ('"Coffee keeps me up, but I want to feel treated."', 'a hot chocolate', 'a mint tea', 'a double espresso', 'chocolate decaf tea'),
        ('"I spilt my drink. I am so sorry."', 'no harm done, here is another', 'a cloth for you', 'a long sigh', 'harm worry another fine'),
        ('"Something to take to a friend who is poorly."', 'a flask of something warm and a bun', 'a slice of cake', 'a cup with no lid', 'flask warm soup honey bun'),
    ),
    'pet store': (
        ('"My rabbit has chewed everything I own."', 'a willow chew', 'a bigger run', 'a new chair to chew', 'chew willow wood'),
        ('"The fish just stare at me. Are they bored?"', 'a little arch to swim through', 'some new gravel', 'a bell on a string', 'arch plant cave hide'),
        ('"Something for a dog who is scared of thunder."', 'a snug bed with a blanket', 'a chew toy', 'a squeaky horn', 'bed blanket den cuddle quiet'),
        ('"A treat for a tortoise who is very hard to please."', 'a dandelion treat', 'a leaf of lettuce', 'a rubber ball', 'dandelion flower tortoise leaf'),
        ('"My cat ignores every toy I buy."', 'a cardboard box', 'a feather on a stick', 'a jigsaw', 'box feather string'),
        ('"I am thinking about a first pet, and I work all day."', 'a fish, with a proper tank', 'a pair of guinea pigs', 'a puppy', 'fish snail stick'),
        ('"The hamster wheel squeaks all night."', 'a quiet wheel', 'a drop of oil on the old one', 'earplugs', 'quiet silent wheel'),
        ('"My budgie has started saying a rude word."', 'a bell, and teach it a new word', 'a cloth over the cage at night', 'say the word back', 'word bell song teach'),
        ('"Something for the hedgehog who visits my garden."', 'a dish of water and hedgehog food', 'a pile of leaves', 'a saucer of milk', 'water food leaves house'),
        ('"My snail needs a bigger home."', 'a tank with a tight lid and damp moss', 'a larger jam jar', 'a bird cage', 'moss tank lid damp'),
    ),
    'bar': (
        ('"Something fizzy that feels like a party."', 'a mocktail with an umbrella', 'a lemonade', 'a glass of still water', 'mocktail fizz sparkl umbrella'),
        ('"It has been a long day. Something gentle."', 'a warm apple and cinnamon', 'a lemonade', 'the loudest thing we have', 'apple warm gentle honey'),
        ('"Surprise me, but no ginger."', 'the raspberry fizz', 'a plain lemonade', 'a ginger beer', 'raspberry berry peach'),
        ('"I am driving the tandem home."', 'a tall lemonade with mint', 'an orange juice', 'whatever spins the most', 'lemonade juice mint water'),
        ('"We are celebrating: the marrow won."', 'two sparkling elderflowers', 'a bowl of nuts', 'a polite nod', 'sparkl elderflower toast congrat'),
        ('"I am too hot from dancing."', 'iced water and a slice of lime', 'a lemonade', 'a hot chocolate', 'water ice lime cold'),
        ('"Where can I sit where I can hear myself think?"', 'the end booth, away from the piano', 'by the door', 'on top of the piano', 'booth corner quiet end'),
        ('"Something to nibble while I wait for a friend."', 'a bowl of salted nuts', 'a slice of lime', 'a whole cake', 'nut crisp olive'),
        ('"I never know what to do with my hands at these things."', 'a drink with a straw and a cherry', 'a beer mat to fold', 'gloves', 'straw cherry drink game'),
        ('"Make me the same colour as my scarf. It is purple."', 'a blackcurrant sparkle', 'a grape juice', 'a lemonade, and squint', 'blackcurrant blackberry grape violet purple'),
    ),
}

GREET = {
    'new': ('{name} looks up, a little shy: "Oh, hello. I am {name}."', '"Good day to you. {name}, since you ask." They offer a small wave.',
            '"Hello! I do not think we have met. {name}."', '{name} beams: "A new face behind the counter! I am {name}."',
            '"{name}," they say, as if it were a password, and smile.', '{name} clears their throat: "I am {name}. I was hoping someone would ask."'),
    'familiar': ('"Hello again!" says {name}.', '{name} waves before the door has shut.', '"Ah, it is you. Good," says {name}.',
                 '{name} remembers your name and looks pleased about it.', '"Still keeping this place in order?" asks {name}.',
                 '{name} leans on the counter like someone who belongs there.'),
    'friend': ('"Clara! I hoped you would be on today," says {name}.', '{name} has saved you a story and can hardly wait.',
               '"My favourite face in Bramble Bottom," says {name}, meaning it.', '{name} hands you a conker, for no reason but friendship.',
               '"I told my neighbour about you," says {name}.', '{name} comes straight to you, past everyone else.'),
    'sore': ('"Oh. You again," says {name}, not quite looking at you.', '{name} folds their arms. "Let us hope for better this time."',
             '"I have not forgotten last time," says {name}.', '{name} looks round for anyone else, finds nobody, and sighs.',
             '"I will keep it short," says {name}, stiffly.', '{name} gives the smallest nod in the history of nods.'),
}
MAYOR = ('Mayor Jenkins thumps his stick. "Is nobody serving? In my day people served."', '"I am the Mayor," says Mayor Jenkins, who is aware you know.',
         'Mayor Jenkins peers at the shelves. "All this has been moved. I am against it."', '"Hmph," says Mayor Jenkins, as a greeting.')
# outcome -> what they do, best first
OUTCOMES = ('delighted', 'happy', 'so-so', 'grumpy', 'cross')
REACT = {
    'delighted': ('"Oh, that is EXACTLY it!"', 'A delighted little clap. "Perfect."', '"That has made my whole week."', 'They go pink with joy. "You marvel."',
                  '"I shall tell everyone who is any good at anything is behind this counter."', 'A happy sort of hop. "Spot on!"'),
    'happy': ('"Yes, that will do very nicely. Thank you."', '"Now why did I not think of that?"', '"I knew you would know."', 'They smile. "Lovely."',
              '"Good idea. I will take it."', '"That is kind of you. Just right."'),
    'so-so': ('"Hm. I suppose it could do."', '"Not quite what I had in mind, but all right."', 'They nod slowly. "Maybe."', '"Well, why not?"',
              '"I will think about it on the way home."', 'A polite, medium sort of shrug.'),
    'grumpy': ('"Is that the best there is?"', 'They tut. "Never mind."', '"I could have thought of that myself, and worse."', 'A heavy sigh. "If you say so."',
               '"Hm. No. Not really."', 'They mutter something about how things used to be.'),
    'cross': ('"Certainly NOT."', '"Are you having me on?" They go quite red.', '"I have never heard anything so daft."', 'They leave the counter in a huff.',
              '"I shall be writing to somebody about this." They will not.', '"No. No, no, and also no."'),
}
MENDED = ('All is forgiven.', 'The frost has thawed.', '"We are all right, you and I," they add.', 'Whatever was wrong last time is put right.')
FEEL = {'new': 'new to you', 'familiar': 'knows you', 'friend': 'a friend', 'sore': 'still put out with you'}


class NotNow(Exception):
    pass


def name_of(n):
    if not customers.stranger(n):
        return customers.name(n)
    return STRANGER_NAMES[(n - customers._FIRST_STRANGER) % len(STRANGER_NAMES)]


def mood(n, today):
    """Their mood that day: -1 sour, 0 ordinary, 1 sunny. The same all day."""
    r = random.Random('mood|%s|%d' % (today, n)).random()
    if name_of(n) == GRUMBLER:
        return -1 if r < 0.8 else 0
    return -1 if r < 0.25 else 0 if r < 0.75 else 1


def outcome(fit, mood_):
    """fit: 'good', 'fine' or 'miss' idea."""
    score = {'good': 2, 'fine': 0, 'miss': -2}[fit] + mood_
    return 'delighted' if score >= 3 else 'happy' if score >= 1 else 'so-so' if score == 0 else 'grumpy' if score >= -2 else 'cross'


def sore(person):
    return person.get('went') in ('grumpy', 'cross')


def warmth(person):
    if sore(person):
        return 'sore'
    score = person.get('visits', 0) + person.get('good', 0)
    return 'friend' if score >= 8 else 'familiar' if score >= 1 else 'new'


def met(w):
    """The numbers of the people she has served."""
    return {int(n) for n in w.get('people', {})}


def greet(w, spot, here, today, who=''):
    """Someone in the shop says what they need. here = who is in (customers.present). -> what she is told."""
    if not here:
        raise NotNow('nobody is in just now: it is a quiet moment')
    people = w.get('people', {})
    waiting = [n for n in here if people.get(str(n), {}).get('last') != today]
    if who:
        n = next((n for n in here if (str(n) in people or not customers.stranger(n)) and name_of(n).lower() == who.strip().lower()), None)
        if n is None:
            raise NotNow('there is nobody you know by that name in just now (leave who out to greet whoever is next)')
        if n not in waiting:
            raise NotNow('you have served %s already today' % name_of(n))
    elif not waiting:
        raise NotNow('you have served everyone who is in: someone else will come by')
    else:
        n = waiting[0]
    asked = w.setdefault('asked', {}).get(spot, [])
    r = random.Random('%s|%s|%d' % (today, spot, n))
    need = r.choice([i for i in range(len(NEEDS[spot])) if i not in asked])
    w['asked'][spot] = (asked + [need])[-ASKED_KEEP:]
    w['serving'] = {'who': n, 'spot': spot, 'need': need, 'on': today}
    row = NEEDS[spot][need]
    ideas = r.sample(row[1:4], 3)
    feels = warmth(people.get(str(n), {}))
    hello = r.choice(MAYOR if name_of(n) == GRUMBLER and feels != 'sore' else GREET[feels]).format(name=name_of(n))
    return '%s %s Ideas: %s. Answer with clara_world serve (suggestion = one of these, or your own words).' % (hello, row[0], '; '.join(ideas))


def serve(w, spot, here, today, suggestion):
    """Her answer to the need. -> (what she is told, the outcome)."""
    open_ = w.get('serving')
    if not open_ or open_['spot'] != spot or open_['on'] != today or open_['who'] not in here:
        w.pop('serving', None)
        raise NotNow('nobody is waiting for an answer: greet someone first (clara_world greet)')
    said = ' '.join(str(suggestion or '').lower().split())
    if not said:
        raise NotNow('say what you suggest (suggestion = one of the ideas, or your own words)')
    n, row = open_['who'], NEEDS[spot][open_['need']]
    ideas = {row[1].lower(): 'good', row[2].lower(): 'fine', row[3].lower(): 'miss'}
    fit = ideas.get(said.rstrip('.!')) or ('good' if any(k in said for k in row[4].split()) else 'fine')
    how = outcome(fit, mood(n, today))
    person = w.setdefault('people', {}).setdefault(str(n), {'visits': 0, 'good': 0})
    before = warmth(person)
    person.update(visits=person['visits'] + 1, good=person['good'] + (how in ('delighted', 'happy')), last=today, went=how)
    w.pop('serving', None)
    r = random.Random('%s|%s|%d|%d' % (today, spot, n, person['visits']))
    out = '%s is %s: %s' % (name_of(n), how, r.choice(REACT[how]))
    if before == 'sore' and how in ('delighted', 'happy'):
        out += ' ' + r.choice(MENDED)
    elif warmth(person) == 'friend' and before != 'friend':
        out += ' You have made a friend of %s.' % name_of(n)
    return out, how


def watch(w, spot, here, today):
    """Task 964: whoever she has seen waiting and who has gone again without being served complains to the boss: a gold star, at
    most once a day. Only those she has seen (she was doing something in her world while they were in) can complain."""
    seen = w.get('noticed') or {}
    waited = seen.get('who', []) if (seen.get('day'), seen.get('spot')) == (today, spot) else []
    left = [n for n in waited if n not in here and w.get('people', {}).get(str(n), {}).get('last') != today]
    if left and (w.get('complaint') or {}).get('day') != today:
        who = name_of(left[0]) if not customers.stranger(left[0]) or left[0] in met(w) else 'A customer'
        w['complaint'] = {'day': today, 'words': '%s waited, was not served and complained to your boss.%s' % (who, goldstars.lose(w))}
    w['noticed'] = {'day': today, 'spot': spot, 'who': list(here)}


def told_met(w):
    """For her look: the people she has served, the ones served most first."""
    rows = sorted(w.get('people', {}).items(), key=lambda x: (-x[1]['visits'] - x[1]['good'], int(x[0])))
    return ['%s: %s, served %d times, last time %s' % (name_of(int(n)), FEEL[warmth(p)], p['visits'], p.get('went', 'so-so')) for n, p in rows[:12]]

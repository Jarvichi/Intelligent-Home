"""Task 926: the Bramble Bottom parish council newsletter, which comes in Clara's post. Every person and thing in it is invented.
Ready written: no AI calls, no timers, nothing is sent. How many have arrived comes from the clock and the day the first one came."""
import datetime

EVERY_DAYS = 14                              # one issue a fortnight
POST_HOUR = 8                                # later issues drop through the door at this hour
TELL_DAYS = 3                                # how long she is told an unread one is on the mat

ISSUES = (
    ('The Bramble Bottom Bugle, No. 1: NOT IN OUR BOTTOM',
     'FROM THE TOWN HALL\n'
     'It has come to the notice of the Council that there are PLANS for a NIGHTCLUB in Bramble Bottom. The Council is against it. '
     'The Council was against it before reading the plans, and having now read the first page is against it even more.\n\n'
     'Mayor Jenkins writes: "A nightclub. At night. With a club in it. We have managed perfectly well since 1611 by going to bed. '
     'First it is flashing lights, next it is people wanting a second bus. I was against the zebra crossing and I stand by that."\n\n'
     'The Clerk is obliged to add that nothing has been built, dug or painted. It is a plan only. Residents may see it at the town hall, '
     'weekdays or weekends, but not between half past twelve and one, when Clerk Addams has a sandwich.\n\n'
     'OTHER BUSINESS\n'
     'The duck pond bench has been repainted. Please do not sit on it, or if you have, please return the paint.\n'
     'Lost: one left wellington. Found: one left wellington. These are not the same wellington.'),
    ('The Bramble Bottom Bugle, No. 2: PETITION LATEST',
     'THE NIGHTCLUB (STILL ONLY A PLAN)\n'
     'The Council petition against the nightclub now has eleven names, four of which are Mayor Jenkins in different pens. '
     'The Clerk has asked him to stop.\n\n'
     'A rival petition in favour was left in the pub. It has nine names and a ring from a glass of ginger beer.\n\n'
     'A public meeting will be held on a date to be announced, once the Council has agreed how to announce dates.\n\n'
     'OTHER BUSINESS\n'
     'The church hall tea urn has been declared "only resting".\n'
     'Would whoever keeps putting a knitted hat on the post box please note that it now has seven.\n'
     'Marrow Show entries close soon. Marrows must be the entrant\'s own work.'),
    ('The Bramble Bottom Bugle, No. 3: THE PUBLIC MEETING',
     'WHAT HAPPENED\n'
     'Twenty-three residents attended to discuss the proposed nightclub. Discussion began promptly with forty minutes on the chairs.\n\n'
     'Mayor Jenkins spoke against noise for some time, at great volume. A resident asked whether a nightclub might be nice for young people. '
     'The Mayor said young people could enjoy the library, quietly, and from a distance.\n\n'
     'Clerk Addams took the minutes, which run to nine pages, six of them "(muttering)".\n\n'
     'No decision was reached. The plan remains a plan, and the biscuits remain unaccounted for.\n\n'
     'OTHER BUSINESS\n'
     'The speed limit for wheelbarrows on the high street is under review.'),
    ('The Bramble Bottom Bugle, No. 4: A COMPROMISE IS REFUSED',
     'THE NIGHTCLUB\n'
     'It has been suggested that the nightclub, if ever built, could close at nine in the evening. Mayor Jenkins has refused this '
     'compromise on the grounds that he did not think of it, and that nine is practically tomorrow.\n\n'
     'He proposes instead an Afternoon Club, with no music, open alternate Tuesdays. So far the only member is the Mayor, and he has '
     'complained about the other members.\n\n'
     'The matter is deferred. Nothing has been built.\n\n'
     'FROM THE CLERK\n'
     'The suggestion box at the town hall is for suggestions. It is not for conkers.'),
)


def _due(first, n, tz):
    """When issue n (from 0) arrives: the first at once, the others fortnights later in the morning."""
    if not n:
        return first
    d = datetime.datetime.fromtimestamp(first, tz or datetime.timezone.utc) + datetime.timedelta(days=n * EVERY_DAYS)
    return d.replace(hour=POST_HOUR, minute=0, second=0, microsecond=0).timestamp()


def arrived(first, now, tz=None):
    """How many issues have come by now."""
    return sum(1 for n in range(len(ISSUES)) if now >= _due(first, n, tz))


def fresh(first, read, now, tz=None):
    """The title of an unread issue that has just come (within TELL_DAYS), else ''."""
    got = arrived(first, now, tz)
    if got > read and now < _due(first, got - 1, tz) + TELL_DAYS * 86400:
        return ISSUES[got - 1][0]
    return ''

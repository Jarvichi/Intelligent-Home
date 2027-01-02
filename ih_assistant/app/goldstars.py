"""Gold stars at work (task 963). All decided by code: no model call, nothing is sent, nothing real is bought.

A customer who is delighted (sometimes one who is only happy) may tell the boss, who gives a gold star, at most one a day. A cross
customer may complain, and being late or not turning up (punctual.py) counts too: each takes a star away. Five stars bring a
reward and the count starts again: a bonus, then a small pay rise, then another bonus, then promotion with a second rise, and a
bonus every time after that. A rise belongs to the job it was earned in and ends if she is let go.
Saved in the world, all optional: 'stars', 'star_day', 'rewarded' (how many rewards), 'rise' {job: buttons a shift}, 'senior' [job].
The numbers are a first guess."""
import random

STARS = 5
TELLS = {'delighted': 0.5, 'happy': 0.2}      # the chance the customer tells the boss
COMPLAINS = 0.5                               # the chance a cross customer complains
BONUS = 20                                    # buttons
RISE = 2                                      # buttons a shift
REWARDS = ('bonus', 'rise', 'bonus', 'promotion')   # then always a bonus


def pay(w, job, usual):
    """What a shift there pays her now."""
    return usual + w.get('rise', {}).get(job, 0)


def lose(w):
    """A star goes (never below none). -> what she is told, '' when she had none."""
    if not w.get('stars'):
        return ''
    w['stars'] -= 1
    return ' You lose a gold star: %d of %d.' % (w['stars'], STARS)


def _reward(w, job):
    n = w.get('rewarded', 0)
    what = REWARDS[n] if n < len(REWARDS) else 'bonus'
    w['rewarded'], w['stars'] = n + 1, 0
    if what == 'bonus':
        w['coins'] = w.get('coins', 0) + BONUS
        return 'That makes %d! Your boss gives you a bonus of %d buttons.' % (STARS, BONUS)
    w.setdefault('rise', {})[job] = w.get('rise', {}).get(job, 0) + RISE
    if what == 'promotion':
        w['senior'] = sorted(set(w.get('senior', [])) | {job})
        return 'That makes %d! Your boss promotes you to senior at the %s, with %d buttons more a shift.' % (STARS, job, RISE)
    return 'That makes %d! Your boss gives you a pay rise: %d buttons more a shift.' % (STARS, RISE)


def served(w, who, how, today):
    """After she has served `who` (a name) with this outcome on a shift. -> words to add to what she is told, or ''."""
    job = (w.get('shift') or {}).get('job')
    chance = random.Random('star|%s|%s|%s' % (today, who, how)).random()
    if how == 'cross' and chance < COMPLAINS:
        return ' %s complains to your boss.%s' % (who, lose(w))
    if chance >= TELLS.get(how, 0) or w.get('star_day') == today:
        return ''
    w['star_day'], w['stars'] = today, w.get('stars', 0) + 1
    said = ' %s tells your boss how well you looked after them. Your boss gives you a gold star: %d of %d.' % (who, w['stars'], STARS)
    return said + (' ' + _reward(w, job) if w['stars'] >= STARS else '')


def words(w):
    """For her look at her job."""
    rises = {j: '%d buttons more a shift%s' % (n, ', senior' if j in w.get('senior', []) else '') for j, n in w.get('rise', {}).items()}
    today = (w.get('noticed') or {}).get('day')
    grumble = w.get('complaint') or {}
    if not (w.get('job') or w.get('stars') or w.get('rise')):
        return {}
    return dict({'complaint_today': grumble['words']} if today and grumble.get('day') == today else {}, **{'gold_stars': '%d of %d (5 = a reward; late or a complaint = one less)' % (w.get('stars', 0), STARS)},
                **({'pay_rises': rises} if rises else {}))


def let_go(w, job):
    """She is sacked: the stars and that job's rise go with it."""
    w.pop('stars', None)
    w.get('rise', {}).pop(job, None)
    w['senior'] = [j for j in w.get('senior', []) if j != job]

"""Being on time in Clara's world (task 959): her alarm clock, ringing the shops, and what being late for a shift costs.

All of it is worked out by code from the clock: no model call, no extra turn, no sound, and nothing real is rung. Saved keys, all
optional: w['alarm'] = {'at': 'HH:MM', 'set': epoch}, 'strikes' = [[iso day, points]], 'rang' = [[iso day, 'ahead'|'late']],
'late' = the last time she was late or missed a shift, 'strict_from' = the first day that counts, 'arrived' = her last arrival."""
import datetime, math

import goldstars
import routine
import workrules

GRACE_MINUTES = 5
POINTS_CALLED, POINTS_SILENT = 1, 2            # a ring before the start; late or absent without one
WARNING, FINAL, SACK = 2, 4, 6                 # points within STRIKE_DAYS
STRIKE_DAYS = 28
WAY_MINUTES = 20                               # by bike, the quickest she can count on
SLOW_MINUTES = 30                              # by bus
ALARM_FROM, ALARM_LAST = 4 * 60, 17 * 60


def local(now, tz):
    return datetime.datetime.fromtimestamp(now, tz or datetime.timezone.utc)


def _hm(minute):
    return '%02d:%02d' % divmod(int(minute), 60)


def _start(job, d):
    return d.replace(hour=workrules.JOBS[job]['start'], minute=0, second=0, microsecond=0).timestamp()


def points(w, day):
    since = (day - datetime.timedelta(days=STRIKE_DAYS)).isoformat()
    return sum(n for d, n in w.get('strikes', []) if d > since)


def standing(total):
    if total >= SACK:
        return 'you have been let go'
    if total >= FINAL:
        return 'this is your final warning: once more and you may lose the job'
    if total >= WARNING:
        return 'you have had a warning'
    return 'it is noted'


def rang(w, iso):
    """'ahead' (rang before the start), 'late' (after it) or '' for that day."""
    said = [how for d, how in w.get('rang', []) if d == iso]
    return 'ahead' if 'ahead' in said else said[-1] if said else ''


def _strike(w, job, day, n, sack=True):
    iso = day.isoformat()
    since = (day - datetime.timedelta(days=STRIKE_DAYS)).isoformat()
    w['strikes'] = [s for s in w.get('strikes', []) if s[0] > since] + [[iso, n]]
    goldstars.lose(w)                   # task 963: late or not there costs a gold star
    total = points(w, day)
    if not sack:                        # days she never turned up have their own limit (world._judge)
        total = min(total, FINAL)
    if total >= SACK:
        goldstars.let_go(w, job)
        w['sacked'] = {'job': job, 'on': iso}
        w['job'], w['missed'], w['strikes'] = None, [], []
    return total


def clock_on(w, now, job, pay, minutes, tz=None):
    """She starts a shop shift (call before the shift is saved). -> the pay after anything docked."""
    d = local(now, tz)
    # had she been waiting in town (her journey was over), that is when she was there, however late the world is looked at
    there = w.get('arrived') or now
    late = int((max(_start(job, d), min(there, now)) - _start(job, d)) // 60)
    if late <= GRACE_MINUTES:
        return pay
    iso = d.date().isoformat()
    how = rang(w, iso)
    docked = min(pay, math.ceil(pay * late / minutes) * (1 if how else 2))
    total = _strike(w, job, d.date(), POINTS_CALLED if how == 'ahead' else POINTS_SILENT)
    w['late'] = {'day': iso, 'job': job, 'minutes': late, 'rang': how, 'docked': docked, 'points': total}
    return pay - docked


def no_show(w, day):
    """A shift day that went by with no shift and no sick call (world._judge). Costs points; never the job by itself."""
    iso = day.isoformat()
    if not w.get('job') or iso < w.get('strict_from', '9999'):
        return
    job, how = w['job'], rang(w, iso)
    total = _strike(w, job, day, POINTS_CALLED if how else POINTS_SILENT, sack=False)
    w['late'] = {'day': iso, 'job': job, 'minutes': None, 'rang': how, 'docked': 0, 'points': total}


def late_words(late):
    did = 'You did not turn up for your shift at the %s' % late['job'] if late['minutes'] is None else \
        'You were %d minutes late for your shift at the %s' % (late['minutes'], late['job'])
    call = {'ahead': 'You did ring ahead', 'late': 'You only rang after you should have been there', '': 'You did not ring'}[late['rang']]
    cost = ' %d buttons were docked from your pay and' % late['docked'] if late['docked'] else ''
    return '%s. %s. Your boss is cross:%s %s. A gold star goes too, if you had one.' % (did, call, cost, standing(late['points']))


# ---- the alarm clock

def set_alarm(w, now, at, tz=None):
    """at = 'HH:MM' (it then rings every day) or 'off'. -> what she is told. ValueError with a plain reason."""
    want = str(at or '').strip().lower()
    if want == 'off':
        w.pop('alarm', None)
        return 'Your alarm is off. If you oversleep now, that is on you.'
    if not want:
        a = w.get('alarm')
        return 'Your alarm is set for %s every day.' % a['at'] if a else "Your alarm is not set (clara_world alarm at='07:30')."
    try:
        hour, minute = (int(x) for x in want.split(':'))
        total = hour * 60 + minute
        if not (0 <= minute < 60 and ALARM_FROM <= total <= ALARM_LAST):
            raise ValueError
    except ValueError:
        raise ValueError("say at = a time from %s to %s, like '07:30', or 'off'" % (_hm(ALARM_FROM), _hm(ALARM_LAST))) from None
    w['alarm'] = {'at': _hm(total), 'set': int(now)}
    out = 'Alarm set for %s, every day until you turn it off. When it rings and you are in bed at home, you get up.' % _hm(total)
    job = w.get('job')
    if job in workrules.JOBS:
        latest = workrules.JOBS[job]['start'] * 60 - routine.minutes(routine.MORNING) - SLOW_MINUTES
        if total > latest:
            out += ' Careful: to be at the %s on time you need to be up by %s.' % (job, _hm(latest))
    return out


def ring(w, now, tz=None):
    """The alarm, by the clock: the first time it comes round after she is in bed (and after she set it) gets her up."""
    a, r = w.get('alarm'), w.get('routine')
    if not a or not r or r['to'] != 'bed' or w.get('place') != 'home' or w.get('trip') or w.get('holiday'):
        return
    after = local(max(routine.ends(r), a['set']), tz)
    hour, minute = (int(x) for x in a['at'].split(':'))
    at = after.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if at <= after:
        at += datetime.timedelta(days=1)
    if now >= at.timestamp():
        w['routine'] = {'to': 'day', 'at': int(at.timestamp())}


def no_alarm_words(w, now, tz=None):
    """Said when she is turning in, or in bed early, with a shift coming and no alarm."""
    job = w.get('job')
    if job not in workrules.JOBS or w.get('alarm'):
        return ''
    d = local(now, tz)
    day = d.date() + datetime.timedelta(days=1 if d.hour >= 12 else 0)
    if not workrules.works_on(job, day):
        return ''
    return "You work at the %s at %s and your alarm is not set: if you oversleep, that is your own doing (clara_world alarm at='07:30')." % (
        job, workrules.start_words(job))


# ---- today

def _there_by(w, now):
    """The soonest she can be in town, or None when she is away on something longer."""
    if any(w.get(k) for k in ('holiday', 'hike')):
        return None
    trip = w.get('trip')
    if trip:
        return trip['arrives'] + (0 if trip['to'] == 'town' else WAY_MINUTES * 60)
    if w['place'] == 'town':
        return now
    r = w.get('routine')
    name = routine.step(r, now)[0]
    if name == 'bed':
        return now + (routine.minutes(routine.MORNING) + WAY_MINUTES) * 60
    if r and r['to'] == 'day' and name != 'up':
        return routine.ends(r) + WAY_MINUTES * 60
    return now + WAY_MINUTES * 60


def line(w, now, tz=None):
    """What her prompt says about being late: today's, or the one she is heading for. '' when all is well."""
    d = local(now, tz)
    iso, job, late = d.date().isoformat(), w.get('job'), w.get('late')
    if late and late['day'] == iso:
        return 'This matters, do not shrug it off. ' + late_words(late)
    if d.hour >= 18 or d.hour < 5:
        return no_alarm_words(w, now, tz)
    if job not in workrules.JOBS or not workrules.works_on(job, d.date()) or iso in w.get('worked', []) or iso in w.get('sick', []):
        return ''
    start, there = _start(job, d), _there_by(w, now)
    if there is None or now < start - 2 * 3600 or there <= start + GRACE_MINUTES * 60:
        return ''
    if there > start + workrules.LATE_MINUTES * 60:
        head = 'You were due at the %s at %s and it is now too late to work the shift: that is a missed shift.' % (job, workrules.start_words(job))
    else:
        head = 'You are due at the %s at %s and cannot be there before about %s: %d minutes late.' % (
            job, workrules.start_words(job), local(there, tz).strftime('%H:%M'), int((there - start) // 60))
    up = ' Get up now.' if w['place'] == 'home' and routine.step(w.get('routine'), now)[0] == 'bed' else ''
    call = ' You have rung to say sorry; that helps, but it is still your lateness.' if rang(w, iso) else \
        " Ring the %s NOW and say sorry (clara_world call who='%s'); it goes much worse without a call." % (job, job)
    return head + ' Being late is not all right: your boss will be cross, pay is docked and you get a warning.' + call + up


# ---- the shops' telephones

def numbers(places, own=()):
    """{place: number} (numbers from the range kept for stories; none of them is real)."""
    out = {p: '01632 960%03d' % n for n, p in enumerate(places, 1)}
    out.update({p: '01632 960%03d' % n for n, p in enumerate(own, 500) if p not in out})
    return out


def place_called(who, w, places):
    """The place she means by `who`, or None."""
    want = ' '.join(str(who or '').split()).lower()
    want = want[4:] if want.startswith('the ') else want
    if want in ('work', 'boss', 'my boss', 'my work') and w.get('job'):
        return w['job']
    return next((p for p in places if p.lower() == want), None)


def ring_place(w, now, spot, hours, hours_words, tz=None):
    """Ring a shop or workplace. -> what she hears."""
    d = local(now, tz)
    iso, shut = d.date().isoformat(), workrules.closed(spot, d.date()) if spot in workrules.CLOSING else ''
    if spot == w.get('job') and spot in workrules.JOBS:
        if not workrules.works_on(spot, d.date()) or iso in w.get('worked', []):
            return 'Your boss answers: "Hello! You are not due in just now. Nothing to worry about."'
        if iso in w.get('sick', []):
            return 'Your boss answers: "I have you down as off sick. Feel better."'
        start = _start(spot, d)
        how = 'ahead' if now < start else 'late'
        w['rang'] = (w.get('rang', []) + [[iso, how]])[-10:]
        if how == 'ahead':
            return ('Your boss answers. You say sorry, that you may be late. "Thank you for ringing ahead. Get here as soon as you can: '
                    'after %s it still comes out of your pay."' % workrules.clock(workrules.JOBS[spot]['start'] * 60 + GRACE_MINUTES))
        return ('Your boss answers, not pleased. You say sorry. "You should have been here at %s. Ring me BEFORE you are late next time."'
                % workrules.start_words(spot))
    open_now = not hours or (not shut and hours[0] - 60 <= d.hour * 60 + d.minute < hours[1])   # minutes after midnight; staff are in an hour early
    if not open_now:
        return 'An answering machine: "Sorry, we are shut. We are open %s."' % hours_words
    return '"Hello, the %s! We are open %s. How can I help?"' % (spot, hours_words)

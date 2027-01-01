"""Her savings account at the Bramble Bottom bank: pretend buttons kept apart from the ones in her purse. Deposits and
withdrawals are made at the bank. Interest is worked out from the clock whenever her world is looked at: no AI calls, no timer.

Why these numbers: 1% a week, paid on Fridays (before the weekend), and never more than INTEREST_MAX a payday. A shift pays 12 to
18 buttons and a week's work 36 to 72, so 100 saved earns 1 a week and even a fortune earns less than one shift: work still matters.
Parts of a button are carried over, so a small balance earns too.

The saved keys ('savings', 'bank') are optional, so an older version reading the same world ignores them. 'bank' existing is also
what says the opening present has been paid: it is never paid twice, however often the add-on restarts or is updated."""
import datetime

OPENING = 100                      # the one-time present that opens the account
RATE = 1                           # per cent a week
PAYDAY = 4                         # Friday (Monday is 0)
INTEREST_MAX = 10                  # buttons a payday: reached at 1000 saved
KEEP = 20                          # statement lines


def _line(w, day, buttons, why):
    w['bank']['statement'] = (w['bank']['statement'] + [{'on': day.isoformat(), 'buttons': buttons, 'for': why}])[-KEEP:]


def next_payday(day):
    return day + datetime.timedelta(days=(PAYDAY - day.weekday() - 1) % 7 + 1)


def settle(w, today, most):
    """Open the account (once) and pay every Friday's interest due up to `today`. `most` is the most the account can hold."""
    if 'bank' not in w:
        w['savings'] = OPENING
        w['bank'] = {'opened': today.isoformat(), 'paid_to': today.isoformat(), 'carry': 0, 'statement': []}
        _line(w, today, OPENING, 'a present from your person to open the account')
        return
    b = w['bank']
    day = next_payday(datetime.date.fromisoformat(b['paid_to']))
    while day <= today:
        due = min(w['savings'] * RATE + b['carry'], INTEREST_MAX * 100)        # in hundredths of a button
        paid, b['carry'] = min(due // 100, most - w['savings']), due % 100
        if paid:
            w['savings'] += paid
            _line(w, day, paid, 'interest')
        b['paid_to'] = day.isoformat()
        day = next_payday(day)


def move(w, today, amount, into):
    """Move `amount` buttons into the account (into=True) or out of it. -> why not, or '' when done. The caller has checked she is
    at the bank and changes nothing itself."""
    have = w['coins'] if into else w['savings']
    if type(amount) is not int or amount < 1:
        return 'say how many buttons: amount, a whole number from 1'
    if amount > have:
        return 'you only have %d buttons %s' % (have, 'on you' if into else 'in your savings')
    sign = 1 if into else -1
    w['savings'] += sign * amount
    w['coins'] -= sign * amount
    _line(w, today, sign * amount, 'paid in' if into else 'taken out')
    return ''

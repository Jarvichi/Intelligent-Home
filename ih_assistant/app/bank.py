"""Her two accounts at the Bramble Bottom bank, in pretend buttons.

Money is in three places: her purse (w['coins']: wages arrive there), her current account (w['current']: the debit card spends
from it) and her savings (w['savings']: earns interest). Cash is paid in and taken out at the bank counter only. Moving money
between the accounts, and seeing balances and statements, needs the bank or online banking: a laptop at home or a smartphone
anywhere (world.online). A purchase takes the card if the account covers it, else cash, else both: she is never refused while
she has enough altogether. Interest is worked out from the clock whenever her world is looked at: no AI calls, no timer.

Why these numbers: 1% a week, paid on Fridays (before the weekend), and never more than INTEREST_MAX a payday. A shift pays 12 to
18 buttons and a week's work 36 to 72, so 100 saved earns 1 a week and even a fortune earns less than one shift: work still matters.
Parts of a button are carried over, so a small balance earns too.

The saved keys ('savings', 'bank', 'current', 'card') are optional, so an older version reading the same world ignores them.
'bank' existing is also what says the opening present has been paid, and 'card' that the card has come: neither happens twice,
however often the add-on restarts or is updated. Nothing is lost when the card comes: what she had in her purse (if she had been
playing) is moved to the current account, button for button. (An older version after a rollback does not see that money; it is
still saved and is back with this one.)"""
import datetime

OPENING = 100                      # the one-time present that opens the account
RATE = 1                           # per cent a week
PAYDAY = 4                         # Friday (Monday is 0)
INTEREST_MAX = 10                  # buttons a payday: reached at 1000 saved
KEEP = 20                          # statement lines
ACCOUNTS = {'current': 'current account', 'savings': 'savings'}


def _line(w, day, buttons, why):
    w['bank']['statement'] = (w['bank']['statement'] + [{'on': day.isoformat(), 'buttons': buttons, 'for': why}])[-KEEP:]


def next_payday(day):
    return day + datetime.timedelta(days=(PAYDAY - day.weekday() - 1) % 7 + 1)


def settle(w, today, most):
    """Open the savings account and send the card (each once), and pay every Friday's interest due up to `today`.
    `most` is the most an account can hold."""
    played = 'bank' in w or bool(w.get('ledger'))
    if 'bank' not in w:
        w['savings'] = OPENING
        w['bank'] = {'opened': today.isoformat(), 'paid_to': today.isoformat(), 'carry': 0, 'statement': []}
        _line(w, today, OPENING, 'a present from your person to open the account')
    if 'card' not in w:
        w['card'] = {'opened': today.isoformat(), 'statement': []}
        w['current'] = 0
        if played and w['coins']:
            n = min(w['coins'], most)
            w['current'], w['coins'] = n, w['coins'] - n
            card_line(w, today, n, 'moved from your purse when your card came')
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


def card_line(w, day, buttons, why):
    """A line of the current account's statement (day: a date)."""
    card = w.get('card')
    if card is not None:
        card['statement'] = (card['statement'] + [{'on': day.isoformat(), 'buttons': buttons, 'for': why}])[-KEEP:]


def funds(w):
    """All she can pay with: purse and card."""
    return w['coins'] + w.get('current', 0)


def pay(w, day, n, why):
    """Take n buttons for a purchase (the caller has checked funds). -> how much of it went on the card."""
    have = w.get('current', 0)
    card = n if have >= n else 0 if w['coins'] >= n else have
    if card:
        w['current'] = have - card
        card_line(w, day, -card, why)
    w['coins'] -= n - card
    return card


def move(w, today, amount, into, account='savings'):
    """At the counter: pay `amount` from her purse into an account (into=True) or take it out. -> why not, or '' when done."""
    if account not in ACCOUNTS:
        return 'account is current or savings'
    have = w['coins'] if into else w.get(account, 0)
    if type(amount) is not int or amount < 1:
        return 'say how many buttons: amount, a whole number from 1'
    if amount > have:
        return 'you only have %d buttons %s' % (have, 'on you' if into else 'in your %s' % ACCOUNTS[account])
    sign = 1 if into else -1
    w[account] = w.get(account, 0) + sign * amount
    w['coins'] -= sign * amount
    (_line if account == 'savings' else card_line)(w, today, sign * amount, 'paid in' if into else 'taken out')
    return ''


def transfer(w, today, amount, to):
    """Between her accounts: `amount` into `to` ('current' or 'savings') from the other. -> why not, or ''."""
    if to not in ACCOUNTS:
        return 'say where it goes: account = current or savings'
    source = 'current' if to == 'savings' else 'savings'
    if type(amount) is not int or amount < 1:
        return 'say how many buttons: amount, a whole number from 1'
    if amount > w.get(source, 0):
        return 'you only have %d buttons in your %s' % (w.get(source, 0), ACCOUNTS[source])
    w[to] = w.get(to, 0) + amount
    w[source] -= amount
    for name, n, why in ((to, amount, 'from your %s' % ACCOUNTS[source]), (source, -amount, 'to your %s' % ACCOUNTS[to])):
        (_line if name == 'savings' else card_line)(w, today, n, why)
    return ''

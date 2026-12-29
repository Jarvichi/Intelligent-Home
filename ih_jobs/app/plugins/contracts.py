"""contracts: hourly sensor of contracts, leases and loans plus the daily reminder check (port of the host script contracts/contracts.py).
Private data: the rows and the sent log live in the add-on data folder (<data>/contracts/contracts.json and sent.json, mode 600), never in a shared folder.
Rules are the host script's, unchanged: kind 'car lease' reminds [6, 3] months before the end, any other kind [1] (or the row's remind_months);
lease maths (monthly_payment, balance_snapshot, payment_day, estimated payments, settlement_quote) is copied as is.
Sensor (twin sensor.contracts_ih; swap to sensor.contracts): state = number of contracts, attributes rows, md (a markdown progress table), unit contracts.
Reminders: from 08:00 local, once each (key '<id>:<months>' in sent.json), one message per person in `who` through the IH assistant route
  POST <assistant_url>/persona/<key>/reply {text}   (bearer option assistant_token). A name in `who` is sent as the persona of the same name unless persona_map renames it.
Settings (JSON in plugins[].settings), defaults in brackets:
  publish_entity  (sensor.contracts_ih; empty = do not publish), remind (false: leave reminders to the old host script until the swap; true: send them),
  remind_from_hour (8), persona_map ({} = none; {"person": "persona"} sends that person's reminders through another persona), minutes (60)
Seeding: copy the old contracts.json into <data>/contracts/contracts.json (and sent.json, so nothing is sent twice) before the swap.
Dry: computes and logs counts only; publishes and sends nothing; sent.json is not changed."""
from logfail import fail
import calendar
import datetime as dt
from decimal import Decimal, ROUND_CEILING

NAME = 'contracts'
SCHEDULE = {'kind': 'every', 'minutes': 60}
DEFAULTS = {'publish_entity': 'sensor.contracts_ih', 'remind': False, 'remind_from_hour': 8, 'persona_map': {}, 'minutes': 60}


def D(s):
    return dt.date.fromisoformat(s)


def addm(d, m):
    y, mo = divmod(d.year * 12 + d.month - 1 - m, 12)
    mo += 1
    return dt.date(y, mo, min(d.day, calendar.monthrange(y, mo)[1]))


def lease_financials(c, today):
    monthly = c.get('monthly_payment')
    if monthly is None:
        return {}
    payment = Decimal(str(monthly))
    if payment <= 0:
        raise ValueError('monthly_payment must be positive')
    result = {'monthly_payment': float(payment)}
    snapshot = c.get('balance_snapshot')
    if snapshot:
        anchor = D(snapshot['as_of'])
        initial = Decimal(str(snapshot['amount']))
        day = c['payment_day']
        if not 1 <= day <= 31 or initial < 0:
            raise ValueError('invalid payment day or balance')
        elapsed = 0
        month = anchor.replace(day=1)
        while month <= today:
            due = month.replace(day=min(day, calendar.monthrange(month.year, month.month)[1]))
            if anchor < due <= today:
                elapsed += 1
            month = (month.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        balance = max(Decimal('0'), initial - payment * elapsed)
        result.update(balance_as_of=anchor.isoformat(), balance_snapshot=float(initial),
                      projected_balance=float(balance),
                      remaining_payments=int((balance / payment).to_integral_value(rounding=ROUND_CEILING)))
    else:
        end = D(c['end'])
        months = max(0, (end.year - today.year) * 12 + end.month - today.month + 1)
        result.update(estimated_payments=months, estimated_scheduled_total=float(payment * months))
    if c.get('settlement_quote'):
        result['settlement_quote'] = c['settlement_quote']
    return result


def load(rows, today):
    out = []
    for c in rows:
        s, e = D(c['start']), D(c['end'])
        tot = (e - s).days
        el = (today - s).days
        rem = c.get('remind_months') or ([6, 3] if c['kind'] == 'car lease' else [1])
        out.append(dict(c, **lease_financials(c, today), days_total=tot, days_left=(e - today).days,
                        percent=max(0, min(100, round(100 * el / tot))) if tot else 100,
                        reminders=[addm(e, m).isoformat() for m in rem], months=rem))
    return sorted(out, key=lambda c: c['end'])


def md(rows):
    t = ['| Contract | Start | End | Progress | Left |', '|---|---|---|---|---|']
    for c in rows:
        n = c['percent'] // 10
        t.append("| %s | %s | %s | %s%s %s%% | %s d |" % (c['name'], c['start'], c['end'], '█' * n, '░' * (10 - n), c['percent'], c['days_left']))
    return '\n'.join(t)


def due_reminders(rows, sent, today):
    """-> [(key, text, who)] not yet sent and due today (from the reminder date until the end date)."""
    iso = today.isoformat()
    out = []
    for c in rows:
        for m, d in zip(c['months'], c['reminders']):
            key = '%s:%s' % (c['id'], m)
            if d <= iso <= c['end'] and key not in sent:
                kind = 'time to organise a new car' if c['kind'] == 'car lease' else 'check renewal or switch'
                out.append((key, 'Contract reminder: %s ends %s (%d month%s to go) - %s.' % (c['name'], c['end'], m, 's' if m > 1 else '', kind), list(c['who'])))
    return out


def send(ctx, who, text, persona_map=None):
    """One message through the IH assistant route. -> True when accepted (HTTP 200)."""
    url, token = ctx.option('assistant_url').strip() or 'http://172.30.32.1:8830', ctx.option('assistant_token').strip()
    if not token:
        return False
    key = (persona_map or {}).get(who, who)
    try:
        return ctx.http.post_json('%s/persona/%s/reply' % (url.rstrip('/'), key), {'text': text}, headers={'Authorization': 'Bearer ' + token}) == 200
    except Exception as e:
        fail(ctx.log, 'reminder send', e)
        return False


def published_keep(settings):
    """For pluginhost.drop_switched_off: with publish_entity empty, no saved sensor value of this plugin is posted again."""
    return None if settings.get('publish_entity') else set()


def run(ctx):
    s = ctx.settings
    rows_in = ctx.state.load('contracts', default=[])
    if not isinstance(rows_in, list) or not rows_in:
        ctx.log('no contracts.json in the data folder (copy the old file in), skipped')
        return False
    today = ctx.now.date()
    rows = load(rows_in, today)
    sent = ctx.state.load('sent')
    due = due_reminders(rows, sent, today) if s['remind'] and ctx.now.hour >= int(s['remind_from_hour']) else []
    if ctx.dry:
        ctx.log('[DRY] contracts: %d rows, %d reminders due (none sent); would publish %s' % (len(rows), len(due), s['publish_entity'] or '(off)'))
        return True
    for key, text, who in due:
        ok = True
        for w in who:
            ok = send(ctx, w, text, s['persona_map']) and ok
        if ok:
            sent[key] = today.isoformat()
        ctx.log('reminder %s %s' % (key, 'sent' if ok else 'FAILED'))
    if due:
        ctx.state.save('sent', sent)
    ctx.log('contracts: %d rows' % len(rows))
    if s['publish_entity']:
        ctx.publish(s['publish_entity'], str(len(rows)), {'rows': rows, 'md': md(rows), 'unit_of_measurement': 'contracts',
                                                        'icon': 'mdi:file-document-clock', 'friendly_name': 'Contracts'})
    return True


def http_data(folder, settings, now, rest, query):
    """GET /plugin/contracts (0.56.0) -> (code, obj): the rows and markdown table the sensor carries, computed for today from <data>/contracts/contracts.json.
    {"count": n, "rows": [...], "md": "..."}. Read-only: nothing is written and nothing is sent."""
    if rest:
        return 404, {'ok': False, 'why': 'not found'}
    import json
    import os
    try:
        with open(os.path.join(folder, 'contracts.json')) as f:
            rows_in = json.load(f)
    except (OSError, ValueError):
        rows_in = None
    if not isinstance(rows_in, list) or not rows_in:
        return 404, {'ok': False, 'why': 'no contracts'}
    try:
        rows = load(rows_in, now.date())
    except (KeyError, ValueError, TypeError):
        return 500, {'ok': False, 'why': 'contracts file is not valid'}
    return 200, {'count': len(rows), 'rows': rows, 'md': md(rows)}

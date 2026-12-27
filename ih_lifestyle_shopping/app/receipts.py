"""Receipt apply: tick open items by uid, build the summary, write the shop log, post the ledger.

Reading the photos stays on the host (receipt_check.sh); it sends the result.json here.
"""
import datetime
import json
import os
import urllib.request

CATEGORY_NOTE = 'Category totals are net of savings (read from the receipt photo by Claude).'


class ReceiptError(ValueError):
    pass


def tick(entries, names):
    """Match each name to one OPEN entry by uid. Returns (ticked names, uids). A completed twin never matches."""
    pool, done, uids = list(entries), [], []
    for name in names:
        hit = next((e for e in pool if e[1] == name and e[0]), None)
        if hit:
            pool.remove(hit)
            done.append(name)
            uids.append(hit[0])
    return done, uids


def summary(res, ticked, left):
    out = [f"🧾 **{res.get('shop') or 'Receipt'}**, {res.get('date') or '?'}: **£{float(res.get('total') or 0):.2f}** for {res.get('lines') or '?'} items"
           + (f", £{float(res['savings']):.2f} saved" if res.get('savings') else '')]
    out.append(('**Ticked off:** ' + ', '.join(ticked)) if ticked else 'Nothing on the list matched the receipt.')
    out.append(('**Still on the list:** ' + ', '.join(left)) if left else 'The shopping list is now empty.')
    out += ['• ' + str(n) for n in (res.get('notes') or [])[:4]]
    return '\n'.join(out)


def shop_log_text(res, text):
    """New shop-log text with this receipt added above '## Earlier', or None when nothing should change."""
    groups = res.get('groups') or {}
    if not groups or not res.get('total') or '## Earlier' not in text:
        return None
    try:
        day = datetime.date.fromisoformat(str(res.get('date')))
    except ValueError:
        day = datetime.date.today()
    head = f"## {day.strftime('%a')} {day.day} {day.strftime('%b %Y')}: total {float(res['total']):.2f}"
    if head in text:
        return None
    lines = [head + (f", {res['lines']} items" if res.get('lines') else '') + (f" ({res['shop']})" if res.get('shop') else '')]
    for k, v in sorted(groups.items(), key=lambda kv: -float(kv[1])):
        lines.append(f'- {k} {float(v):.2f}')
    lines.append(CATEGORY_NOTE)
    return text.replace('## Earlier', '\n'.join(lines) + '\n\n## Earlier', 1)


def ledger_body(res):
    """The body for ih_lifestyle_groceries /receipts, or None when the receipt has no lines."""
    lines = res.get('ledger') or []
    if not lines:
        return None
    return {'shop': res.get('shop') or 'Shop', 'bought_on': res.get('date') or datetime.date.today().isoformat(),
            'total': res.get('total'), 'savings': res.get('savings') or 0, 'source': 'photo', 'lines': lines}


class Ledger:
    """Posts to the groceries add-on (the ledger owner). No url or token = skipped."""
    def __init__(self, url, token, opener=urllib.request.urlopen, resolve=None):
        self.url, self.token, self.opener = (url or '').rstrip('/'), token or '', opener
        self.resolve = resolve   # -> (url, token) to use for this post

    def post(self, body):
        url, token = self.resolve() if self.resolve else (self.url, self.token)
        url = (url or '').rstrip('/')
        if not url or not token:
            return 'skipped'
        req = urllib.request.Request(url + '/receipts', data=json.dumps(body).encode(), method='POST',
                                     headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        with self.opener(req, timeout=20) as r:
            r.read()
        return 'posted'


class Receipts:
    def __init__(self, shopping, ledger, shop_log_path=''):
        self.shopping, self.ledger, self.shop_log_path = shopping, ledger, shop_log_path

    def apply(self, res, dry=False):
        if not isinstance(res, dict) or not isinstance(res.get('tick', []), list):
            raise ReceiptError('result.json is not usable')
        names = [n for n in (res.get('tick') or []) if isinstance(n, str)]
        entries = [(i.get('uid'), i['summary']) for i in self.shopping.items()['open']]
        have = [s for _, s in entries]
        ticked, uids = tick(entries, names)
        left = list(have)
        for x in ticked:
            left.remove(x)
        out = {'ticked': ticked, 'left': left, 'summary': summary(res, ticked, left), 'dry': dry,
               'ledger': 'dry', 'shop_log': 'dry'}
        if dry:
            return out
        for uid in uids:
            self.shopping.set_completed(uid, True)
        out['ledger'] = self._ledger(res)
        out['shop_log'] = self._log(res)
        return out

    def _ledger(self, res):
        body = ledger_body(res)
        if body is None:
            return 'skipped'
        try:
            return self.ledger.post(body)
        except Exception as e:
            return 'failed: ' + type(e).__name__

    def _log(self, res):
        if not self.shop_log_path:
            return 'skipped'
        try:
            with open(self.shop_log_path) as f:
                new = shop_log_text(res, f.read())
            if new is None:
                return 'skipped'
            tmp = self.shop_log_path + '.tmp'
            with open(tmp, 'w') as f:
                f.write(new)
            os.replace(tmp, self.shop_log_path)
            return 'written'
        except Exception as e:
            return 'failed: ' + type(e).__name__

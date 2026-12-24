"""Fact check for the assistants (task 634): ask ih_ai_layer `current_facts` about PUBLIC facts and news only.

The search query is a short cleaned question. Anything that looks private (names of the household, emails, addresses, long numbers,
IP/MAC, entity ids) is refused here, before anything leaves the add-on. The token is the AI Layer's `assistant_facts` token: it can
send `current_facts` and nothing else. Never raises, never logs the question text.
"""
import json, re, urllib.error, urllib.request

MAX_Q = 120
TIMEOUT_S = 30
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
IPV4 = re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b')
MAC = re.compile(r'\b[0-9a-f]{2}(?:[:-][0-9a-f]{2}){5}\b', re.I)
ENTITY = re.compile(r'\b[a-z_]+\.[a-z0-9_]+_[a-z0-9_]+\b')           # light.kitchen_main, sensor.x_y
LONG_NUM = re.compile(r'\d[\d \-]{6,}\d')                            # phone, card, account, id numbers
POSTCODE = re.compile(r'\b[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}\b', re.I)
STREET = re.compile(r'\b\d+\s+\w+(?:\s\w+)?\s(?:street|st|road|rd|lane|ln|avenue|ave|close|drive|dr|way|court|crescent)\b', re.I)
URL = re.compile(r'https?://', re.I)
MSG = {'private': 'That question looks private, so I did not search for it.',
       'empty': 'There was no question to check.',
       'off': 'Fact checking is not set up, so I cannot check that. Do not present the answer as current.',
       'fail': 'I could not check that just now. Do not present the answer as current.',
       'cap': 'The daily search limit is used up, so I could not check that. Do not present the answer as current.'}


def clean(question, block_words=()):
    """-> (query, reason). reason is '' when the query is fine, else 'empty' or 'private'. Whole words, any case."""
    q = re.sub(r'\s+', ' ', str(question or '')).strip()
    if not q:
        return '', 'empty'
    if URL.search(q) or EMAIL.search(q) or IPV4.search(q) or MAC.search(q) or ENTITY.search(q) or LONG_NUM.search(q) or POSTCODE.search(q) or STREET.search(q):
        return '', 'private'
    low = q.lower()
    for w in block_words:
        w = str(w or '').strip().lower()
        if len(w) >= 2 and re.search(r'(?<!\w)' + re.escape(w) + r'(?!\w)', low):
            return '', 'private'
    return q[:MAX_Q].rstrip(), ''


def host_ok(url, allow):
    """Optional allowlist of domains for source links; empty list = everything allowed."""
    if not allow:
        return True
    m = re.match(r'https?://([^/:?#]+)', str(url or ''), re.I)
    h = m.group(1).lower() if m else ''
    return any(h == d or h.endswith('.' + d) for d in allow)


def filter_sources(text, allow):
    """Drop answer lines that carry a link to a domain outside the allowlist."""
    if not allow:
        return text
    keep = []
    for line in str(text or '').splitlines():
        urls = re.findall(r'https?://[^\s)>\]]+', line)
        if urls and not all(host_ok(u, allow) for u in urls):
            continue
        keep.append(line)
    return '\n'.join(keep).strip()


def check(question, url, token, block_words=(), allow=(), opener=None):
    """-> dict {ok, text, sources_filtered?}. `text` is the answer (with source links) when ok, else a plain sentence for the persona."""
    q, why = clean(question, block_words)
    if why:
        return {'ok': False, 'reason': why, 'text': MSG[why]}
    base = str(url or '').strip().rstrip('/')
    if not (base.startswith('http://') or base.startswith('https://')) or not token:
        return {'ok': False, 'reason': 'off', 'text': MSG['off']}
    req = urllib.request.Request(base + '/request', method='POST', data=json.dumps({'capability': 'current_facts', 'text': q}).encode(),
                                 headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT_S) as r:
            obj = json.loads(r.read(200000) or b'{}')
    except urllib.error.HTTPError as e:
        return {'ok': False, 'reason': 'cap' if e.code == 429 else 'fail', 'text': MSG['cap' if e.code == 429 else 'fail']}
    except Exception:
        return {'ok': False, 'reason': 'fail', 'text': MSG['fail']}
    ans = obj.get('answer') if isinstance(obj, dict) else None
    if not (isinstance(obj, dict) and obj.get('ok') and isinstance(ans, str) and ans.strip()):
        err = str((obj or {}).get('error') or '') if isinstance(obj, dict) else ''
        k = 'cap' if ('cap' in err or 'limit' in err) else 'fail'
        return {'ok': False, 'reason': k, 'text': MSG[k]}
    out = filter_sources(ans, allow)
    return {'ok': True, 'text': out or MSG['fail'], 'filtered': out != ans.strip()}

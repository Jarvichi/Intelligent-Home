"""Persona inbox write (task #619): forward one private note to ih_brain /inbox_add (own narrow token), where the brain inbox sorter files it.
Text is checked here too (length, secret-looking text) and is never logged or returned. Stdlib only."""
import json, re, urllib.error, urllib.request

TEXT_MAX = 4000
DAILY_MAX = 10
TIMEOUT_S = 8
SECRET_RE = re.compile(
    r"(?i)(password|passwd|passcode|pin|secret|token|api[_-]?key|private[_-]?key)\s*(?:is\s*)?[:=]?\s*[\"']?[A-Za-z0-9_\-+/=]{8,}"
    r"|eyJ[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY")


def check_text(body):
    """-> (text, None) or (None, (code, answer))."""
    text = body.get('text')
    if not isinstance(text, str) or not text.strip():
        return None, (400, {'ok': False, 'why': 'text required'})
    text = text.strip()
    if len(text) > TEXT_MAX:
        return None, (413, {'ok': False, 'why': 'text too long (max %d characters)' % TEXT_MAX})
    if SECRET_RE.search(text):
        return None, (400, {'ok': False, 'why': 'refused: this looks like a password, token or key'})
    return text, None


def forward(opts, persona, text, opener=None):
    """POST to ih_brain. -> (code, json). The token is never logged or returned."""
    url, tok = opts.get('brain_url'), opts.get('inbox_add_token')
    if not (url and tok):
        return 503, {'ok': False, 'why': 'the inbox write is not set up yet (brain_url and inbox_add_token)'}
    req = urllib.request.Request('%s/inbox_add' % url, json.dumps({'author': persona, 'text': text}).encode(),
                                 {'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT_S) as r:
            out = json.loads(r.read())
            return 200, {'ok': True, 'filed': True, 'dry': False, 'name': out.get('name'), 'chars': len(text)}
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read()).get('why') or 'refused'
        except ValueError:
            why = 'the brain refused (HTTP %d)' % e.code
        return (e.code if e.code in (400, 413, 429) else 502), {'ok': False, 'why': why}
    except Exception:
        return 502, {'ok': False, 'why': 'the brain did not answer'}

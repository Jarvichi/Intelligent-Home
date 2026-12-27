"""A persona's own new profile picture (task 776): ask ih_ai_layer `POST /image` for one. Never raises, never logs the description.
The description goes to a public picture service, so it is refused here when it looks private (see facts.clean, in main.make_picture)."""
import json, re, urllib.error, urllib.request

SIDE = 512
MAX_DESC = 400
DAILY_MAX = 3               # pictures a persona may have made in one day
TIMEOUT_S = 120             # the layer allows the service 90 s
KEEP = 6                    # made pictures kept per persona
MADE_RE = re.compile(r'^(?:made|character)-(.+)-\d{14}\.(png|jpg)$')   # character- = drawn from its own character (task 861)
WHY = {'busy': 'the picture service is busy (free tier: one picture per 45 seconds): try again in a minute', 'cap': 'the daily limit of the picture service is reached',
       'not_available': 'the picture maker is not set up', 'spend_cap': 'the picture maker may not make paid calls'}


def made_by(name):
    """-> the persona key a made picture belongs to, or '' for any other file."""
    m = MADE_RE.match(str(name or ''))
    return m.group(1) if m else ''


def image_ext(data):
    return 'jpg' if data[:3] == b'\xff\xd8\xff' else 'png' if data[:8] == b'\x89PNG\r\n\x1a\n' else ''


def fetch(url, token, prompt, request_id, max_bytes, opener=None):
    """-> (bytes, '') or (None, why). why: 'dry', 'busy', 'cap', 'not_available', 'spend_cap', 'guard', 'too_big' or 'failed'."""
    body = {'prompt': prompt, 'width': SIDE, 'height': SIDE, 'caller': 'ih_assistant', 'request_id': request_id}
    req = urllib.request.Request(url.rstrip('/') + '/image', data=json.dumps(body).encode(), method='POST',
                                 headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=TIMEOUT_S) as r:
            data = r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        return None, 'busy' if e.code == 429 else 'not_available' if e.code == 404 else 'failed'
    except Exception:
        return None, 'failed'
    if image_ext(data):
        return (None, 'too_big') if len(data) > max_bytes else (data, '')
    try:
        obj = json.loads(data)
        if obj.get('mode') == 'dry' and obj.get('ok'):
            return None, 'dry'
        err = str(obj.get('error') or '')
    except (ValueError, AttributeError):
        return None, 'failed'
    return None, 'guard' if err.startswith('guard_') else err if err in WHY else 'failed'

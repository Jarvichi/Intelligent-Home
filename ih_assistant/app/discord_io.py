"""Minimal Discord REST client for one bot (private messages only). opener / sleep are injectable for tests.
Honours 429 retry_after. Never logs message text or the token."""
import json, time, urllib.error, urllib.parse, urllib.request

API = 'https://discord.com/api/v10'
MAX_RETRY_WAIT = 60.0
MAX_TRIES = 3


class DiscordError(Exception):
    pass


class Discord:
    def __init__(self, token, opener=None, sleep=time.sleep):
        self._h = {'Authorization': 'Bot ' + token, 'User-Agent': 'IntelligentHomeAssistant (local, 1.0)', 'Content-Type': 'application/json'}
        self.opener, self.sleep = opener or urllib.request.urlopen, sleep
        self.rate_waits = 0

    def call(self, method, path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        for attempt in range(MAX_TRIES):
            req = urllib.request.Request(API + path, method=method, headers=self._h, data=body)
            try:
                with self.opener(req, timeout=15) as r:
                    raw = r.read()
                return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < MAX_TRIES - 1:
                    try:
                        wait = float(json.loads(e.read() or b'{}').get('retry_after', 1))
                    except (ValueError, TypeError, AttributeError):
                        wait = 1.0
                    self.rate_waits += 1
                    self.sleep(min(max(wait, 0.0), MAX_RETRY_WAIT))
                    continue
                raise DiscordError('http %d' % e.code)
            except (urllib.error.URLError, OSError) as e:
                raise DiscordError(type(e).__name__)
        raise DiscordError('rate limited')

    def open_dm(self, user_id):
        return str(self.call('POST', '/users/@me/channels', {'recipient_id': user_id})['id'])

    def messages_after(self, channel, after=None, limit=50):
        q = '?limit=%d' % limit + ('&after=%s' % after if after else '')
        return self.call('GET', '/channels/%s/messages%s' % (channel, q)) or []

    def send(self, channel, text, reply_to=None):
        d = {'content': text[:1900]}
        if reply_to:
            d['message_reference'] = {'message_id': reply_to, 'fail_if_not_exists': False}
        r = self.call('POST', '/channels/%s/messages' % channel, d)
        self.last_id = str(r['id']) if r and r.get('id') else None   # 0.13.1: lets the caller watch this message for reactions
        return bool(r and r.get('id'))

    def send_file(self, channel, path, filename='reaction.gif', content_type='image/gif', text=''):
        """0.9.10: post one small file (a GIF, or a picture with a short text). Single try; raises DiscordError on any failure."""
        boundary = 'ihassistant' + str(int(time.time() * 1000))
        with open(path, 'rb') as f:
            blob = f.read()
        payload = json.dumps({'content': text[:1900]} if text else {})
        body = (('--%s\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n%s\r\n' % (boundary, payload)).encode()
                + ('--%s\r\nContent-Disposition: form-data; name="files[0]"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (boundary, filename, content_type)).encode()
                + blob + ('\r\n--%s--\r\n' % boundary).encode())
        h = dict(self._h); h['Content-Type'] = 'multipart/form-data; boundary=' + boundary
        req = urllib.request.Request(API + '/channels/%s/messages' % channel, method='POST', headers=h, data=body)
        try:
            with self.opener(req, timeout=30) as r:
                out = json.loads(r.read() or b'{}')
            self.last_file_id = str(out['id']) if out.get('id') else None   # 0.50.0: so a reaction can be traced to its GIF
            return bool(out.get('id'))
        except urllib.error.HTTPError as e:
            raise DiscordError('http %d' % e.code)
        except (urllib.error.URLError, OSError) as e:
            raise DiscordError(type(e).__name__)

    def react(self, channel, msg_id, emoji):
        self.call('PUT', '/channels/%s/messages/%s/reactions/%s/@me' % (channel, msg_id, urllib.parse.quote(emoji)))

    def typing(self, channel):
        self.call('POST', '/channels/%s/typing' % channel)

    def send_buttons(self, channel, text, buttons):
        """0.33.0: post text with one row of buttons [(label, custom_id), ...] (at most 5; label 80, custom_id 100 chars). -> message id."""
        row = [{'type': 2, 'style': 2, 'label': l[:80], 'custom_id': c[:100]} for l, c in buttons[:5]]
        r = self.call('POST', '/channels/%s/messages' % channel, {'content': text[:1900], 'components': [{'type': 1, 'components': row}]})
        return str(r['id'])

    def answer_click(self, interaction_id, token, text=None, disable=None):
        """0.33.0: answer a button click (must happen within 3 s). text given -> replace the message, buttons removed, with
        text; None -> acknowledge silently (type 6). The callback needs no Authorization header."""
        data = {'type': 7, 'data': {'content': text[:1900], 'components': []}} if text is not None else {'type': 6}
        self.call('POST', '/interactions/%s/%s/callback' % (interaction_id, urllib.parse.quote(token, safe='')), data)

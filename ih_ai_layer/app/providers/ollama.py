"""Ollama running on ANOTHER machine in the house (plain Ollama, not a Home Assistant machine). No key. Off until setting base_url is set.
Only a private address is accepted (home network IP or a .local name), so a typo can never send text to the internet.
Before each answer it asks /api/tags: a host that is off or slow is reported as unavailable quickly, so the layer's cool-down skips it."""
import ipaddress, json, urllib.parse, urllib.request
from .base import Provider, SYSTEM, USER_AGENT


def private_base_url(raw):
    """-> cleaned 'http://host:port' when raw is an http(s) URL whose host is a private/loopback/link-local IP or a *.local name, else ''."""
    try:
        u = urllib.parse.urlsplit(str(raw or '').strip())
        host, port = u.hostname, u.port
    except ValueError:
        return ''
    if u.scheme not in ('http', 'https') or not host or u.username or u.password:
        return ''
    try:
        ip = ipaddress.ip_address(host)
        ok = ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        ok = host.lower().endswith('.local') and len(host) > 6
    if not ok:
        return ''
    h = '[%s]' % host if ':' in host else host
    return '%s://%s%s' % (u.scheme, h, ':%d' % port if port else '')


class Ollama(Provider):
    NAME, LABEL, VERSION = 'ollama', 'Ollama', '0.1.0'
    LOCAL_ONLY = True                 # the prompt stays in the house: the privacy guard is skipped
    DEFAULT_MODEL = 'llama3.2'
    KEY_OPTION = ''
    KEY_REQUIRED = False
    DEFAULT_FREE = True
    PROBE_S = 3          # seconds to wait for /api/tags

    @classmethod
    def extra_opts(cls, s, num):
        raw = str(s.get('base_url') or '').strip()
        return {'base_url': private_base_url(raw), 'url_refused': bool(raw) and not private_base_url(raw)}

    def config_error(self):
        if self.opts['url_refused']:
            return 'Ollama address refused: it must be a home-network IP address or a .local name.'
        return None if self.opts['base_url'] else 'Ollama is not configured (no base_url setting).'

    def configured(self):
        return bool(self.opts['base_url']) or self.opts['url_refused']      # a refused address shows its own message

    def _get(self, path, timeout):
        req = urllib.request.Request(self.opts['base_url'] + path, method='GET', headers={'User-Agent': USER_AGENT})
        with self.opener(req, timeout=timeout) as x:
            return json.loads(x.read(2000000))

    def generate(self, cap, text, timeout):
        """Calls only the configured home host. -> reply text (may be empty). Raises when the host is down or the model is missing."""
        tags = self._get('/api/tags', min(self.PROBE_S, timeout))
        names = [m.get('name') or m.get('model') for m in tags.get('models', []) if isinstance(m, dict)]
        want = self.opts['model']
        if want not in names and (want + ':latest') not in names:
            raise LookupError('model_not_installed')
        body = json.dumps({'model': want, 'stream': False, 'options': {'num_predict': self.opts['max_tokens']},
                           'messages': [{'role': 'system', 'content': SYSTEM[cap]}, {'role': 'user', 'content': text}]}).encode()
        req = urllib.request.Request(self.opts['base_url'] + '/api/chat', data=body, method='POST',
                                     headers={'Content-Type': 'application/json', 'User-Agent': USER_AGENT})
        with self.opener(req, timeout=timeout) as x:
            data = json.loads(x.read(2000000))
        try:
            c = data['message']['content']
            return c.strip() if isinstance(c, str) else ''
        except (KeyError, TypeError, AttributeError):
            return ''

    def status(self):
        s = super().status()
        s.update({'configured': bool(self.opts['base_url']), 'host_set': bool(self.opts['base_url']), 'address_refused': self.opts['url_refused']})
        return s

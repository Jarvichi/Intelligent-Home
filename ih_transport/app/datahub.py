"""Car state from the ih_data hub (GET <data_url>/data/car/<id>, read only, short timeout, bearer data_token = this add-on's entry in ih_data `clients`).
The hub id of a car is its name in lower case, spaces as `_`, other characters dropped (the same rule the hub's `cars` option expects). Anything that goes
wrong (no url or token, hub down, car unknown, bad answer) gives no overlay and the car is built from Home Assistant entities as before. Answers are cached for 30 s."""
import json, re, time, urllib.parse, urllib.request

CACHE_S = 30
MAX_BYTES = 256 * 1024


def hub_id(name):
    return re.sub(r'[^a-z0-9_-]', '', str(name).lower().replace(' ', '_'))[:40]


class Hub:
    def __init__(self, url='', token='', opener=None, clock=time.time):
        self.url, self.token = str(url or '').rstrip('/'), str(token or '')
        self.opener, self.clock, self._cache = opener or urllib.request.urlopen, clock, {}

    @property
    def enabled(self):
        return bool(self.url.startswith(('http://', 'https://')) and self.token)

    def metrics(self, name):
        """{field: {state, unit, updated}} for the car called `name`, or {} when the hub cannot answer."""
        ident = hub_id(name)
        if not self.enabled or not ident:
            return {}
        hit = self._cache.get(ident)
        if hit and self.clock() - hit[0] < CACHE_S:
            return hit[1]
        out = {}
        try:
            request = urllib.request.Request('%s/data/car/%s' % (self.url, ident), headers={'Authorization': 'Bearer ' + self.token})
            with self.opener(request, timeout=4) as r:
                doc = json.loads(r.read(MAX_BYTES))
            raw = (doc.get('data') or {}).get('metrics') if isinstance(doc, dict) and doc.get('ok') else None
            for key, m in (raw or {}).items():
                if isinstance(m, dict) and m.get('value') is not None and not isinstance(m['value'], (dict, list)):
                    out[str(key)] = {'state': str(m['value'])[:150], 'unit': str(m.get('unit') or '')[:20], 'updated': str(m.get('updated') or '')[:40]}
        except (OSError, ValueError, AttributeError):
            out = {}
        self._cache[ident] = (self.clock(), out)
        return out


    def rail(self, station, destination=''):
        """Train departures from the hub (GET <data_url>/data/rail?from=..&to=..): {services, updated_at, stale, cached, notice?} or None when the hub cannot answer
        (not set, down, token rejected, Realtime Trains not configured there, bad answer). The caller then asks Realtime Trains itself. Answers are cached for 30 s."""
        if not self.enabled:
            return None
        key = 'rail:%s:%s' % (station, destination)
        hit = self._cache.get(key)
        if hit and self.clock() - hit[0] < CACHE_S:
            return hit[1]
        out = None
        try:
            query = {'from': station}
            if destination:
                query['to'] = destination
            request = urllib.request.Request('%s/data/rail?%s' % (self.url, urllib.parse.urlencode(query)), headers={'Authorization': 'Bearer ' + self.token})
            with self.opener(request, timeout=20) as r:
                doc = json.loads(r.read(MAX_BYTES * 4))
            data = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
            if isinstance(data, dict) and isinstance(data.get('services'), list):
                out = {'services': [x for x in data['services'] if isinstance(x, dict)][:100], 'updated_at': data.get('updated_at'), 'stale': bool(data.get('stale')), 'cached': False}
                if data.get('notice'):
                    out['notice'] = str(data['notice'])[:200]
        except (OSError, ValueError, AttributeError):
            out = None
        if out is not None:
            self._cache[key] = (self.clock(), out)
        return out

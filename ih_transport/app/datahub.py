"""Car state from the ih_data hub (GET <data_url>/data/car/<id>, read only, short timeout, bearer data_token = this add-on's entry in ih_data `clients`).
The hub id of a car is its name in lower case, spaces as `_`, other characters dropped (the same rule the hub's `cars` option expects). Anything that goes
wrong (no url or token, hub down, car unknown, bad answer) gives no overlay and the car is built from Home Assistant entities as before. Answers are cached for 30 s."""
import json, re, time, urllib.error, urllib.parse, urllib.request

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
        (not set, down, token rejected, Realtime Trains not configured there, bad answer). The caller then reports a clear error. Answers are cached for 30 s."""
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

    def flight(self, callsign):
        """Live position of one flight from the hub (GET <data_url>/data/flights?callsign=..): the hub's `data` dict reduced to known fields, or None when the hub cannot
        answer (not set, down, token rejected, bad answer). A callsign or flight number the hub finds nothing for is still an answer (`found` false). Cached for 30 s."""
        text = re.sub(r'[\s-]+', '', str(callsign or '')).upper()
        if not self.enabled or not re.fullmatch(r'[A-Z0-9]{3,8}', text):
            return None
        key = 'flight:' + text
        hit = self._cache.get(key)
        if hit and self.clock() - hit[0] < CACHE_S:
            return hit[1]
        out = None
        try:
            request = urllib.request.Request('%s/data/flights?%s' % (self.url, urllib.parse.urlencode({'callsign': text})), headers={'Authorization': 'Bearer ' + self.token})
            with self.opener(request, timeout=20) as r:
                doc = json.loads(r.read(MAX_BYTES))
            data = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
            if isinstance(data, dict) and isinstance(data.get('found'), bool):
                out = {k: data.get(k) for k in ('callsign', 'found', 'state', 'airborne', 'lat', 'lon', 'altitude_m', 'speed_kmh', 'heading_deg', 'last_contact', 'origin_country', 'source', 'updated_at') if k in data}
                out['stale'] = bool(data.get('stale'))
                out['notice'] = str(data.get('notice') or '')[:200]
                out['note'] = str(data.get('note') or '')[:400]
                for k in ('callsign', 'state', 'last_contact', 'origin_country', 'source'):
                    if k in out: out[k] = str(out[k] or '')[:40]
        except (OSError, ValueError, AttributeError, TypeError):
            out = None
        self._cache[key] = (self.clock(), out)
        return out

    SCHEDULE_CACHE_S = 600
    SCHEDULE_SIDE = ('scheduled_local', 'scheduled_utc', 'revised_local', 'terminal', 'gate', 'baggage_belt')

    def flight_schedule(self, flight, day):
        """Scheduled times, terminal, gate, status and delay of a flight on a date from the hub (GET <data_url>/data/flight_schedule?flight=..&date=..): the hub's `data` dict reduced to
        known fields, or None when the hub cannot answer (not set, down, token rejected, bad answer). `configured` false = the hub has no schedule key; `found` false = no schedule for that
        date. The hub keeps schedules for hours, so this add-on only asks again after 10 minutes (60 s after a failure)."""
        text = re.sub(r'[\s-]+', '', str(flight or '')).upper()
        if not self.enabled or not re.fullmatch(r'[A-Z0-9]{3,8}', text) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(day or '')):
            return None
        key = 'schedule:%s:%s' % (text, day)
        hit = self._cache.get(key)
        if hit and self.clock() - hit[0] < (self.SCHEDULE_CACHE_S if hit[1] is not None else 60):
            return hit[1]
        out = None
        try:
            request = urllib.request.Request('%s/data/flight_schedule?%s' % (self.url, urllib.parse.urlencode({'flight': text, 'date': day})), headers={'Authorization': 'Bearer ' + self.token})
            with self.opener(request, timeout=20) as r:
                doc = json.loads(r.read(MAX_BYTES))
            data = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
            if isinstance(data, dict) and isinstance(data.get('found'), bool):
                clip = lambda v, n: str(v)[:n] if isinstance(v, (str, int, float)) and not isinstance(v, bool) else None
                out = {'flight': text, 'date': day, 'configured': data.get('configured') is not False, 'found': data['found'], 'stale': bool(data.get('stale')),
                       'cached': bool(data.get('cached')), 'source': clip(data.get('source'), 20), 'updated_at': data.get('updated_at') if isinstance(data.get('updated_at'), (int, float)) else None,
                       'notice': str(data.get('notice') or '')[:300], 'note': str(data.get('note') or '')[:300]}
                if data['found']:
                    out.update(airline=clip(data.get('airline'), 60), status=clip(data.get('status'), 30), status_text=clip(data.get('status_text'), 40), aircraft=clip(data.get('aircraft'), 60),
                               delay_minutes=data.get('delay_minutes') if isinstance(data.get('delay_minutes'), int) and not isinstance(data.get('delay_minutes'), bool) else None)
                    for side in ('departure', 'arrival'):
                        d = data.get(side) if isinstance(data.get(side), dict) else {}
                        ap = d.get('airport') if isinstance(d.get('airport'), dict) else {}
                        out[side] = {'airport': {k: clip(ap.get(k), 80) for k in ('iata', 'name', 'city', 'timezone')}, **{k: clip(d.get(k), 40) for k in self.SCHEDULE_SIDE}}
        except (OSError, ValueError, AttributeError, TypeError):
            out = None
        self._cache[key] = (self.clock(), out)
        return out

    def bus(self, route, stop='', direction='', limit=10):
        """Live buses on a line from the hub (GET <data_url>/data/bus?route=..&stop=..&direction=..&limit=..): the hub's `data` dict (route, stop, buses, live, window_open, updated_at, notice?)
        or None when the hub cannot answer (not set, down, token rejected, bods_api_key not set there, stop not one of its bus_stops, bad answer). A stop the hub does not know is
        asked again without the stop, so the buses still show (without distances). Answers are cached for 30 s."""
        if not self.enabled or not re.fullmatch(r'[A-Za-z0-9]{1,12}', str(route or '')):
            return None
        for use_stop in ((stop, '') if stop else ('',)):
            key = 'bus:%s:%s:%s:%s' % (route, use_stop, direction, limit)
            hit = self._cache.get(key)
            if hit and self.clock() - hit[0] < CACHE_S:
                if hit[1] is not None:
                    return hit[1]
                continue
            out = None
            try:
                query = {'route': route, 'limit': int(limit)}
                if use_stop:
                    query['stop'] = use_stop
                if direction in ('inbound', 'outbound'):
                    query['direction'] = direction
                request = urllib.request.Request('%s/data/bus?%s' % (self.url, urllib.parse.urlencode(query)), headers={'Authorization': 'Bearer ' + self.token})
                with self.opener(request, timeout=20) as r:
                    doc = json.loads(r.read(MAX_BYTES * 4))
                data = doc.get('data') if isinstance(doc, dict) and doc.get('ok') else None
                if isinstance(data, dict) and isinstance(data.get('buses'), list):
                    out = {'route': str(data.get('route') or route)[:12], 'stop': use_stop, 'live': bool(data.get('live')), 'window_open': bool(data.get('window_open')),
                           'updated_at': data.get('updated_at'), 'notice': str(data.get('notice') or '')[:200],
                           'buses': [{k: b.get(k) for k in ('vehicle', 'direction', 'origin', 'destination', 'age_min', 'stale', 'eta_min', 'eta_method', 'distance_km', 'deck') if k in b}
                                     for b in data['buses'] if isinstance(b, dict)][:20]}
            except (OSError, ValueError, AttributeError, TypeError):
                out = None
            self._cache[key] = (self.clock(), out)
            if out is not None:
                return out
        return None

    def _windows_request(self, method, body=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {'Authorization': 'Bearer ' + self.token}
        if data is not None:
            headers['Content-Type'] = 'application/json'
        return urllib.request.Request('%s/data/bus/windows' % self.url, data=data, headers=headers, method=method)

    def windows_get(self):
        """The hub's bus window lines: ({'windows': [...], 'source': 'stored'|'option'}, '') or (None, reason) when it cannot answer."""
        if not self.enabled:
            return None, 'The ih_data hub is not set (data_url and data_token in the Transport settings).'
        try:
            with self.opener(self._windows_request('GET'), timeout=8) as r:
                doc = json.loads(r.read(MAX_BYTES))
        except urllib.error.HTTPError as e:
            return None, 'The ih_data hub refused this add-on (403): add it to the hub clients.' if e.code == 403 else 'The ih_data hub answered with an error (%s).' % e.code
        except (OSError, ValueError):
            return None, 'The ih_data hub is not answering.'
        if not isinstance(doc, dict) or not isinstance(doc.get('windows'), list):
            return None, 'The ih_data hub gave an answer this add-on does not understand (update ih_data?).'
        return {'windows': [str(x) for x in doc['windows']][:200], 'source': str(doc.get('source') or '')}, ''

    def windows_put(self, lines):
        """Replace the hub's list. Returns the lines the hub now holds; raises buswindows.Invalid (HubRefused with `bad` lines for a 400) when it did not accept them."""
        import buswindows
        if not self.enabled:
            raise buswindows.Invalid('The ih_data hub is not set (data_url and data_token in the Transport settings), so bus windows cannot be saved.')
        try:
            with self.opener(self._windows_request('PUT', {'windows': list(lines)}), timeout=8) as r:
                doc = json.loads(r.read(MAX_BYTES))
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise buswindows.Invalid('The ih_data hub refused this add-on (403): add it to the hub clients.')
            try:
                doc = json.loads(e.read(MAX_BYTES))
            except (OSError, ValueError, AttributeError):
                doc = {}
            if e.code == 400 and isinstance(doc, dict):
                bad = [str(x) for x in (doc.get('bad') or []) if isinstance(x, (str, int))][:20] if isinstance(doc.get('bad'), list) else []
                raise buswindows.HubRefused('The ih_data hub rejected the list: %s' % str(doc.get('error') or 'bad lines')[:200], bad)
            raise buswindows.Invalid('The ih_data hub answered with an error (%s).' % e.code)
        except (OSError, ValueError):
            raise buswindows.Invalid('The ih_data hub is not answering. Nothing was saved.')
        if not isinstance(doc, dict) or not doc.get('ok'):
            raise buswindows.HubRefused('The ih_data hub rejected the list: %s' % str((doc or {}).get('error') or 'not accepted')[:200] if isinstance(doc, dict) else 'not accepted')
        return [str(x) for x in (doc.get('windows') or [])]

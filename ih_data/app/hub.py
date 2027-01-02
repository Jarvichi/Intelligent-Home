"""The Data hub: one read-only interface for house data. Clients (assistants, jobs, displays, the AI layer) each hold their own bearer token.

GET /data                 -> list of topics
GET /data/<topic>?...     -> {topic, ok, data, fetched_at, age_s, cached, stale} (JSON) or ?format=text for a plain-text block when the topic has one
A provider may declare a poll policy: window(client, params, now) -> {open, next_open}; outside the window it answers from its own cache and makes no outside call (bus).
Answers are cached a short time per (topic, params); when a provider fails the last good answer is served flagged stale for up to STALE_KEEP_S.
The last good answer and per-client request counts live in /data/ih.db; tokens are options and never stored or logged.
"""
import hmac, json, os, re, time

import health
from ihlib import log as ihlog
from sources import SOURCES, ready
from providers import apple_music_playlists, apple_music_search, property_search, property_zoopla, bus, car, costs, fires, flight_schedule, flights, games, lookup, news, octopus, parcels, places, playing, rail, route, sensors, showtimes, streaming, weather, metoffice, bus_times

PROVIDERS = {apple_music_playlists.TOPIC: apple_music_playlists, parcels.TOPIC: parcels, costs.TOPIC: costs, weather.TOPIC: weather, rail.TOPIC: rail, bus.TOPIC: bus, car.TOPIC: car, fires.TOPIC: fires, flights.TOPIC: flights, flight_schedule.TOPIC: flight_schedule, news.TOPIC: news, showtimes.TOPIC: showtimes, places.TOPIC: places, route.TOPIC: route, lookup.TOPIC: lookup, games.TOPIC: games, streaming.TOPIC: streaming, apple_music_search.TOPIC: apple_music_search, property_search.TOPIC: property_search, playing.TOPIC: playing, octopus.TOPIC: octopus, sensors.TOPIC: sensors, bus_times.TOPIC: bus_times}
PARAMS = ('added_days', 'all', 'area', 'callsign', 'cinema', 'country', 'date', 'days', 'direction', 'film', 'flight', 'from', 'limit', 'max_price', 'min_beds', 'min_price', 'name', 'player', 'q', 'radius', 'room', 'route', 'source', 'station', 'stop', 'title', 'to', 'topic', 'when')
CACHE_S = 30
STALE_KEEP_S = 6 * 3600
MIGRATIONS = [
    (1, 'CREATE TABLE last_good(key TEXT PRIMARY KEY, at REAL NOT NULL, body TEXT NOT NULL)'),
    (2, 'CREATE TABLE usage(client TEXT NOT NULL, topic TEXT NOT NULL, day TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, last REAL, PRIMARY KEY(client, topic, day))'),
    (3, costs.MIGRATION),
    (4, health.MIGRATION),
    (5, 'CREATE TABLE bus_windows_store(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, at REAL NOT NULL)'),
]


def parse_clients(raw):
    """option list of 'name:token' -> {token: name}. Bad lines and short tokens (< 16 chars) are ignored."""
    out = {}
    for line in raw or []:
        name, _, tok = str(line).partition(':')
        name, tok = name.strip().lower(), tok.strip()
        if name and len(tok) >= 16:
            out[tok] = name
    return out


def parse_client_topics(raw):
    """option list of 'client:topic,topic' (or 'client:*') -> {client: set of topics}. A client with a line may ask ONLY those topics;
    a client without a line keeps the old behaviour (every topic, except costs and games which have their own lists). Bad lines are ignored."""
    out = {}
    for line in raw or []:
        name, _, rest = str(line).partition(':')
        name = name.strip().lower()
        topics = {t.strip().lower() for t in rest.split(',') if re.fullmatch(r'[a-z0-9_-]{1,32}|\*', t.strip().lower())}
        if name and topics:
            out.setdefault(name, set()).update(topics)
    return out


class Hub:
    def __init__(self, db, ha, opts, clock=time.time, log=lambda *a: None, rail_db=None, rail_opener=None, bus_opener=None, news_opener=None, showtimes_opener=None, showtimes_cache=None, places_opener=None, places_cache=None, places_sleep=time.sleep, fires_opener=None, flights_opener=None, flight_schedule_opener=None, lookup_opener=None, lookup_cache=None, games_opener=None, games_psn=None, metoffice_opener=None, metoffice_path=None, streaming_opener=None, streaming_cache=None, apple_music_opener=None, apple_music_cache=None, apple_playlists_opener=None, property_opener=None, property_cache=None, bus_times_path=None, bus_times_opener=None):
        self.db, self.ha, self.clock, self.log = db, ha, clock, log
        self.opts = opts
        self.clients = parse_clients(opts.get('clients'))
        self.client_topics = parse_client_topics(opts.get('client_topics'))
        self.entity = str(opts.get('weather_entity') or weather.DEFAULT_ENTITY).strip()
        self.mo = metoffice.MetOffice(opts, clock=clock, opener=metoffice_opener, state_path=metoffice_path, log=log)
        self.cars = car.parse_cars(opts.get('cars'))
        self.car_basic = car.parse_basic_clients(opts.get('car_basic_clients'))     # these clients see only car.BASIC_FIELDS
        self.costs = costs.Costs(db, opts, clock=clock)
        self.parcels = parcels.Parcels(opts)
        self.sensors = sensors.Sensors(opts)
        self.fires = fires.Fires(opts, clock=clock, opener=fires_opener)
        self.flights = flights.Flights(opts, clock=clock, opener=flights_opener)
        self.flight_schedule = flight_schedule.FlightSchedule(opts, clock=clock, opener=flight_schedule_opener)
        self.streaming = streaming.Streaming(opts, clock=clock, opener=streaming_opener, cache_path=streaming_cache)
        self.apple_music = apple_music_search.AppleMusic(opts, clock=clock, opener=apple_music_opener, cache_path=apple_music_cache)
        self.playlists = apple_music_playlists.Playlists(opts, clock=clock, opener=apple_playlists_opener)
        self.property = property_search.PropertySearch(opts, clock=clock, opener=property_opener, cache_path=property_cache)
        self.property.zoopla = property_zoopla.ZooplaSearch(opts, clock, opener=property_opener, cache_path=os.path.join(os.path.dirname(property_cache), 'property_zoopla.json') if property_cache else None)
        self.games = games.Games(opts, clock=clock, opener=games_opener, psn_titles=games_psn)
        self._cache = {}
        self.health = health.Health(db, opts, lambda: list(PROVIDERS), clock=clock, log=log)
        self.news = news.News(opts, clock=clock, opener=news_opener)
        self.showtimes = showtimes.Showtimes(opts, clock=clock, opener=showtimes_opener, cache_path=showtimes_cache)
        self.geo = places.Geo(opts, clock=clock, opener=places_opener, cache_path=places_cache, sleep=places_sleep)
        self.bus_times = bus_times.BusTimes(opts, ha=ha, path=bus_times_path, geo=self.geo, clock=clock, opener=bus_times_opener, log=log)
        self.lookup = lookup.Lookup(opts, clock=clock, opener=lookup_opener, cache_path=lookup_cache)
        self.bus = bus.Bus(opts, clock=clock, opener=bus_opener)
        self.bus_admins = {str(c).strip().lower() for c in opts.get('bus_admin_clients') or [] if str(c).strip()}     # empty = nobody may write bus windows
        stored = self._stored_windows()
        if stored is not None:
            self.bus.set_windows(stored)
        self.rail = rail.Rail(rail_db, opts.get('rtt_api_token'), opts.get('rtt_token_type') or 'access', clock=clock, opener=rail_opener) if rail_db else None

    def who(self, header):
        """'Authorization: Bearer <token>' -> client name or None (constant-time compare against every configured token)."""
        if not isinstance(header, str) or header[:7].lower() != 'bearer ':
            return None
        sent, found = header[7:].strip().encode(), None
        for tok, name in self.clients.items():
            if hmac.compare_digest(sent, tok.encode()):
                found = name
        return found

    def _stored_windows(self):
        try:
            rows = self.db.query('SELECT body FROM bus_windows_store WHERE id=1')
            lst = json.loads(rows[0][0]) if rows else None
            return lst if isinstance(lst, list) else None
        except Exception as e:
            ihlog.report(self.log, 'bus windows load', e)
            return None

    def bus_windows(self, client):
        """GET /data/bus/windows -> (status, body). A stored list wins; without one the bus_windows option is shown."""
        if not self.allows(client, 'bus'):
            return 403, {'topic': 'bus', 'ok': False, 'error': 'not allowed for this client'}
        stored = self._stored_windows()
        if stored is not None:
            return 200, {'ok': True, 'windows': stored, 'source': 'stored'}
        return 200, {'ok': True, 'windows': [str(x) for x in self.opts.get('bus_windows') or []], 'source': 'option'}

    def _bus_write_ok(self, client):
        if not self.allows(client, 'bus') or str(client).lower() not in self.bus_admins:
            return 403, {'ok': False, 'error': 'not allowed for this client'}
        return None

    def put_bus_windows(self, client, payload):
        """PUT /data/bus/windows {"windows": [lines]}: replaces the whole stored list. Every line must be one parse_windows keeps; any bad line = 400 and nothing stored."""
        denied = self._bus_write_ok(client)
        if denied:
            return denied
        lines = payload.get('windows') if isinstance(payload, dict) else None
        if not isinstance(lines, list) or len(lines) > bus.MAX_STORED_LINES:
            return 400, {'ok': False, 'error': 'send {"windows": [up to %d lines]}' % bus.MAX_STORED_LINES, 'bad': []}
        bad = bus.bad_window_lines(lines)
        if bad:
            return 400, {'ok': False, 'error': 'bad window line', 'bad': bad}
        lines = [x.strip() for x in lines]
        try:
            self.db.execute('INSERT INTO bus_windows_store(id,body,at) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,at=excluded.at', (json.dumps(lines), self.clock()))
        except Exception as e:
            ihlog.report(self.log, 'bus windows save', e)
            return 500, {'ok': False, 'error': 'could not save'}
        self._bus_changed(lines)
        return 200, {'ok': True, 'windows': lines, 'source': 'stored'}

    def delete_bus_windows(self, client):
        """DELETE /data/bus/windows: drops the stored list, the bus_windows option applies again."""
        denied = self._bus_write_ok(client)
        if denied:
            return denied
        try:
            self.db.execute('DELETE FROM bus_windows_store WHERE id=1')
        except Exception as e:
            ihlog.report(self.log, 'bus windows delete', e)
            return 500, {'ok': False, 'error': 'could not delete'}
        self._bus_changed(None)
        return 200, {'ok': True, 'windows': [str(x) for x in self.opts.get('bus_windows') or []], 'source': 'option'}

    def _bus_changed(self, lines):
        self.bus.set_windows(lines)
        for k in [k for k in self._cache if k.startswith('bus?')]:     # cached answers carry window_open: drop them
            del self._cache[k]

    def allows(self, client, topic):
        """Per-client topic list (client_topics). No line for the client = unrestricted (as before 0.17.0); a line = only those topics ('*' = all)."""
        allowed = self.client_topics.get(str(client).lower())
        return allowed is None or '*' in allowed or topic in allowed

    def health_for(self, client):
        """Health summary limited to the topics this client may ask (a restricted client does not learn the other topics exist)."""
        h = self.health.summary()
        if str(client).lower() not in self.client_topics:
            return h
        rows = [x for x in h['topics'] if self.allows(client, x['topic'])]
        return dict(h, topics=rows, stale=[x['topic'] for x in rows if x['stale']], ok=not any(x['stale'] for x in rows))

    def topics(self, client=None):
        """Topics the client may ask (all when client is None, for the ingress page and /status)."""
        basic = str(client).lower() in self.car_basic
        return [{'topic': k, 'description': car.BASIC_DESCRIPTION if basic and k == car.TOPIC else p.DESCRIPTION}
                for k, p in sorted(PROVIDERS.items()) if client is None or self.allows(client, k)]

    def _count(self, client, topic, now):
        day = time.strftime('%Y-%m-%d', time.localtime(now))
        try:
            self.db.execute('INSERT INTO usage(client,topic,day,n,last) VALUES(?,?,?,1,?) ON CONFLICT(client,topic,day) DO UPDATE SET n=n+1,last=excluded.last',
                            (client, topic, day, now))
        except Exception as e:
            ihlog.report(self.log, 'usage count', e)

    def get(self, topic, params, client, count=True):
        """-> (status, body dict). Never raises."""
        topic, _, sub = topic.partition('/')     # /data/car/<id>: the part after the topic is the item id
        p = PROVIDERS.get(topic)
        if p is None or (sub and topic not in ('car', 'lookup', 'games')):
            return 404, {'ok': False, 'error': 'unknown topic', 'topics': [t['topic'] for t in self.topics(client)]}
        if not self.allows(client, topic):
            return 403, {'topic': topic, 'ok': False, 'error': 'not allowed for this client'}     # default deny for a client with a client_topics line
        now = self.clock()
        if topic == 'costs' and not self.costs.allows(client):
            return 403, {'topic': topic, 'ok': False, 'error': 'not allowed for this client'}     # money numbers only reach the clients named in costs_clients
        if topic == 'parcels' and not self.parcels.allows(client):
            return 403, {'topic': topic, 'ok': False, 'error': 'not allowed for this client'}     # parcel info is personal: only the clients named in parcels_clients
        if topic == 'sensors' and not self.sensors.allows(client):
            return 403, {'topic': topic, 'ok': False, 'error': 'not allowed for this client'}     # house sensor values only reach the clients named in sensors_clients
        if topic == 'games' and not self.games.allows(client):
            return 403, {'topic': topic, 'ok': False, 'error': 'not allowed for this client'}     # personal game data only reaches the clients named in games_clients
        if count:
            self._count(client, topic, now)
        clean = {k: v for k, v in sorted(params.items()) if k in PARAMS}
        if sub:
            clean['id'] = sub
        key = topic + '?' + json.dumps(clean, sort_keys=True)
        basic = topic == car.TOPIC and str(client).lower() in self.car_basic
        if basic:
            key += '#basic'     # own cache and last_good rows: a full answer is never reused for a limited client
        hit = self._cache.get(key)
        if hit and now - hit[0] < CACHE_S:
            return 200, dict(hit[1], cached=True)
        try:
            if topic == 'weather':
                data = p.get(self.ha, clean, now, self.entity, self.mo)
            elif topic == 'rail':
                if self.rail is None:
                    raise LookupError('rail not set up')
                data = p.get(self.rail, clean, now)
            elif topic == 'bus':
                data = p.get(self.bus, clean, now)     # the provider applies its own poll window (bus.window) before calling out
            elif topic == 'bus_times':
                data = p.get(self.bus_times, clean, now)
            elif topic == 'news':
                data = p.get(self.news, clean, now)
            elif topic == 'showtimes':
                data = p.get(self.showtimes, clean, now)
            elif topic in ('places', 'route'):
                data = p.get(self.geo, clean, now)
            elif topic == 'car':
                data = p.get(self.ha, self.cars, clean, now, basic)
            elif topic == 'lookup':
                data = p.get(self.lookup, clean, now)
            elif topic == 'fires':
                data = p.get(self.fires, clean, now)
            elif topic == 'flights':
                data = p.get(self.flights, clean, now)
            elif topic == 'flight_schedule':
                data = p.get(self.flight_schedule, clean, now)
            elif topic == 'streaming':
                data = p.get(self.streaming, clean, now)
            elif topic == 'apple_music_search':
                data = p.get(self.apple_music, clean, now)
            elif topic == 'apple_music_playlists':
                data = p.get(self.playlists, clean, now)
            elif topic == 'property_search':
                data = p.get(self.property, clean, now)
            elif topic == 'parcels':
                data = p.get(self.parcels, self.ha, clean, now)
            elif topic == 'costs':
                data = p.get(self.costs, clean, now)
            elif topic == 'sensors':
                data = p.get(self.sensors, self.ha, clean, now)
            elif topic == 'games':
                data = p.get(self.games, clean, now)
            else:
                data = p.get(self.ha, clean, now)
            stale = bool(isinstance(data, dict) and data.get('stale'))     # a provider may serve its own last answer, flagged
            body = {'topic': topic, 'ok': True, 'data': data, 'fetched_at': now, 'age_s': 0, 'cached': False, 'stale': stale}
            self._cache[key] = (now, body)
            if stale:
                self.health.error(topic, 'served stale')
                return 200, body
            self.health.ok(topic)
            try:
                self.db.execute('INSERT INTO last_good(key,at,body) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET at=excluded.at,body=excluded.body', (key, now, json.dumps(data)))
            except Exception as e:
                ihlog.report(self.log, 'last_good save', e)
            return 200, body
        except ValueError as e:
            if topic in ('rail', 'bus', 'bus_times', 'car', 'fires', 'flights', 'flight_schedule', 'costs', 'sensors', 'news', 'showtimes', 'places', 'route', 'lookup', 'games', 'streaming', 'apple_music_search', 'apple_music_playlists', 'property_search'):
                return (404 if str(e) == 'unknown car' else 400), {'topic': topic, 'ok': False, 'error': str(e)}
            ihlog.report(self.log, topic, e)
            self.health.error(topic, e)
        except Exception as e:
            ihlog.report(self.log, topic, e)
            self.health.error(topic, e)
        rows = []
        try:
            rows = self.db.query('SELECT at, body FROM last_good WHERE key=?', (key,))
        except Exception:
            pass
        if rows and now - rows[0][0] <= getattr(p, 'STALE_KEEP_S', STALE_KEEP_S):
            kept = json.loads(rows[0][1])
            return 200, {'topic': topic, 'ok': True, 'data': kept, 'fetched_at': rows[0][0], 'age_s': int(now - rows[0][0]), 'cached': True, 'stale': True}
        return 503, {'topic': topic, 'ok': False, 'error': 'no data available'}

    def text(self, topic, body):
        p = PROVIDERS.get(topic.partition('/')[0])
        fn = getattr(p, 'text', None)
        return fn(body['data']) if fn and body.get('ok') else json.dumps(body)

    def card(self):
        """Weather card for the ingress page, or None."""
        try:
            return weather.card(self.ha, self.clock(), self.entity)
        except Exception:
            return None

    def sources(self):
        """Topic cards for the ingress page: description, where from, params, example, whether set up, requests today. No secrets."""
        day = time.strftime('%Y-%m-%d', time.localtime(self.clock()))
        used = {}
        try:
            for c, t, n in self.db.query('SELECT client,topic,n FROM usage WHERE day=?', (day,)):
                used.setdefault(t, {})[c] = n
        except Exception:
            pass
        out = []
        for t, p in sorted(PROVIDERS.items()):
            m = SOURCES.get(t, {})
            out.append({'topic': t, 'title': m.get('title', t), 'summary': p.DESCRIPTION, 'source': m.get('source', ''), 'holds': m.get('holds', ''),
                        'params': [{'name': a, 'note': b} for a, b in m.get('params', [])], 'example': m.get('example', '/data/' + t),
                        'option': m.get('option', ''), 'ready': ready(t, self), 'safe': bool(m.get('safe')) and ready(t, self),
                        'today': sum(used.get(t, {}).values()), 'clients_today': sorted(used.get(t, {}))})
            if t == 'property_search':
                out[-1]['quota'] = self.property.usage(self.clock())
                out[-1]['quota_zoopla'] = self.property.zoopla.usage(self.clock())        # calls used this month, the cap set here, plan remaining (None until upstream has said)
        return out

    def usage(self, days=7):
        try:
            return [{'client': c, 'topic': t, 'day': d, 'n': n} for c, t, d, n in
                    self.db.query('SELECT client,topic,day,n FROM usage ORDER BY day DESC, client LIMIT ?', (days * 20,))]
        except Exception:
            return []

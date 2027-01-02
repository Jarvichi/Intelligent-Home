"""What each data topic is, for the ingress page: where it comes from, what it holds, how to ask, and whether it is set up.
Descriptions only; no secrets. `ready(hub)` says whether the topic is set up; `safe` = the page may load it without being asked (no paid or rate-limited call)."""

SOURCES = {
    'weather': dict(title='Weather', source='Home Assistant weather entity (the Met Office job, then weather.forecast_home)', safe=True,
                    holds='Conditions now, then high/low, condition and rain chance per day, up to 7 days.',
                    params=[('days', 'optional, 1 to 7, default 3')], example='/data/weather?days=3', preview={'days': '2'}, option='weather_entity'),
    'costs': dict(title='Running costs', source='Home Assistant cost sensors (Octopus electricity and gas, heating); kept day by day in the hub database', safe=True,
                  holds='Pounds for electricity, gas and heating: today, this week, this month and the last N days. Numbers only. Only the clients named in costs_clients may ask.',
                  params=[('days', 'optional, 1 to 366, default 30')], example='/data/costs?days=7', preview={'days': '7'}, option='costs_clients'),
    'sensors': dict(title='House sensors', source='A short list of Home Assistant temperature, humidity and battery sensors chosen in sensors_entities (read only, no outside call)', safe=True,
                    holds='Label, value, unit and last changed of each listed sensor; unavailable ones say so. Only the clients named in sensors_clients may ask.',
                    params=[('room', 'optional word in the label, e.g. snug')], example='/data/sensors?room=snug', preview={}, option='sensors_entities, sensors_clients'),
    'parcels': dict(title='Parcels', source='Evri parcel sensors in Home Assistant (found by name; read only, no outside call)', safe=True,
                    holds='Parcels on the way: status, expected date or window, last update. No tracking numbers. Only the clients named in parcels_clients may ask.',
                    params=[], example='/data/parcels', preview={}, option='parcels_clients'),
    'playing': dict(title='Playing now', source='Home Assistant media players of the house speakers (read only, no outside call)', safe=True,
                    holds='What is playing now: room, title, artist, playing or paused. Nothing playing = empty list. No album art, volume or controls.',
                    params=[], example='/data/playing', preview={}, option=''),
    'octopus': dict(title='Octopus free hours', source='Octopus Energy integration entities in Home Assistant, found by name, and the hourly usage statistics (read only, no outside call)', safe=True,
                    holds='Token balance, free-hour slots on offer (code, start, end, token cost), booked free hours still to come, the free-electricity sessions of today sessions (start, end, live now) and the next 14 days, and mean hourly kWh per weekday and hour over 8 weeks. Facts only: it never books.',
                    params=[], example='/data/octopus', preview={}, option=''),
    'fires': dict(title='Log-burner fires', source='Fire Advisor plugin of IH Jobs (the owner keeps the history; this only reads it)', safe=True,
                  holds='Every fire lit: start, end, room, room temperature before and after, outside temperature. Not who was at home.',
                  params=[('days', 'optional, only fires from the last N days'), ('limit', 'optional, newest N, up to 500')], example='/data/fires?days=30',
                  preview={'limit': '3'}, option='fires_url, fires_token'),
    'car': dict(title='Car', source='Home Assistant entities mapped in the `cars` option (read only, no cloud calls)', safe=True,
                holds='Odometer, fuel or charge, range, locks, doors, service due. Never position or pictures.',
                params=[], example='/data/car   then   /data/car/<id>', preview={}, option='cars'),
    'news': dict(title='News headlines', source='BBC and Guardian RSS feeds (cached, stale kept 6 h)', safe=True,
                 holds='Headlines with summary, link and time published.',
                 params=[('topic', 'uk, world, technology, business...'), ('source', 'bbc or guardian'), ('limit', '1 to 30, default 10')],
                 example='/data/news?topic=uk&limit=5', preview={'limit': '3'}, option='news_feeds (optional)'),
    'lookup': dict(title='Barcode and book lookup', source='Open Library (ISBNs) and UPCitemdb trial API (about 100 free calls a day); answers kept 30 days', safe=False,
                   holds='A product name (and for books authors and date) for a barcode or ISBN. Only the number leaves the house.',
                   params=[('path', '/data/lookup/barcode/<digits> or /data/lookup/book/<isbn>')], example='/data/lookup/book/<isbn>', preview=None, option='lookup_upc_daily_cap (optional)'),
    'games': dict(title='Games', source='Steam Web API, IGDB (Twitch app), Bungie API and PlayStation Network (own keys held in this add-on); last good answer kept 48 h', safe=False,
                  holds='Steam owned games and playtime, game facts, Destiny 2 characters and recent activities, PSN games with earned trophies. Only the clients named in games_clients may ask.',
                  params=[('player', 'player key from games_players (default the first)'), ('q', 'game name (igdb only)'), ('limit', 'igdb only, 1 to 20, default 5')],
                  example='/data/games/steam?player=<key>   (also igdb, bungie, psn)', preview=None, option='games_players, games_clients, steam_api_key, igdb_client_id, igdb_client_secret, bungie_api_key, psn_npsso'),
    'rail': dict(title='Train departures', source='Realtime Trains', safe=False,
                 holds='Departures from a station, optionally to a destination, with times and platforms.',
                 params=[('from', 'station code (required)'), ('to', 'station code, optional'), ('when', 'ISO date-time, optional')],
                 example='/data/rail?from=<code>&to=<code>', preview=None, option='rtt_api_token'),
    'flights': dict(title='Flight position', source='OpenSky Network anonymous API (free, live positions only, 400 credits a day)', safe=False,
                    holds='Where one flight is now (position, altitude, speed, heading) when it is in the air. No schedules or arrival times: OpenSky does not have them.',
                    params=[('callsign', 'ICAO callsign such as BAW123, or a flight number such as BA123 (required)')],
                    example='/data/flights?callsign=<callsign>', preview=None, option='opensky_min_interval_s, opensky_daily_cap (optional)'),
    'flight_schedule': dict(title='Flight schedule', source='AeroDataBox (RapidAPI), then Aviationstack as fallback; cached 6 h (1 h on the flight day), daily and monthly call caps', safe=False,
                            holds='Scheduled and revised departure and arrival times (airport local), airports, terminal, gate, status, delay and aircraft of a flight on a date, weeks ahead.',
                            params=[('flight', 'flight number such as BA2037 (required)'), ('date', 'YYYY-MM-DD (required)')],
                            example='/data/flight_schedule?flight=<BA2037>&date=<YYYY-MM-DD>', preview=None,
                            option='aerodatabox_key, aviationstack_key, flight_schedule_daily_cap, flight_schedule_monthly_cap'),
    'streaming': dict(title='Streaming availability', source='Streaming Availability (RapidAPI); cached 12 h, monthly call cap', safe=False,
                      holds='Which UK streaming services (subscription, free, rent, buy) carry a film or series, with price, quality and link.',
                      params=[('title', 'film or series name (required)'), ('country', '2-letter country, default gb')],
                      example='/data/streaming?title=<name>&country=gb', preview=None, option='rapidapi_key, streaming_monthly_cap'),
    'apple_music_search': dict(title='Apple Music artist search', source='Apple Music Scraper (RapidAPI); cached 12 h, monthly call cap', safe=False,
                               holds='Top Apple Music artist match for a name: genre, origin, short bio and latest albums.',
                               params=[('q', 'artist name (required)')],
                               example='/data/apple_music_search?q=<artist>', preview=None, option='rapidapi_key, apple_music_monthly_cap'),
    'apple_music_playlists': dict(title='Apple Music playlists', source='ih_jobs apple_music plugin (the playlists the iPhone Shortcut sends; read over the home network, no Apple account)', safe=True,
                                  holds='Playlist names with song counts and updated time, and the top 10 artists across them (Heavy Rotation counts 3 times). With a name: up to 50 songs of that playlist.',
                                  params=[('name', 'optional playlist name: up to 50 songs of that one playlist')],
                                  example='/data/apple_music_playlists', preview={}, option='apple_playlists_url, apple_playlists_token'),
    'property_search': dict(title='Homes for sale', source='Rightmove and Zoopla via RapidAPI; the search comes from the request parameters; cached, monthly call cap', safe=False,
                            holds='Homes for sale that match the search, newest first: price, bedrooms, address, type, link, date added and first photo.',
                            params=[('area', 'area text or Rightmove identifier (required)'), ('min_price', 'pounds, 0 = any'), ('max_price', 'pounds, 0 = any'), ('min_beds', '0 = any'), ('radius', 'miles, snapped to 0, 0.25, 0.5, 1, 3, 5, 10, 15, 20, 30, 40'), ('added_days', '1, 3, 7 or 14'), ('source', 'rightmove (default) or zoopla')], example='/data/property_search?area=<area>', preview=None, option='rapidapi_key, property_max_pages, property_cache_h, property_monthly_cap, property_zoopla_monthly_cap'),
    'bus': dict(title='Live buses', source='Bus Open Data Service (SIRI-VM)', safe=False,
                holds='Buses on a line with a rough distance and ETA to a configured stop.',
                params=[('route', 'line (required)'), ('stop', 'configured stop code'), ('direction', 'inbound or outbound'), ('limit', '1 to 20'), ('all', '1 = every bus')],
                example='/data/bus?route=<line>&stop=<code>', preview=None, option='bods_api_key, bus_stops'),
    'bus_times': dict(title='Bus timetables', source='Bus Open Data Service timetables (GTFS, free; fetched at night about weekly)', safe=False,
                      holds='Scheduled direct buses between two places or stops near home on a date. No changes of bus.',
                      params=[('from', 'place or stop name (required)'), ('to', 'place or stop name (required)'), ('date', 'YYYY-MM-DD, default today')],
                      example='/data/bus_times?from=<place>&to=<place>&date=<YYYY-MM-DD>', preview=None, option='bus_times_region, bus_times_radius_km'),
    'showtimes': dict(title='Cinema showtimes', source='SerpApi (cached hard, daily call cap)', safe=False,
                      holds='Films and times at a cinema.',
                      params=[('cinema', 'name, or the configured default'), ('film', 'optional'), ('date', 'YYYY-MM-DD, optional')],
                      example='/data/showtimes?cinema=<name>', preview=None, option='serpapi_key'),
    'places': dict(title='Places', source='OpenStreetMap Nominatim (cached, 1 request a second)', safe=False,
                   holds='Latitude and longitude for a place name or UK postcode.',
                   params=[('q', 'place or postcode (required)')], example='/data/places?q=<postcode>', preview=None, option='places_user_agent'),
    'route': dict(title='Driving route', source='OSRM (no traffic, cached)', safe=False,
                  holds='Driving distance and time between two points.',
                  params=[('from', 'lat,lon or place (required)'), ('to', 'lat,lon or place (required)')], example='/data/route?from=<a>&to=<b>', preview=None, option='osrm_url'),
}


def ready(topic, hub):
    o = hub.opts
    if topic == 'weather':
        return True
    if topic == 'fires':
        return bool(hub.fires.url and hub.fires.token)
    if topic == 'car':
        return bool(hub.cars)
    if topic == 'costs':
        return bool(hub.costs.allowed)
    if topic in ('playing', 'octopus'):
        return True
    if topic == 'sensors':
        return bool(hub.sensors.allowed and hub.sensors.entities)
    if topic == 'parcels':
        return bool(hub.parcels.allowed)
    if topic == 'games':
        return hub.games.ready()
    if topic == 'rail':
        return hub.rail is not None and bool(o.get('rtt_api_token'))
    if topic == 'bus':
        return bool(o.get('bods_api_key'))
    if topic == 'bus_times':
        return hub.bus_times.configured()
    if topic == 'showtimes':
        return bool(o.get('serpapi_key'))
    if topic == 'flight_schedule':
        return hub.flight_schedule.configured()
    if topic == 'streaming':
        return hub.streaming.configured()
    if topic == 'apple_music_search':
        return hub.apple_music.configured()
    if topic == 'apple_music_playlists':
        return hub.playlists.configured()
    if topic == 'property_search':
        return hub.property.configured()
    return True     # news, places and route use public sources with built-in defaults

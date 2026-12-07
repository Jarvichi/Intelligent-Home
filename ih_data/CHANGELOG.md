# Changelog

## [0.7.0] - 2026-12-07
- New topics `places` and `route`. `GET /data/places?q=<place or postcode>` geocodes with OpenStreetMap Nominatim; `GET /data/route?from=<lat,lon or place>&to=<lat,lon or place>` gives driving km and minutes from OSRM (no traffic). Logic ported from the Jobs car_charge plugin (full string, then UK postcode, then leading address parts dropped; straight line x 1.3 when OSRM is down, flagged `estimate`). Only the place text goes to Nominatim and only coordinates to OSRM.
- Nominatim usage policy: one outside call at a time, at least 1.1 s apart across all clients; identifying User-Agent from the new option `places_user_agent` (generic default; add a contact); answers cached hard in `/data/places.json` (found 90 days, not found 7 days, route 30 days, failures never cached, max 3000 entries); an expired entry is served flagged `stale` if the service fails. New options `places_countrycodes` (default `gb`) and `osrm_url` (https only, default the public OSRM server). Jobs car_charge and ih_where are unchanged; clients switch later. Based on 0.6.0 (showtimes).

## [0.6.0] - 2026-12-07
- New topic `showtimes`: `GET /data/showtimes?cinema=&film=&date=YYYY-MM-DD` (cinema listings from SerpApi / Google). Fetch and parse ported from the AI Layer's `serpapi` provider; web search and game art stay there. New options `serpapi_key` (empty by default, never returned, logged or cached), `showtimes_default_cinema`, `showtimes_cache_h` (default 12), `showtimes_daily_cap` (default 20 live calls a day, counted before the call). SerpApi is paid, so one listing per (film, cinema) is cached on disk (`/data/showtimes.json`, survives restarts), the `date` param only filters it, and when SerpApi fails or the cap is hit the last listing is served flagged `stale` for up to 7 days. The AI Layer is unchanged; it switches later. Based on 0.5.0 (news).

## [0.5.0] - 2026-12-07
- New topic `news`: `GET /data/news?topic=&source=&limit=` (headlines from BBC and Guardian RSS, merged newest first). Feed fetch and parse ported from ih_news (host allow-list, 2 MB cap, redirects kept on allowed hosts); selection, summaries, pictures and article text stay in ih_news. New options `news_feeds` (lines `<source>:<topic>:<url>`, empty = defaults) and `news_cache_s` (default 600). Per-feed cache; a failed feed's last stories are served flagged stale for up to 6 h. ih_news is unchanged. Based on 0.4.0 (car).

## [0.4.0] - 2026-12-07
- New topic `car`: `GET /data/car` (list) and `GET /data/car/<id>` (odometer, fuel or charge level, range, locks, doors, service due) read from Home Assistant entities. The car-to-entity mapping is the new `cars` option (lines `<id>:<fuel_type>:<field>=<entity>,...`), so no ids or registrations are in the code. Entity reading ported from ih_transport (`cars.py`, `car_sources`); position, images and controls are not read. Unknown id gives 404; HA failure serves the last answer stale. ih_transport is unchanged; it switches later. Based on 0.3.0 (bus).

## [0.3.0] - 2026-12-07
- New topic `bus`: `GET /data/bus?route=<line>&stop=<code>&direction=&limit=` (live buses from Bus Open Data, SIRI-VM, with a rough distance and ETA to a configured stop). Feed fetch and parse ported from the Jobs bus job. New options `bods_api_key` (empty by default, never returned or logged), `bods_operator_ref`, `bus_stops`.
- Per-topic poll policy: a provider can declare `window(client, params, now)`. For bus, options `bus_windows`, `bus_closed`, `bus_window_before_min`, `bus_window_after_min` limit BODS calls to the usual-time windows on open days; outside a window the answer comes from the cached feed (`live: false`, `next_window`) with no BODS call. No windows set = always allowed, limited by the `bus_min_interval_s` cache (30 s) and 4 calls a minute. A bus answer is only served stale for 15 minutes.
- ih_transport, the Jobs bus job and rob_bus are unchanged; clients switch later. Based on 0.2.0 (rail).

## [0.2.0] - 2026-12-07
- New topic `rail`: `GET /data/rail?from=<code>&to=<code>&when=<iso>` (departures from a station, optionally trains to a destination). Realtime Trains logic ported from ih_transport (server-side token option `rtt_api_token`, durable rate limits and cache in `/data/rail.sqlite`, last answer served stale on failure). ih_transport is unchanged; clients switch later.

## [0.1.0] - 2026-12-07
- New add-on (Andrew, 7 Dec 2026): the one read-only data interface for the house. Jobs and assistants get the same data through it. First topic: weather (1 to 7 days, Met Office via the Jobs job, Home Assistant weather as fallback). Per-client bearer tokens, 30 s cache, last good answer served stale for 6 h, own /data/ih.db, ingress page with the weather card.

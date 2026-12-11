# Changelog

## [0.14.0] - 2026-12-11
- New topic `lookup`: `GET /data/lookup/barcode/<digits>` and `GET /data/lookup/book/<isbn>`. Ported from ih_assets: ISBNs go to Open Library first, other barcodes to the UPCitemdb trial API. Same contract as the other topics (`value`, `source`, `age_s`, `stale`, hub cache and last good answer). Found answers are kept 30 days and misses 6 h in /data/lookup.json; if every upstream fails the kept answer is served flagged stale. New option `lookup_upc_daily_cap` (default 80, max 100) protects the free UPCitemdb limit. Only the number is sent out. Nothing existing changes.

## [0.13.1] - 2026-12-10
- Fix: the bus feed asked BODS with `Accept: application/xml`, which BODS answers with 406, so every bus answer was 503 (found on install). Now `Accept: */*`. The version shown at start-up was still 0.12.0; now correct.

## [0.13.0] - 2026-12-10
- Bus rows get `deck` (`single`, `double` or null while unknown), from the fleet number. Looked up in a background thread from bustimes.org HTML pages (vehicle page, then the operator fleet list `bus_fleet_url`; at most 1 request a second; never waits in a bus answer; a failed lookup retries after 6 h) and kept in /data/bus_types.json. Ported from rob_bus. New options `bus_deck` (default true), `bus_fleet_url` (https://bustimes.org/... only), `bus_deck_types` (lines `<fleet no>:<double|single|type text>` to seed or pin).

## [0.12.0] - 2026-12-10
- New topic `costs`: running energy costs in pounds (Octopus electricity and gas, heating) for today, this week, this month and the last N days (`days`, 1 to 366, default 30). A collector reads the Home Assistant cost sensors every 15 minutes (read only; the meter ids are found by pattern) and keeps one row per day in a new table `costs_daily` in the hub's own database, because the sensors reset every day. A sensor that is missing or unavailable never overwrites an earlier value; yesterday's row is finished from the "previous" sensors. Served only to clients named in the new option `costs_clients` (default empty = nobody; the ingress page can always look). Numbers only. New Costs card on the ingress page. Nothing existing changes.

## [0.11.0] - 2026-12-08
- The ingress page now lists every data source. Each opens to show where it comes from, what it holds, what it needs set up, which clients used it today, how to ask for it (parameters, example call) and the current data. Free sources (weather, fires, car, news) load their current data when opened; paid or rate-limited ones (rail, bus, showtimes, places, route) load only when you type parameters and press Load. Looking at the page does not count as use. Read only; no tokens or options are sent to the page.

## [0.10.0] - 2026-12-08
- New topic `fires`: when the log burner was lit, read from the Fire Advisor plugin of ih_jobs (the owner keeps the history; the hub only reads it). Options `fires_url` and `fires_token` (empty = topic off, nothing in the repo). `days` and `limit` params; newest first; who was at home is not passed on. Last good answer is served stale if the plugin is down. Lets Room Insights drop its typed-in `fire_starts` list.

## [0.9.0] - 2026-12-07
- Bus topic, so the Jobs `bus_watch` plugin can later read it (additive, nothing existing changes): (1) each bus has `journey_code` (the BODS `DatedVehicleJourneyRef`, what the plugin calls `code`; empty when the feed has none). (2) Per-window times in `bus_windows`: `<days>@HH:MM-B+A` opens from usual - B to usual + A minutes (`-B` before, `+A` after, either order, each optional, 0 to 240; a missing one uses `bus_window_before_min` / `bus_window_after_min`), e.g. `mon,tue@07:45-25+25` or `STOP:wed@07:45+25`. A sweep entry `<days>@HH:MM-HH:MM` (e.g. `sat@07:00-09:00`) opens exactly from the first to the second time. Old lines `<stop>:days@HH:MM` behave as before. (3) New param `all=1` returns every bus of the route (after the `direction` filter, at most 500) for shadow logging; `limit` default 10 and its cap of 20 are unchanged. Based on 0.8.0.

## [0.8.0] - 2026-12-07
- Bus ETA improved: with the new option `bus_routes` (lines `<stop>:<inbound|outbound>:<lat,lon>;<code>@<lat,lon>;...`, the route's points in order, the stop's point marked by its code) the ETA is the distance ALONG the route x road factor / speed, ported unchanged from the Jobs `bus_watch` plugin (`project`, `remaining_km`), instead of straight-line. New per-bus fields (additive): `eta_method` (`route`, `straight_line`, `passed_or_off_route`), `rem_km`, `off_route_km`. A bus that already passed the stop or is over 6 km off the route gets `passed_or_off_route` and no `eta_min`; with a route configured buses sort by route ETA. No `bus_routes` for a stop/direction = the old straight-line answer unchanged. New options `bus_road_factor` (1.25) and `bus_speed_kmh` (35). Poll windows, cache and the 4 calls a minute limit are unchanged; Jobs `bus_watch` is unchanged. Based on 0.7.0.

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

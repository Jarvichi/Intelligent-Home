# Changelog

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

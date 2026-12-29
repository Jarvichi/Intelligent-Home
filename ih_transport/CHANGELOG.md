# Changelog

## [0.20.0] - 2026-12-29
- Car page: a car with no tyre pressure sensors now shows the battery graph across the full width (a top-down car picture alone no longer shows an empty tyre drawing).
- Car page: the lease bar now says "lease allowance so far: N mi" instead of "N allowed today", next to the existing miles over or under.
- Car page: the charging history starts with monthly totals (month, sessions, kWh, cost). It uses the sessions the history sensor sends (the latest 50), and marks the oldest month when it may be incomplete.

## [0.19.0] - 2026-12-29
- **Check after updating:** the default ids of the four bus entities are now `sensor.college_bus_ih`, `sensor.college_bus_home_ih`, `sensor.college_bus_promise_ih` and `sensor.college_bus_schedule_ih`. If your bus job publishes under other ids and these fields are blank, enter your ids under Settings > Bus route settings, or the College bus view shows no status.
- No personal names in the add-on's comments, docs, changelog or tests.

## [0.18.1] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.18.0] - 2026-12-28
- New optional `broker_url` and `broker_key` (broker migration 5/5): ask the Orchestrator broker first for the Bus Open Data key and the AI Layer token. A broker value is used only when it equals the option or the option is empty; if it differs the option stays. The AI Layer address is taken from the broker only when `ai_layer_url` is empty. The log says `broker`, `option` or `differs`, never a value. With both new options empty nothing changes.

## [0.17.1] - 2026-12-24
- Bus tracking no longer stops until a restart when IH Jobs sends a broken reply or a pass fails unexpectedly.
- Fuel: miles per gallon and pence per mile now count every fill between two full tanks, including partial fills.

## [0.17.0] - 2026-12-19
- New **Bus windows** view in the Buses tab: a table of when the ih_data hub may ask the bus feed (stop or all stops, days, From, To) with add, edit and remove (admin only). The rows are kept in this add-on's database; every save builds the whole line list and sends it to the hub (`PUT <data_url>/data/bus/windows`, needs the ih_data release that has this route). If the hub refuses (bad line, 403, not answering) the page shows the reason and the lines it rejected, and nothing is saved here.
- On start-up the stored list is sent to the hub again so the two cannot drift. The first time (no rows yet) the rows are copied from the hub's current lines (`GET /data/bus/windows`); the page says so, or says clearly when the hub is not set, answers 403 or is down. Usual-time lines (`days@HH:MM-B+A`) are kept as they are. New routes `GET/POST api/bus/windows`, `PUT/DELETE api/bus/windows/<id>`. Part of task #691.

## [0.16.0] - 2026-12-15
- Removed the direct Realtime Trains fetcher (`rail.py` search, token handling, rate limits) and the options `rtt_api_token` and `rtt_token_type`. Train departures now come only from the ih_data hub `rail` topic (needs `data_url` and `data_token`). If the hub is not set or not answering, `GET api/rail/departures` returns a clear error (no fallback). The station directory download is unchanged; the bus fetcher is untouched. `rail_cache_seconds` is now unused. Part of task #583.

## [0.15.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.15.0] - 2026-12-14
- Flights now show the schedule. As soon as a flight has a date the card asks the ih_data hub's new `flight_schedule` topic (AeroDataBox, Aviationstack as fallback; needs ih_data 0.16.0 and a key there) and shows scheduled departure and arrival times (airport local time, revised time and delay when known), both airports, terminal, gate, status, aircraft and where the answer came from. Missing values are said honestly ("Gate shown nearer the day", "Terminal not published yet"); an older (stale) answer says so. The schedule is asked from the day the date is set up to the day after the flight; a long past flight makes no call. This add-on keeps each schedule for 10 minutes (the hub keeps it for hours).
- The OpenSky live position is unchanged and still only asked on the flight day and the day after (or with no date); on a card it now sits under a "Live position" heading below the schedule, and before the flight day the card says "Live position shows from the flight day.". `flightdate.windows()` decides both windows. The look-up form gained an optional Date, and Save this flight keeps it.
- `GET api/flights` and `GET api/flights/status` also return `schedule` and `schedule_available`. Read-only. Flights without a date behave as before.

## [0.14.0] - 2026-12-14
- Flights: new optional **flight date**. With a date the hub (OpenSky) is asked only on the flight day and the day after (Europe/London dates, so overnight flights are covered); before that the card shows "Flight on <date> · in N days" and after it "Past flight", with no hub call (saves OpenSky credits). Without a date nothing changes. `GET api/flights` and `GET api/flights/status` now return `date`, `phase` (upcoming, active, past, undated) and `days_until`; status takes an optional `date`.
- Removed, at the owner's request: the five Home Assistant entity pickers (status, departure, arrival, departure and arrival time) from the flight form and the entity rows on flight cards. Old saved flights still load (entities dropped on read); one without a callsign shows "Add a callsign to track this flight". Cars, buses and trains are unchanged.

## [0.13.0] - 2026-12-14
- Flights no longer need Home Assistant entities. A flight is now a saved callsign (`BAW123`) or flight number (`BA123`) and its live position (airborne or on the ground, position with an Apple Maps link, altitude, speed, heading, last contact) comes from the ih_data hub's new `flights` topic (OpenSky Network, free), through the same `data_url` and `data_token` as the cars and trains. New: a look-up form on the Flights tab with Save this flight, a callsign field in Add flight (entities now optional), `GET api/flights`, `GET api/flights/status?callsign=..` and `Hub.flight()`. The tab refreshes once a minute while open.
- Nothing is lost: flights saved with entities still load, edit and show their entity values; the store only gained an optional `callsign`. With the hub not set the card says so.
- OpenSky has live positions only: no schedules, departure or arrival times or delays, so a flight that is not in the air shows "Not airborne or not found". Needs ih_data 0.15.0 or later.

## [0.12.2] - 2026-12-13
- The "This is my car" button moved from the Cars page into Settings > Cars ("Make my car" per car). Same device-local setting, so an existing choice is kept.

## [0.12.1] - 2026-12-13
- Cars page tidy (the owner's UI feedback, 13 Dec 2026): the car picture now replaces the red dot on the map (and is shown beside nothing else when a map is present); the latitude and longitude text under Location is gone, since the map shows it; the Reorder button moved out of the tab bar into Settings > Cars (up and down buttons per car, still saved on this device). Cars with no location keep the picture as before.

## [0.12.0] - 2026-12-11
- Buses tab redesign (task #646, owner, 11 Dec 2026). The tab is split into four views: **College bus** (live status for the morning bus and the bus home with the same plain sentence the old Transport dashboard showed, a Details fold-out, and the usual weekly buses with search, Journey and Day filters and Clear), **Double-decker** (promise summary, filterable journey history with coloured results, and the record-a-bus-type controls), **Look up** and **Watches**.
- Look up: choose a stop to see the next usual buses there (marking closed days), and/or enter a route number to see the buses on the road now (through the ih_data hub topic `bus`; shows why when the hub is not set). New `GET api/bus/lookup`; new `Hub.bus()`. Transport never calls the Bus Open Data service for this.
- Watches: a form (name, direction, days, stop or a new stop, usual time) that adds, edits and removes scheduled watches in the Transport bus settings (new `GET/POST api/bus/watch`, `PUT/DELETE api/bus/watch/<id>`). To college writes the morning schedule; To home writes the return leg's fixed schedule.
- The four output entities now have default ids when blank (a value you set still wins). What the IH Jobs bus job publishes is unchanged and the Transport bus runner stays off.

## [0.11.1] - 2026-12-10
- Add icon, logo and `options.example.json`; changelog headings now use the `## [version]` form. No code change.

## [0.11.0]
- The Buses tab no longer depends on a Home Assistant dashboard (task #603). It draws live status, the weekly timetable (Monday to Sunday), a filterable journey history and the bus-type controls itself, from the entities the bus job publishes (new read-only `GET api/bus/page`; bus types use the existing `api/bus/types`). The "Could not find a unique Transport dashboard" error is gone. The IH Jobs transport_page plugin is retired separately.

## [0.10.0]
- Car tab (task #615, owner, 9 Dec 2026): when a car reports a location, a map sits beside the car picture, with a red dot on the car, "Open in Apple Maps" and the OpenStreetMap credit. The Pi fetches the map tiles (`GET api/map/tile/<z>/<x>/<y>`) and caches them on disk for 30 days, so the tile service sees only the Pi (never the phone) and a parked car costs no requests. Only a tile number (about a 1 km square, 3 x 3 tiles around the car at zoom 15) is ever asked for, never the exact coordinates. At most one tile fetch at a time, with a short delay. New options `map_enabled` (default true) and `map_tile_url` (https only, `{z}/{x}/{y}`; default OpenStreetMap).
- Car tabs can be reordered (Reorder, then the arrows) and each device can mark "This is my car": that tab opens first. Both are saved in the browser on that device, so no login is needed.

## [0.9.0]
- Train departures can come from the ih_data hub. With `data_url` and `data_token` set (the same options as the car state) `GET rail/departures` asks the hub (`GET /data/rail?from=..&to=..`, Realtime Trains with the hub's own token, cache and limits) and returns the same fields (`services`, `updated_at`, `stale`, `cached`, `notice`). If the hub is not set, is down, or cannot answer, the add-on asks Realtime Trains itself with `rtt_api_token` exactly as before. With the hub set the Rail tab no longer needs `rtt_api_token` here. The station directory and bus/flight handling are unchanged. Hub answers are cached for 30 seconds.

## [0.8.0]
- Car state can come from the ih_data hub. New optional settings `data_url` (the hub, for example its host port 8870) and `data_token` (this add-on's entry in the hub's `clients`). When both are set, a car whose name matches a car in the hub's `cars` option (lower case, spaces as `_`) takes the fields the hub supplies (level, range, odometer, locks, doors, windows, service and so on) from `GET /data/car/<id>`; tyres, pictures, location, charge history, lease and controls still come from Home Assistant, and fill-ups stay in this add-on. If the hub is not set, is down, or does not know the car, the car is built from Home Assistant entities exactly as before. Answers are cached for 30 seconds.

## [0.7.0]
- A car can link to a Money car lease. New optional car setting `lease_id` and a "Lease" dropdown in the car settings (lists Money contracts of kind car lease, read from `sensor.lifestyle_money_contracts`; new admin route `GET api/cars/leases`). When linked, the lease's miles a year, start date, collection date and excess mile rate fill the lease mileage bar, and the panel shows "N mi over = £X" when the car is over (miles over only when the lease has no rate). Allowed miles follow Money's rule: miles a year x days since start / 365, stopping at the collection date. The linked lease wins over the allowance sensor and the manual fields; a missing or deleted lease, or one without miles a year or a start date, shows the old display with no error. Money itself is unchanged.

## [0.6.0]
- New optional car settings `annual_allowance` (lease miles a year) and `lease_end_allowance` (total lease miles), shown in the car settings form beside the allowed mileage entity. They fill the lease footer ("8,000 miles a year · 24,000 total lease allowance") when the allowed mileage sensor has no such attribute; a sensor attribute always wins. Each must be a positive number up to 200,000 or empty. Saved cars keep working without them.

## [0.5.0]
- Cars tab: a petrol car now shows what the old petrol card showed. New fuel log in the add-on's own database (`/data/ih.db`, table `fuel_fillups`, schema step 2): the Information block gets `miles per gallon`, `cost per mile` and `this month` rows beside the tyres, a small bar graph (bars = cost of each fill-up, line = price per litre) where the charge graph goes, and the last fill-up box (litres, cost, price per litre, odometer, part fill, date). Each part stays hidden while the log is empty.
- `last fill` now counts days from the date of the last fill-up (today / yesterday / N days ago); without a log it still shows the distance since refuelling.
- New routes: `GET api/cars/<id>/fuel` (read token allowed; same numbers as the old `fuel_log.stats`), and for the admin token `POST api/cars/<id>/fuel` (add a fill-up), `DELETE api/cars/<id>/fuel/<number>`, and `POST api/cars/<id>/fuel/import` (body `{"rows":[...]}`: the rows of the old `fuel_log.json`; repeats are skipped, one bad row stores nothing).
- Phone layout: status lines, range and odometer, and the gauge stay in one row of three columns on a narrow screen (smaller gauge, long text wraps); information and tyres stay side by side.
- Lease mileage bar: the allowance sensor's attributes are often text (`"24000"`); they are now read, so `24,000 total lease allowance` shows under the bar. Lighter blue bar like the old card. The yearly figure is only shown when the sensor itself has `annual_allowance`.

## [0.4.0]
- Cars tab closer to the old car card: compact top block (grey car name left, yellow UK number plate right, photo, then status lines | range and odometer | gauge); odometer shows one decimal (8069.1 mi); the Information block has label-left / value-right rows (time to full, limit, 12V battery) beside the tyres, with the 48 h charge graph (0 / 50 / 100 grid, dashed charge-limit line, `48h ago` / `now`).
- New read-only route `GET api/cars/<id>/history?hours=48` (battery, else fuel, history from Home Assistant; cached 10 minutes; the read token may use it).
- New optional car field `allowed_mileage` (settings form, source hints for bmw_cardata and vag_connect): draws the lease mileage bar (driven against allowed today, under / over, "miles a year" and total allowance when the sensor has those attributes).
- Charge and fuel history is now a table with a filter box, sortable date and expandable rows (up to 50 sessions).

## [0.3.0]
- The Cars tab now looks and behaves like the old Home Assistant car card: photo, status lines in words (doors, windows, boot, bonnet: open / closed / locked; cable in / out; last fill), range and odometer in rounded miles, round gauge with red / amber / green bands and a tick at the charge limit, time to full (`2h 15m`, charged, paused, waiting), limit, 12V battery as good / low / very low, tyre pressures in PSI at each wheel over the top-down picture (amber under 90% and red under 80% of target, "target N PSI"), a maintenance box (service, oil change, oil level) and a last charge or fill-up box. Controls and the sample / unavailable badges are unchanged.
- Car format (still contract version 1, all new fields optional, saved cars keep working): `door_fl`, `door_fr`, `door_rl`, `door_rr`, `window_fl`, `window_fr`, `window_rl`, `window_rr`, `doors_secured`, `tyre_target_fl`, `tyre_target_fr`, `tyre_target_rl`, `tyre_target_rr`, `since_refuel`, `oil_change_in`, `service_in`, `status`. The `history` field also passes on its `last` attribute. The car settings form lists every field, including the tyres, which could not be chosen before.
- Source patterns: `bmw_cardata` and `vag_connect` suggest the new fields (doors, windows, tyres and targets, tailgate, bonnet, since refuel, oil change, service, all-closures-secured); `bmw_cardata` now prefers the HV state of charge, range and vehicle mileage entities; `polestar_api` suggests cable and tyres (guesses).

## [0.2.1]
- New option `api_admin_token` (empty = off). A client that sends it as a bearer token on port 8864 may use every `api/` route the admin page uses (add, change and remove cars and saved items, bus settings, entity list), so the add-on can be set up without the page. `api_token` stays read-only.

## [0.2.0]
- Cars are now set up inside Transport (Settings > Cars): add a car, choose a source, suggest and check its entities, turn it on or off. Several cars may share a source. Sources are small files in `app/car_sources/` (vag_connect, bmw_cardata, polestar_api, ha_entities); DOCS.md explains how to add a car or a source and what to change when an integration changes.
- The separate vehicle add-ons (ih_car_*, ih_vehicle_common) and ih_polestar are removed. The Cars page no longer discovers add-ons; it reads the car list in Transport.
- New tables: `cars` in `transport.sqlite`. New API: `GET api/cars/config`, `GET api/cars/suggest`, `POST/PUT/DELETE api/cars/config`.

## [0.1.14]
- Restore the page styles. The previous release replaced `ui.css` with the vehicle panel script, so the whole page lost its styling (white on white). The old stylesheet is back, with new styles for the vehicle panel (tabs, card, gauge, tyres, history) that use the shared theme colours.

## [0.1.13]
- Discover vehicle adapters and render a shared car panel with supported controls.

## [0.1.12]
- Sort weekly bus days in calendar order.

## [0.1.11]
- Improve mobile layouts for bus and train information, show train destinations, remove the redundant heading and make navigation tabs span the page.
- Fix bus import after an empty database is created, and explain why a handover is blocked.

## [0.1.10]
- Show the existing Transport dashboard bus views and controls in the Buses tab.

## [0.1.9]
- Fix Cars dashboard card rendering and add charging-period totals.

## [0.1.8]
- Remove the separate Other cars view and use the existing Cars dashboard.

## [0.1.7]
- Reuse the Overview Cars dashboard in the Transport Cars tab.

## [0.1.6]
- Add a searchable Home Assistant entity picker for transport settings.

## [0.1.5]
- Try exchanging a refresh token when the default access setting is rejected.

## [0.1.4]
- Cache a public station directory and clarify train authentication errors.

## [0.1.3]
- Move transport setup and editing into a dedicated Settings tab.

## [0.1.2]
- Show selectable station results and lookup errors in the route editor.

## [0.1.1]
- Find train stations by name in searches and saved routes.

## [0.1.0]
- Introduce IH Transport with bus migration, Realtime Trains, vehicle and flight views.

# Setup

Install IH Transport and open its panel from Home Assistant. Access is restricted to administrators. Credentials belong in add-on settings, not in the transport page or the repository.

## Trains

Train departures come from the ih_data hub (set `data_url` and `data_token`; the Realtime Trains token lives in the hub). This add-on no longer holds a Realtime Trains token. If the hub is not set or not answering, the Trains tab shows a clear error. Search for station names in the Trains tab or when adding a saved route. Station names and codes come from a public directory downloaded in full and cached locally for 30 days; no credentials are sent to the directory provider. An internet connection is needed the first time; the last cached directory is used if a later refresh fails. The hub keeps its own cache and request limits.

## Cars and flights

## Cars

The Cars tab shows every car you have set up in **Settings > Cars**, one panel per car, all built from the same car format. Everything lives inside this add-on: there are no separate car add-ons.

**Add a car (supported source).** Settings > Cars > Add car. Choose the *source* (how the car's data reaches Home Assistant), give it a name, optional registration and fuel type, then press **Suggest entities**. Transport looks for the entities that source normally creates and fills them in; check them and fix any that are wrong. Type part of the car's name in "Only match entities containing" (for example `t_roc`) when you have more than one car on the same source. Save. You can add several cars on the same source, and **Turn off** hides a car from the Cars page without losing its setup. Only controls you choose appear, and only while the car's data is fresh.

**Sources today:** `vag_connect` (Volkswagen, checked against the real T-Roc entities), `bmw_cardata` (BMW and Mini, patterns are guesses), `polestar_api` (the Polestar HACS integration, patterns are guesses until the car arrives on 23 Dec 2026), and `ha_entities` (choose every entity yourself; works for any car).

**Add a car that has no source yet.** Use `ha_entities` and choose each entity by hand. That works at once and needs no code. To make it one click for the next car of that kind, add a source (below).

**Add a source (a developer step, about 15 lines).** Create `app/car_sources/<name>.py` with:

| Name | Meaning |
|---|---|
| `NAME` | short id stored with each car; never rename it once cars use it |
| `LABEL` | the name shown in the source list |
| `WHERE` | which integration or HACS repository supplies the data (so a future change is easy to trace) |
| `FUEL` | default fuel: electric, petrol, diesel, hybrid or unknown |
| `HINTS` | `{field: [regex, ...]}` entity-id patterns tried in order to suggest an entity for each field |
| `ACTIONS` | the same for controls (`lock`, `preheat`, `cool`) |
| `CONFIRMED` | `False` while the patterns are guesses not yet checked against real entities |
| `adapt(metrics)` | optional: convert odd values into the car format |

The fields (contract version 1; every field is optional, and a car saved before a field existed keeps working) are:

| Group | Fields |
|---|---|
| Level and trip | `battery`, `fuel` (percent shows as a round gauge), `charge_limit` (the tick on the gauge), `range`, `odometer`, `since_refuel` (km is shown as miles, rounded) |
| Charging | `charging`, `status` (short text such as "Charging", "Finished", "Paused"), `time_to_full` (minutes, shown as `2h 15m`), `cable` (`CONNECTED`, `CHARGING_CABLE_LOCKED` or `on` shows "in") |
| Closures | `doors` (overall: `on` = open, or text such as `LOCKED`/`SECURED`), `door_fl`, `door_fr`, `door_rl`, `door_rr` (open sensors, `on` = open), `windows`, `window_fl`, `window_fr`, `window_rl`, `window_rr` (`on` = open), `boot`, `bonnet` (`on` = open), `lock_state` (`locked`/`unlocked`; a binary `on` means locked), `doors_secured` (binary, `on` = everything locked and closed) |
| Tyres | `tyre_fl`, `tyre_fr`, `tyre_rl`, `tyre_rr` (kPa, bar or psi; shown in PSI), `tyre_target_fl`, `tyre_target_fr`, `tyre_target_rl`, `tyre_target_rr` (same units; a tyre under 90% of target turns amber, under 80% red; "target N PSI" is shown), `top_image` (transparent top-down photo, front at the top) |
| Maintenance | `service_in`, `oil_change_in` (days), `service_due` (older name for `service_in`; text is shown as it is), `oil_level` (percent) |
| Lease | `allowed_mileage` (miles allowed to date; optional attributes `odometer` (driven, else the car's odometer is used), `lease_end_allowance` and `annual_allowance` fill the footer line "6,000 miles a year · 24,000 total lease allowance"). Draws the lease mileage bar. |

Two optional numbers in the car settings form, `Lease miles a year` and `Total lease miles` (positive, up to 200,000), fill the footer line when the sensor has no `annual_allowance` / `lease_end_allowance` attribute. A sensor attribute wins over the setting. They are stored with the car (`annual_allowance`, `lease_end_allowance`).
| Other | `voltage_12v` (12.4 V and above "good", 12.0 V and above "low", else "very low"), `location`, `history` (rows from its `rows` attribute; its `last` attribute, an object such as `{t, kwh, cost, p, off}`, fills the "last charge session" box), `image` (the car photo) |

The Cars page lays a car out like the old Home Assistant car card: photo, then status lines (doors, windows, boot, bonnet and cable or last fill) beside range and odometer and the gauge, then time to full, limit and 12V beside the tyre pressures over the top-down picture, a maintenance box and the last session. Lines with no matching field are left out. The file is found automatically; add a test line in `tests/test_transport.py` (the source test already checks the required names and fields) and bump the version. Copy `car_sources/vag_connect.py` as the model.

**When the integration for a car changes.** If a HACS integration renames its entities or adds new ones, only that source file needs updating: change the patterns in `HINTS` or `ACTIONS` (and `WHERE`). Cars already saved keep their chosen entities, so open the car, press **Suggest entities** (it only fills empty boxes, so clear a box first to re-suggest it), check and save. Use `adapt` if a value's format changed rather than its name. Set `CONFIRMED` to `True` once you have checked the patterns against the real car.

The Cars page reads `GET api/cars` (the same format for every car), so a new source never needs a change to the panel. The 48 h charge graph reads `GET api/cars/<id>/history?hours=48` (read-only, so the read token may use it): `{points:[[ms,value],...], limit, hours}` from the Home Assistant history of the car's `battery` (else `fuel`) entity, cached for 10 minutes. The charge history is a table with a filter box, a sortable date column and rows that open for the rest; it needs the `history` entity's `rows` attribute.

The existing Overview / Cars dashboard remains in the Cars tab during migration, including charging and fuel history. Registration numbers and private entity IDs stay in Home Assistant and in this add-on's data.

**Flights from the ih_data hub.** A saved flight is a callsign (`BAW123`) or a flight number (`BA123`); use Settings > Flights > Add flight, or look one up on the Flights tab and press Save this flight. The live position (airborne or on the ground, position with an Apple Maps link, altitude, speed, heading, last contact) comes from the hub's `flights` topic (`GET /data/flights?callsign=..`, OpenSky Network anonymous API) through the same `data_url` and `data_token` as the cars and trains; with the hub not set the card says so. This add-on never calls OpenSky itself and needs no flight key. The Flights tab refreshes once a minute while open; the hub caches for 30 s and OpenSky data for 60 s.

OpenSky shows **live positions only: no schedules, departure or arrival times or delays.** A flight that has not taken off, has landed or is out of receiver range shows "Not airborne or not found". Flight numbers are converted to callsigns by the hub for common airlines only; the callsign can also differ from the flight number (letter suffixes), so enter the callsign when a number finds nothing.

**Flight schedule (0.15.0).** A flight with a date also shows its schedule from the hub's `flight_schedule` topic (`GET /data/flight_schedule?flight=..&date=..`: AeroDataBox first, Aviationstack as fallback; needs ih_data 0.16.0 or later with `aerodatabox_key` set, otherwise the card says schedules are not set up): scheduled departure and arrival times in each airport's local time (and the revised time with a delay when the source has one), both airports, terminal, gate, status, aircraft type and the source. The schedule is asked from the day the date is set up to the day after the flight (Europe/London dates; a long past flight makes no call), so a flight weeks away already shows its times; this add-on keeps an answer 10 minutes and the hub keeps it 6 hours (1 hour on the flight day). Gate and terminal are usually published only close to the day, so the card says "Gate shown nearer the day" rather than leaving a blank. The OpenSky live position is separate and unchanged: only on the flight day and the day after (or with no date), shown under "Live position". Honest limits: schedule sources have small free quotas (the hub caps calls and serves the last answer with a notice when a limit is reached); a codeshare number can show nothing; a flight number with several legs shows the first leg; a flight without a date shows no schedule.

**Flight date.** A saved flight can have an optional date (Settings > Flights > Add flight, "Flight date"; the card shows it as, for example, Fri 30 Jul 2027). With a date OpenSky (through the hub) is asked only on the flight day and the day after, by the Europe/London calendar date, so a flight that crosses midnight is still covered; the schedule is asked earlier (see above). Before the flight the card says "Flight on <date> · in N days" and afterwards "Past flight" (no hub call at all). Without a date the card behaves as before. `GET api/flights` and `GET api/flights/status?callsign=..&date=yyyy-mm-dd` return `date`, `phase` (`upcoming`, `active`, `past` or `undated`), `days_until`, `schedule` and `schedule_available`; both are read-only.

**Home Assistant entities were removed from flights (0.14.0, on purpose).** Flights no longer take status, departure, arrival or time entities. Flights saved earlier still load: their entities are dropped when read, and one saved without a callsign stays on the Flights tab as "Add a callsign to track this flight" (Edit it in Settings to add one). Cars, buses and trains are unchanged.

**Car state from the ih_data hub (optional).** Set `data_url` and `data_token` (an entry for this add-on in ih_data `clients`) and map the car in ih_data's `cars` option under its name in lower case with `_` for spaces. Fields the hub returns replace the Home Assistant reading of the same field; tyres, pictures, location, history, lease and controls are not in the hub and stay as they are. With the hub unset or unreachable nothing changes.

**Train departures (ih_data hub, required for trains).** With `data_url` and `data_token`, train departures are read from the hub's `rail` topic (it holds `rtt_api_token`). There is no direct Realtime Trains fallback. The station directory is still downloaded by this add-on.

## Car map, tab order and "my car"
If a car reports `latitude` and `longitude`, the card shows a map beside the car picture. The tiles come through this add-on (`GET api/map/tile/<z>/<x>/<y>`), which fetches them from `map_tile_url` (default OpenStreetMap) and caches them in `/data/maptiles` for 30 days (3000 tiles at most). Option `map_enabled: false` turns it off. Reorder and "This is my car" are stored in the browser (`localStorage`), per device.

## Fuel log (petrol and diesel cars)

Fill-ups are kept in the add-on's database (`/data/ih.db`, table `fuel_fillups`). With the admin token: `POST /cars/<car id>/fuel` with `{"date":"2026-11-08","litres":30,"cost_gbp":45.5,"odometer":18000,"full":true}` adds one (`odometer` optional, `full` false for a part fill); `DELETE /cars/<car id>/fuel/<number>` removes one; `POST /cars/<car id>/fuel/import` with `{"rows":[...]}` loads the list of an old `fuel_log.json` (same field names) and skips rows already stored. `GET /cars/<car id>/fuel` returns the numbers the Cars tab shows: `mpg` and `ppm` (mean of the latest three full-tank intervals), `month_cost`, `series` (last 12 fill-ups), `last`, `avg_ppl`.

## Bus dashboard

The Buses tab has four views. **College bus**: live status for the morning bus and the bus home (read from the entities the bus job publishes) and the usual weekly buses, with search and filters. **Double-decker**: the promise summary, the journey history and the controls to record a bus type. **Look up**: pick a stop to see the next usual buses there, and/or enter a route number to see the buses on the road now (live buses need `data_url` and `data_token`: they come from the ih_data hub `bus` topic, which holds the Bus Open Data key; the usual buses are the ones saved for the college runs, not a full timetable). **Watches**: add, edit and remove scheduled watches (name, direction, days, stop and usual time). A watch is stored in the Transport bus settings: To college in the morning schedule, To home in the return leg's fixed schedule (which replaces the lesson-end rule for that day). Only a bus job that reads the Transport settings uses them, i.e. the Transport runner once it is switched on; the IH Jobs bus job keeps its own settings until you move it over. The four output entities default to `sensor.college_bus_ih`, `sensor.college_bus_home_ih`, `sensor.college_bus_promise_ih` and `sensor.college_bus_schedule_ih`; change them under Settings > Bus route settings if needed. The settings below are for the optional bus-runner handover.

## Move buses from IH Jobs

1. Set IH Jobs' `files_token` and enable its internal HTTP port. Set `jobs_url` and the matching `jobs_token` in Transport's add-on settings. Keep both add-ons running.
2. Switch the IH Jobs `bus_watch` job off and ensure any older host bus loop is also stopped. Transport starts with `bus_mode` disabled. Never run two live bus writers.
3. Open Transport inside Home Assistant as an administrator and open **Settings**, choose **Move the bus job from IH Jobs**, then **Import from IH Jobs**. It copies the supported route settings, route files, history, sessions, type cache and manual type answers. The import refuses to overwrite Transport bus data.
4. Enter the Bus Open Data API key as `bods_api_key` in Transport's add-on settings. Review the route settings in the Settings tab. The existing output entity IDs are retained. Create a bus journey card and choose those existing entity IDs to display them.
5. Set `bus_mode` to `preview` and review the runner status. Preview does not publish HA states. When ready, set it to `live`; the add-on checks the IH Jobs status before every live pass and blocks if the old job is live or its status is unavailable. Leave IH Jobs accessible for this check. Use normal add-on controls to apply setting changes.

Custom feed, fleet and webhook URLs are not imported because they can contain credentials. The runner uses the default BODS feed and vehicle lookup; any custom webhook or fleet integration requires separate work before switching over. The IH Jobs dashboard generator can remain enabled because it reads the same output entities. Import is a snapshot: do not change bus answers in Jobs after taking the final snapshot.

## Private API

The unpublished port 8864 offers `GET /healthz` and a bearer-token-protected read-only API. Set a nonempty `api_token` before using it. To also change settings by API (add or remove cars, saved items, bus settings), set `api_admin_token` and send it as the bearer token; routes are the page's, without the `/api` prefix (for example `POST /cars/config`). Keep this token private; leave it empty to turn writes off. The administrative panel is served through Home Assistant ingress on port 8865.

## Broker

With `broker_url` (Orchestrator address) and `broker_key` (this add-on's module key) set, the add-on asks the Orchestrator broker first for these shared values, at start and every minute. The Orchestrator must hold this add-on's registration (`app/manifest.json`), list each name in `broker_secrets` (source below) and allow `ih_transport`. Both options empty (default) = broker not used.

| Option | Broker secret name | Source | Address option |
|---|---|---|---|
| `bods_api_key` | `bods_api_key` | `ih_data.bods_api_key` | none |
| `ai_layer_token` | `ai_layer_api_token` | `ih_ai_layer.api_token` | `ai_layer_url` |

- A broker value is used only when it equals the option, or the option is empty. If it differs the option stays and the log says `differs`.
- The AI Layer address is taken from the broker only when `ai_layer_url` is empty and the token is the broker's. A filled address is never replaced.
- With the broker on, an empty `ai_layer_token` is filled, so the AI Layer lookups that were off for lack of a token start to run.
- Broker off, not answering or not allowed: the options are used, as before. No value is ever logged.

## Station data attribution

Station names and CRS codes are downloaded from [UK railway stations](https://github.com/davwheat/uk-railway-stations), by davwheat, based on [Trainline EU station data](https://github.com/trainline-eu/stations) and its listed sources. The data is licensed under the [Open Database License](STATION-DATA-LICENCE.txt). The locally cached copy contains only names and CRS codes.

### Linking a car to a Money lease
In the car settings, choose a **Lease** (optional). Transport then reads miles a year, start date, collection date and the excess mile rate from that Money contract and shows miles over or under the allowance, plus the over-mileage cost. Clear the dropdown to go back to the allowance sensor and manual fields.

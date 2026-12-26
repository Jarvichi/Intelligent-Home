# Changelog

## [0.6.3] - 2026-12-26
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.6.2] - 2026-12-24

- "Valve warm, room cold": one cold stretch is now one event. It was logged again on every check, so the count kept rising; existing overlapping copies still inside the history window are merged.
- Warm-up learning: a run stored while still heating is completed later, so minutes per degree no longer comes from the first half hour only.

## [0.6.1] - 2026-12-24

- Fix config.yaml: `sensors: [str]?` was not valid YAML, so the store could not read the add-on and offered no update after 0.4.1.

## [0.6.0] - 2026-12-20
- New read-only check "valve warm, room cold" (task 692): a radiator valve hidden behind furniture can report its target while the room is still cold. For each entry in the new option `valve_checks` (name, climate, room_sensor, optional target helper) the add-on replays history every run and logs an event when the valve reads at/above target minus 0.3 (or is idle) while the room sensor is at least `valve_gap_c` (default 1.0) below target for `valve_gap_min` (default 30) minutes, with the boiler (`boiler_entity`) on 15 min or more in that time. Events are kept in the add-on's own database (table `valve_events`) and shown in a new table on the page and as `valve_vs_room` on `/insights`. No notification, no setpoint change, no service call.

## [0.5.0] - 2026-12-19
- New: room temperature per room. The room-to-sensor map is read from Home Assistant areas (temperature sensors and climate valves in each area; `room_temp_exclude` skips ids containing a word, default `underfloor`; `room_temp_rooms` overrides a room's sensors, valves or target entity). Room temperature = mean of the free-standing sensors, else the mean of the valves (they read warm by the radiator).
- Live mode publishes `sensor.room_temp_<room>`. Dry mode computes only. A new table keeps readings, source and error (60 days).
- Dry-run nudger: logs and shows the setpoint it would ask for (target + gain x error, clamped). It sets nothing; no service call exists in the add-on.
- UI page: new Room temperature table (temperature, source, target, error, would-set).

## [0.4.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.4.0] - 2026-12-08
- Fire times come from IH Data (`/data/fires`, read from the Fire Advisor) instead of the typed-in `fire_starts` option, which is removed. New options `data_url` and `data_token`. If IH Data cannot be reached the last list is kept; at first start it is empty.

## [0.3.2] - 2026-12-08
- No skipped-climate words are built in any more: `exclude` is empty by default and is set in the add-on options after install (nothing household-specific in the repo). An empty `exclude` skips nothing.

## [0.3.1] - 2026-12-08
- The kitchen and dining room underfloor heating are now included by default (they were skipped, so those rooms never showed). Their `hvac_action: cooling` is read as heating. Put `underfloor` in `exclude` to skip them again.
- The rooms are now set in the add-on config. New option `heating_rooms` (name, climates, optional target helper) replaces the room lists that were written in the code; its climates are also the rooms analysed when `rooms` is empty. New options `boiler_entity`, `nest_entity`, `weather_entity`.
- DOCS.md now explains every option, what empty means and what the add-on finds on its own.

## [0.3.0] - 2026-12-07
- Heating analysis ported from the old claude_scripts (task #519): warm-up race, observed Nest schedule, daily heating table, gas per degree-day, boost comparison (library) and a read-only warm-room status. New `heating` key on `/insights` and a new `/heating` endpoint (bearer token). History reads only: no TRV or boiler write, no service call. The old warm_room hold-the-Nest loop is NOT ported.
- New options: `heating_every_min` (60), `gas_prefix` (found automatically), `fire_starts` (list of fire start times, optional).

## [0.2.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.3] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.2] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

## 0.2.1

- Run and retry database backups independently of insight calculation and sensor publishing.

## [0.2.0] - 2026-11-25
- New read-only UI page (ingress port 8813, admin only): warm-up minutes per room with a bar, suspect valves with last-change time, mould risk per humidity sensor, mode, last run, rooms analysed, history days. Shows in the IH Jump-to row.
- Frozen-valve entries now carry a `since` time (additive; existing API keys unchanged).
- Port 8812 API and api_token endpoints unchanged.

## [0.1.0] - 2026-11-19
- First version: learned warm-up minutes per room, frozen-valve check, mould risk. Read-only. Dry by default.

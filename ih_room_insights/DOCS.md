# Room Insights

## What it does
Every `interval_min` minutes it reads the last `history_days` days of each TRV (`climate.*`) and each humidity sensor.
1. **Warm-up learning.** A run = consecutive readings with `hvac_action: heating`. Runs of 20 min or more that rose 0.5 C or more give minutes per degree. The median of the last 20 runs per room is kept in `/data/ih.db`. Output: `sensor.ih_warmup_<room>` = minutes to reach the TRV's own target from now (0 = reached). Reference: the office warm-up of 19 Oct (18.3 to 21.5 C in about 80 min, about 25 min per degree).
2. **Frozen valve.** `sensor.ih_frozen_valves` = number of suspect rooms (list in attribute `rooms`). Suspect = reading unchanged for `frozen_hours` (6) while the valve calls for heat or is 1 C or more below its target, or unavailable that long.
3. **Mould risk.** `sensor.ih_mould_risk` = `ok`, `watch` (above `mould_pct` now) or `high` (above for `mould_hours` without a break). Per-sensor detail in attributes. A row only: no push, no sound.

## Safety
No service calls exist in the code. The only writes are the three kinds of sensor above, and only in `mode: live`. In `dry` it computes and logs only. Excluded: the hall Nest (used for the heating analysis instead) and any word you list in `exclude`. The electric underfloor climates (kitchen, dining room) ARE included; the add-on reads their `hvac_action: cooling` as heating.

## Options
Every list option may stay empty: empty means "find them yourself". You only fill one in to override that.

| Option | Default | What it does |
|---|---|---|
| `mode` | dry | `dry` computes and logs only. `live` also publishes the sensors. |
| `api_token` | (set by you) | Bearer token for `/status` and `/insights`. `/healthz` is open. |
| `interval_min` | 15 | Minutes between runs (5-1440). |
| `history_days` | 14 | Days of history read (2-60). |
| `frozen_hours` | 6 | Hours with no change before a valve is suspect. |
| `mould_pct` / `mould_hours` | 70 / 2 | Humidity level and how long it must stay above it for `high`. |
| `rooms` | empty | Climate entities to analyse. Empty = every `climate.*` that is not unavailable and not excluded: the TRVs and the underfloor heating (kitchen, dining room). The hall Nest is never in this list. |
| `exclude` | empty | Words; a climate whose entity id contains one is skipped. Empty skips nothing. Set the words in the add-on options after installing; the repo carries no household names. |
| `humidity_sensors` | empty | Empty = every sensor with device class humidity. |
| `heating_every_min` | 60 | Minutes between the heavier heating analysis runs. |
| `gas_prefix` | empty | Start of the gas meter entity names. Empty = found automatically from the entity list. |
| `data_url` | empty | Address of the IH Data add-on (for example `http://<host>:8870`). Room Insights asks it for `/data/fires` (when the log burner was lit) so those days are not blamed on the boiler. Empty = no fires known. |
| `data_token` | empty | A client token from IH Data's `clients` option. |
| `heating_rooms` | empty | THE room list. Each row: `name` (shown in the race table), `climates` (one or more climate entities, e.g. both radiators of a bedroom), `target` (optional input_number holding that room's target, used by the boost comparison). Its climates are the rooms analysed when `rooms` is empty. Nothing is written in the code. |
| `room_temp_rooms` | empty | Optional overrides for the per-room temperature. The room-to-sensor map comes from HA areas; each row `room` (area name), optional `sensors`, `valves`, `target` (input_number; default `input_number.heating_target_<room>`) replaces the area-derived value. |
| `room_temp_exclude` | empty (built-in `underfloor` when empty) | Entity-id words to skip when building the map. |
| `room_temp_gain`, `room_temp_min`, `room_temp_max` | 0.5, 5, 25 | Dry-run nudger: would-set = target + gain x (target - room temperature), clamped. Logged and shown only; nothing is sent to a valve. |
| `boiler_entity` | empty | Boiler on/off sensor for the race and heating days. Empty = that analysis is skipped. |
| `nest_entity` | empty | The hall thermostat (schedule and warm-room status). Empty = skipped, and no climate is left out of the room list because of it. |
| `weather_entity` | empty | Weather entity for degree-days. Empty = skipped. |
| `valve_checks` | empty | List for the "valve warm, room cold" check. Each item: `name`, `climate` (the radiator valve), `room_sensor` (a temperature sensor in the room), optional `target` (a helper holding the wanted temperature; empty = the valve's own target). Empty list = check off. |
| `valve_gap_c` | 1.0 | How many degrees the room sensor must be below target to count. |
| `valve_gap_min` | 30 | For how many minutes that must last. |

**Valve warm, room cold.** A valve behind furniture can read its target while the room is still cold, and close early. An event is logged when the valve reads at or above target minus 0.3 (or is idle) while the room sensor is `valve_gap_c` or more below target for `valve_gap_min` minutes, with `boiler_entity` on for 15 minutes or more in that time (a cold room with the boiler off is normal). Events are kept in the add-on's database and shown in a table on the page. Read-only: no notification, no setpoint change.

## After install (Andrew)
Set `api_token`, turn on auto_update in the Supervisor page of the add-on. Boot is auto and the watchdog is set in config.yaml. Dry first: read the log, then switch to `live`.

## Rollback
Stop and uninstall. Delete the three sensor kinds if you want (they are plain states and vanish on a Home Assistant restart).

## Restore
Stop the add-on. Copy the newest file from /data/backup over /data/ih.db, delete ih.db-wal and ih.db-shm, start the add-on.

## Page (0.2.0)
The add-on has a read-only page in the Home Assistant side panel ("IH · Room Insights", admin only, ingress port 8813). It shows the mode, last run, rooms analysed and history days; a rooms table with learned minutes per degree and minutes to reach the target from now; suspect valves with the time their reading last changed; and mould risk per humidity sensor. It has no controls. The page answers only the Home Assistant ingress gateway and never shows the api_token, options or any Home Assistant token. Port 8812 and its api_token endpoints are unchanged.

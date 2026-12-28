# House (prototype)

A single page in the Home Assistant side panel ("IH · House", open to every household user; the household controls work for everyone, other changes are admin only). It reads Home Assistant states through the add-on's own API access and shows them in one consistent layout. Missing entities show a "not available" state, never an error. A prototype banner is always shown.

## Tabs (one registry)
Tabs are listed once in `TABS` in `app/house.py` (slug, title, icon, builder). Adding a tab = one entry there plus a drawing function in `app/ui/house.js` (`RENDER`). A builder that fails only blanks its own tab.

| Tab | Shows | Source |
|---|---|---|
| Today (first tab) | Date and festive line, weather (now, 6 hours, 2 days), birthdays in 14 days, lights on per floor with links to the Floorplan dashboard, link to IH Transport (admins only), the to-do list | `sensor.weather_forecast_best` or `sensor.weather_forecast`, `weather.forecast_home`, IH Jobs `/plugin/birthdays_feed`, `light.*` with the floor registry |
| Status | Needs-a-look list and one card per other tab (who is home, heating headline, batteries due, security, networks, energy). Cards open their tab. | the other tabs |
| Bedtime | House check (lights, doors, alarm, TVs and music, plugs, oven, bins) and the household controls | `sensor.bedtime_check` and the entities listed under Household controls |
| Heating | A card per room: temperature, target, heating / below target / check valve, minutes to target, mould and stuck-valve headline; the warm-up race (minutes per room on the last boiler run, and the usual time) | `climate.*`, Room Insights sensors (`sensor.ih_warmup_*`, `ih_mould_risk`, `ih_frozen_valves`), `sensor.heating_race` |
| Where | Who is home and in which room | Where add-on `/where` (options below); falls back to `person.*` (home or away only) |
| Batteries | Forecast (search, Area, Kind, Clear), audit (tap a row), spare stock steppers, swap log | `sensor.battery_forecast`, `battery_audit`, `battery_swap_log`, `input_number.battery_stock_*` |
| Security | Motion-while-you-were-out warning (with Dismiss), locks, door/window contacts, alarm panels | `lock.*`, `binary_sensor` door/window/garage_door/opening, `alarm_control_panel.*` |
| Energy | Power now, electricity and gas used and cost today, week and month cost, current price, next 24 hours of prices and the cheap slot, saving and free electricity sessions, 24 hour demand and gas graphs. Dishwasher and oven cards (state, programme, progress, time left, door, oven temperature). Admins also get **Start overnight wash** (asks first) | Octopus Energy entities found by name pattern (export meters skipped); recorder history, re-read every 5 minutes; Home Connect dishwasher and oven entities; `script.overnight_wash` |
| Networks | Zigbee device count, offline devices, weakest signal; connectivity sensors. WiFi, Thread and Matter are placeholders | entities with `linkquality`/`lqi`; `binary_sensor` connectivity |

## Household controls
`POST /api/action {action, value?, confirm?}` (JSON only). It answers only the ingress peer and only a request with `X-Remote-User-Id`; any signed-in user may use it. The client sends a name; it cannot choose a service or entity. Nothing here is on the Kindle port.

| Action | Does |
|---|---|
| `lock_up` (needs `confirm`) | `script.bedtime_lock_up` |
| `alarm_night` (needs `confirm`) | `alarm_control_panel.alarm_arm_home` on `alarm_control_panel.intrusion_detection_system` |
| `wake_time` (`value` HH:MM) | `input_datetime.wake_up_time` |
| `wake_on`, `wake_off` | `automation.wake_up_light_sunrise_before_the_wake_time` |
| `pause_ads` | `script.pihole_pause_toggle` |
| `halloween_on`, `halloween_off` | `input_boolean.halloween_mode` |
| `dismiss_motion` | `script.dismiss_away_motion` |

The away-motion warning reads `input_boolean.away_motion_alert` and `input_text.away_motion_log`. It shows while latched, whether or not anyone is home.

## Battery stock (admins only)
`POST /api/battery/stock {type, delta}` moves `input_number.battery_stock_<type>` by an integer delta (not 0, within 50), never below 0 or above the helper's max. It touches no other entity and answers only the ingress peer and only for admins (403 otherwise). Admin = owner or the system-admin group, looked up with `config/auth/list` and cached 60 s; if the lookup fails nobody new is treated as admin. Non-admins also do not get the Networks tab.

`POST /api/overnight_wash {confirm: true}` runs `script.overnight_wash` and nothing else. Same rules: ingress peer and admins only.

## Options
- `exclude`: words; a climate whose entity id contains one is left out of Heating (for example the car climate).
- `where_url` (default the Where add-on's internal address) and `where_token` (its `api_token`). Empty token = the Where tab shows home/away from `person.*` only.

- `jobs_url` (default the IH Jobs internal address) and `jobs_token` (its `files_token`), for birthdays on Today. Empty token = "not available". Note that `files_token` also lets its holder run IH Jobs tasks and write plugin files; this add-on only reads the birthdays feed.

- `kindle_token` (optional password). Empty = the Kindle page is off (port 8882 not opened). Set it to any long random string; the display add-on sends it as `?t=` or a bearer header.

## Kindle page
`http://<this add-on>:8882/kindle?mode=heat|doors|alarm&floor=ground|first|second&t=<kindle_token>` (floor slugs come from the plan file; `floor=all` shows every floor exploded). One isometric floor, rotation locked, black on white, with one summary row per room under it; the floor buttons and Back are drawn by the display add-on. Read-only: the port answers GET for `/kindle`, three assets and `/api/house` (floor plan overlay and alarm panels only). Keep the port on the home network; never forward it.

## After install
Set `where_token` and `jobs_token`, turn on auto_update in the Supervisor page of the add-on. Boot auto and the watchdog are in config.yaml.

## Not done
Cars and Buses are out of scope (IH Transport has them). Heating has no controls and no history charts. The non-Zigbee networks are placeholders. The Jobs Batteries page stays until parity is proven.

## Restore
Nothing to restore: the add-on keeps no data. Uninstall to remove.


## Floor plan config
The Floor plan tab reads `floorplan.json`. Start from the shipped default (`app/floorplan.default.json` in the add-on repository), save a copy as `/share/ih_house/floorplan.json` and edit it. A copy that is not valid JSON or has no floors is ignored and the shipped plan is used.

**Editor tab (admins only).** Instead of editing the file by hand: pick a floor, choose *Draw room* and click the corners (double-click or *Finish room* to close), drag the blue corner dots to adjust, then name the room and pick its areas and sensors on the right. *Add door* (hinge, then far end), *Add window* (both ends) and *Add doorway* (both ends of a gap with no door, stored as `<line data-doorway="name" x1 y1 x2 y2/>`) go on walls. Drag a wall in *Move corners* to move both corners (walls sharing them follow). *Snap to walls* (on by default) snaps points to wall corners and to the nearest spot along a wall; *Snap to grid* snaps to 10 units otherwise. Unsaved edits are kept as a draft in the browser (restored after a reload with a *Discard* button, cleared on Save) and leaving the page warns first. *Preview* hides the handles; *Check* asks the add-on to validate the draft; *Save* writes `/share/ih_house/floorplan.json` after copying the old file to `floorplan.json.bak-<date-time>` (the last 5 are kept). To roll back, copy the newest `.bak-` file over `floorplan.json`. Other things in the file (furniture details, extra drawing parts) are kept as they are. The add-on needs `/share` mapped read-write for this.
- `floors[].svg`: one `<polygon data-room="KEY" points="...">` per room; stairs are `<rect class="stairs">`.
- `rooms.KEY.name`, `label` ([x, y] for the name), `areas` (HA area names or Where room names that belong to the room).
- `rooms.KEY.entities`: optional `climate` [ids], `temperature` id, `fire` id, `motion` [ids], `openings` [{entity, kind: door|window}]. Sensors in an HA area are found without listing them.

## 3D floor plan
The Floor plan tab has a 2D / 3D switch (2D is the default and unchanged). 3D is drawn by `app/ui/house-iso.js` from the same `floorplan.json`: each `<polygon data-room>` becomes a slab with walls (one wall height, adjustable), `rect.stairs` become treads, `data-door` and `data-window` marks sit on the wall they touch. Walls facing the viewer are see-through (or cut low, or full: your choice) and recomputed at every rotation. The view can be panned, zoomed, turned and focused on a room (mouse, touch or keyboard: arrows, +/-, Q/E, 0). Data sources are the same as 2D (api/house floor tab). No WebGL or canvas, so any browser works. Clicking a room shows its detail card. Doors or windows whose line is not on a room edge are not drawn in 3D.

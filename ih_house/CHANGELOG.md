# Changelog

## [0.21.2] - 2026-12-29
- Energy tab: the price chart and list no longer round a price twice (0.133488 showed 13.4p, now 13.3p).
- Energy tab: the 24 hour graphs end with the sensor value now ("Latest", last point of the line, "Now" row in the list), so they match the figures above.
- Energy tab: the gas graph title says that the daily total starts again at midnight.

## [0.21.1] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.21.0] - 2026-12-28
- Heating tab: **Warm-up race** section, moved from the Overview. Minutes from boiler on until each room reached its target, with the usual time. Read from `sensor.heating_race`; read only. Part of the House parity work (7/7).

## [0.20.0] - 2026-12-28
- Energy tab (part of #772): dishwasher and oven cards (state, programme, progress, time left, door, oven temperature). Appliances are found by the kind of entities they have; no serial numbers in the code.
- **New write, admins only:** a "Start overnight wash" button that asks first. `POST /api/overnight_wash` can only run `script.overnight_wash`. Part of the House parity work (6/7).

## [0.19.0] - 2026-12-28
- Security tab: new **Activity** section (part of #772), like the Overview Activity view: motion in the last 3 hours and how recent per room, grouped by floor-plan floor, with motion detected now and the room doors. Read only. Uses `sensor.activity_*`, `sensor.motion_recency_*`, motion/occupancy detectors and door sensors. The Kindle page data is unchanged.

## [0.18.0] - 2026-12-28
- **Today** is now the first tab and the one the page opens on. Above the to-do list: date and festive line, weather now, next 6 hours and next 2 days, birthdays in the next 14 days, and lights on per floor (tap a floor to open the Floorplan dashboard). Admins also get a link to IH Transport (cars and buses). Part of the House parity work (2/7).
- New options `jobs_url` and `jobs_token`. **Set `jobs_token` to the IH Jobs `files_token`** (needs ih_jobs 0.56.0 or newer); until then birthdays show "not available".

## [0.17.0] - 2026-12-28
- New **Bedtime** tab: a house check (lights, doors, alarm, TVs and music, plugs, oven, bins, from `sensor.bedtime_check`) and controls: lights off and lock up, set alarm night (both ask first), wake-up time and on/off, pause ads, and Halloween mode (October and 1 November, or while on).
- **Security** tab: "Motion while you were out" warning with Dismiss. Not sent to the Kindle page.
- **Access change:** every signed-in household user, not only admins, can use these controls. New endpoint `POST /api/action` runs only a fixed list of named actions. Battery stock and the floor plan stay admin only. Part of the House parity work (1/7).

## [0.16.0] - 2026-12-27
- Energy tab (part of #772): next 24 hours of electricity prices with the cheap slot, saving and free electricity sessions, and 24 hour electricity demand and gas graphs, each with a list view. Still read only; Octopus entities are found by name pattern. Export meters are now skipped.

## [0.15.0] - 2026-12-27
- New **Today** tab: one to-do list with the same conditions as the Overview dashboard's to-do rows (bins, dishwasher, free electricity, robots not run or parts worn, batteries, smoke alarm, backup, frost, Pi-hole, Home Assistant health, Kindle, tomorrow's first event, House Bot messages, oven clean, wheel spin). Robot faults and smoke or CO alarms from the urgent panel are included. Tap a row for its detail. Built in the add-on (`app/today.py`), read only. Part of the House parity work (3/7).

## [0.14.1] - 2026-12-24
- Example names in comments, tests and changelog are now neutral placeholders (task 629). No behaviour change.

## [0.14.0] - 2026-12-19
Floor plan editor (tasks #722, #723, #724, #725):
- **Fixed: the editor reloaded by itself and lost edits (#722).** Cause: the page re-fetched `/api/house` every 60 seconds and rebuilt the open tab each time, which re-created the editor from the saved file. The timer now leaves the Editor tab alone, and leaving the tab and coming back keeps unsaved edits.
- **Local draft (#722).** Every edit is saved in the browser (`localStorage`); after a reload the draft comes back with a "Restored unsaved draft" banner and a **Discard** button. A successful Save clears it. Leaving the page with unsaved edits asks first.
- **Snap to walls (#723).** New "Snap to walls" switch (on by default): while drawing or moving points they snap to existing wall corners, else to the nearest point along a wall (10 px reach), with an orange ring as the hint.
- **Doorway (#724).** New **Add doorway** tool: a gap in the wall with no door, lock or sensor (`<line data-doorway="...">` in the floor drawing). The 2D plan draws it as a gap with a thin dashed line; 3D leaves the wall as it is. The server check accepts it (valid unique name, numeric ends, not zero length). Older plans load unchanged. The Kindle pages are unaffected (they only show the page, nothing parses the drawing).
- **Drag a wall (#725).** In Move corners mode drag any wall to move both its corners; walls of any room sharing those corners follow. It also snaps (to walls, else the 10-unit grid). There is no undo in the editor yet; Discard or Check before Save.

## [0.13.0] - 2026-12-19
- New admin-only **Editor** tab: draw rooms (click corners, drag them, snap to a 10-unit grid), name them, pick Home Assistant areas and extra sensors per room (motion, temperature, fire, heating, door and window sensors), place doors (with sensor and lock) and windows on walls, add or remove floors, preview, check, and save `floorplan.json`. Nothing is saved until Save.
- Save is checked on the server first (valid floors, plain SVG shapes only, unique room keys, three or more corners, every drawn room named). A bad draft is refused and the file is left alone. The old file is copied to `floorplan.json.bak-<date-time>` and the last 5 backups are kept.
- New endpoints, admin only: `GET /api/editor`, `POST /api/floorplan` (`dry: true` only checks).
- **Access change:** the `/share` mapping is now read-write (was read-only) so the editor can write `/share/ih_house/floorplan.json`. The add-on writes nowhere else on the share.

## [0.12.0] - 2026-12-18
- 3D floor plan: new **Details** switch in the View panel (off by default, remembered per device). It draws furniture outlines, light dots (yellow when the room has a light on) and interior door swings on the floor slabs. Data is an optional `details` list per floor in the floor plan file (see `floorplan.default.json`); missing or bad entries are ignored and the 3D view looks exactly as before.

## [0.11.0] - 2026-12-15
- Family (non-admin) users can open IH · House (`panel_admin: false`, like IH Shopping). The add-on asks Home Assistant who is an admin (`config/auth/list`, cached 60 s; anything unclear counts as not admin).
- Family users can look but not change: the spare-stock - and + buttons are greyed out with "Only an admin can change this", and `POST /api/battery/stock` answers 403 for them. The Networks tab is admin only. `/api/house` now carries `me.admin`.

## [0.10.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.10.0] - 2026-12-13
- Where tab: new "Movement story" section (newest first, local HH:MM, empty state "No movement yet") from the Where add-on 0.18.0 `story`. Older Where versions simply show the empty state.

## [0.9.2] - 2026-12-13
- Floor plan: a room's own temperature sensor (`rooms.KEY.entities.temperature`) now beats the radiator valve reading, which sits by the radiator and reads low when a fire is heating the room; and while the room's fire is lit the tile is judged against the fixed limits (cold below 18, hot above 23) instead of the boiler target. Living room showed Cold with the fire going (valve 17.3, target 21, room sensor 19.3). Set the living room's `temperature` and `fire` entities in `/share/ih_house/floorplan.json`.

## [0.9.1] - 2026-12-13
- Where tab and floor plan room details show the Where add-on's rough odds per room (bar chart, open by default) and the moving line for each person, as the Where page does.

## [0.9.0] - 2026-12-13
- 3D rooms: Alex, Sam and Jo show as pixel-art figures standing in the room instead of a round photo (task #668). Anyone else keeps the round initials. A figure is dimmed when the room is only a likely guess.

## [0.8.8] - 2026-12-12
- Kindle page: the drawing sits in a fixed 800 px area (scaled to fit, centred) so the room rows below it always start at the same height, whichever floor or mode.
- Kindle page: wall height really is 80 now (the 0.8.7 merge still had 44).

## [0.8.7] - 2026-12-12
- Kindle page: wall height is now 80, the same maximum as the web page (it was 44).
- Kindle page: a room with no sensors for the chosen mode no longer says "No data": its label shows just the name and it is left out of the summary rows.

## [0.8.6] - 2026-12-12
- The status pill ("3 to check") moves up into the top bar, and tapping it opens the Status tab, which lists what needs checking.
- 2D/3D, the floor buttons and View share one row (the empty strip is gone).

## [0.8.5] - 2026-12-12
- Kindle page for the display add-on: `/kindle?mode=alarm|doors|heat&floor=<plan floor slug>` (`floor=all` draws every floor exploded). It draws one floor of the same 3D plan engine (`house-iso.js` in a new kiosk mode, plan parsing moved to `HouseIso.parsePlan`, shared with the main page) as a still, high-contrast picture for a greyscale e-ink screen (1072 px wide, no handlers, no emoji, no people pictures, no nav), plus one summary row per room (heat: temperature, target, heating; doors: door shut/open, locked/unlocked; alarm: alarm panel state, motion, doors and windows). Empty values say "No data".
- Served on its own port 8882 (new, "trusted network only") and only when the new option `kindle_token` is set. Needs the token as `?t=` or `Authorization: Bearer`; constant-time compare; GET only (never POST); serves just `/kindle`, its three assets and `/api/house` cut down to the floor plan overlay and the alarm panels.
- The ingress page is unchanged.

## [0.8.4] - 2026-12-12
- Less clutter: removed the "House" page heading, the Floor plan card title and subtitle, and the tap/drag/zoom/door-colour hint under the 3D drawing.

## [0.8.3] - 2026-12-12
- The Floor plan tab remembers how you left it on this device (browser storage): 2D or 3D, the floor shown in each, All floors or one, Exploded, the turn angle, See-through / Low / Full and the wall height.  Zoom, pan and the focused room are remembered too (as a share of the drawing, so it still fits on another screen size). A saved floor that no longer exists falls back to the default.

## [0.8.2] - 2026-12-12
- People pictures now come first from the Discord "arrived home" photos (`/media/arrivals/<name>/<name>_<n>_round.png`, the one used in the last arrival message, from `input_number.arrival_last_photo_<name>`; else photo 1). The add-on now maps `/media` read-only. Then the Home Assistant person picture, then the wall display photo, then initials.

## [0.8.1] - 2026-12-12
- 3D view: a room with lights on glows yellow (floor tint and glow, 💡 flag, in the legend). Lights belong to a room by their Home Assistant area, or by a `lights` list under the room's `entities` in the plan file.
- 3D view: doors are drawn at 84% of the wall height (they were capped at 34 units, so they looked too short on tall walls and out of scale with the wall).
- 3D view: walls are now sorted one by one across the whole floor (after all floor slabs) instead of room by room, so walls of L-shaped and other complex rooms no longer draw in front of walls that should hide them. Heat colour, hover, selection, click and focus dimming work as before; doors and windows sit with their own wall piece.
- People pictures: someone with no Home Assistant picture (Jo) now gets the round photo the wall display uses for "who is home" (`www/house-wall-profiles/<first name>.png`, read through Home Assistant `/local`). A person.* picture still wins when there is one. If no picture can be found the circle shows initials.

## [0.8.0] - 2026-12-12
- 3D floor plan now fits the screen width on a phone (viewBox scaling, no sideways scroll). Labels, people and icons grow when the drawing is shrunk so they stay readable (about 10 px).
- 3D view: drag to pan, mouse wheel or pinch to zoom (clamped), turn the plan with the Turn left / Turn right buttons (90 degree steps), Q / E keys (Shift for 15 degrees) or the right mouse button for any angle. The projection takes a yaw and the back-to-front sort works at every angle. Arrow keys pan, + / - zoom, 0 or Escape resets. Fit to width stays the default; Reset view puts everything back. Respects reduced motion.
- Focus: tap a room, or a row in "To look at", to zoom and centre on it and dim the others; tap it again to leave.
- Walls are about twice as tall. Walls facing you are see-through with a crisp top line (choose See-through, Low or Full); a Wall height slider changes the height. Doors and windows on faded walls stay visible.
- Less clutter above the plan: one caption line, heading with a segmented 2D | 3D, floors as one short row (All, Ground, 1st, 2nd) and the rotate, zoom, reset, exploded, cutaway and wall controls behind a View button. The duplicate help line is now one short line; the 3D legend names the battery and stuck-valve icons (the 2D legend is unchanged).

## [0.7.0] - 2026-12-12
- Floor plan: new 2D / 3D switch. 2D stays the default and is unchanged. 3D draws the same plan file (room polygons, doors, windows, stairs) as an isometric block model in plain SVG (no WebGL, works in any browser): floor slab and walls per room, nearest walls see-through, rooms sorted back to front.
- 3D keeps the heating colours and temperatures (rooms without a reading say "No data"), people, flags (heating, fire, motion, battery, stuck valve), door and lock icons, and door/window state: shut sensed doors are green, open or unlocked doors show a dark gap and a red swung leaf, windows are blue panes.
- 3D floor chooser: All floors (with an Exploded / stacked toggle, animated unless reduced motion is on), or one floor. Hover or focus highlights a room; click, tap or Enter opens a detail card (temperature, target, heating, people, batteries, doors/locks, notes). The "To look at" list follows the floors shown.
- New file `app/ui/house-iso.js` (geometry helpers tested by `tests/test_house_iso.py` under node).

## [0.6.2] - 2026-12-11
- Floor plan: doors and windows are drawn from the plan file (`<g data-door="id">` with leaf, swing arc and closed line; `<line data-window="id">`). A door listed under the floor's `openings` with a contact sensor and/or lock turns green when shut and shows its open swing in red when open or unlocked, and is listed under "To look at".

## [0.6.1] - 2026-12-11
- The shipped floor plan is a generic example house (two floors, seven rooms, no sensors). Copy it to `/share/ih_house/floorplan.json` and change it to match your home.

## [0.6.0] - 2026-12-11
- The floor plan is now a config file: `floorplan.default.json` holds each floor as SVG and, per room, the HA areas, Where names and extra sensors (temperature, fire, motion, doors/windows/locks, climate) that belong to it. Copy it to `/share/ih_house/floorplan.json` to change the drawing or the mapping; a valid copy replaces the shipped one, a broken copy is ignored. The add-on now maps `/share` read-only to read it.

## [0.5.1] - 2026-12-11
- Floor plan: rooms are blue (cold), orange (warm) or red (hot); emoji for heating, a lit fire and motion; bigger people with profile pictures (served by the add-on from the HA person pictures); doors, windows and locks with a red circle when open or unlocked; a "To look at" list that says what is wrong (battery level and change date, open or unlocked, stuck valve).
- Floor plan: thermostats are matched to rooms by their Home Assistant area (Jo's Room and the first-floor Bathroom were missing), short labels for the landings, WC and bathroom, labels no longer clipped, and the drawing is cropped to the house.
- Floor plan: the Snug shows its temperature from the Twinguard sensor (the room has no thermostat).

## [0.5.0] - 2026-12-11
- New Floor plan tab (task 656): the ground, first and second floor outlines from the old Floorplan dashboard, each room coloured by heating status with its temperature, people likely in the room (from Where) and a marker for batteries due soon. Read-only; the car is not shown.

## [0.4.1] - 2026-12-11
- Heating: the car's climate control (climate.garage_volkswagen_*) is never shown as a room.

## [0.4.0] - 2026-12-11
- Networks: Wi-Fi (mesh points online/offline, connected device counts from the TP-Link router sensors), Matter (devices and whether each is online, via the device registry) and Thread (network name, channel) replace the placeholders.

## [0.3.1] - 2026-12-11
- Networks: Zigbee devices come from ZHA (zha/devices over the websocket: link quality, availability), so the tab and the Status tile have real data. Where fallback: a person whose phone tracker has not reported for 3 hours shows as Unknown, not Home (Alex: respect the last update time).

## [0.3.0] - 2026-12-11
- Alex's phone review. Energy tab now shows named Octopus sources (using now, rate, today and yesterday, gas, week and month cost trackers, heating cost) instead of guessing by sensor type. Tabs are one swipeable row. Battery cards fill with the due colour; dates read like Tue 29 Dec. Networks says No data when no Zigbee devices are found. Connectivity drops raw IP addresses and the car; Security drops the car. Heating tags no longer stretch. Where wording simplified.
- Reused: existing tokens and ihFilter. New: none shared.

## [0.2.0] - 2026-12-11
- UI style guide pass. Removed the Prototype banner. The status chip shows only when something needs attention. Each item under "Needs a look" has an Open button for the tab that fixes it. Status tags carry an icon as well as colour. Batteries: sortable column headers, list header "Showing x of y batteries", "Reset filters" wording, and each battery is a card on a phone instead of hidden columns.
- Reused: ih-nav, ihFilter, ih-ui tokens. New: none shared; page-local card layout for the battery table only (phone cards are not in the shared library yet).

## [0.1.0] - 2026-12-11
- First prototype. Tabs come from one registry (`TABS` in app/house.py): Status, Heating, Where, Batteries, Security, Energy (placeholder sources), Networks (Zigbee from link-quality entities; WiFi, Thread, Matter are labelled placeholders).
- Batteries is a port of the Jobs page (forecast with filters, audit with row expand, 14 stock steppers, swap log). The Jobs page is untouched.

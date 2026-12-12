# Changelog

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
- Floor plan: thermostats are matched to rooms by their Home Assistant area (Rob's Room and the first-floor Bathroom were missing), short labels for the landings, WC and bathroom, labels no longer clipped, and the drawing is cropped to the house.
- Floor plan: the Snug shows its temperature from the Twinguard sensor (the room has no thermostat).

## [0.5.0] - 2026-12-11
- New Floor plan tab (task 656): the ground, first and second floor outlines from the old Floorplan dashboard, each room coloured by heating status with its temperature, people likely in the room (from Where) and a marker for batteries due soon. Read-only; the car is not shown.

## [0.4.1] - 2026-12-11
- Heating: the car's climate control (climate.garage_volkswagen_*) is never shown as a room.

## [0.4.0] - 2026-12-11
- Networks: Wi-Fi (mesh points online/offline, connected device counts from the TP-Link router sensors), Matter (devices and whether each is online, via the device registry) and Thread (network name, channel) replace the placeholders.

## [0.3.1] - 2026-12-11
- Networks: Zigbee devices come from ZHA (zha/devices over the websocket: link quality, availability), so the tab and the Status tile have real data. Where fallback: a person whose phone tracker has not reported for 3 hours shows as Unknown, not Home (Andrew: respect the last update time).

## [0.3.0] - 2026-12-11
- Andrew's phone review. Energy tab now shows named Octopus sources (using now, rate, today and yesterday, gas, week and month cost trackers, heating cost) instead of guessing by sensor type. Tabs are one swipeable row. Battery cards fill with the due colour; dates read like Tue 29 Dec. Networks says No data when no Zigbee devices are found. Connectivity drops raw IP addresses and the car; Security drops the car. Heating tags no longer stretch. Where wording simplified.
- Reused: existing tokens and ihFilter. New: none shared.

## [0.2.0] - 2026-12-11
- UI style guide pass. Removed the Prototype banner. The status chip shows only when something needs attention. Each item under "Needs a look" has an Open button for the tab that fixes it. Status tags carry an icon as well as colour. Batteries: sortable column headers, list header "Showing x of y batteries", "Reset filters" wording, and each battery is a card on a phone instead of hidden columns.
- Reused: ih-nav, ihFilter, ih-ui tokens. New: none shared; page-local card layout for the battery table only (phone cards are not in the shared library yet).

## [0.1.0] - 2026-12-11
- First prototype. Tabs come from one registry (`TABS` in app/house.py): Status, Heating, Where, Batteries, Security, Energy (placeholder sources), Networks (Zigbee from link-quality entities; WiFi, Thread, Matter are labelled placeholders).
- Batteries is a port of the Jobs page (forecast with filters, audit with row expand, 14 stock steppers, swap log). The Jobs page is untouched.

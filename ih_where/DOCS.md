# Where

IH Where is a read-only view of household location evidence. It reads Home Assistant states, stores a short anonymous movement timeline and returns answers; it does not run automations or send notifications.

## How it works (2.0.0): a forward filter

Each person carries a **belief** over the rooms of the house plan from one tick to the next. The belief is kept in the add-on's own database (`/data/ih.db`, table `belief`), so a restart picks up where it left off (a belief older than 12 hours is dropped). It follows Andrew's five-part model:

1. **Predict**: a person can only be where their belief allows. Without a motion edge, probability only drifts (very slowly) from a room with no sensor to a neighbour that fires nothing on entry (another room with no sensor, or a watched room whose sensor is already on). A watched, quiet room cannot be left unseen.
2. **Deduce**: every real rising edge of a motion sensor, in time order, is given to **one** person: the people at home whose belief can reach that room (the room, its neighbours, and neighbours across rooms with no sensor). One candidate: the motion is theirs (`deduced`). Several: the signal model chooses (`moved`), and only if it is clear (55% or more); otherwise the edge is shared as one event and logged as `unclear`. Nobody can have made it: it is logged as unassigned (guest, pet) and moves nobody. If everyone else is away, the one person at home takes any motion. Two edges closer than 2 s cannot be one walking person. `room_person_rules` (`room=person`) weights a fixed candidate for a sensor that is someone's only way out of their room.
3. **Triangulate**: BLE signal strength weights the rooms the belief allows and chooses among candidates. It never moves anyone alone: a room the belief rules out stays ruled out, and the answer records a `held` entry ("the room model says the dining room, but no movement led there"). Rooms with no training data are neither favoured nor excluded by the signal.
4. **Presence**: a TV, light switched by hand or hint entity in a room is a reason to stay there (the slow drift out of that room is switched off and the room gets a small weight). It is never motion and never opens a path. Absence of motion is never evidence against a room.
5. **Motion**: only real rising edges count. A sensor that stays on gives one edge.

Wi-Fi node, linked-device and iBeacon reports are weights inside the belief too (a report for a room the belief rules out is ignored); they also seed a belief nothing has placed yet. After a restart or an arrival with no saved belief, the first usable signal reading (or report) seeds the belief and the answer says "model only since the restart". A person with no tracked device (no entry in `training_devices`) is placed by motion and deduction only, and the answer says so.

**Confidence is honest.** `likely` needs a posterior of 80% or more **and** either a signal model whose accuracy was tested on held-out labels (two-fold cross-validation by labelled stretch; at least 20 windows and two rooms) or a person who was placed by a motion edge while alone at home. Anything else is `weak`, and without a calibrated model the answer shows no percentage. The Training tab and `GET /training/calibration` show accuracy per room and a reliability table.

**One room vocabulary.** The floor plan's room ids (`training_floorplan`) are the canonical rooms. Option names the plan does not know are mapped by built-in aliases (`hall` to `hallway`, `upstairs_hallway` and `bathroom_approach` to `first_floor_landing`, `top_floor_hallway` to `top_floor_landing`) and by the option `room_aliases` (`name=plan room`). Several sensors may watch one plan room. The page has a **Config health** card, and `/where` returns `config_health`: unknown room names (with the option they came from), mapped names, rooms with fewer than 3 labelled stretches, boards that logged nothing for 10 minutes, people without a tracked device and the calibration result. Unknown names also appear in `notes`.

**The page.** Each person has a badge for how they were placed (calibrated, not calibrated, motion only, held, model only since restart), a **Trail** (moved / deduced / held / corrected entries with times), a **Why this answer** panel (moved because, deduced because, held because, evidence) and a **Not here** button: pick the real room, the belief is reset and a training label is saved (people without a device get no label). The held-move count covers the last 24 hours.

Training: stand in a room, tap it on the plan (Training tab), stay about a minute; aim for at least 3 stretches per room. Options: `training_boards` (`name` or `name=text in the entity id`), `training_devices` (`person=device`, matching sensors whose id ends `_<device>_rssi`), `training_extra_links` (`room=room` pairs, e.g. the stairs), `training_keep_days`, `training_floorplan` (default `/share/ih_house/floorplan.json`, read through the `share:ro` mapping).

## Answers and room activity

Home/away comes from household on/off entities configured in `people`. If a switch is unavailable, the answer is unknown and the belief is dropped. An away answer describes what the switch says; it is not a guarantee.

Motion identifies room activity, not the person who caused it. The page lists current sensor activity under **Recent room activity**, with rooms that are in use (TV, hint, light) shown as presence, not motion. A room is named when the belief gives it 40% or more; otherwise the answer says "room unknown".

A sensor's active state is recorded once as an observation; a short pulse recovered from Home Assistant history is recorded at its rising edge. The timeline retains up to 24 hours locally and presents at most 80 recent events. Trail entries are kept for 7 days.

If an update fails for more than three polling intervals (at least 90 seconds), the page marks the result stale and the answer API returns 503 instead of serving an old location as current.

## Optional evidence

For step-by-step setup and verification, see [tracking setup](TRACKING_SETUP.md).

Each list uses `left=right` entries in the add-on configuration. The lists start empty; installing this version does not create sensors, discover personal devices or change Home Assistant.

- `room_motion_entities`: room key to HA binary motion/occupancy sensor, e.g. `office=binary_sensor.office_motion`. Adds to or replaces a recovered room mapping; repeat a room to watch it with two sensors. Sensor `on` is an observation (its rising edge); `off` is not proof that a room is empty.
- `room_tv_entities`: room key to a TV `media_player`, e.g. `lounge=media_player.lounge_tv`. A TV that is on, playing, paused or idle is Presence for that room (a reason to stay; not motion). Off, standby or unavailable gives no signal, so a Wi-Fi TV that drops off in standby is not a fault.
- `wifi_reach`: `node_room=other_room`, repeat the node room for several (e.g. `kitchen=bathroom`, `kitchen=snug`). A Wi-Fi node reading then gives half its weight to the node room and shares the other half between the rooms it also reaches, since the phone cannot tell them apart.
- `room_light_entities`: `room=light.x`, several lights per room allowed (repeat the room). A light switched on, off or dimmed recently is Presence for that room (a reason to stay and a small weight, never motion), timed from the light's last real state change (the change is ignored just after the add-on or HA starts, when last_changed is the restart time). A light that has simply been on for longer than the window keeps only a very small weight. List only lights that people switch by hand: lights switched by automations (schedules, robots, scenes or sunset timers) can mislead.
- `room_hint_entities`: `room=entity`, e.g. `lounge=input_boolean.lounge_fire_lit` or `lounge=media_player.lounge_speaker`. An entity that is `on` or `playing` is a sign the room is in use (Presence): a reason to stay, a small weight inside a belief that already allows the room. It never places a person by itself, never counts as motion and does not say who.
- `room_person_rules`: `room=person`, e.g. `top_floor_landing=resident`. Use only where that room's motion sensor is the sole way out of that person's own room. The person must be home and able to reach the room; the sensor's edges are then weighted 4 to 1 towards them when others could also have made it. Another person using the same room can be mistaken for them: that is the accepted risk.
- `room_context_entities`: room key to media player, e.g. `office=media_player.office`. Playing media is displayed as context, never as proof of occupancy or identity. A HomePod can be used this way if its playing state is available in HA.
- `person_room_entities`: person to a sensor whose state is a room name, e.g. `<person>=sensor.example_room`. This can accept an existing room estimate from a separate phone/watch proximity system. It must actually report a room; a standard `home`/`not_home` phone tracker is not a room sensor.
- `person_bssid_entities` (`person=sensor.entity`) and `bssid_rooms` (`address=room`): a phone sensor whose STATE is the connected Wi-Fi node address (for example the Companion app's BSSID sensor, `aa:bb:cc:00:00:01`). Each mesh node has its own address, so the address names that person's room; several addresses may map to one room. Addresses are matched case-insensitively with each hex group padded to 2 digits. Timed from the sensor's last CHANGE (the phone reports only on change). The phone is sticky and can lag behind the person, so the reading is only a weight inside the person's belief (it counts less as it ages, readings up to 6 hours old are kept) and never moves anyone alone; with no belief yet it seeds one. `unknown`, `unavailable`, empty or unmapped addresses give no signal.
- `bssid_firm_people` (`room=person`, repeat the room for several people; default empty = no change): only the people listed for a room get the full weight from that room's Wi-Fi node; anyone else on that node (for example a phone that joins a child's node from the next room) gets a quarter of it.
- `wifi_trackers`: person to device tracker, and `node_rooms`: reported Wi-Fi node to room. `wifi_node_attributes` selects the attribute names (the defaults include `node`, `ap` and `access_point`). Some router integrations do not expose the connected node; configuration alone does not make it available.
- `ibeacon_sensors`: person to an iBeacon estimated-distance sensor. `ibeacon_receivers` maps its `source` attribute to a room, and `ibeacon_max_distance_m` limits the accepted estimated distance (default 3 m). The beacon must be uniquely associated with the person, and the reporting receiver must be mapped. Distance, receiver selection and device association are approximate; a phone can be left behind. The add-on never provisions beacons or Bluetooth receivers. iBeacon Tracker reports the receiver with the strongest signal, not a verified room.
- `room_links`: extra adjacent room pairs on top of the doors and doorways of the house plan, e.g. `kitchen=hall`. A room with no entry in `room_motion_entities` is a sensorless room: the filter lets belief drift slowly between sensorless neighbours, and nowhere else, without an edge.
- `missed_sensor_window_s` (default 60): one motion sensor on a walk may stay silent. When motion appears in a room nobody can normally reach, and one person was last seen (edge or placement) in a room whose shortest path to it has exactly ONE sensed room between them that did not fire, within this many seconds (and at least 2 s), they move on timing alone; the trail says `a sensor on the way (hallway) did not fire; moved on timing`. Two silent sensors, or several people who could have done it, still hold. `/where` returns `missed_sensors` (room to count, 24 h) and the Config health card lists it, so an unreliable sensor shows.
- `room_aliases`: `name=plan room`, for an option name the house plan does not know. Built-in aliases cover the older default names (see above). The Config health card lists every name that is still unknown.

For room identifiers use simple names such as `living_room`; names are normalised. iPhone Companion app location is useful for home/away, but it does not by itself provide a continuous room location. Apple Watches and HomePods are not automatically person-linked room sensors in this add-on. Any optional room estimate needs an existing HA entity and appropriate setup.

## Answers

`GET /where?person=<person>` (header `Authorization: Bearer <api_token>`) returns `{person, home, room, confidence, evidence[], age_s, text}`. Each answer also carries `basis`, `calibrated`, `has_device`, `trail`, `held`, `held_24h` and `why`. Without `person`, the response also includes anonymous `activity`, `presence`, `context`, `timeline`, `config_health`, `unassigned` and sensor availability alongside `people`. `room` is null when identity cannot be established. Existing consumers should handle null rather than treating the latest anonymous room as a person's location.

`/healthz` is open. The answers endpoint returns 401 without a token, 404 for an unknown person, and 503 before the first successful update or when the result is stale. The admin-only ingress page displays the last result with a stale warning if necessary.

## Other options

Add each household member to `people` as `person=home_status_entity`; the entity must be a switch, binary sensor or input boolean. New installations start with no household-specific people or room mappings. Existing installations can recover previously recorded names and motion entity mappings from the local database when `people` is empty, but any room without a prior motion record must be configured. Explicit settings take precedence.

`api_token`, `interval_s` (30), `window_min` (10), `wifi_trackers`, `wifi_node_attributes`, and `node_rooms` are retained from the first version. Answer changes are retained for 14 days; the separate anonymous movement timeline is retained for 24 hours. Set `api_token` after installing and compare the page against real movements before relying on any inference.

## Restore

Stop the add-on. Copy the newest file from `/data/backup` over `/data/ih.db`, delete `ih.db-wal` and `ih.db-shm`, and start the add-on. Uninstalling removes the add-on; it does not change Home Assistant sensors or automations.

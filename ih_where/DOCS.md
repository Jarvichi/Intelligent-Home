# Where

IH Where is a read-only view of household location evidence. It reads Home Assistant states, stores a short anonymous movement timeline and returns answers; it does not run automations or send notifications.

## Room model and training (0.20.0)

The room answer comes from one predictor. Inputs: the signal strength (RSSI) each BLE proxy board hears from each tracked device, motion/door/lock changes, the house map (`training_floorplan`, default `/share/ih_house/floorplan.json`, read through the add-on's `share:ro` mapping) and, as extra evidence, Wi-Fi node, linked-device, iBeacon, light and TV reports. It learns from labels you tap on the **Training page** (link at the top of the main page): stand in a room, tap it on the plan, stay about a minute; aim for at least 3 stretches per room. Options: `training_boards` (`name` or `name=text in the entity id`), `training_devices` (`person=device`, matching sensors whose id ends `_<device>_rssi`), `training_extra_links` (`room=room` pairs, e.g. the stairs), `training_keep_days`. Confidence is the model's share for the best room, not a calibrated probability. Where the older text below mentions rule-based odds, elimination, stay-put, route previews or the movement story, those were replaced by this model in 0.20.0.

## Answers and room activity

Home/away comes from household on/off entities configured in `people`. If a switch is unavailable, the answer is unknown. An away answer describes what the switch says; it is not a guarantee.

Motion identifies room activity, not the person who caused it and not whether anyone is still present. If several people are home, or anyone else's home status is unknown, anonymous motion is shown once under **Recent room activity** and, without person-linked evidence, a home person is given the best room as a `weak` guess (a room beats "unknown", even when unknown has the higher share in the odds); "room unknown" is only said when no room has any evidence. If every other resident is known to be away, recent motion is a likely indication for the remaining resident, subject to visitors and other motion sources.

Person-linked Wi-Fi, room and iBeacon reports can suggest a room. A report means a device was observed, not that its owner must be there; motion in the same room provides supporting but anonymous evidence. No combination is called certain. Reports older than `window_min`, unavailable sensors and conflicting person-linked room reports are not used to select a room. The page lists unavailable motion sensors and keeps historical motion clearly separate from current activity.

A sensor's active state is recorded once as an observation; a short pulse recovered from Home Assistant history is recorded at the end of that motion period. The timeline retains up to 24 hours locally and presents at most 80 recent events. Earlier events will only exist from the time this version begins recording them.

If an update fails for more than three polling intervals (at least 90 seconds), the page marks the result stale and the answer API returns 503 instead of serving an old location as current.

## Possible routes: test mode

The page can display experimental route suggestions, separately from the answers. Configure `room_links` for adjacent rooms and a recent person-linked device source. For example, `kitchen=hall` connects the rooms in both directions. The tracker follows later motion along those connections only while its conservative ambiguity checks pass; untracked or unknown residents, competing routes and near-simultaneous events can prevent a suggestion. A route is only a possibility, can be caused by someone else, and never changes the location answer. Tracks are kept in memory and expire after the motion window or a restart.

## Optional evidence

For step-by-step setup and verification, see [tracking setup](TRACKING_SETUP.md).

Each list uses `left=right` entries in the add-on configuration. The lists start empty; installing this version does not create sensors, discover personal devices or change Home Assistant.

- `room_motion_entities`: room key to HA binary motion/occupancy sensor, e.g. `office=binary_sensor.office_motion`. Adds to or replaces a recovered room mapping. Sensor `on` is an observation; `off` is not proof that a room is empty.
- `room_tv_entities`: room key to a TV `media_player`, e.g. `lounge=media_player.lounge_tv`. A TV that is on, playing, paused or idle counts as a room signal like motion (someone, not who). Off, standby or unavailable gives no signal, so a Wi-Fi TV that drops off in standby is not a fault.
- `wifi_reach`: `node_room=other_room`, repeat the node room for several (e.g. `kitchen=bathroom`, `kitchen=snug`). A Wi-Fi node reading then gives half its weight to the node room and shares the other half between the rooms it also reaches, since the phone cannot tell them apart.
- `room_light_entities`: `room=light.x`, several lights per room allowed (repeat the room). A light switched on, off or dimmed recently is a weak room signal like motion (someone, not who), counted at half the motion weight and timed from the light's last real state change (the change is ignored just after the add-on or HA starts, when last_changed is the restart time). A light that has simply been on for longer than the window is not evidence of presence: it keeps only a small flat weight (0.2, never more than half the strongest other room) and never beats fresher motion, Wi-Fi or device reports. A light switched off counts only as a short 'someone was here' event at that time. List only lights that people switch by hand: lights switched by automations (motion lights are harmless, but schedules, robots, scenes or sunset timers) can mislead.
- `room_hint_entities`: `room=entity`, e.g. `lounge=input_boolean.lounge_fire_lit` or `lounge=media_player.lounge_speaker`. An entity that is `on` or `playing` is a sign the room is in use. It only tilts the stay-put odds between sensorless neighbours (4 to 1); it never places a person by itself and does not say who.
- `room_person_rules`: `room=person`, e.g. `landing=resident`. Use only where that room's motion sensor is the sole way out of that person's own room. The person must be home. Later motion along `room_links` is followed as them; answers are `weak` and say they were followed. Another person using the same room would be mistaken for them: that is the accepted risk.
- `room_context_entities`: room key to media player, e.g. `office=media_player.office`. Playing media is displayed as context, never as proof of occupancy or identity. A HomePod can be used this way if its playing state is available in HA.
- `person_room_entities`: person to a sensor whose state is a room name, e.g. `<person>=sensor.example_room`. This can accept an existing room estimate from a separate phone/watch proximity system. It must actually report a room; a standard `home`/`not_home` phone tracker is not a room sensor.
- `person_bssid_entities` (`person=sensor.entity`) and `bssid_rooms` (`address=room`): a phone sensor whose STATE is the connected Wi-Fi node address (for example the Companion app's BSSID sensor, `aa:bb:cc:00:00:01`). Each mesh node has its own address, so the address gives that person's room; several addresses may map to one room. Addresses are matched case-insensitively with each hex group padded to 2 digits (`aa:bb:cc:0:0:1` equals `aa:bb:cc:00:00:01`). Timed from the sensor's last CHANGE (the phone reports only on change). The phone is sticky and can lag behind the person, so this ranks below fresher motion: motion newer than the reading in a linked room (or anywhere once the reading is older than 2 x `window_min`) wins and both appear in the odds; with no other evidence the answer is `likely`, "on the X Wi-Fi node (may lag)". Readings up to 6 hours old are kept. `unknown`, `unavailable`, empty or unmapped addresses give no signal. Rooms without a node never come from this signal.
- `bssid_firm_people` (`room=person`, repeat the room for several people; default empty = no change): only the people listed for a room are placed in it by that room's Wi-Fi node. Anyone else on that node (for example a phone that joins a child's node from the next room) gets confidence `weak`, "probably upstairs, room unclear". Any newer motion or room-light change (list bedside lamps in `room_light_entities`), in any room and without a room link, still wins over that weak reading. Rooms with no entry here behave as before.
- `wifi_trackers`: person to device tracker, and `node_rooms`: reported Wi-Fi node to room. `wifi_node_attributes` selects the attribute names (the defaults include `node`, `ap` and `access_point`). Some router integrations do not expose the connected node; configuration alone does not make it available.
- `ibeacon_sensors`: person to an iBeacon estimated-distance sensor. `ibeacon_receivers` maps its `source` attribute to a room, and `ibeacon_max_distance_m` limits the accepted estimated distance (default 3 m). The beacon must be uniquely associated with the person, and the reporting receiver must be mapped. Distance, receiver selection and device association are approximate; a phone can be left behind. The add-on never provisions beacons or Bluetooth receivers. iBeacon Tracker reports the receiver with the strongest signal, not a verified room.
- `room_links`: adjacent room pairs, e.g. `kitchen=hall`, for the test-mode route preview. Without these and fresh person-linked evidence, the preview cannot propose routes.
  A room that appears in `room_links` but has no motion sensor (no `room_motion_entities` entry) is a sensorless room. The stay-put rule uses these links: a person last placed in a watched room is assumed to have stepped into a sensorless neighbour once the sensor has been quiet for 2 min, and to stay there until an exit sensor fires.

For room identifiers use simple names such as `living_room`; names are normalised. iPhone Companion app location is useful for home/away, but it does not by itself provide a continuous room location. Apple Watches and HomePods are not automatically person-linked room sensors in this add-on. Any optional room estimate needs an existing HA entity and appropriate setup.

## Answers

`GET /where?person=<person>` (header `Authorization: Bearer <api_token>`) returns `{person, home, room, confidence, evidence[], age_s, text}`. Without `person`, the response also includes anonymous `activity`, `context`, `timeline`, `preview` and sensor availability alongside `people`. `room` is null when identity cannot be established. Existing consumers should handle null rather than treating the latest anonymous room as a person's location.

`/healthz` is open. The answers endpoint returns 401 without a token, 404 for an unknown person, and 503 before the first successful update or when the result is stale. The admin-only ingress page displays the last result with a stale warning if necessary.

## Other options

Add each household member to `people` as `person=home_status_entity`; the entity must be a switch, binary sensor or input boolean. New installations start with no household-specific people or room mappings. Existing installations can recover previously recorded names and motion entity mappings from the local database when `people` is empty, but any room without a prior motion record must be configured. Explicit settings take precedence.

`api_token`, `interval_s` (30), `window_min` (10), `wifi_trackers`, `wifi_node_attributes`, and `node_rooms` are retained from the first version. Answer changes are retained for 14 days; the separate anonymous movement timeline is retained for 24 hours. Set `api_token` after installing and compare the page against real movements before relying on any inference.

## Restore

Stop the add-on. Copy the newest file from `/data/backup` over `/data/ih.db`, delete `ih.db-wal` and `ih.db-shm`, and start the add-on. Uninstalling removes the add-on; it does not change Home Assistant sensors or automations.

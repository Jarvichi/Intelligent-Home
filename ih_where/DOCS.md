# Where

## What it does
Every `interval_s` seconds it reads Home Assistant states (read-only) and works out, per person (andrew, claire, rob):
1. **Home or away** from `switch.<person>_home` (certain). A missing or unavailable switch gives "cannot tell".
2. **Room**, newest evidence inside `window_min` minutes:
   - Motion: kitchen, living room, hall and utility room detectors; upstairs and top-floor hallway occupancy sensors. Motion says someone, not who. Unavailable sensors count as no signal.
   - Wi-Fi node (strong): only when `wifi_trackers` and `node_rooms` are set and the tracker exposes the node (see below).
3. **Who-is-it rule.** One person home: motion is them (confidence `likely`). Several home: motion is `weak` ("someone is in the kitchen, cannot tell who"); a person is named only when their Wi-Fi node agrees (`certain` if motion agrees too, `likely` otherwise). No evidence: `room: null`, confidence `none`, "room unknown". A room is never invented.

## Wi-Fi node: what was found (30 Nov 2026)
The router integration (`tplink_router`, Deco type) gives each phone only `connection`, `band` and `source_type`. It does NOT say which node a phone is on. So today the add-on runs on motion only and says so in the answer. If an attribute with the node name ever appears (or a template sensor is made from the router's own API, which needs the router admin login: Andrew's decision), set:
- `wifi_trackers`: `["andrew=device_tracker.xxx"]`
- `wifi_node_attributes`: attribute names to read (empty = node, ap, ap_name, access_point, connected_to, connected_node, access_host)
- `node_rooms`: `["Kitchen=kitchen"]` (node name = room key: kitchen, living_room, hall, utility_room, upstairs_hallway, top_floor_hallway)

## Answers
`GET /where?person=andrew` (header `Authorization: Bearer <api_token>`):
`{person, home, room, confidence, evidence[], age_s, text}`. Without `person`: `{at, version, window_min, wifi_available, notes, people{...}}`. `/healthz` is open. 401 without the token, 404 for an unknown person, 503 before the first run.
Rob and Claire location answers are for household members and their own assistant only.

## Options
`api_token`, `interval_s` (30), `window_min` (10), `wifi_trackers`, `wifi_node_attributes`, `node_rooms`.

## After install (Andrew)
Set `api_token`, turn on auto_update in the Supervisor page of the add-on. Boot is auto and the watchdog is set in config.yaml. Dry run for a day: compare the page's "Recent changes" with real movements.

## Rollback
Stop and uninstall. Nothing else was changed in Home Assistant.

## Restore
Stop the add-on. Copy the newest file from /data/backup over /data/ih.db, delete ih.db-wal and ih.db-shm, start the add-on.

## Page
Side panel "IH · Where" (admin only, ingress port 8863): one card per person with confidence and evidence, the Wi-Fi note, recent changes. No controls; it never shows the token or options.

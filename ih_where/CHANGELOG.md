# Changelog

## [2.1.2] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [2.1.1] - 2026-12-24
- **Room training is no longer forgotten.** The daily purge deleted all signal rows older than `training_keep_days`, including the ones under your room labels, so a month after labelling the rooms the model had no training left. The signal under a room label (the 55 s after it) is now kept until the label is deleted. Other old signal and all old motion rows are purged as before. Signal already purged cannot be brought back: label those rooms again. Also: `app/manifest.json` version now matches `config.yaml`.

## [2.1.0] - 2026-12-22
- **Replay tab and "Say where I am" (task #727, part 2).** New **Replay** tab on the Where page: pick a person and a day, drag the time slider through the logged signal and see, at that moment, the strength per board, the motion, door and lock events and labels within two minutes, and the floor plan with the guessed room. The guessed room is green when it matches the labelled room, red when it does not, dashed amber for the labelled room it missed. A colour strip above the plan shows every point (green match, red miss, grey guess with no label). The day list shows a match score per labelled day. A **Say where I am** card writes a label for the chosen person and room (the same label the Training tab writes).
- New read-only endpoints `GET /api/training/replay?person&from&to` (one point per 10 s, thinned to at most 400 points, 7 days at most; signal per board, guess, label, match, cues, labels, score) and `GET /api/training/replay_days?person&offset` (score per local day). The guess is the signal model plus motion cues, without the movement rules, and the model is trained on all labels, so scores on labelled times are optimistic until part 3 measures on held-out days. A window with no signal counts as a miss. New module `replay.py`; no new tables, nothing is written except labels. Tests: range and thinning, scoring, day grouping with time-zone offset, routes and errors, label to replay.

## [2.0.7] - 2026-12-22
- **Import of the old logger's data (task #727, part 1).** The add-on already logs signal (every 5 s), motion, door and lock cues and labels in its own database. New: on start, if a copy of the old stand-alone logger database exists at `/share/ih_where/rssi.db` (env `IHWH_IMPORT_DB` overrides the path), its signal, cue and label rows are copied in once. The old file is opened read-only and never changed. Rows already present are skipped, and signal and cue rows at or after this add-on's own first signal row are skipped so the same time is never counted twice. A file already imported (same name, size and time) is not read again. New table `legacy_import` records each import. The old logger can keep running until you retire it. Tests: copy, repeat, overlap cut, read-only, missing file.

## [2.0.6] - 2026-12-21
- **Weaker model-only seed** (task 729, Andrew 20 Dec: Claire shown in a room with no board while in the bedroom). After a restart, reset or arrival the first signal report seeds the belief. The seed now keeps only rooms with training data, caps the top room at 0.6 (`SEED_CAP`) and gives the rest to trained rooms next to it so the first movement event can correct it, and the answer shows as weak ("unsure") until movement confirms it. Tests: cap, a strong signal for a room with no board cannot win, seeded answer is never 'likely'.

## [2.0.5] - 2026-12-20
- **Pathway rooms** (Andrew, 20 Dec). New option `pathway_rooms` (default hall, foyer, upstairs_hallway, bathroom_approach, top_floor_hallway) and `pathway_timeout_s` (default 60). Motion in a pathway room moves a person through it, but it is a weak hold: after the timeout with no later sensor the belief falls back to the last normal room (or the nearest normal rooms, weighted by the signal model), trail kind `settled`. A pathway room never wins a tie against a normal room, and the signal model is never reported as 'held' for a pathway room. `/where` people and trail rows carry `pathway`; the page tags pathway rooms. `[]` disables it. Tests: the 20 Dec walk ends and stays in the living room; a person seen only in the hall is not left there.

## [2.0.4] - 2026-12-20
- **Copy trail button.** Each person's Trail section has a **Copy trail** button that copies a compact encoded snapshot (answer, last 40 trail entries, sensor activity, last motion events, top 5 of the belief, missed sensors, unassigned count, health) to paste into Discord for Claude to decode. Format `WHERE1:` + base64url (no padding) of zlib-deflate of compact JSON (`WHERE1u:` + plain JSON when the browser has no CompressionStream). Times are seconds before the snapshot, rooms are canonical plan ids, no device addresses. Typically under 1900 characters (one Discord message); if longer, the oldest trail entries are dropped to fit. Falls back to a temporary textarea copy inside the HA iframe, and shows a read-only box when copying is blocked. `/api/where` gains a `snapshot` object (canonical rooms, 40 trail rows and belief top 5 per person). Decoder: `claude_scripts/where/decode_trail.py`.

## [2.0.3] - 2026-12-20
- **Edge order tolerance.** Real case 20 Dec 09:13: Andrew walked bathroom, landing, hall, living room, but the hall sensor (above the front door) reported 0.66 s AFTER the living room sensor, so 2.0.2 held him on the bathroom ("model says living room but no movement led there"). Edges within `edge_jitter_s` (new option, default 3, 1 to 10) of the one before are now one simultaneous group. When exactly one person at home could have walked the group's rooms as one path of adjacent rooms (nearest first), the rooms are ordered by path distance from that person, not by report order, and the "two rooms under 2 s apart cannot be one walker" rule does not apply to them. Rooms not on one path from one person still cannot be one walker (could be two people).
- A hand-corrected belief still moves on a clean chain (test added); a correction only denies momentum for tie-breaks.

## [2.0.2] - 2026-12-20
- **Momentum tie-break.** Real case 20 Dec 09:02: Andrew was in the hallway (hall edge 08:58:39); the first-floor landing edge at 09:02:14 and the rear-landing edge at 09:02:21 could be Andrew (hallway, next door) or Claire (bedroom, placed by the signal model only, no edge ever), so Deduce called it ambiguous and held both while Andrew walked to the bathroom. Now, when several people can reach an edge and the signal model does not reach 55%, exactly ONE person with momentum (last movement edge in the same or a neighbouring room within `momentum_window_s`, new option, default 300, 30 to 1800) takes it; trail "followed on from <room> (walking chain)". Two people with momentum, or none, stay ambiguous as before. Claire's 20 Dec dining room case still holds.
- **Repeated unassigned entries.** A sensor reading 'on' without a usable rising edge (stale or skewed `last_changed`) was given the current time as its sighting and could be recorded again every tick (a living room entry every ~30 s in `unassigned`). One on-period now gives one event. Note: the live sensor history showed a single clean on-period, so the exact trigger was not reproduced; this closes the only path in the code that creates a new event time each tick.
- **Unique room names.** The house map parse adds the floor to a name shared by rooms on different floors ("Bathroom (First floor)"). Answer text, trail, why panel and the page use the map's unique name (fall back to the id spaced out).

## [2.0.1] - 2026-12-20
- **One missed sensor on a walk is tolerated.** Real case 20 Dec 08:52: Andrew walked living room to kitchen (only route is the hall); the hall sensor missed him, the living room fired 08:52:22 and the kitchen 08:52:41, and 2.0.0 held him in the living room for minutes. Now, when an edge has no normal candidate, a person believed in room A moves if the shortest path A to the event room has exactly one sensed room between that did not fire, the last edge in A (or their placement) is within `missed_sensor_window_s` (new option, default 60) and at least 2 s before, and they are the only person who can make the move this way (several: the usual Deduce choice, else held). Trail entry kind `moved`: "a sensor on the way (hallway) did not fire; moved on timing". Two or more silent sensors on the path still hold (Claire's 20 Dec dining room case is a replay test). New `missed_sensors` counter (room to count in 24 h) in `/where` and `config_health`, and a Config health card line "sensor X missed N walks in 24 h".

## [2.0.0] - 2026-12-20
- **Forward filter replaces the 0.21.0 gate** (design review of 20 Dec, Andrew's five-part model). Each person's belief over the rooms is carried from tick to tick and saved in this add-on's own `ih.db` (tables `belief`, `trail`; migrations 11-13), so a restart re-seeds from the last saved belief (dropped after 12 h). `_gate`, `can_move` and `placed` are gone: one memory, not two. The 60 s Viterbi no longer decides the answer.
- **Predict**: belief only drifts, very slowly, from a room with no sensor to a neighbour that fires nothing on entry; a watched, quiet room cannot be left unseen. **Deduce**: every real rising edge, in time order, goes to ONE person among those who can reach it (the room, its neighbours, and neighbours across sensorless rooms); one edge never moves two people; nobody could have made it = logged as unassigned; alone at home = theirs; two edges under 2 s apart cannot be one walker. `room_person_rules` is back as a weighted fixed candidate. **Triangulate**: BLE weights the rooms the belief allows and chooses among candidates; it can no longer move anyone alone (a `held` trail entry says what the model wanted). **Presence**: TV, hand-switched lights and hints are a reason to stay (slower drift, small weight), never motion; they are no longer written into the motion table or timeline, and "no motion" never lowers a room (the quiet penalty is removed).
- **One room vocabulary**: the house plan's ids are canonical. Option names it does not know (`hall`, `upstairs_hallway`, `top_floor_hallway`, `bathroom_approach`) are mapped by built-in aliases and the new option `room_aliases`; motion from the hall, landing and top floor now reaches the filter, and `room_links`/rules/Wi-Fi/light/TV names resolve too. Several sensors may watch one room. New config health check (`config_health` in `/where` and `/api/where`, notes, a card on the page, a log line at start): unknown room names with their option, mapped names, rooms with fewer than 3 stretches, silent boards, people without a device, calibration.
- **Honest confidence**: the signal model is cross-validated on the labels (two folds by stretch); one temperature is fitted and accuracy per room and a reliability table are reported (`GET /training/calibration`). `likely` needs 80% or more and a calibrated model (or a person placed by a motion edge while alone at home); everything else is `weak`, and without calibration no percentage is shown. A room with no training data scores the median of the trained rooms in a window instead of a flat -50 and is neither favoured nor excluded by the signal. A person with no device (no `training_devices` entry) is answered from motion and deduction only, and says so.
- **Page**: per-person trail (moved / deduced / held / corrected / seeded / unclear, with times), "Why this answer" panel (moved, deduced, held, evidence), confidence badges (calibrated, not calibrated, motion only, held, model only since restart), held-move count (24 h), a **Not here** button (pick the real room; resets the belief and saves a training label) via `POST /api/correct`, a Config health card, TV/light shown as presence, not motion. Removed dead `best_guess` and the "rule-of-thumb" note.
- New fields on each answer: `basis`, `calibrated`, `has_device`, `trail`, `held`, `held_24h`, `why`. `VERSION` in `engine.py` was stuck at 0.20.0; now 2.0.0 in `engine.py`, `config.yaml` and `manifest.json`. Existing options keep working; no option needs changing (set `room_aliases` only for names the built-ins do not cover).
- Known limits: a sensor that is already on gives no new edge for the next person to enter (a watched room whose sensor is on is treated as enterable); a wrong first seed is only corrected by motion or the Not here button; the calibration grades single 10 s windows, so it is conservative.

## [0.21.0] - 2026-12-20
- A person can no longer change room on signal strength alone (task #729, Andrew 20 Dec). The room model may only say WHO moved; the move itself needs movement since they were placed: fresh motion in every sensed room on the walk from the old room to the new one (or in the old room when nothing on the way has a sensor), or a report tied to that person naming the new room. Otherwise the answer stays in the old room and the evidence list shows a `held` entry. Cause: the 60 s model has no memory and a noisy phone reading outweighed the small travel penalty (Claire put in the dining room at 97% with no downstairs motion and no board there).
- Placement is forgotten when the person is away or unknown. After an add-on restart the first answer is the model's (no earlier room to hold).

## [0.20.1] - 2026-12-19
- Training is now a **Training** tab on the Where page (beside Overview and Floor plan), not a separate page with a text link. `train.html` removed. It only polls while the tab is open.

## [0.20.0] - 2026-12-19
- Room model replaces the old room logic (task #728, hard cutover, no flag). `/where` and the page now answer with one trained predictor: Gaussian BLE signal strength per room per proxy board, anonymous motion cues, and moves only between linked rooms (links read from the house map `floorplan.json`). Wi-Fi node, linked-device, iBeacon, light, TV, hint and identity-rule reports are kept as evidence inputs to the model. Confidence is `likely` at 80% model share or more, otherwise `weak`.
- Removed with the old logic: the rule-based decision, elimination, stay-put, rough odds, route preview and movement story (story table dropped by migration 10); `story`, `preview` and `preview_configured` are gone from `/where` and `/api/where`.
- New training page (`train.html`): floor plan with per-floor tabs, tap a room to label where a person is, Moving and Out buttons, live signal bars per board, live prediction vs label, samples per room (rooms with fewer than 3 stretches flagged), delete a bad label.
- Own data in `/data/ih.db` (tables rssi, cue, label) with a 5 s logger thread inside the add-on. Token endpoints: `/training/{config,map,samples,labels,readings,predict,state}`.
- New options: `training_boards`, `training_devices`, `training_floorplan`, `training_extra_links`, `training_keep_days`.

## [0.19.0] - 2026-12-17
- New option `bssid_firm_people` (`room=person`): a Wi-Fi node reading places only the listed people in that room. Anyone else on that node gets a weak "probably upstairs, room unclear"; newer motion or a room-light change in any room beats it. Empty option = old behaviour (task #639).

## [0.18.2] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.18.1] - 2026-12-14
- Privacy clean-up (task #629): household first names removed from code comments, tests and the changelog (placeholders instead). No behaviour change.

## [0.18.0] - 2026-12-13
- Movement story: every explained motion event is logged (own table in `ih.db`, newest 200, at most 24 h) as "Motion in the hall: A or B." and rewritten to the resolved story when later evidence (elimination, Wi-Fi node, who was already moving) settles it, keeping the old text. After a person is moved by elimination, a prediction row names the rooms next to it. Returned as `story` in `/where` and `/api/where`.

## [0.17.0] - 2026-12-13
- Elimination rule: with others home, each motion event is explained first by people already placed in that room (stay-put); otherwise the people placed in a linked room are the candidates. One candidate left: the motion is theirs and they move there, chaining along the room links, with the stay-put rule then predicting the sensorless rooms beyond. Several left: the person moved by motion in the last 2 minutes, else the one whose Wi-Fi node room is next to the motion room. Fresh motion now beats a stale Wi-Fi node reading, and the reading no longer drags them back, unless it is newer than the motion. Alone at home is unchanged.

## [0.16.1] - 2026-12-13
- `wifi_reach`: when the node room has its own motion sensor and it has been silent for 2 minutes or more, the node room keeps only 20 % of the reading (was 50 %) and the rooms it also reaches share the rest. the owner sat still in the snug while the kitchen node (kitchen sensor silent) kept saying kitchen.

## [0.16.0] - 2026-12-13
- Deduction: motion in a sensor room that has been quiet for 2 minutes, with none of its sensored exits fired since and a sensorless room next door, now gives that sensorless room weight (0.8, fading over the window) in the normal odds too, not only in the stay-put rule. Utility room motion, then silence from the kitchen and hall, now points to the snug.

## [0.15.2] - 2026-12-13
- A room whose only signal is a TV is now a dark (sensorless) room while the TV is off, so the stay-put rule can place someone there when the sensor rooms around it have gone quiet. Before, the snug TV made the snug count as a sensor room and Where kept the owner and a second resident in the utility room while they sat in the snug.

## [0.15.1] - 2026-12-13
- A light that has been on a long time now counts more (0.8, still capped at half the strongest other room) for a person last placed in that room or next to it. a third resident's bedroom light was on while Where had him in the upstairs hallway.

## [0.15.0] - 2026-12-13
- New option `wifi_reach` (`kitchen=bathroom`): a Wi-Fi node reading shares half its weight with the rooms the node also reaches. The kitchen node reaches the bathroom above the snug, so Where put the owner in the kitchen while he was upstairs.

## [0.14.1] - 2026-12-13
- A hint entity (speaker, fire switch) that paused or went idle in the last 30 minutes now counts as a sign of use, as well as on / playing. The snug speaker (AirMusic) pauses while someone is still sitting there, and Where had placed the owner in the utility room.

## [0.14.0] - 2026-12-02
- Odds between people and on the floor plan (the owner, 30 Nov 2026). A person confirmed (likely/certain) in a room now explains the motion there: every other person's odds for that room are scaled down (x0.3) and renormalised to 1. Every room is capped at 95 % (the rest goes to unknown). Away people get `p_away` 1.0 and no rooms. The Floor plan tab draws one avatar per room with odds above 5 %, opacity = odds, percent on hover, and lists the percentages below the plan. TVs, Apple TV and the snug TV already count as anyone-motion for every person. Not in this version: learning walking times from history, HomeKit/phone data.

## [0.13.3] - 2026-12-01
- Most recent data wins (the owner, 1 Dec 2026). When the person is the only one home, any motion newer than the phone's Wi-Fi reading beats it, in any room and even after the recent window has passed. With others home the old rules stay (motion cannot say who moved). Before, a phone that only reports when its app wakes kept the answer on the old room (or unknown) once the motion aged out.

## [0.13.2] - 2026-12-01
- A stale Wi-Fi reading no longer outlives the motion that proves the person moved on. When the Wi-Fi reading is older than two windows and the person is the only one home, motion newer than the reading counts even after the recent window has passed.

## [0.13.1] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.13.0] - 2026-11-30
- **Room lights are a room signal.** New option `room_light_entities` (`room=light.x`, several per room). A light switched on, off or dimmed within the window counts like motion (someone, not who) at half the motion weight in the rough odds, with a new evidence kind `light`. It is timed from the light's last real change; changes within 5 min of the add-on start or inside a burst of other entities changing together (an HA restart) are ignored. A light that has been on for longer than the window is only a weak, flat 0.2 weight capped at half the strongest other room (never beats fresher motion, Wi-Fi or device reports). A light switched off is a short 'someone was here' event only. Lights stay out of the motion table and the path timeline. Also removed duplicate `person_bssid_entities`/`bssid_rooms` keys in config.yaml and corrected the engine's VERSION string.

## [0.12.0] - 2026-11-30
- **A room beats "unknown".** the owner's rule: when the choice is between unknown and a room, the room is used, even if unknown has the higher share. When a person is home but the answer would say "room unknown" and any room has evidence (a room with p > 0 in the rough odds, a last-known or stay-put room, anonymous motion while others are home), the answer now names the best room, `weak`, with its age ("home, probably in the kitchen (last seen 12 min ago; weak guess, best of the rough odds)") and a `best_guess` evidence line. "unknown" stays in the odds list but is never the headline when a room exists. "room unknown" is only said when there is no room evidence at all. The page's person card, the plan's away line and the odds footnote follow the same rule. Existing rules (device reports, followed paths, stay-put) still run first.

## [0.11.0] - 2026-11-30
- New room signal: the phone's Wi-Fi node. Options `person_bssid_entities` (`person=sensor.entity`, the sensor state is the connected node address) and `bssid_rooms` (`address=room`, several addresses may share a room). Addresses are normalised (lowercase, hex groups padded to 2 digits); `unknown`, `unavailable`, empty and unmapped values are ignored. Timed from the sensor's last change. Because the phone sticks to its old node, it ranks below fresher motion: newer motion in a linked room (or anywhere once the reading is older than 2 windows) wins and both show in the odds; alone it gives `likely`, "on the X Wi-Fi node (may lag)". A node reading never conflicts with other device reports (they take precedence) and yields to a sensorless neighbour that shows signs of use.

## [0.10.0] - 2026-11-30
- **A motion sensor's sighting is its ON edge, never its OFF edge.** Room sensors hold `on` for about 4 minutes after the last movement, then turn `off`; that off edge (and the per-poll refresh while `on`) was treated as fresh motion, so a person who had walked on was placed back in the room they left. Now a sensor that is `on` is timed from when it turned on (an `on` older than 6 min means it keeps being retriggered and counts as now), a short pulse found from history is timed from its start, and an off edge is ignored. A later on-edge in a linked room beats an earlier one in the room that is still held `on`.

## [0.9.0] - 2026-11-30
- Context hints for the stay-put rule. A sensorless room with a sign of use (a TV from `room_tv_entities` that is awake, or any entity in the new option `room_hint_entities`, e.g. `snug=input_boolean.snug_fire_lit`, that is `on` or `playing`) is 4 times as likely as a neighbour without one when a person is placed in a sensorless neighbour of the room they were last seen in. Hints never place a person by themselves.

## [0.8.0] - 2026-11-30
- **Stay put until an exit fires.** `ih_where` remembers each person's last firm position (a followed path end or a person-linked report timed from its change). While no sensor on that room's exits has fired since, they are assumed still there; once the room's own sensor has been quiet for 2 min and the room has sensorless neighbours (listed in `room_links` but without a motion sensor, e.g. a snug), most of the odds move to those neighbours. The answer only fills a gap (when no other evidence names a room), is `weak`, and says so. If an exit sensor fires the memory is cleared. The odds no longer fade over the window in this case; `unknown` rises slowly (5 % an hour, at most 40 %). The memory is kept in RAM only (lost on restart).

## [0.7.0] - 2026-11-30
- A person-linked room report that is re-asserted every minute is now timed from when its value last CHANGED, not from the latest refresh. Motion along the room links after that change now overrules the stale report (before, a refreshed report hid the walk that followed it). Only motion in the last `window_min` is considered, and a report stays valid while it is re-asserted.

## [0.6.0] - 2026-11-30
- Person cards get a collapsible "Where might they be? (rough odds)" list with a percentage per room (a rule-of-thumb estimate, not a measured probability; `unknown` is always kept) and a line when the person looks to be moving between rooms (a followed path with a step in the last 90 s). New fields `rooms` and `moving` on each person in `/where`.

## [0.5.0] - 2026-11-30
- New option `room_person_rules` (`room=person`, e.g. `landing=resident`): motion in that room is taken to be that person while they are home. All later motion along the `room_links` is then followed as them (until the trail goes cold after `window_min`, a device report replaces it, or two rooms fire at once). When nothing better is known the answer is `weak`: "probably in the X (followed from the Y)". Fixes the case where the only exit of a room has a motion sensor. Also: a person with a known position (device or `person_room_entities`) is followed along the room links even when other residents are unlocated, a path that continues from a known person beats an identity rule, and a trail that keeps moving stays alive.

## [0.4.0] - 2026-11-30
- New option `room_tv_entities` (`room=media_player.x`): a TV that is on, playing, paused or idle counts as a room signal like motion (someone is there, not who). A TV that is off, in standby or offline (Wi-Fi TVs drop off in standby) gives no signal.

## [0.3.0] - 2026-11-30
- New **Floor plan** tab: each person's circle (profile picture or initial) in the room the answer names, faded when only a weak guess. The plan and pictures are private and are read from `/share/ih_where` (`floorplan.json`, `avatars/`); nothing about the house layout is in this repository. Shared folder mounted read-only. Task #381.

## [0.2.0] - 2026-11-30
- Separate anonymous motion from person locations, show a 24-hour movement timeline and add conservative route previews. Avoid stale and overconfident answers.

## [0.1.0] - 2026-11-30
- First version (task #356, part of #124 "Where am I?"). Read-only room finder: home or away per person from `switch.<person>_home`; room from motion in the last 10 minutes (kitchen, living room, hall, utility room, upstairs hallway, top floor hallway); room from a Wi-Fi node when one is configured.
- `GET /where` and `GET /where?person=<name>` on port 8862 (bearer `api_token`). JSON per person: person, home, room, confidence (certain, likely, weak, none), evidence, age_s, text.
- Own `/data/ih.db` (last motion per room; answer changes kept 14 days). Ingress page (admin only, port 8863).
- Answers only: no notifications, no automations, no service calls.

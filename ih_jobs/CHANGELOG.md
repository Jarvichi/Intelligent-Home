# Changelog

## [0.63.0] - 2027-01-02
- `property_alert`: also searches Zoopla (needs ih_data 0.33.0; setting `zoopla`, default 1). The same home on both sites (same price, bedrooms and street) is alerted once. The first Zoopla run records what is there and sends nothing. If one site fails the other carries on. The Jobs page has a Site column.

## [0.62.0] - 2026-12-31
- `car_charge`: can watch more than one car. New optional setting `cars` (one entry per extra car). An extra car is alert only: no daily briefing, and a DM only when it is not plugged in and the charge does not cover later today or tomorrow, or the battery is low. It has its own calendar, sensors, recipient and state. With no `cars` setting nothing changes. Tests in `tests/test_car_charge_multi.py`; not tested against a live car or Discord.

## [0.61.1] - 2026-12-28
- Job and plugin failure log lines now say why: `what failed: ErrorType: reason`, with the add-on's secrets removed (they used to show only the error type). The same failure is logged at most once a minute, with a count of the ones held back. Plugins whose log never holds names or file names (mail, brain inbox, receipts, house search, plan writer, spare AI, trust, data views) keep that: network errors show the reason, other errors show the type and code line only.

## [0.61.0] - 2026-12-28
- Switched-off sensors stay off: with `publish_entity` empty (contracts), or `publish_kindle` / `publish_upcoming` empty (birthdays_feed), the saved value is dropped and no longer re-posted, including values saved by earlier versions. A sensor Home Assistant already holds stays until Home Assistant restarts.
- `daily_status` reads birthdays from the birthdays_feed data instead of `sensor.upcoming_birthdays`; its `birthdays_entity` setting is gone.

## [0.60.0] - 2026-12-27
- New optional `broker_url` and `broker_key` options: the shared Discord bot token is asked from the Orchestrator broker first (secret name `discord_bot_token`). The broker token is used only when it matches `discord_token`, or that option is empty; if it differs, your option is kept. With the broker off, unset or not answering, the option is used as before. The log says only `broker`, `option` or `differs`. Tested with fakes only; not tested against a live broker.

## [0.59.0] - 2026-12-26
- New built-in job `backupaddons` (daily 04:30, and once after start): compares the installed add-ons with the Home Assistant backup add-on list (`sensor.backup_addons_list`, published only when the job is live). Home Assistant can only back up all add-ons or a fixed list, so a new add-on could be left out without notice.
- Report only until `backupaddons` is added to `live_jobs`; then it writes the list when it differs.
- New option `skip_addons` (comma list, default `playwright-browser,ytuner`).
- Brings back the job of the removed `ih_jobs_backup` child add-on, inside the parent. Tested with fakes only; not tested against the real Supervisor or backup settings.

## [0.58.2] - 2026-12-25
- Privacy: household names and a host folder name removed from the changelog, docs, comments and test fixtures. No behaviour change.

## [0.58.1] - 2026-12-25
- `battery_watch`: car sensors are no longer treated as gadget batteries (no forecast, no "change it by" DM). New setting `skip_platforms`, default `cardata`, `bmw_connected_drive`, `polestar_api`.

## [0.58.0] - 2026-12-25
- `car_log`: log charges and costs for more than one car. New optional setting `cars` (one entry per extra car) with its own history, its own sensor and its own `friendly_name` and `battery_kwh`. With no `cars` setting nothing changes. Tests in `tests/test_car_multi.py`.

## [0.57.0] - 2026-12-24
- `github_issues`: only import issues from listed authors. New setting `allowed_authors` (list, or names separated by commas/spaces; case-insensitive; default: the owner part of `repo`). Other issues get no task, comment or label; the log shows how many were skipped. Tested with a fake GitHub and Tasks server; not tested on the live add-on.

## [0.56.0] - 2026-12-24
- Read endpoint for plugin data (task #749, part of #733): `GET /plugin/<name>` (also `/plugin/<name>/data`) with `Authorization: Bearer <files_token>` returns the plugin's data as JSON when the plugin has a data view. Two plugins have one: `birthdays_feed` gives `{upcoming, week7, items, count}` (the same values as `sensor.upcoming_birthdays` and `sensor.kindle_birthdays`, including the `week7` list) and `contracts` gives `{count, rows, md}` (as `sensor.contracts`, computed for today from the add-on's own contracts file). Read-only: nothing is written, sent or published. Plugins without a data view answer 404; no people folder 503; no contracts file 404. Existing routes are unchanged. Lets readers (Kindle display, wall card, daily status) drop the HA sensors. Tested with a fake brain folder and fake contracts over a real local HTTP server (auth 401/403, both views, errors, read-only); not tested against the live add-on.

## [0.55.0] - 2026-12-24
- Apple Music: make a playlist from a song list (task #672). The Apple Music job page has a "Queue for my iPhone" form (name + `Title || Artist` lines). The house keeps ONE pending list in the plugin's own database (new table `queue`, migration 3; a new list replaces the old one). `GET /plugin/apple_music/queue` (same files_token as the receiver) returns `{name, count, songs}` and CLEARS the list once fetched; with nothing waiting it returns count 0. The second iPhone Shortcut fetches it, searches each song in Apple Music and adds the matches to a new playlist (only the iPhone can write to Apple Music). New UI route `POST /api/playlist/queue`. No new access. Tested with unit tests and the HTTP route; the form and the Shortcut are not tested live.

## [0.54.0] - 2026-12-23
- New plugin `disk_io` (task #745): every 5 minutes it measures how much the Pi writes to its SSD and publishes `sensor.nvme_write_gb_day` (24 h average; whole disk when `/sys/block/nvme0n1/stat` is readable, else the add-on sum; attributes show both and the gap), `sensor.nvme_top_writers` (top 3 add-ons, GB/day), `sensor.nvme_projected_life_years` (remaining endurance / average write rate) and `sensor.nvme_life_used` (the drive's life used, %). It DMs when the 24 h average is over `limit_gb_day` (45, needs 6 h of data), when one add-on has written over its limit for the last hour (`addon_limit_gb_day` 15, per-add-on `addon_limits`), and when the drive's life used steps up. At most one alert per kind (per add-on) in 24 h; DMs need `user_id`. NEW ACCESS: `hassio_role: manager` (with the existing `hassio_api`), used only for read-only GETs of `/core/stats`, `/addons`, `/addons/<slug>/stats` and `/host/info`. A counter that goes down (restart) skips that interval for that add-on. The projection uses `tbw_total_tb` (default 200, an ESTIMATE; set the drive's real rating when known). The leftover preview server check from task 742 is not possible from an add-on. Tested with a fake Supervisor, fake Discord and fake /sys counter (rate, restart skip, projection, alerts once, per-add-on limit, life step, dry, a failing add-on, Supervisor down); not tested against the real Supervisor.

## [0.53.0] - 2026-12-21
- One Jobs page (task #678): the job detail now shows **Last success** (time and mode), **Running as** (what is really running, with a note when the setting and the running mode differ) and, for plugins, a **Make live / Make test** button (two taps to confirm) plus **Undo last mode change**. NEW ACCESS: `hassio_api: true`. It is used only for `/addons/self/info`, `/addons/self/options` and `/addons/self/restart`, so only this add-on's own options are read or written and only this add-on restarts. Before each change the old options go to a private file (`mode_backup.json`, mode 600, in the add-on data folder) and Undo puts them back. Options are never returned to the browser. New route `POST /api/job-mode` `{name, live}` or `{undo:true}`. Built-in jobs and the child add-ons are not switchable here. Tested with a fake Supervisor (change, no-op, unknown name, bad input, failure, undo); not tested against the real Supervisor or a real restart.

## [0.52.1] - 2026-12-21
- Standard failure logging (task #674): the log helper `ihlib/log.py` is updated to the shared version, and the failure lines in main.py (forward to a child, push to the Intelligent Home add-on, scheduler start) and jobs/common.py (saving a published value) now use `ihlog.report`: error type AND reason, secret option values scrubbed. The start-up line uses `ihlog.startup`. Other `type(e).__name__` lines in plugins are still to do (later slices). Tested with a unit test; the live add-on was not tested (needs update and restart after merge).

## [0.52.0] - 2026-12-20
- property_alert: `user_id` may now hold several Discord ids, separated by commas and/or spaces (`"111, 222"`; a JSON list also works; a single id works as before; non-numeric entries are ignored). Every new-listing alert and the "and N more" summary goes to every recipient. Guarantees kept: a listing is marked sent BEFORE any DM; it goes back to pending only if the DM failed for ALL recipients; if some got it, it stays sent (never resent to those who already have it, the others miss that one alert) and a count-only line is logged. Dry mode logs only. Logs hold counts only, never ids or addresses. New optional setting `channel_id`: when set, each alert (and the summary) is ONE post in that Discord channel starting with an @-mention of every id in `user_id`; empty = DM each id as before. A failed post puts the listing back to pending; a good one keeps it sent. No Jobs page change was needed (the page does not edit `user_id`; it is a plugin setting in `plugins[].settings`). Tested with fakes (two recipients, one failing, all failing, summary, dry, spaces/commas).

## [0.51.0] - 2026-12-19
- Read-only Apple Music playlists over HTTP (task #719, part of #664): `GET /plugin/apple_music/playlists` answers `{playlists:[{name, songs, updated}]}` and `GET /plugin/apple_music/playlists/<name>` (URL-encoded, max 200 characters) answers `{name, total, tracks:[[title, artist]]}` with optional `offset` and `limit` (limit max 500, default 50). Same `files_token` Bearer rule as the other plugin routes (none set: 403, wrong: 401). Unknown playlist is 404. Never creates the database and never logs names. New generic hook: a plugin with `http_playlists(folder, rest, query)` gets `GET /plugin/<name>/playlists...`. Tested with a fake playlist database and a real local server (auth, list, offset/limit, unknown name); not tested against the real phone-sent data.

## [0.50.0] - 2026-12-20
- New plugin `plan_writer` (IH task 676; replaces the host scripts plan_todos.py, context_pack.py and the two-step test): once a day it writes an UNREVIEWED outside-AI plan for each To do task that has none. It first searches the public repo tree for files whose names match the task words and puts them in the prompt as `POSSIBLY ALREADY BUILT`, then asks the AI for a short spec (step 1) and the design from that spec plus the repo facts (step 2), both through ih_ai_layer `general_qa`. The plan goes into a brain note `projects/<slug>/plan.md` in the format `plan_check` reads (so its per-AI matrix still works) and on the task as a comment plus a note link; the task stays in To do. Names become roles from the setting `roles`, IPs, MACs, emails, phones, postcodes and long numbers are masked, and anything still private is refused and stays local; with no `roles` nothing is sent. No names are in the code. Money, health and people items are skipped by the setting `skip`. 3 empty answers in a row stop the run. Dry by default: it logs sizes and refusals and sends and writes nothing. Settings: `repo`, `roles`, `skip`, `guide`, `context`, `limit`, `pause`, `brain_folder`, `tasks_url`, `at`. Options used: `ai_layer_url`, `ai_layer_token`, `tasks_token`. Tested with fakes (repo tree, task list, AI layer); not tested with a real AI call, the real Tasks add-on or the real GitHub API.

## [0.49.0] - 2026-12-18
- New plugin `octopus_booking` (IH PR 702, replaces the Home Assistant automation that books the Octoplus free hours): every 5 minutes it reads the facts from the ih_data `octopus` topic (needs `data_url` and `data_token`; ih_data 0.26.0 or newer), picks the best back-to-back pair that fits the token balance (scored by the kWh the house normally uses then, small penalty per token, up to `max_pairs` pairs) and, only when live, books it. Dry by default: it keeps what it would book in its state, shows it on the plugin page and writes `would book ...` to the status text entity, never over a `booked ...` line. Live refuses while the old automation is on, saves the attempt before booking, waits 6 hours before another attempt and writes `booked ...` or `failed ...` afterwards. Nothing is booked while the pause switch is off. Kill switches `/data/STOP_LIVE` and `/data/STOP_octopus_booking`. Settings: `max_pairs`, `pause_entity`, `status_entity`, `old_automation`, `event_entity` (empty = found by name). New page rows via `GET api/octopus` (names and statuses only). Tested with a fake hub and fake Home Assistant; not tested against the real integration or a real booking.

## [0.48.0] - 2026-12-17
- New plugin `daily_status` (task #633): the 06:00 Discord morning card (weather and what to wear, yesterday's electricity and gas, bins, car charge, dishwasher, low batteries, family calendar today, birthdays) with the weather icon as thumbnail, replacing the Home Assistant automation of the same name. Birthdays come from the `week7` attribute published by `birthdays_feed`. Every house value (channel, entities, icons folder) is a plugin setting; an empty entity setting leaves that line out. Dry by default: it logs the card and posts nothing; live it posts once a day. Do not set it live while the old automation is still on. New `ctx.discord.post_rich(channel_id, text, embeds, file)` (channel post with embeds and one file, dry-aware). Tested with fake states (card text, birthdays, dry and live, once a day); not tested against the real Discord or the real icon files.

## [0.47.0] - 2026-12-16
- Retry / Run now (task #650): new `POST /run/<job>` with the same `files_token` as the plugin routes (no token set: 403, wrong token: 401). It runs one built-in job or registered child add-on through the normal `dispatch()` and answers `{ok, job, mode}`. An unknown name is 400; a second run of the same job within 30 s is 429 (stops double clicks). A job in test mode stays in test mode on a manual run, and the answer says so. The Jobs page proxies it as `POST api/run` (the token is read inside the add-on, never sent to the browser) and shows a Retry button on failing rows and the "What matters now" list, and Run now on the others. Not covered: plugin rows (Plugin kind) have no button; they keep their own `POST /plugin/<name>/run`.

## [0.46.16] - 2026-12-16
- Trust plugin pushes its result (task #649): after each monthly run it POSTs a small summary to the AI layer's new `/trust` (ih_ai_layer 0.13.3 or newer), using the same `ai_layer_url` and `ai_layer_token` as the questions. Fixed fields only: month, date, dry flag, forced flag, and per AI the test mark, scored count and "made things up" flag. No question or answer text. A forced "run now" is sent marked dry and forced, so the layer never lets it replace a real month. A failed push is logged (status code only) and never fails the run; an older AI layer simply answers 404. Nothing else changes.

## [0.46.15] - 2026-12-16
- bus_watch (owner, 15 Dec 2026, task #584): the plugin's own BODS poller is removed (fetch, XML parse and the fallback). It reads bus positions only from the ih_data hub; the new rows matched the old poller over 5 mornings (7 to 11 Dec). With the hub down nothing is recorded and the sensor shows "No data" ("Bus data failed: ..."). The add-on option `bods_api_key` stays but is deprecated and unused, so existing settings do not break. The shadow.jsonl copy to /share is kept. Tests rewritten to the hub row shape, plus one that checks eta_method `route` reaches the candidates.

## [0.46.14] - 2026-12-15
- car_charge (task #684, part of #583): removed the direct Nominatim and OSRM calls. The ih_data hub (/data/places, /data/route) is now the only source. If the hub is not set up (data_url / data_token), is down or refuses the token, the run logs a clear "ih_data hub ..." error, sends nothing, saves nothing new for that lookup and tries again in 10 minutes. The `user_agent` setting is no longer used (still accepted). Needs data_url and data_token set on the live add-on (they were already for the hub path).

## [0.46.13] - 2026-12-15
- One Jobs page (owner, 15 Dec 2026, task #678): the Manager no longer has its own Jobs tab; this page is the only one. The job list now opens sorted problem-first (failed, then not run yet, then OK, then off) instead of by next run, as the Manager list did. Sorting by any column still works. Not carried over: the Manager's "Make live / Make test mode" buttons (this page is read-only; change modes in the add-on settings) and the settings key names.

## [0.46.12] - 2026-12-15
- Job page on a phone (owner, 15 Dec 2026): the property page was still wider than the white card in Safari (hint and status text cut off, form in three columns). The page layers `ih-stack` and the card body are grids with an implicit auto column, which Safari sizes to the widest max-content child; they now have one explicit `minmax(0, 1fr)` column. Also `text-size-adjust: 100%` so iOS does not inflate the small text. Not reproducible in Chromium (the test browser), so verified there for no regression only.

## [0.46.11] - 2026-12-15
- Hard cutover (owner, 15 Dec 2026, task #677): the Jobs page is now the ONLY owner of the property search and pause. Removed from `property_alert`: the no-parameters fallback to the data hub's own saved search, the use of the hub's `search_id` and `paused` flag, and the "hub flag until the switch is set" pause logic. With no search saved the plugin logs `not set up` and does nothing; the pause switch is the plugin's own (default not paused). The Jobs page says "No search saved yet. Enter the area and save to start the alert." and `POST api/property/refresh` answers 400 with that text when nothing is saved. Kept: baseline on change, snapshot table, refresh, form, table.

## [0.46.10] - 2026-12-15
- Property alert page (owner, 15 Dec 2026): on a phone the form and text ran off the right edge; they now wrap inside the card. The Area box has a hint and example saying what to type (a town, a postcode area or a Rightmove identifier). No behaviour change.

## [0.46.9] - 2026-12-15
- `property_alert` now owns its saved search, pause switch and results (owner, 15 Dec 2026: ih_data is only a data adapter; task #677 step 2). The job page has a search form (area, min and max price, min bedrooms, radius, days added), a pause switch, "Refresh now" and the last fetched homes as a filterable, sortable table (Address, Price, Beds, Type, Added, Status, Rightmove link). New admin-only `GET api/property` (reads the plugin's own database, never calls the hub) and `POST api/property/search`, `api/property/pause`, `api/property/refresh` (one hub call, stores the list, sends no DMs).
- Plugin: the saved search is sent to the hub as query parameters on `/data/property_search` (`area, min_price, max_price, min_beds, radius, added_days`). With no search saved here it asks with no parameters (the old behaviour) and keeps using the hub's `search_id` and `paused` flag, so nothing changes until the search is entered. Once saved, the plugin's own `search_id` (same formula as ih_data) decides when to re-baseline silently. The local pause switch wins once it has been set. Each run stores the fetched list in a new `listings` table (migration 3).

## [0.46.8] - 2026-12-15
- `apple_music`: the title and artist split now accepts `||` with or without spaces ('Title|| Artist' arrived from the Shortcut and stayed in one column; the owner 15 Dec 2026). A playlist sent again is stored with the new split.

## [0.46.7] - 2026-12-15
- Apple Music job page: each playlist row has a "Remove this playlist" button (tap twice to confirm; the owner 15 Dec 2026, wrongly named test playlists could not be deleted). New admin-only `POST api/playlist/remove` with `{name}` deletes that playlist and its songs. The plugin's behaviour is otherwise unchanged.

## [0.46.6] - 2026-12-15
- Playlist songs now use the standard table pattern (owner, 15 Dec 2026): the shared filter panel (search) above the shared sortable table with columns #, Title and Artist, instead of 'Show more'. All of a playlist's songs (up to 5,000) load when the playlist is opened, so search and sorting cover every song. `api/playlist` allows `limit` up to 5000.

## [0.46.5] - 2026-12-15
- Apple Music job page (owner, 15 Dec 2026: "store as 2 columns, the display doesn't paginate"): tapping a playlist now shows its songs as a Title / Artist table, 50 at a time with "Show 50 more" and "Showing N of M songs" (nothing is cut off any more; the old page showed the first 500). Songs are stored as title and artist in separate columns already. New read-only `GET api/playlist?name=<playlist>&offset=0&limit=50` returns one playlist's songs a page at a time; `api/playlists` now lists playlists only (name, song count, received). Searching the top box matches playlist names only.

## [0.46.4] - 2026-12-15
- Fix: `POST /plugin/apple_music/event` answered 'body too large' for a real playlist (limit 16 KB). An event plugin can now set its own `EVENT_MAX` (bytes); `apple_music` allows 2 MB. Other plugins keep 16 KB.
- `apple_music`: when a call is ignored, the log now says which part was missing (playlist name present or EMPTY, number of song lines, and the names of the JSON fields received). Field names only, never playlist or song names. Nothing else changes.

## [0.46.3] - 2026-12-15
- Job page redesign (owner, 15 Dec 2026: "that ui is gross"). The page now uses the same components as the Jobs list: results first, then a collapsed "About this job". Apple Music shows a searchable table of playlists (name, songs, received); tap a playlist to see its songs (title - artist, in playlist order, first 500). The search also matches song and artist names. Plan check shows its matrix as a table. `GET api/playlists` now includes each playlist's songs (title and artist). No other change. The text links to and from the job page are now buttons ("Open job page", "Back to Jobs"), as the UI style guide requires.

## [0.46.2] - 2026-12-15
- One page per job (owner, 15 Dec 2026): each job's row on the Jobs page has "Open this job's page" (`/job?name=<job>`). The page shows the job's overview (kind, mode, schedule, last and next run, runs, errors) and its own results: Apple Music playlists for `apple_music`, the outside AI plan checks for `plan_check`; other jobs say there are no extra results yet. The playlists and plan-check cards are no longer on the main Jobs page (same endpoints `api/playlists` and `api/plan-check`; an empty list says "No data"). Nothing else changes.

## [0.46.1] - 2026-12-15
- The Apple Music playlists card and the Outside AI plan checks card moved off the main Jobs page (owner, 15 Dec 2026) to a new page, Plugin results (`/plugins`, linked from the Jobs page). Same data and endpoints (`api/playlists`, `api/plan-check`); an empty list now says "No data" instead of hiding the card. Nothing else changes.

## [0.46.0] - 2026-12-15
- New plugin `plan_check` (owner, 15 Dec 2026): once a day it reads the outside-AI plans saved in the brain (`projects/*/plan.md`, read-only) and tallies, per AI and month, how many plans name a Home Assistant entity that does not exist now, how many only propose a new one, how many said UNCONFIRMED and how many Claude has reviewed. Own database `/data/plan_check/plan_check.db`; counts only in logs. Dry (default) stores nothing. New Jobs page card "Outside AI plan checks" (`GET api/plan-check`, admin ingress only, hidden until data exists). Add `plan_check` to the `plugins` option to use it. Nothing existing changes.

## [0.45.4] - 2026-12-15
- Jobs page: new "Apple Music playlists" card (owner, 15 Dec 2026) listing the playlists the iPhone Shortcut has sent: name, song count and when it arrived. Read-only from the `apple_music` plugin's own database (`GET api/playlists`, admin ingress only); the card stays hidden until a playlist has arrived. No new option, token or access. The plugin's behaviour is unchanged.

## [0.45.3] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.45.2] - 2026-12-14
- `property_alert` honours the pause flag from the ih_data Property page (ih_data 0.20.0): while the hub answer has `paused: true` no DM is sent, and new and pending listings are recorded as seen, so resuming never floods. Dry mode logs what it would record. No new option, token or access. Nothing else changes.

## [0.45.1] - 2026-12-14
- Fix: the add-on options `data_url` and `data_token` now reach the plugins (`ctx.option`). They were in the schema but never copied into the options the plugin host passes on, so `property_alert` always said "not set". Side effect to know: `bus_watch` and `car_charge`, which already read these two options, now use the Data hub for their route and places lookups when both are set (as their docs describe), instead of their direct fallback.

## [0.45.0] - 2026-12-14
- New plugin `property_alert` (owner, 14 Dec 2026): a Discord DM for each NEW home for sale in the saved Rightmove search kept by ih_data 0.19.0 (topic `property_search`). Polls the hub about twice a day (`minutes` 720). The first run, and the first run after the saved search changes, records what is listed as already seen and sends nothing. A listing id is alerted at most once ever (its row is marked sent before the DM goes out; a failed send is retried next run). One short DM per listing: price, bedrooms, type, address, Rightmove link, one emoji. More than `max_per_run` (5) new at once: the newest are sent and one line says how many more. Own database `/data/property_alert/property_alert.db` (ids, state and price only). Needs the existing options `data_url` and `data_token`, and a hub client allowed the topic. Dry (default): reads the hub, logs what it would record or send, writes and sends nothing. Nothing existing changes.
- The version in `app/manifest.json` was left at 0.34.0 by earlier releases; it now matches config.yaml.

## [0.44.0] - 2026-12-13
- New event plugin `apple_music` (task 664): receives playlists from an iPhone Shortcut at POST /plugin/apple_music/event (Bearer files_token). Body {"playlist": name, "songs": "Title || Artist" lines}; each line is split once on ' || '. Stored in its own database /data/apple_music/apple_music.db (a playlist is replaced on each send). Logs counts only. Dry stores nothing. Add `apple_music` to the `plugins` option to use it.

## [0.43.0] - 2026-12-12
- fire_advisor: second way to spot a fire. A room (setting `ref_entity` = a thermostat, `above_c`) that is at least `above_c` degrees above the higher of that thermostat's setpoint and the outside temperature now counts as a lit fire, so a slow warm-up the 'quick rise' check misses (Snug, 12 Dec: 21.1 to 23.0 over 80 min, no fire shown on the floor plan) is still recorded. Off while `above_c` is 0. New tests.

## [0.42.1] - 2026-12-12
- Fix: the hourly housekeeping of ih_jobs' own database (jobsdb.maintain) failed every hour since 14 Nov with `FileNotFoundError ... 'ih-<date>.db'`. It read the age of the newest snapshot from the bare file name instead of the full path, so it never saw a snapshot and could never take the nightly one. The log showed this under bus_watch (451 lines in the go-live compare report). It now joins the backup folder. New tests (TestMaintain). The same line exists in ih_transport/app/jobsdb.py (separate add-on, not changed here).

## [0.42.0] - 2026-12-11
- ih-filter-panel: the reset control is now a fixed 44px ↺ button in the bar (disabled until a search or filter is active), so the search box no longer shrinks and the panel no longer jumps when a filter is set (owner, 11 Dec).

## [0.41.0] - 2026-12-11
- Jobs filter bar reworked after the owner's review (shared ih-filter-panel / ih-table): a small x inside the search box clears only the search text; the Filters button shows how many filters are active and opens the selects; "Reset filters" sits next to it (only while something is active) and resets filters and search; the Clear button inside the collapsed area is gone. The count moved out of the filter box into the list header ("30 jobs", or "Showing 4 of 30 jobs" while filtered) with a compact Sort by control on the right on a phone.

## [0.40.0] - 2026-12-11
- The Jobs page is now the exemplar for the shared IH page components (ih_ui/elements.js): ih-page-heading with an ih-tools-menu, ih-chip, ih-card, ih-metric, ih-collapsible-row, ih-filter-panel, ih-table, ih-button and the ih-loading / ih-error / ih-empty states. The page file is layout and data only and has no page CSS. The job list is now a sortable table (cards on a phone) with a filter panel (search, Status, Mode, Clear) and a visible count; the health chip hides while all is well. Every behaviour of 0.39.0 is kept. The Batteries page keeps its old styles in batteries.css.

## [0.39.0] - 2026-12-11
- Jobs page rewritten against the owner's 11 Dec UI review. "N jobs failing" now names each job, its last error in plain words and a button (Open details; Open PR when a link is known). Family add-ons are rows in the same job list (a down add-on counts as failed). The AI trust test results moved into a collapsed "Latest test results" detail on the trust row (data kept; to be published to the AI layer later). The "PR guard ... commits but no PR" message is shown as a plain sentence with Open PR only when a link exists, otherwise what to do. "Live" chips are gone: a chip shows only for Test mode / Off / Paused, with a one-line explanation on tap. Removed the stale Bus types / Batteries footer note and the Batteries link (the batteries page itself still works).

## [0.38.0] - 2026-12-11
- Batteries page now has everything the old HA dashboard Tech > Batteries had, so that dashboard can be retired. New: the audit table (per battery type: devices, in use, spares, soon, flag BUY/Low/OK/Spare, buy at least; tap a row to see its devices and what is needed within 30 days) and the spare-stock steppers (- / + for every type, new `POST /api/battery/stock` with `{type, delta}`; moves `input_number.battery_stock_<type>`, never below 0 or above the helper's max, only those helpers). The + button is also the undo for an automatic decrement after a swap.
- Parity list (old -> new): forecast table -> "All batteries"; battery audit table with row-expand -> "Batteries in use, spares and needed soon"; 14 spare-stock steppers -> "Spare stock"; swap log -> "Recent battery swaps". Not copied: the old page's type chips (use the table instead).

## [0.37.0] - 2026-12-11
- New Batteries page (open it from the link on the Jobs page, or `batteries`) and read-only `GET /api/battery`. Shows every battery from sensor.battery_forecast sorted by change-by date (Name, Area, Kind, Battery type, % now, Change by, Empty on) with search, Area and Kind filters and Clear; due soon (change by within 21 days, or 25% or less) is highlighted. Also the last battery swaps from sensor.battery_swap_log and whether the battery_watch plugin is live or in test mode. Missing sensors show an empty page, not an error.

## [0.36.0] - 2026-12-11
- battery_watch: optional Discord DM alert (owner, 11 Dec 2026: the kitchen lock emailed them but IH said nothing). New settings `alert_user_id` (empty = off), `alert_token_option` (`discord_token`), `alert_days` (21), `alert_pct` (25). One DM per battery when its change-by date is within `alert_days` days or it is at or under `alert_pct` %; sent once, and armed again when the battery is no longer due (replaced). Dry mode logs the DM and saves nothing. Nothing changes with `alert_user_id` empty.

## [0.35.1] - 2026-12-11
- Removed the `transport_page` plugin (the HA Transport dashboard builder). The Buses tab in IH Transport (0.11.0) now draws live status, timetable, journey history and bus-type controls itself. If an old Transport dashboard exists in Home Assistant it stays as it is and is no longer updated; delete it by hand if not wanted. Bus-type answers still go through `POST /plugin/bus_watch/overrides`.

## [0.35.0] - 2026-12-10
- bus_watch: after each poll it copies `/data/bus_watch/shadow.jsonl` to `/share/bus_watch/shadow.jsonl` (new option `share_dir`, default `/share/bus_watch`, empty = off; never in dry mode; a failed copy is logged and does not stop tracking). Why: the shadow rows could not be read from outside the add-on, so the ih_data rows could not be compared with the old poller's log before the own poller is retired.

## [0.34.0] - 2026-12-07
- bus_watch: reads the bus positions from the ih_data hub (`/data/bus`, `all=1`) FIRST, using the existing options `data_url` and `data_token`; its own BODS poller is the automatic fallback. The fallback is used when the hub options are unset, the hub is down, answers 4xx/5xx or something unusable, says `live: false` (outside its poll window: no data), or returns no buses. Selection logic, vehicle-type tiers, promise log and shadow logging are unchanged. From the hub, `journey_code` becomes the bus `code`; the hub's `rem_km`/`off_route_km` (it projects each bus onto the route of that stop) replace the plugin's own projection when `eta_method` is `route` (the minutes are still made with the plugin's `avg_speed_kmh` and `road_factor`); `eta_method` `route` is written as `route: "stops"` in shadow poll rows; `passed_or_off_route` buses are skipped; a `straight_line` answer is ignored and the plugin projects the bus itself. The `kind: "all"` shadow rows list every bus of the line (`all=1`). The BODS key option is only needed for the fallback. One hub call per pass and stop. Nothing changes with `data_url`/`data_token` empty.

## [0.33.0] - 2026-12-07
- car_charge: place lookups and driving distances can come from the ih_data hub (`/data/places`, `/data/route`). New optional add-on options `data_url` and `data_token` (this add-on's entry in the hub's `clients`). When both are set the plugin asks the hub first (the hub follows the Nominatim and OSRM usage rules and keeps a long cache); if the hub is down or cannot answer, it asks Nominatim and OSRM itself exactly as before. Distances are the same OSRM driving figures (km converted to miles); when the hub reports its straight-line estimate, the plugin uses it like its own straight-line x 1.3 fallback and does not cache it. Nothing changes with the options empty. train_watch and bus_watch are unchanged (they need fresher or fuller data than the hub serves).

## [0.32.0] - 2026-12-07
- New plugin `claude_login_watch` (owner, 7 Dec 2026): a Discord DM when the Claude login on the HA terminal is lost (again every 3 h while it stays lost), when it is back, once a day while it expires within 3 days, and when the host check stops (no new result for 20 min). Runs every 5 minutes. An add-on cannot run `claude`, so a small host script writes `claude auth status` (no model call, no tokens) to `/share/claude_login/status.json` every 5 minutes and this plugin reads it. Settings: `user_id`, `token_option`, `status_file`, `warn_days`, `repeat_h`, `stale_min`. Dry by default like other plugins.

## [0.31.0] - 2026-12-07
- New plugin `train_watch` (task #384): a Discord DM when a train you list is 3+ min late (or the forecast moves 3+ min again), cancelled, or changes platform. Any journey: list `{from, to, date, time, name?, window_min?, delay_min?}` entries in the plugin settings (station codes, scheduled departure); entries outside their window (default 120 min before departure) or past departure are skipped.
- Uses the Real Time Trains free tier: one `/gb-nr/location` call per route per run (every 2 min, only inside a window), well inside 10/min, 100/h, 1000/day. Backs off on a rate-limit (Retry-After) or any error; one DM if RTT stays unreachable in the last 30 min before a train. Each alert is sent once (state per journey). Dry by default: logs what it would DM, saves nothing.
- New option `rtt_token` (password): the RTT refresh token; exchanged for a short-lived access token, never logged.
- Not tested against the real RTT service (needs one live dry run after merge).

## [0.30.0] - 2026-12-08
- `trust` plugin (task #15): `POST /plugin/trust/run` (existing route, files_token) now does a forced run. It skips the "day 1 of the month, after run_hour" check, is ALWAYS dry (no to-do, even when the plugin is live) and does not touch the month's row or state, so a real monthly result is never overwritten. The result (scores per AI and question, calls made, no answer text) is written to `/data/trust/forced_run.json`, readable with `GET /plugin/trust/file/forced_run.json`. Use it to compare the scoring with the old host job.
- A forced run still asks the AI layer the 8 questions per eligible AI (dry does not mean no calls: about 80 calls in all). The timer and the plugin's normal run are unchanged.
- Plugin context: new `ctx.trigger` ('api' for the route, 'timer', 'manual', ...).

## [0.29.1] - 2026-12-07
- Jobs list: search, Show and Sort by now sit in the shared Filters button and hidden panel, with the "3 of 9" count (UI standard slice 3, task #504).

## [0.29.0] - 2026-12-08
- New plugin `github_issues` (task #501): every 15 minutes it turns each new open issue of the public Intelligent-Home repo into an IH Task (title `IH <addon>: <issue title> (GH #N)`, description = issue URL + body, priority high, due in 7 days), then comments `Tracked as IH Task #N` and adds the label `ih-task` (created if missing). Pull requests, closed issues and issues that already have the label, an `IH Task #N` comment or a row in the plugin's own table are skipped. The table (`/data/github_issues/ih.db`) is the dedupe, so a restart never makes duplicates; a failed comment or label is retried alone on the next run. Seeded with issue 439 -> task 500.
- Dry by default: reads GitHub, logs what it would do, writes nothing to GitHub or the Tasks add-on. The comment on GitHub holds only the task number (the repo is public).
- New options `github_token` (REPLACE_ME until set; needs issues write), `tasks_url` and `tasks_token` (the Tasks add-on worker token).
- Page: new "GitHub issues to tasks" card (last run and the issue-to-task map, numbers only).

## [0.28.0] - 2026-12-04
- New plugin `brain_snapshot` (task #416): the daily 04:00 local git snapshot of the House Brain ("Daily snapshot <date>"). Dry by default: logs "would commit N files" and commits nothing. Refuses to run if the repo has any remote, so private notes can never leave the house.
- Dockerfile now installs git (needs an add-on rebuild). Not installed or switched live: the host snapshot job stays until the owner approves the cutover.

## [0.27.0] - 2026-12-03
- New plugin `birthdays_feed`: publishes the upcoming and Kindle birthday sensors from the brain people notes (port of birthdays.py; first names, day and month only). Twin entity ids by default.
- New plugin `contracts`: contracts, leases and loans sensor with the daily reminders sent through the IH assistant (port of contracts.py; data in the add-on data folder). New options `assistant_url` and `assistant_token`. Reminders are off until `remind` is set.
- Both start in dry mode and publish nothing until set live.

## [0.26.0] - 2026-12-03
- New plugin `battery_watch` (task #468, part of #421): the house battery forecast and the spare-battery swap detector as one plugin. Dry by default: it logs what it would publish and writes nothing (no sensor, no helper, no saved state).
- Forecast (start-up and every 6 h): days left per battery from HA long-term statistics (websocket) plus the entity, device and area registries and history for the solo drop-out check. Same maths as the old `battery_forecast.py` (Theil-Sen slope, reset jump, per-model empty level, stuck-at-100 flag, keys d r e c p n a k b s f); checked equal on the live data. Publishes `sensor.battery_forecast`.
- Swap detector (every 5 min): reads battery states over REST, sets `input_number.battery_stock_<type>` itself, keeps the 30-point jump and 540 s hold rules; its state and last 10 events live in the plugin's own state; publishes `sensor.battery_swap_log`.
- Not installed or switched live here: the old shell commands and the `battery_swap_watch` automation stay until the owner approves the swap.

## [0.25.0] - 2026-12-03
- Shared tab bar (Tasks, Work, Runner, Jobs, Usage) under the top bar: each tab links to that add-on's own page, so one IH Tasks experience across five add-ons (task #456). Data, logins and old endpoints are unchanged.

## [0.24.0] - 2026-12-01
- New plugin `trust`: the monthly AI trust test, ported from the add-on ih_jobs_trust (task #359, first step of the Jobs family merge). Day 1 of the month at or after `run_hour`, 8 fixed non-private questions to each eligible AI through the AI layer, scored, one row per month in its OWN database `/data/trust/trust.db` (not ih.db). Dry by default (records, adds no to-do); live = `plugins[].live` true and no `STOP_LIVE` / `STOP_trust` file. Uses the options `ai_layer_url` and `ai_layer_token`; settings JSON: `run_hour`, `pause_s`, `providers`, `exclude`, `keep_answers`, `todo_entity`, `timezone`.
- The old child's history is copied, never moved: host helper `ih/trust_copy.py` reads the child's new `GET /export` and posts the files to `POST /plugin/trust/import`; the plugin then copies them into `trust.db` (verified) and trashes only the flat files.
- Page: new "AI trust test" card (latest month and score per AI; names and scores only).
- `backupstore` and `metoffice` already run here, so nothing changes for them. The child add-ons stay installed and keep registering; nothing is switched off by this release.
## [0.23.3] - 2026-12-02
- Bus types now live only in IH Transport. The "Bus types" card is gone from the Jobs admin page (a one-line note points to IH Transport), and so are its ingress endpoints `/api/bus-types` (GET and POST). The Transport page card (`transport_page`) no longer shows the "Open the admin Bus types card" link, and the `type_admin_url` setting is ignored.
- Unchanged: `GET` and `POST /plugin/bus_watch/overrides` (used by IH Transport and the Home Assistant save script), the answers in `/data/ih.db`, and the `unknown_codes` attributes.

## [0.23.2] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.23.1] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.23.0] - 2026-11-27
- Sensors published by plugins (speed_measure, brain_stats, car_log, bus_watch, photo_albums, legacy set_state) are saved and posted again after a Home Assistant restart: at add-on start, on homeassistant_started, and every 5 min for any that are missing/unavailable/unknown. Dry and kill-switched plugins post nothing.

## [0.22.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.22.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.22.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.22.0] - 2026-11-27

### Added
- `transport_page`: optional "Bus types" card on the Transport page (settings `type_code_entity`, `type_deck_entity`, `type_save_entity`, `type_admin_url`): a code dropdown, a single/double/unknown choice, a Save button and a link to the admin Bus types card as a fallback. The save itself is a Home Assistant script that calls `POST /plugin/bus_watch/overrides`, so the token never goes in a dashboard. The admin card is unchanged.
- `bus_watch`: the promise entity now carries `unknown_codes` (ALL unclassified codes without an answer, newest first, at most 200) and `unknown_count`, to fill that dropdown.

### Changed
- `bus_watch`: the AI question now asks for make and model, deck (single or double) and the registration plate, not only the model. Only the first line (make and model) is used as before.

## [0.21.0] - 2026-11-20

### Added
- "Bus types" card on the admin ingress page: lists bus codes the `bus_watch` promise log could not classify (count, last seen) and lets you choose single, double or unknown for each. The answer is saved in the add-on's own database, the same place as `POST /plugin/bus_watch/overrides`. If the database is down the page says nothing was saved.
- `GET /plugin/bus_watch/overrides` also returns `unknown`: the unclassified codes from the promise log that have no answer yet.

## [0.20.0] - 2026-11-14

### Added
- New plugin `transport_page`: builds and keeps the read-only "Transport" Home Assistant dashboard (the bus page) from the entities `bus_watch` publishes (morning and home sensors, promise log, schedule). It replaces the host script `build_rob.py`, so the page is generated by this add-on. It checks every 30 minutes, saves through the Home Assistant websocket only when the content changed, creates the dashboard if it is missing, and never touches anything else. Dry logs what it would save. Every house value (entity names, route label, intro text, optional "record a bus type" card entities) is a setting; the defaults are generic.

### Changed
- `bus_watch` promise rows (the promise entity attribute `rows`) now carry an `id` (`date-journey-time`), so a table can key them.

## [0.19.0] - 2026-11-14

### Added
- The add-on has its own SQLite database, `/data/ih.db` (table `bus_deck_overrides`), made with `ihlib.db` (new `app/jobsdb.py`). A person's answer to "what type is bus OP-12345?" is stored there, not in a plain file. Nightly snapshot (kept 3, restore-checked) and the 30-day trash are handled by the same helper.
- `GET` and `POST /plugin/bus_watch/overrides` (same `files_token` as the other plugin endpoints). POST body `{"code": "OP-12345", "deck": "single" | "double" | "unknown"}`; `unknown` removes the answer. A database that cannot save answers `503` with the reason, never a false "saved".

### Changed
- `bus_watch` reads deck answers from the database. An old `deck_overrides.json` in the plugin state folder is imported once in live mode (entries it cannot use are logged) and then moved to `/data/trash` (deleted after 30 days). In dry mode the file is only read, never moved.
- If the database cannot open, lookups fall back to the old file and the bus job keeps running.

## [0.18.3] - 2026-11-14

### Added
- `bus_watch` reads manual deck answers from the plugin state file `deck_overrides.json` (same shape as the old tracker's file, e.g. `{"63705": "single"}`). A manual answer wins over the vehicle page, the fleet list and any cached AI guess, and is never cached. "unknown" or any other value is ignored. The AI step (tier 3) was already in 0.18.x and stays "unverified" = unknown for promise records.

## [0.18.2] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.18.1] - 2026-11-08

### Changed
- `bus_watch` matches the old scripts more closely. Vehicle type lookup has all three tiers: the vehicle page, the operator fleet list page (setting `fleet_list_url`, cached 24 h) and, last, an outside AI through the `ih_ai_layer` add-on (options `ai_layer_url`, `ai_layer_token`; settings `operator_name`, `ai_order`, `ai_retry_days`). The AI step is off without the token, never runs in dry, sends only the operator name and fleet number, keeps one short plain-text model name marked "(AI, unverified)" and never decides a promise verdict. Unusable answers are not asked again for 7 days; layer trouble retries after an hour.
- The sensor `deck` uses the old script's full double-decker list.
- The pass interval is now 30 s. The tracker asks the feed every `poll_seconds` (90) and the sensors and page data publish every `publish_interval` (120 s) exactly, whatever the pass. No feed calls outside windows.
- A return-journey "would send" line is logged when the bus is about to arrive (shadow only, as before).

## [0.18.0] - 2026-11-08

### Added
- `bus_watch` return journey: a second journey in the other direction (settings `return_leg`, `return_route_stops`) is tracked and recorded like the morning one. Shadow rows and promise records carry `"journey": "return"`; return records are never the promised journey. The usual bus is the first departure a set time after the lesson ends.
- `bus_watch` publishes its data as Home Assistant entities (live only; dry logs): `publish_entity` (return sensor, same state text and attributes as the old script), `morning_entity` (same for the morning journey), `promise_entity` (record count, newest rows under 60 KB, counts, summary) and `schedule_entity` (week rules and closed days). A dashboard only reads them; no script has to run. Settings `publish_interval` (120 s), `publish_name`, `morning_name`, `promise_rows`, `return_row_prefix`, `direction_label`.
- Tracker and sensors share one feed fetch per pass; outside a window there is no feed call.

### Changed
- Promise records now have a `journey` field (`morning` for all earlier records) and are matched per journey.
- `promise_webhook_url` is no longer the way to feed a dashboard (the option still works).

## [0.17.1] - 2026-11-08

### Fixed
- `spare_ai` reviews: text is cut at a whole line and ends with a note that a cut-off last line is not a bug (reviews were reporting half lines as bugs).
- `spare_ai` reads `<folder>/decisions.json`, a ledger of findings a person already checked, and tells the AIs not to report them again (stops the same false finding coming back night after night).

## [0.17.0] - 2026-11-07

### Added
- `spare_ai` standing backlog: when the commit review leaves budget, it works one add-on directory of the public repo per night in rotation (whole-code review, docs-versus-code check, docs drafting). Results go to `done/` as UNCHECKED suggestions, never edits. New plugin settings `backlog` (default true), `backlog_share` (max percent of the night's budget, default 40), `backlog_files` (3) and `backlog_repeat_days` (14, no repeats). Providers with most spare allowance answer first. Text is scrubbed before sending. Tests added.

## [0.16.2] - 2026-11-05

### Changed
- The add-on page has a sticky top bar with a one-tap "‹ Intelligent Home" link back to the Operations console (whole Home Assistant window). Job rows are unchanged.

## [0.16.1] - 2026-11-05

### Changed
- The Jobs page now matches the Games-style pages: a health pill, a "What matters now" summary (failing jobs, last run, next run, not run yet), search, a Show filter (All, Live, Test mode, Switched off, Not run yet), sorting (Next run, Last run, Name, Most runs) and a visible count.
- One compact row per job. Opening a row shows every field (kind, mode, why, last run, last run mode, result, next run, runs, errors, last error). Switched-off jobs sit in one collapsed section. About is collapsed.
- Separate, plain messages for loading, no jobs, no filter matches and a failed read (a failed read never looks like an empty list). Next-run sorting uses real times, so a job due tomorrow never sorts before one due sooner today.
- New "Family add-ons" card: whether each child add-on (Backup, Met Office, Trust) is running, and its mode, from the same status the page already read.

### Added
- `GET api/jobs` now also returns each job's `schedule` (cleaned) and a `children` list (name, mode, running, version). Existing fields are unchanged. The page logic is in `jobs-logic.js` (served by the same ingress server) with unit tests.

## [0.16.0] - 2026-11-05

### Added
- New plugin `spare_ai`: each night it spends the unused part of each free AI provider's daily allowance (read from the AI Layer `/status`) on queued, non-private tasks and on a free second-opinion review of the last day's commits to a public GitHub repository. Each task is asked of several different providers, then compared by another one. Answers are unverified and saved as Markdown files. Dry by default (no AI calls).
- New add-on options `ai_layer_url` (default `http://172.30.32.1:8801`) and `ai_layer_token` (the AI Layer `api_token`; password).

## [0.15.7] - 2026-11-04

### Added
- Show Jobs child reports inside Manager using their existing signed status channel; retain original sample times so stale children cannot appear freshly reported.

## [0.15.6] - 2026-11-04

### Added
- Push a bounded, read-only Jobs report into Intelligent Home Manager, including mode, built-in runs, errors, child count and last activity; stale reports are labelled.

## [0.15.5] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.

## [0.15.4] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs. Plugin event spans carry the payload size.

## [0.15.3] - 2026-11-04

### Changed
- Any Jobs child add-on can register its own job (name: lowercase letters, digits, `_`), not only `backupstore` and `metoffice`. Child-only jobs are run through their child (no built-in copy). Fixes `ih_jobs_trust` being refused.

## [0.15.2] - 2026-11-04

### Changed
- Add an ingress-only summary of built-in and plugin runs, modes, outcomes, timestamps and unavailable states.

### Fixed
- Remove the house-specific fleet page from the public default; the optional fleet fallback is now disabled until an operator-specific URL is configured privately.

## [0.15.1] - 2026-11-03

### Added
- one metadata-only trace per plugin pass (shared ihlib.trace; service-loop plugins are not traced); off without an ingest token. Also publishes the free_power_value plugin (0.15.0, dry first).

## [0.15.0] - 2026-11-01
### Added
- Plugin `free_power_value` (hourly, dry first): after each supplier free electricity session or Happy Hour, works out the kWh used (Home Assistant long-term statistics), what it would have cost at the normal rate, and the extra over the usual baseline. Keeps one line per session and a winter total (season 1 Nov to 14 Feb) in its own data file; posts one message per session block (live) or logs it (dry).
## [0.14.3] - 2026-11-02

### Added
- Report last successful plugin completion and mode, preserving that evidence after a later failure. Success includes dry runs and expected skips; it is not a delivery acknowledgement.

## [0.14.2] - 2026-11-01
### Fixed
- Count and log plugin failures when run or event handlers return false.

## [0.14.1] - 2026-10-31
### Fixed
- `photo_albums` waits out a Home Assistant restart inside the pass (one "not reachable" line, no error).
- `brain_inbox` treats 429, 5xx and network errors as retry (keeps channel and cursor); refusals log the HTTP code.
- `bus_watch` dry mode keeps in-progress sessions across an add-on restart.
### Added
- `car_tyres` draws its own tyre picture (setting `draw_picture`, default true).
- `car_tyres` setting `tyre_image_url`: use a transparent top-down car PNG (fetched at send time) under the four pressure labels instead of the drawn line-art car. Pure Python PNG decode (all colour types, bit depths 1-16, all filters); any failure falls back to the drawn car.

## [0.14.0] - 2026-10-31
### Added
- Plugin `speed_measure` (every 6 hours): download speed from 4 parallel downloads, published as a sensor (port of the speedtest shell script).
- Plugin `brain_stats` (hourly): brain size and complexity numbers plus search timing, published as a sensor. Reads the brain folder in share, read-only.
### Changed
- `car_log` `publish_entity` now also writes the unit (GBP), icon and name, so it can replace the old command-line sensor.

## [0.13.1] - 2026-10-30
### Changed
- Plugin `receipt_photos` now needs no paid key. New setting `mode` (default `handoff`): receipt photos from the shopping channel are saved to `/share/receipts/inbox/<message id>/<n>.<ext>` and the acknowledgement is posted; the host reads them on the owner's own Claude subscription, ticks the open items and posts the summary. Dry logs `[DRY] would save receipt N photo(s) B bytes` and writes nothing. The paid API mode is kept (`mode` api, only works when the option `anthropic_key` is set). New setting `inbox_dir`.

## [0.13.0] - 2026-10-30
### Added
- Plugin `receipt_photos` (every 5 minutes): receipt photos posted in the shopping channel by allowed users are read by the Anthropic API, matching items on the shopping list are ticked, and a summary is posted (port of receipt_check.sh and receipt_apply.py). Dry runs read the channel and download the photos but make no AI call and change nothing; they log counts only.
- Option `anthropic_key` (password, optional): the Anthropic API key for `receipt_photos` (live only).

## [0.12.0] - 2026-10-30
### Added
- Plugin kind `event` (no timer): `POST /plugin/<name>/event` (files_token, JSON object up to 16 KiB) hands one event to a plugin's `event(ctx, payload)`. Same dry/live and kill-switch rules as other plugins. `POST /plugin/<name>/run` answers 409 for event plugins.
- Plugin `eufy_person` (event): a person at an outdoor Eufy camera -> the event picture and a line of text in a Discord channel (default `camera`), with the host script's rules (5 minutes per camera, fresh-picture checks, duplicate picture check). Uses the existing `discord_token` option, `homeassistant_api` and media map. Dry runs fetch the picture and log `[DRY] would post camera=<key> image=<bytes> bytes` only.

## [0.11.0] - 2026-10-29
### Added
- Plugin `brain_inbox` (service, polls every 10 seconds): files messages from a Discord channel (default `brain-inbox`) sent by allowed users into the brain inbox as notes, with attachments, and reacts with a check mark. Uses the existing `discord_token` option and the existing share folder map. Dry runs only read the channel and log note names and sizes.

## [0.10.1] - 2026-10-29
### Added
- `POST /plugin/<name>/run` (files_token): run a timer plugin now, for example a persona's "check email". Service plugins answer 409.

## [0.10.0] - 2026-10-29
### Added
- Plugin `mail_inbox` (every 30 minutes): files unread mail from allowed senders that pass the DMARC check into the brain inbox (notes and attachments), marks everything else read, and logs counts only. Dry runs connect read-only and change nothing.
- Option `mail_password` (password, optional): the mailbox app password for `mail_inbox`.

## [0.9.1] - 2026-10-29
### Fixed
- bus_watch could never read the bus feed: the `bods_api_key` option was not passed to plugins.

## [0.9.0] - 2026-10-29

### Added
- Option `files_token` (empty = off, endpoints answer 403). With it, `GET /plugin/<name>/files`, `GET /plugin/<name>/file/<file>` and `POST /plugin/<name>/import` let the host read and seed plugin state files (`.json` / `.jsonl` only, validated, atomic, 1 MiB limit).

## [0.8.2] - 2026-10-28

### Fixed
- Event listeners (photo_albums) no longer drop and reconnect every 50 seconds: a websocket ping from Home Assistant is answered and the listener goes back to waiting.

## [0.8.1] - 2026-10-28

### Changed

- Uses the shared ihlib library for Home Assistant calls and log masking. No change in behaviour.

## [0.8.0] - 2026-10-28

### Added
- Folder access: `map: media:rw, share:rw` in `config.yaml`. Needed for the two photo plugins only (the albums live under `/media`, the brain photos and a private file share under `/share`). No other plugin reads or writes these folders. This widens what the add-on can touch, so check it when updating.
- Plugin `photo_catalogue` (daily 03:20): catalogues photos from the brain attachments and allow-listed media folders into viewable albums (1600 px copies, 400 px thumbnails, by topic and by month, optional private file-share copy, family-shared albums). Skip rules (file-name pattern, private-note marker) are settings. Dry by default.
- Plugin `photo_albums` (service): manual albums driven by a dashboard card through a Home Assistant event (create, rename, add, move, share, delete, upload ingest). Dry by default (runs each action in memory only).
- Pillow 11.0.0 in the image (resizing; replaces the old node tool). Missing Pillow is logged and the live plugin does nothing.
- Shared library: `HA.subscribe_events` (bounded event subscription over the websocket) and `WS.wait`.

## [0.7.0] - 2026-10-28

### Added
- New plugin schedule kind `service`: the host runs the plugin in its own supervised thread, one pass every `seconds` (settings can override it). Each pass gets a fresh context, so dry/live, kill-switch files and the clock are re-read; a crash in a pass is logged and the loop carries on. The 30-second timer ignores service plugins.
- Plugin `bus_watch`: recorder for one bus route during morning windows. Reads the Bus Open Data vehicle feed, estimates minutes to a stop, keeps a shadow log and a promise log (which vehicle came, double-decker or not), and can POST the promise log to a host webhook so the host can rebuild a page. Never sends a message. Dry by default (reads the feed, logs what it would write, writes nothing).
- Option `bods_api_key` (optional password) for the feed key; plugins read options through `ctx.option(name)`.
- Shared library: `Http.post_json` (JSON POST, returns the status code).

## [0.6.0] - 2026-10-28

### Added
- Plugin `trv_watch`: every 30 minutes finds radiator valves (ZHA) whose temperature reading is frozen, reconfigures them (12 h cap per valve) and puts one display message if still frozen an hour later. Dry by default; only ONE live copy (host loop or plugin) may run.
- Plugin `fire_advisor`: log-burner helper (fire detection every 10 minutes, fire-lit switch and stuffy nudge, daily advice row, weekly review text in plugin state).
- Shared library: `ihlib.series` (history rows to time series, windows, value-at), used by both plugins. Websocket calls (`ctx.ha.ws`, `ctx.ha.ws_many`) now used for registries, ZHA and statistics.

## [0.5.0] - 2026-10-28

### Added
- Plugin `car_log`: logs electric-car charge sessions with their cost (every 10 minutes); can publish a summary entity for a dashboard.
- Plugin `car_tyres`: DM with a picture when a tyre is low (cold tyres only, with a cooldown).
- Plugin `car_charge`: evening car card and heads-up about tomorrow's calendar trips (geocoder and router lookups, cached).
- Plugin helpers: `ctx.http` (JSON and picture fetch with a polite per-host gap), `ctx.discord.dm(..., embeds=, file=)` (dry = log only), `ctx.ha.calendar_events`, `ctx.sibling_state`.
- Shared library: Discord messages with embeds and one attached file.

## [0.4.2] - 2026-10-28

### Changed
- `mqtt_password` and `signing_key` are optional: only the orchestrator scheduler (off by default) uses them. Status shows the right version.

## [0.4.1] - 2026-10-28

### Added
- Plugin `birthday_reminder`: a daily DM about birthdays 7 and 3 days ahead (list in settings).

## [0.4.0] - 2026-10-28

### Added
- Plugins: extra jobs can be added in app/plugins and enabled by option.

## [0.3.0] - 2026-10-26

### Added
- Parent of the Jobs family: lists and triggers child job add-ons, which register with it.

## [0.2.0] - 2026-10-25

### Changed
- Home-specific details moved into options.

## [0.1.0] - 2026-10-25

### Added
- Initial release: backup storage sensors and Met Office forecast, dry-run by default.

## 0.14.4
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.

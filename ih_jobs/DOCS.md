# Intelligent Home - Jobs

## What it does

Parent of the Jobs family; lists and triggers the child job add-ons. Hourly Home Assistant jobs: backup storage sensors and the Met Office forecast. Dry-run by default; each job goes live only when told to (live_jobs) after any older loop is switched off. Parent of its family.

## Requires

- an MQTT broker (the Mosquitto add-on works)
- Home Assistant OS or Supervised (add-ons need the Supervisor)

## Set-up

1. Add the Intelligent Home repository in the add-on store and install **Intelligent Home - Jobs**.
2. Install the Intelligent Home orchestrator first if you can. When its settings hub is on, it fills shared keys (such as `register_key`, `signing_key` and `ingest_token`) of this add-on automatically.
3. Open the Configuration tab and set `met_office_key`, `ingest_token`, `register_key` (skip any the settings hub fills).
4. Start the add-on and read the log. It starts in dry-run mode, so it changes nothing yet.
5. When the log looks right, set `mode` to `live`.

## Options

Set these in the add-on Configuration tab. Required = must be filled before it can work (the settings hub may fill it).

| Option | Required? | What it is |
|---|---|---|
| `log_payloads` | No | Off: logs one line of metadata per request. On: the line also holds the first 200 characters of the request and reply. Keys are never logged. Default: `false`. |
| `mode` | No | `dry` logs what it would do and changes nothing; `live` acts. Default: `dry`. |
| `live_jobs` | No | Jobs allowed to act |
| `old_loops_disabled` | No | You switched older scripts off. Default: `false`. |
| `met_office_key` | Yes | Met Office DataHub API key (secret) |
| `drive_used_entity` | No | Your two Google Drive storage sensors; empty = no drive sensor |
| `drive_total_entity` | No | Your two Google Drive storage sensors; empty = no drive sensor |
| `timezone` | No | Day boundaries for the forecast (default `Europe/London`, the Met Office area) |
| `zone_entity` | No | Zone whose latitude/longitude is used. Default: `zone.home`. |
| `fallback_weather_entity` | No | Weather entity used when Met Office data is missing or stale. Default: `weather.forecast_home`. |
| `ingest_url` | No | Status page add-on (default host is the Supervisor gateway `172.30.32.1`, port 8790) |
| `ingest_token` | Yes | Status page add-on (default host is the Supervisor gateway `172.30.32.1`, port 8790) |
| `mqtt_host` | No | MQTT broker host (default: the Mosquitto add-on). |
| `mqtt_port` | No | MQTT broker port. Default: `1883`. |
| `mqtt_user` | No | MQTT user name for this add-on. Default: `ih_jobs`. |
| `mqtt_password` | No | MQTT password for this add-on. |
| `enable_scheduler` | No | Receive scheduled runs (needs a signing key). Default: `false`. |
| `signing_key` | No | Receive scheduled runs (needs a signing key) |
| `register_key` | Yes | Shared secret. Must be the same value in this add-on and its parent. Empty = link off. |
| `run_builtin_jobs` | No | Run the built-in jobs in this add-on until the child add-ons take over. Default: `true`. |
| `disk_total_entity` | No | Optional sensor with total disk size. |
| `disk_used_entity` | No | Optional sensor with used disk size. |
| `host_info` | No | Ask the Supervisor for disk size. Switch off if it is refused. Default: `true`. |
| `discord_token` | No | Optional Discord bot token for plugins that post. |
| `files_token` | No | Setting `files_token`. |
| `bods_api_key` | No | Deprecated and unused: bus_watch no longer polls Bus Open Data itself (it reads the ih_data hub). Kept so existing settings do not break. |
| `rtt_token` | No | Real Time Trains refresh token for the train_watch plugin (the plugin setting rtt_option names this option). Never logged. |
| `mail_password` | No | Optional mailbox app password for the mail_inbox plugin (read with ctx.option, never logged). |
| `ai_layer_url` | No | AI Layer address for the spare_ai plugin. Default: `http://172.30.32.1:8801`. |
| `ai_layer_token` | No | The AI Layer `api_token` (admin). spare_ai skips with a log line when empty; never logged. |
| `anthropic_key` | No | Optional Anthropic API key for the receipt_photos plugin (reads receipt photos; live only, paid per call; never logged). |
| `assistant_url` | No | IH assistant address for the contracts plugin reminders. Default: `http://172.30.32.1:8830`. |
| `assistant_token` | No | The ih_assistant `api_token`. contracts sends nothing when empty; never logged. |
| `data_url` | No | ih_data hub address (for example `http://172.30.32.1:8870`). With `data_token` also set, the car_charge plugin looks up event places and driving distances through the hub, and the property_alert plugin reads `/data/property_search`, and the bus_watch plugin reads bus positions from the hub's `/data/bus` (its own BODS poller was removed in 0.46.14: with the hub down it records nothing and shows 'No data'); empty = both ask the public services directly. |
| `data_token` | No | This add-on's entry in the ih_data `clients` option. Never logged. |
| `plugins` | No | Extra job plugins to enable. |

## Broker (optional)

Set `broker_url` (the Orchestrator address) and `broker_key` (this add-on's module key) to ask the broker for the shared Discord bot token. The Orchestrator must also allow this add-on the secret name `discord_bot_token`. The add-on sends its registration (`app/manifest.json`, which declares that name) with its status, so `ingest_token` must be set.

- The broker token is used only when it matches your `discord_token` option, or the option is empty. If it differs, your option is used and the log says `differs`.
- With the broker off, unset or not answering, the option is used. It is asked again every minute.
- Only `discord_token` is asked from the broker. A plugin whose `token_option` names another option still uses that option.

Leave `broker_url` and `broker_key` empty to keep things as they are.

## Troubleshooting

- **Nothing happens, or replies start with `[dry]`.** The add-on starts safe because `mode` is `dry`. Switch it as in the last Set-up step once the log looks right.
- **Still dry after going live.** A file `/data/STOP` or `/data/STOP_LIVE` is a kill switch that forces dry mode. Delete it to re-enable.
- **Parent does not list this add-on / "cannot reach parent".** `register_key` must be identical in both add-ons, and `parent_url` must point at the parent (default gateway address and port). An empty key turns the link off.
- **Silent on the bus.** Check the `mqtt_*` options and that `signing_key` matches this module's entry in the orchestrator's `module_keys` (or let the settings hub fill it).

## Privacy

Everything stays on your network, except optional calls to the services you give keys for (for example the Met Office). No personal data is sent.

## More details

### Backup add-on list (job `backupaddons`, 0.59.0)
Home Assistant backs up all add-ons or a fixed list. This job keeps the fixed list equal to the installed add-ons, less the ones in `skip_addons` (comma separated, slug with or without the repository prefix; default `playwright-browser,ytuner`). It runs daily at 04:30 and once after start.

Until `backupaddons` is in `live_jobs` (with the other gates under "Going live") it only reports: the log shows what it would add or remove, and nothing is written. When live it writes the list to the backup settings and publishes `sensor.backup_addons_list` (`ok` or `changed`). Stop any older script that writes the same list first.

### Parent and children (0.3.0)
This add-on is the **parent**, "Intelligent Home - Jobs". The Backup and Met Office jobs run built in. (The separate `ih_jobs_backup` and `ih_jobs_metoffice` child add-ons were removed on 12 Dec 2026; the child link below is for other children such as `ih_jobs_trust`.)
- Set the same `register_key` here and in each child. Each child posts a signed registration every 30 s (`POST /register`, HMAC-SHA256 of the body, 5-minute freshness window). Empty key = link off, every registration refused.
- `GET /children` lists the children and their last status. `POST /trigger` (signed, body `{"job": "metoffice"}`) runs a job now.
- When the scheduler fires a job and its child is registered and fresh (seen in the last 2 minutes), the parent forwards the run to the child. Otherwise it runs its own built-in copy.
- `run_builtin_jobs` (default on, same as 0.2.x): turn it off once the children are live, so only the children act.
- New backupstore options `disk_total_entity`, `disk_used_entity`, `host_info`: see the child README (the disk size no longer makes the job fail).
- Boot: `boot: manual`. To auto-start set "Start on boot" and add `watchdog: http://[HOST]:[PORT:8792]/healthz` to `config.yaml` after the dry-run looks right.

### Going live
A job acts only when `mode` is `live`, the job is in `live_jobs`, `old_loops_disabled` is on (you stopped any older script doing the same), and `/data/STOP_LIVE` does not exist (kill switch). `set_live.py live|dry` flips the options in one step (needs `SUPERVISOR_TOKEN`).
Jobs run when the scheduler sends a signed message (every hour) and once 90 seconds after start.

### Plugins (0.4.0)
Drop a file in `app/plugins/` exposing `NAME`, `SCHEDULE` (`{"kind":"daily","at":"19:30"}`, `{"kind":"every","minutes":30}` or `{"kind":"service","seconds":90}`), `DEFAULTS`, `run(ctx)`. Turn it on with the option `plugins`: a list of `{name, live, settings}`; `settings` is a JSON text with that plugin's house values. Dry by default (`live: false`: logs what it would do). `/data/STOP_LIVE` or `/data/STOP_<name>` forces dry. State lives in `/data/<name>/`. `/status` shows mode, last run, last error and next run per plugin. Shared helpers: `app/ihlib` (a copy: edit `ihlib/` and run `sync_ihlib.sh`).

First plugin `physio_reminder`: settings `user_id`, `presence_entity`, `exercises` (list), `at`, `pick`, `openers`, `closers`, `token_option`; bot token in option `discord_token`.

Plugin `birthday_reminder`: settings `user_id`, `at` (default 18:00), `leads` (default [7, 3]), `birthdays` (list of `{name, date: "YYYY-MM-DD" or "MM-DD", group}`), `group_labels`, `token_option`. One DM groups all birthdays of that day; age is shown when the year is known.

##### Car plugins (0.5.0)

`car_log` (every 10 minutes):

```
car_log: every 10 minutes, log electric-car charge sessions with their cost. Each rise of the battery percentage since the last run is costed at the
CURRENT electricity rate, so a session that crosses a cheap-rate boundary is priced right. A session ends when the car is unplugged, the battery has not risen
for `stall_min` minutes, or the charge target is reached. Wall energy = battery energy / efficiency (an estimate: there is no charger meter).
Every house value comes from settings (JSON in plugins[].settings):
  soc_entity       battery percentage sensor
  plug_entity      plug sensor; plugged when its state (any case) equals plug_value
  plug_value       the plug_entity state meaning 'cable locked in' (default CHARGING_CABLE_LOCKED)
  plug2_entity     optional second plug sensor; when it has a real state, it wins: plugged when its state equals plug2_value
  plug2_value      default CONNECTED
  target_entity    optional charge-target percentage sensor (session ends on reaching it)
  rate_entity      current electricity rate sensor (money per kWh)
  battery_kwh      usable battery size (default 39.0)
  efficiency       default 0.88
  stall_min        default 60
  offpeak_rate     a rate below this counts as off-peak (default 0.20)
  minutes          run every N minutes (default 10)
  publish_entity   optional: write a summary (month and week cost, last sessions) to this entity id via the HA state API (live only)
State (plugin state 'charges'): {"sessions": [...], "cur": null or {...}, "last_soc": number}. Same shape as the old script's json, so it can be copied in.
Dry: reads the sensors and logs what it would record; saves nothing.
```

`car_tyres` (every 10 minutes):

```
car_tyres: warn one person by Discord DM when a car tyre is low, with a picture. Runs every 10 minutes but acts only inside a daytime window.
A tyre is LOW when its pressure is below `low_fraction` of its own target pressure. Only COLD tyres count: the odometer must not have changed for
`parked_hours`. Cooldown `cooldown_days` between warnings, unless a low tyre dropped `drop_psi` or more since the last warning.
Every house value comes from settings (JSON in plugins[].settings):
  user_id               Discord user id to DM
  token_option          add-on option holding the bot token (default discord_token)
  pressure_entity       entity id of ONE tyre's pressure sensor with the position replaced by {pos}, e.g. sensor.car_tire_pressure_{pos}
  target_entity         same for the target pressure, e.g. sensor.car_tire_pressure_target_{pos}   (both sensors in kPa)
  positions             {"front_left": "front left", ...}: key = {pos} in the entity ids, value = words used in the message
  odometer_entity       sensor that changes while the car is driven
  picture_url           optional URL of a PNG fetched at send time; empty = the plugin draws the car with the four PSI numbers itself (_tyrepic.py, setting draw_picture, default true)
  recipient_name, car_name, signoff   words used in the message ("Hi <recipient_name>. The <car_name>'s tyres ...", "- <signoff>")
  window_start, window_end   hours of the day when it may send (default 8 and 20)
  low_fraction (0.9), parked_hours (2), cooldown_days (3), drop_psi (2)
  ignore_gates          true = ignore window, parked check and cooldown (use with a manual dry run to see the text now)
State (plugin state 'tyres'): {"last_sent", "next_ok", "last_psi": {pos: psi}, "hold_until"}. Same shape as the old script's json.
Dry: logs the message it would send; no DM, no picture fetch, no state change.
```

`car_charge` (every 10 minutes):

```
car_charge: one evening heads-up by Discord DM about the electric car: it looks at tomorrow's events (with a place) in ONE calendar, works out the
driving distance from home, and says whether tonight's charge covers it. Sends at most one card + one message per evening, inside a send window.
Only the place text of an event goes to the ih_data hub (/data/places) and coordinates to /data/route; event titles never leave the add-on except in the DM itself.
The hub is the only source (needs add-on options data_url and data_token); if it cannot answer, the run logs an "ih_data hub ..." error, sends nothing and retries. Runs every 10 minutes; sends once per day.
Every house value comes from settings (JSON in plugins[].settings):
  user_id, token_option      Discord user id to DM; add-on option holding the bot token (default discord_token)
  calendar_entity            the ONE calendar entity to read
  home_zone                  zone entity whose latitude/longitude is home (default zone.home)
  soc_entity, range_entity, charge_state_entity, plug_entity, target_entity     car sensors (battery %, range, charging state, plug lock state, charge target %)
  ttf_entity                 time-to-full sensor (minutes) for the card
  status_entity              optional text status sensor for the card (falls back to charge_state_entity text)
  plug_value                 plug_entity state meaning cable locked in (default CHARGING_CABLE_LOCKED)
  picture_url                optional URL of a car picture for the card thumbnail
  recipient_name, car_name, signoff   words used in messages ("Evening <recipient_name>!", "The <car_name>'s on ...", "- <signoff>", card title "<recipient_name>'s <car_name>")
  send_at "19:30", latest "21:30"   send window (HH:MM)
  min_miles 5, margin 10, factor 1.2, low_soc 25, mi_per_pct 1.4
  skip_regex                 locations matching this are ignored (online meetings, 'home', links ...)
  user_agent                 sent to the geocoder (it asks for one that identifies the app)
  ignore_gates               true = ignore the send window and the 'already sent today' check (manual dry run to see the text now)
State: 'state' = {"sent": {day: "sent"|"none"}, "events": {event key: day}}; 'cache' = geocode and route cache. Same shape as the old script's json files.
The last charge line on the card is read from the car_log plugin's state (if that plugin has run).
Dry: reads everything, logs the message and card it would send; sends nothing and saves nothing (the cache stays in memory).
```

Seeding state from an older loop: stop the old loop, then copy its state files into `/data/<plugin>/` (`car_log/charges.json`, `car_tyres/tyres.json`, `car_charge/state.json`, `car_charge/cache.json`). Shapes are unchanged.

##### Heating plugins (0.6.0)

`trv_watch` (every 30 minutes). Only ONE live copy may exist (the old host loop or this plugin): keep the plugin dry until the host loop is stopped. Dry logs `would reconfigure <entity>` and sends nothing.

```
trv_watch: every 30 minutes, find radiator valves (ZHA) whose temperature reading has frozen, try a ZHA reconfigure (at most one per valve per 12 h),
and put ONE display message on the display if a valve is still frozen an hour after the reconfigure (at most one per valve per day).
Stage 1 (history): current_temperature has not CHANGED value for `frozen_h` hours and the valve was not 'off' during that time.
Stage 2 (the valve itself): read the valve's own temperature (a radio read, which also refreshes HA's cached value). Frozen when it differs from what HA shows by
`diff_c` or more. If the valve does not answer, act only when it was flat >= 24 h and heating (or off its target) during that time.
Valves are found at run time from the device and entity registries (platform zha, climate, device model == `model`), so no addresses are stored.
SAFETY: the reconfigure is a real action on a heating device. Only ONE live copy may exist: if the old host loop (tmux 'trvwatch') is live, keep this plugin dry
(live false). Never both: they would each keep their own 12 h cap.
Every house value comes from settings (JSON in plugins[].settings); defaults in brackets:
  model             device model text to watch (TRVZB)
  display_script     script entity that shows a display row; called with text 'title | detail' (empty = no display message)
  frozen_h          hours without a change = candidate (6)
  diff_c            stage-2 difference counted as frozen (0.5)
  reconf_gap_h      hours before reconfigure is tried again (12)
  check_after_min   minutes after a reconfigure before the follow-up read (60)
  msg_gap_h         hours between display messages for one valve (24)
  ok_read_gap_h     hours before a valve whose read matched HA is asked again (3)
  history_h         hours of history read per valve (30; more than 24 so the 24 h rule still works; the old script read 72)
  title_strip       text removed from the device name in the message (' Thermostat')
  msg_title         message title, {name} = short device name ('{name} valve stuck')
  msg_detail        message detail ('reconfigure did not help, check batteries')
  dry_device_read   true = a DRY run may also do the stage-2 radio read (read only, costs valve battery); default false
  minutes           run every N minutes (30)
State (plugin state 'valves'): {entity_id: {"reconf_ts", "msg_ts", "ok_read_ts"}}, unix seconds. Same shape as the old script's json, so it can be copied in.
Dry: reads history and states, logs the verdict per valve and 'would reconfigure <entity>' / 'would send display'; sends nothing, saves nothing.
```

`fire_advisor` (every 10 minutes; advise and review are gated by time inside the run):

```
fire_advisor: log-burner helper. Runs every 10 minutes and does three jobs, gated by time inside the run:
  detect (every run)        spot a fire being lit from a quick rise of a room temperature, record it, keep a 'fire is lit' switch in step (on while lit, off
                            when the room cools or after max_lit_hours), send ONE 'stuffy' display nudge per fire when the air-quality value stays high, and (while a fire
                            is lit) write a temperature sample into the watch log every run.
  advise (daily, advise_at) decide whether tonight is a good fire night (cold or windy evening, someone home or expected, heating would run anyway) and put a display row.
  review (weekly)           write a markdown week review (fire evenings vs others, advice followed or not, suggested threshold changes) into plugin state and the log. Nothing is sent.
The old script read the recorder database; this one uses Home Assistant history (a few hours for detect, 4 weeks of presence switches once a day for advise,
7-15 days of a few entities for advise and review) and the statistics websocket call for gas use. Starting the old fire_watch.py script is replaced by the watch log.
Every house value comes from settings (JSON in plugins[].settings). A section you give REPLACES the same-named default section's keys one by one (missing keys keep the default).
  weather_entity      weather entity (outside temperature, hourly forecast)
  people              presence switches ('on' = at home); names in the message come from the entity id with '_home' and the domain removed
  boiler_entity       boiler heating binary sensor (review only)
  ufh_entities        list of underfloor climate entities (review only; hvac_action 'heating' counts)
  gas_entity          cumulative gas kWh statistic id (advise and review; optional: without it the saving estimate is skipped)
  display_script       script entity that shows a display row; called with text 'title | detail'
  room_label          words for the room in the advice title ('fire room')
  watch_entities      {label: entity id} sampled into the watch log while a fire is lit (optional)
  rooms               {name: {detect_enabled, state_enabled, temp (entity), temp_attr (or null), rise_c, window_min, min_temp, flag (input_boolean), purity (entity or null),
                              nudge ('title | detail'), warmed_by [names of rooms whose fire also warms this one]}}
  detect              {cooldown_min 240, watch_minutes 240}
  state               {end_drop_c 0.5, end_window_min 30, end_below_c 25.0, min_age_min 40, max_lit_hours 8, purity_over 1200, purity_min 15}
  advise              {cold_evening_c 10, cool_evening_c 13, windy_kmh 30, min_people_home 1, typical_home_fraction 0.5, earliest_light '15:30', latest_light '19:00',
                       lead_min_before_arrival 60, gas_p_per_kwh 7, fire_displaces_fraction 0.3, evening_share_of_daily_gas 0.4, log_cost_per_fire_gbp null,
                       cost_mode 'cosy_not_wasteful'}   ('strict' = the saving must beat the log cost)
  review              {followed_window_min 60, days 7}
  advise_at '14:00'; review_at '18:30'; review_isoweekday 7 (Sunday); gate_min 30 (a timed job still runs up to this many minutes late)
  minutes             run every N minutes (10)
State: 'fires' (list, same shape as the old fires.json), 'advice' (list, same as advice.json), 'done' (dates of the last advise and review), 'reviews' (last 12 texts),
'watch' (samples per fire). The old json files can be copied in.
Dry: reads history, states and the forecast; logs every decision ('would call ...', 'would record fire ...'); sets no switch, sends no display row, saves nothing.
A timed job (advise, review) is logged once per day in dry. SAFETY: only ONE live copy: the old host loop and this plugin would both set the fire switch and send rows.
```

Both need Home Assistant history (REST) and the websocket; the add-on has no access to the recorder database, so history windows are bounded (see each plugin's settings).

##### Bus plugin and the `service` schedule kind (0.7.0)

Schedule kind `service`: the host starts one supervised thread per configured service plugin and calls `run(ctx)` every `seconds` (the plugin default, or `"seconds"` in its settings). Every pass gets a fresh context, so `live`, the kill-switch files (`/data/STOP_LIVE`, `/data/STOP_<name>`) and the clock are re-read each time; an exception in a pass is logged and the loop continues. The 30-second timer never runs a service plugin. Why not `every`: `every` is whole minutes and runs on the shared timer thread, so a slow network call would delay every other plugin; a service pass has its own thread and a seconds interval (90 s for the bus feed). The plugin keeps its progress in state between passes instead of looping inside one call, so a restart in the middle of a window loses nothing.

`bus_watch` (service, 90 s). A recorder only: it has no DM mode. Dry reads the hub (read only) and the vehicle page and logs `would log shadow row`, `would write promise record` and `would POST`; it writes nothing to disk and posts nothing. Live writes `shadow.jsonl`, `promise_log.jsonl`, `sessions.json` and `vehicle_types.json` under `/data/bus_watch/`, and POSTs the promise log to the webhook in settings. With the add-on options `data_url` and `data_token` set it reads bus positions from the ih_data hub (`/data/bus`) only; with the hub unset, down, 4xx/5xx or `live: false` nothing is recorded and the sensor shows 'No data'.

```
bus_watch: a recorder for one bus route. Reads bus positions from the ih_data hub during morning windows, projects each bus onto the route to estimate
minutes to a stop, keeps a SHADOW log (every poll, for scoring the estimate later) and a PROMISE log (one record per day and stop: which vehicle came and whether it
was a double-decker). It never sends a DM and has no 'run' mode: it is a recorder only. Runs as a `service` plugin (its own thread, one pass every `seconds`, 90 by default).
A pass outside every window returns at once without touching the network.
Day logic (same as the old host script): on a day with rules for today that is not in `closed` and is Monday-Friday, each rule {stop, time} is tracked from
(time - start_before_min) to (time + shadow_after_min): the bus whose estimated arrival is nearest `time` is followed, a 'passed' row ends it, and ONE promise record is written.
Any other day (weekend, closed day, weekday without rules) is a SWEEP from sweep_start to sweep_end: every inbound bus seen within sweep_km of `sweep_stop` is recorded
(an empty window is 'no_info', never a no-show, because no timetable is known).
The estimate is distance along the route x road_factor / avg_speed_kmh; it is NOT a timetable estimate.
Every house value comes from settings (JSON in plugins[].settings); defaults in brackets:
  operator_ref, line_ref   feed filters (required)
  (feed_url / bods_key_option: retired, ignored)
  presence_entity          reserved for a future DM mode; not used (this plugin never sends)
  direction                DirectionRef to follow (inbound)
  stops                    {key: {name, code, lat, lon}}  the stops that rules refer to
  schedule                 {mon..sun: [{stop: key, time: 'HH:MM'}]}  time = timetabled time at THAT stop
  closed                   [[from 'YYYY-MM-DD', to, reason]]  days with no service (anything unsure counts as closed)
  route_stops              [{code, lat, lon, name}] real stop coordinates of the route in order, ending at or after your stops (best), OR leave empty and
                           put the old route_stops.json in plugin state; with neither, a rough 'memory' route is built from route_polyline
  route_polyline           [[lat, lon], ...] rough route (first 2 points, then the stop, then the last point) and the closing point used with route_stops
  start_before_min [25], shadow_after_min [25], dm_when_eta_min [15] (only marks 'would_dm' in the log), avg_speed_kmh [35], road_factor [1.25], stale_min [5]
  sweep_start ['07:00'], sweep_end ['09:00'], sweep_km [1.5], sweep_stop (key), promise_stop (key of the promised journey; default sweep_stop)
  vehicle_page_url        page per vehicle with an og:description type text; {veh} = vehicle ref lower case (bustimes style); looked up 1 per second, cached
  promise_webhook_url     host URL that receives {"rows": [all promise records]} after every change (page rebuild stays on the host). Empty = not posted.
  keep_days [90]          shadow log rows older than this are dropped once a day
  seconds [30]            pass interval (the timers below are checked every pass, so keep it a divisor of poll_seconds and publish_interval)
  poll_seconds [90]       the tracker asks the feed this often inside a window (the old script's poll_seconds)
  fleet_list_url          operator fleet list page (tier 2 of the vehicle-type lookup; cached 24 h in plugin state). Empty = tier 2 off.
  operator_name           operator's public name, used only in the AI question (tier 3). Empty = tier 3 off.
  ai_order ['gemini','groq','openrouter'], ai_retry_days [7]  tier 3 asks through the ih_ai_layer add-on (options ai_layer_url, ai_layer_token; no token = off). Only the operator name,
                           fleet number and bus code are sent. The answer is kept as 'Model (AI, unverified)' and never decides a promise verdict. Dry never asks.
RETURN JOURNEY (0.18.0). A second journey in the other direction, tracked and recorded the same way (shadow rows and promise records carry "journey": "return").
  return_leg              {direction ['outbound'], label (text for the sensor attribute 'direction'; default = direction), stop (key in its stops), stops {key: {name, code, lat, lon}},
                           min_gap_min [15], departures ['HH:MM', ...] at that stop, lesson_end {mon..sun: 'HH:MM'}, notes {day: text}, schedule {day: [{stop, time}]} (optional: fixed
                           rules that win over the computed one)}. The usual bus of a day = the first departure at least min_gap_min after lesson_end. Same shape as the old
                           config.json section "return", so it can be pasted or seeded as is. Empty = no return journey.
  return_route_stops      [{code, lat, lon, name}] stops of the return route in order (the old route_stops_outbound.json 'stops'; or put that file in plugin state as route_stops_outbound.json).
                           Required for the return journey. The stop's code must be in this list.
  The return journey uses the same start_before_min / shadow_after_min / closed days / Monday-Friday rule as the morning one. It never sends a DM.
SENSORS AND PAGE DATA (0.18.0, live only; the dashboard only READS these entities, no script has to run). Every entity id is a setting; empty = not published. All are
written with the HA state API every publish_interval seconds (HA forgets REST states when it restarts). Dry logs what it would publish and writes nothing.
  publish_entity          return-journey sensor (state text and attributes as the old publish_return script: state, eta_min, updated, direction, note, stop, usual, arrives, late_min,
                           deck, vehicle, last_seen_near, km_away, data_age_min, others + friendly_name, icon). Asks the feed only inside the window (usual time minus
                           start_before_min .. plus 10 minutes), shared with the tracker (one fetch per pass).
  morning_entity          the same sensor for the morning journey (replaces the command_line sensor that ran the old status script)
  publish_name            friendly_name of the return sensor [''= 'Bus home']; morning_name for the morning one [''= 'Bus']
  promise_entity          state = number of promise records; attributes rows (newest first, at most promise_rows [40] per journey, kept under 60 KB), counts, compare, summary, updated
  schedule_entity         state = number of rules; attributes rows ({mon..sun: [[stop name, 'HH:MM'], ...]} morning rules, then the return rule of each day with return_row_prefix
                           ['Bus home: '] before the stop name) and closed ([[from, to, reason]])
  publish_interval [120]  seconds between publishes (checked every pass, so it is kept within one pass of the interval)
  direction_label         text for the morning sensor attribute 'direction' [default = direction]
Config seeding: lists/dicts you leave empty are read from plugin state (the folder /data/bus_watch/): config.json = the old config.json (stops, schedule, closed,
route_polyline), route_stops.json = the old route_stops.json, vehicle_types.json = the old type cache. Shapes are unchanged, so the old files can be copied in.
Files in /data/bus_watch/: shadow.jsonl (same rows as the old shadow.jsonl), promise_log.jsonl (same records as the old promise_log.jsonl), sessions.json, vehicle_types.json.
Deck answers (0.19.0): what a person says a bus is (single or double) is kept in the add-on's own database `/data/ih.db`, not in a file. Set one with `POST /plugin/bus_watch/overrides` (header `Authorization: Bearer <files_token>`, body `{"code": "OP-12345", "deck": "single"}`; `double` or `unknown` too, `unknown` removes it) and list them with `GET` on the same address. The admin page no longer has a Bus types card (0.23.3): set the answers in IH Transport, which calls this endpoint. An old `/data/bus_watch/deck_overrides.json` is imported once in live mode and moved to `/data/trash` (deleted after 30 days). If the database cannot open, lookups use the old file and a save answers 503 with the reason.

More seed files (0.18.0): route_stops_outbound.json (the return route; config.json may hold the old "return" section).
```

Swap (0.18.0): the sensors and page data above are plain REST states, so the old sensor they replace (a command_line sensor with the same entity id) must be removed first, and the old host loop stopped, or the two overwrite each other. Outside a window the plugin does not touch the bus feed; it still writes the Off sensor to Home Assistant every `publish_interval` because Home Assistant forgets REST states on restart.

Page rebuild: the page generator stays on the host. After every change to the promise log (live only) the plugin POSTs `{"source": "bus_watch", "rows": [...]}` to `promise_webhook_url`. A failed post is retried on the next pass. The host side must (1) write the rows to its `promise_log.jsonl` and (2) run its page builder; that receiver is not part of this add-on. The same rows are also on disk in `/data/bus_watch/promise_log.jsonl`.

SAFETY: the old host loop (tmux `robbus`) and this plugin both append records. Keep the plugin dry until the host loop is stopped, then copy the old `promise_log.jsonl` (to `/data/bus_watch/`) and `vehicle_types.json` first. Never both live.

##### Photo plugins and folder access (0.8.0)

New in 0.8.0: `config.yaml` has `map: [media:rw, share:rw]` (approved for the photo plugins; no other plugin uses the folders), and the image has Pillow 11.0.0 (pinned in the Dockerfile; binary wheels for Python 3.12 on aarch64 and amd64). If Pillow is missing, a live photo plugin logs "Pillow is not installed ... (rebuild the add-on)" and does nothing; dry runs still work.

New helper `ctx.ha.subscribe_events(event_type, on_event, max_seconds, on_idle)` (ihlib): one websocket subscription for one event type; returns after `max_seconds` so a service pass is bounded. `WS.wait(timeout)` makes sure a read is never cut half way.

**Who writes what.** `photo_catalogue` owns `index.json` and the automatic album folders (by-topic, by-month, `_thumbs/by-*`, `_family/by-*`). `photo_albums` owns `albums.json` (the registry), `_lib`, `_originals`, `_uploads`, `_failed`, `_state`, `my-albums` (also in `_family` and in the file share). Each only READS the other plugin's file (`ctx.sibling_state`). Both run in the same process and take one shared lock (`_photolib.LOCK`) around every write into the media and share folders, so a nightly catalogue and an album click never overlap. Files `index.json` and `albums.json` are the plugin state files `/data/photo_catalogue/index.json` and `/data/photo_albums/albums.json` (same JSON shape as the old files; written compact instead of indented).

`photo_catalogue` (daily, 03:20):

```
photo_catalogue: nightly catalogue of photos into viewable albums.
Sources: <brain_dir>/attachments/** and every folder in `media_sources` (an allow-list: nothing else is scanned).
Outputs: index.json (state), <media_out>/by-topic/<topic>/<name>.jpg (1600 px), by-month hard links, _thumbs/* (400 px), _family/* (only auto albums picked in the
registry), <share_out>/{by-topic,by-month} real copies (skipped when share_out is empty). Captions in index.json are kept on re-run.
Privacy rules are SETTINGS: skip_name_regex (file names never catalogued), private_note_marker (a photo whose first mentioning note has this text in its path is skipped).
  at ['03:20']  brain_dir ['/share/brain']  media_out ['/media/albums']  share_out ['']  media_sources []
  skip_name_regex [generic list: licence/passport/receipt/insurance/bank/card/statement/id/private]  private_note_marker ['private']
  big_px [1600] thumb_px [400] jpeg_quality [82]  share_uid [1000] share_gid [1000]
  auto_family_seed []   auto albums picked for the family until the registry exists
  seed_index ['']       path of an old index.json read once when the plugin has no index (keeps captions); never written
Dry: scans and logs counts and what it would resize, link and copy; writes nothing.
```

`photo_albums` (service):

```
photo_albums: manual albums for a dashboard card. Each pass subscribes to the Home Assistant event `event_type` for `listen_s` seconds and handles every event; once a minute it
ingests files dropped in <media_out>/_uploads and refreshes the sensor. Actions: refresh, create_album, rename_album, delete_album, add, remove, move, set_family, delete_photos,
ingest. Destructive and sharing actions need confirm:true.
  event_type ['house_photo_action']  sensor_entity ['sensor.photo_albums']  media_out ['/media/albums']  share_out ['']  skip_name_regex [generic]
  big_px [1600] thumb_px [400] jpeg_quality [82]  share_uid [1000] share_gid [1000]
  seconds [2] listen_s [600] periodic_s [60] settle_s [20] max_upload_mb [10]
  auto_family_seed []  seed_registry ['']   path of an old albums.json read once when the plugin has no registry (never written)
Dry: subscribes (read only), runs each action on an in-memory copy and logs the result; no file, sensor, registry or upload is touched.
```

Both plugins must use the same `media_out`, `share_out` and `skip_name_regex` values.

**Known limits.** A pass ends every `listen_s` seconds and the next starts `seconds` later, so an event fired in that gap (a few seconds every ten minutes) is lost; the card shows the result from the sensor, so a missed click is visible and can be repeated. An action runs on the plugin thread: a long nightly catalogue holds the lock, so clicks wait until it ends.

**Pillow versus the old node resizer.** Same: file names, folder layout, `index.json` and `albums.json` fields, the 1600 px / 400 px sizes, JPEG quality 82, existing files are skipped, never enlarged, EXIF data not copied. Different: (1) resampling is Lanczos (the old tool used its default bilinear), so pixels differ slightly and the files are not byte-identical; (2) the EXIF orientation is applied (phone pictures taken sideways come out upright); (3) a picture with transparency (PNG) is flattened onto white; (4) output is written to a temporary file and renamed, so an interrupted run leaves no half file; (5) the target size follows `round(w x scale)` (checked within 1 pixel against the old tool in tests/test_photo_compare.py).

**Taking over from the host loops (overseer steps).** Keep the plugins dry until the tmux sessions `photocat` and `photoalbums` are stopped (two live copies would both write the same folders). Then: (1) stop both sessions; (2) put copies of the old `index.json` and `albums.json` where the add-on can read them (for example a temporary folder in `/share`) and set `seed_index` / `seed_registry` to those paths; (3) set both plugins live; the first live run saves the seeded files as plugin state, after which the seed settings are ignored; (4) remove the seed copies. Settings values for the real house live on the host (the photo scripts and the old tmux lines), not in this repository.

**Plugin files.** Set the option `files_token` to let the host read and seed plugin state under `/data/<plugin>/`. Empty means off (403). Send `Authorization: Bearer <files_token>` (wrong token: 401). `GET /plugin/<name>/files` lists `{"files": {name: bytes}}`; `GET /plugin/<name>/file/<file>` returns the raw file (404 if missing); `POST /plugin/<name>/import` with `{"files": {name: text}, "overwrite": false}` writes files atomically (mode 0600) and answers `{"ok": true, "written": [...], "skipped": [...]}`. Only plugin names that exist and file names matching `[A-Za-z0-9_][A-Za-z0-9_.-]*.json` or `.jsonl` are accepted. Every file is checked first (valid JSON, every `.jsonl` line valid JSON); one bad file rejects the whole request (400) and nothing is written. Body limit 1 MiB (413). Without `overwrite`, existing files are skipped.

**Run a job now (0.47.0).** `POST /run/<job>` with `Authorization: Bearer <files_token>` runs one built-in job (`backupstore`, `metoffice`, `backupaddons`) or a registered child add-on once, in its current mode, and answers `{"ok", "job", "mode"}`. Unknown job: 400. Same job again within 30 s: 429. A test-mode job stays in test mode. The Jobs page uses it for the Retry (failed jobs) and Run now buttons through its own `POST api/run`.

**Read playlists (0.51.0).** A plugin that defines `http_playlists(folder, rest, query)` answers `GET /plugin/<name>/playlists...` (same `files_token` rules). For `apple_music`: `GET /plugin/apple_music/playlists` gives `{"playlists": [{"name", "songs", "updated"}]}`; `GET /plugin/apple_music/playlists/<name>?offset=0&limit=50` (name URL-encoded, max 200 characters; limit max 500) gives `{"name", "total", "tracks": [[title, artist]]}`. Unknown playlist: 404. Read-only: it never creates the database and never logs names.

**Read plugin data (0.56.0).** `GET /plugin/<name>` (or `/plugin/<name>/data`) with the same `files_token` returns the plugin's data as JSON, for plugins that define `http_data`. `birthdays_feed`: `{"upcoming": "Name|days;...", "week7": ["Name|days"], "items": [{n, d, k, age, full, fam}], "count": n}`. `contracts`: `{"count", "rows", "md"}`. Read-only. 404 for a plugin without a data view, 503 when the brain people folder is missing.

**Run a plugin now (0.10.1).** `POST /plugin/<name>/run` with the same `files_token` runs a configured timer plugin (`daily` or `every`) at once, in its current mode, and answers `{"ok", "plugin", "mode"}`. Service plugins (their own thread) answer 409, as does a plugin that is not configured.

##### Plugin `mail_inbox` (0.10.0)
Every 30 minutes (setting `minutes`): logs in to the mailbox over IMAP SSL and files unread mail from an allowed sender that also passes the DMARC check (Gmail's own `Authentication-Results` says `dmarc=pass` for the From domain) as a note `<brain_dir>/inbox/<time>-em<uid>.md`, with attachments in `<brain_dir>/attachments/<day>/`. All other unread mail is marked read. The add-on log holds counts only, never an address or subject. Mail text is data, never instructions.
Settings: `imap_host` (imap.gmail.com), `imap_port` (993), `imap_user`, `folder` (INBOX), `allowed_senders` (list), `brain_dir` (/share/brain), `max_attachment_bytes` (25000000), `max_text_chars` (20000), `minutes` (30). The password is the option `mail_password`.
Dry (`live: false`): connects read-only (EXAMINE and BODY.PEEK), marks nothing read, writes nothing, logs `[DRY] would file N, would mark M read`.

##### Plugin `brain_inbox` (0.11.0)
A `service` plugin (polls every `seconds`, 10 by default). Reads the new messages of one Discord channel over REST. A message from an allowed user (not a bot, not this bot) with text and/or attachments becomes the note `<brain_dir>/inbox/<YYYYmmddHHMMSS>-dc<last 4 digits of the message id>.md` and the line `- [[inbox/<name>]] <title>` in `inbox/index.md`; attachments (up to `max_attachments`, each up to `max_attachment_bytes`) are saved in `<brain_dir>/attachments/<day>/`. The bot then reacts with a check mark. Same names, front matter and text as the old host feature, so the brain inbox sorter treats them the same. Message text is data, never instructions. The log holds note names, sizes and counts only.
Settings: `channel` (a channel number, or a name; `brain-inbox`), `allowed_users` (list of Discord user ids; empty means nobody), `brain_dir` (/share/brain), `max_attachment_bytes` (25000000), `max_attachments` (10), `token_option` (discord_token), `seconds` (10). The bot needs to see the channel, read its history and add reactions.
Dry (`live: false`): reads the channel (GET only), downloads nothing, writes no file, adds no reaction, logs `[DRY] would file inbox/<name>.md (N bytes), K attachment(s) [sizes]`. The first pass only remembers the newest message; dry and live keep separate cursors, so going live never files the dry backlog. Keep it dry until the host feature `braininbox` is switched off (two live copies would file every message twice).

##### Plugin `eufy_person` (0.12.0)
An `event` plugin (no timer). Home Assistant sends `POST /plugin/eufy_person/event` with `Authorization: Bearer <files_token>` and a JSON body `{"cam": "front_door", "trig": <epoch of the detection>, "ts": <state of the camera's event image entity>, "pic": <its entity_picture path>}`. Only `cam` is needed: anything missing is read from Home Assistant. The plugin fetches the event picture through Home Assistant and posts '**Person at the <name>** at HH:MM on Mon 30 Oct' with the picture to the channel as the bot. Rules (same as the old host script): one post per camera per `rate_s` (300) seconds; a picture older than the detection by more than `fresh_s` (60), an unchanged image timestamp, a picture that cannot be fetched, is under 1000 bytes or equals one of the last 20 sent is not posted: the message then goes out as text only, with the note '(No fresh picture available from the camera: ...)'. Live posts are also saved in `snap_dir` (`/media/eufy_snapshots`, `<key>_<YYYYmmdd_HHMMSS>.jpg`) and pictures older than `keep_days` (7) are deleted.
Settings: `channel` (a channel number, or a name; `camera`), `token_option` (`discord_token`), `cams` (`{key: {name, entity, sensor}}`; defaults front_door, side_door, back_garden, back_garden_2), `rate_s`, `fresh_s`, `keep_days`, `snap_dir`.
Dry (`live: false`): fetches the picture, logs `[DRY] would post camera=<key> image=<bytes> bytes`, posts and saves nothing. The rate limit and duplicate memory still work in dry (kept in the plugin's data folder), so dry lines match what the host posts. Keep it dry until the host automation stops calling `shell_command.eufy_person_post` (two live copies would post every alert twice).

##### Plugin `receipt_photos` (0.13.1)
Default `mode` is `handoff` (no paid key): live, the photos of one receipt are saved to `inbox_dir` (`/share/receipts/inbox`) as `<first message id>/<n>.<ext>` (written in a hidden folder, then renamed) and "Got the receipt (N photos)." is posted. The plugin does not read or tick: a host loop reads the photos on the owner's Claude subscription, ticks the open items by id and posts the summary. Dry logs `[DRY] would save receipt N photo(s) B bytes` and writes nothing. Grouping, settle time and age limit are as below. Settings `mode` (handoff or api) and `inbox_dir`. The rest of this section describes `mode` api, which needs the option `anthropic_key`.
Every 5 minutes (setting `minutes`): reads the shopping channel for photos posted by an allowed user. Photos from messages within 10 minutes of the first one are one receipt; it is read when the newest photo is 2 minutes old. Live: the photos and the open shopping-list items go to the Anthropic Messages API (option `anthropic_key`, setting `model`); the answer is treated as data: only names that are really open on the list are ticked (exactly as written), then a summary is posted in the channel (shop, date, total, ticked, still on the list, up to 4 notes). A receipt that cannot be read gets one apology and is not retried. A short "Got the receipt (N photos)." is posted when the photos are first seen. At most `max_per_day` (10) AI reads a day; photos over `max_photo_bytes` (5000000, the API limit) are skipped.
Settings: `channel` (shopping), `allowed_users` (list of Discord user ids), `list_entity` (todo.shopping_list), `token_option` (discord_token), `key_option` (anthropic_key), `model`, `merge_s` (600), `settle_s` (120), `max_photos` (20), `max_photo_bytes`, `max_per_day`, `max_age_s` (72000: Discord photo links expire), `receipt_reply`.
Dry (`live: false`): GET only on Discord, downloads the photos, makes NO AI call (a paid call the old host loop does not make twice), ticks and posts nothing. Logs `[DRY] would read receipt N photo(s) B bytes`. Dry and live keep separate cursors. The log never holds item names, shop names, totals or file names.

##### Plugin `speed_measure` (0.14.0)
Every 6 hours (setting `minutes`, 360): four parallel downloads of a 100 MB file (`url`, `streams`), each given `max_s` (20) seconds; each must be at least `min_bytes` (90000000) long or the whole run is ignored. Mbit/s = total bytes x 8 / slowest time, rounded down. Live, it writes the whole number to `publish_entity` (`sensor.internet_download_measured`) with unit Mbit/s, state_class measurement. Port of the host shell script. Dry: measures, logs `[DRY] measured N Mbit/s`, publishes nothing. Keeps no state. Swap: remove the old command_line sensor with the same entity id, then set live.

##### Plugin `brain_stats` (0.14.0)
Every hour (`minutes`, 60): counts the notes in `folder` (`/share/brain`, read-only) and times five fixed searches on its search index (`index_db`, `bench`). Live, it writes the note count to `publish_entity` (`sensor.brain_notes`) with attributes words, links, orphans, areas, density and search_ms. Same counting rules as the host script. Dry: logs the numbers, publishes nothing. Keeps no state. Swap: remove the old command_line sensor with the same entity id, then set live.

##### Plugin `birthdays_feed` (0.26.0)
Every 30 minutes (`minutes`): reads the brain people notes (`folder`, `/share/brain`, read-only) and publishes two sensors. `publish_upcoming` (sensor.upcoming_birthdays; state `Name|days;Name|days`, 14 days, no special line for a friend's birthday today, cut at 250 characters; extra attribute `week7` = the 7-day list for the 06:00 status, one `Name|days` per line) and `publish_kindle` (sensor.kindle_birthdays; state = count, attribute `items`: next 8 with weekday and date, days to go, age only when the birth year is known). First names only, day and month only. People with a filled `date of death:` are left out. Default entity ids are the temporary twins `sensor.upcoming_birthdays_ih` and `sensor.kindle_birthdays_ih` for a parallel run; set the real ids at the swap. Dry: logs counts only (no names) and publishes nothing.

##### Plugin `contracts` (0.26.0)
Every hour: contracts, leases and loans from `/data/contracts/contracts.json` (private; copy the old file in before use, plus `sent.json` so nothing is sent twice). Publishes `publish_entity` (twin `sensor.contracts_ih`; state = count, attributes `rows`, `md`) with the host script's rules unchanged: car lease reminds 6 and 3 months before the end, other kinds 1 month, lease balance maths from `balance_snapshot` and `payment_day`. Reminders (setting `remind`, default false) go from `remind_from_hour` (8) once each through the IH assistant: `POST <assistant_url>/persona/<key>/reply` with the new options `assistant_url` (default `http://172.30.32.1:8830`) and `assistant_token` (the ih_assistant `api_token`). Setting `persona_map` (for example `{"person": "persona"}`) sends one person's reminders through another persona; the default sends each name as the persona of the same name. No token = nothing is sent and the reminder stays pending. Dry: counts only, nothing sent or saved.

##### Plugin `free_power_value` (0.15.0)
Every hour (`minutes`, 60). For each supplier free electricity session or Happy Hour that ended more than `settle_h` (2) hours ago and is not recorded yet: the kWh used in the session window (sum of the 5-minute `change` statistics of `consumption_entity`; a half-hour counts only with all six buckets), the value (kWh x the normal unit rate of each half hour, from the day-rate entities in `rates_entities`, VAT included), and the extra over the usual use (history of `baseline_entity`, whose state is the baseline of the current half hour). The slow official sensor `meter_entity` is used as a cross-check only (both figures are logged). Sessions that touch are one block with one message. Incomplete data: nothing is recorded, retried each hour, skipped with a log line after `give_up_days` (3). One line per session id (never counted twice, survives restarts) plus a total for the season (`season_start` 2026-11-01 to `season_end` 2027-02-14).
Message: `Free power, Sun 1 Nov 12:00-14:00: 3.1 kWh, worth GBP 0.98 (1.9 kWh more than usual). Winter total so far: GBP 0.98.` (with the pound sign and a lightning symbol). Settings: `events_free_entity`, `events_happy_entity`, `consumption_entity`, `meter_entity`, `rates_entities`, `baseline_entity`, `channel` (alerts), `token_option`, `season_start`, `season_end`, `settle_h`, `give_up_days`, `min_extra_kwh` (0.05).
Dry (`live: false`): reads only, logs `session N recorded ...` and `[DRY] would post ...`, posts nothing; keeps its own `ledger_dry` so going live still posts each session once. The facts store is not written (needs a new key); totals live in `/data/free_power_value/ledger.json`.

##### Plugin `car_log`: a second car (0.58.0)
Add `cars` to the settings. The flat settings stay the first car. An extra car takes no entity ids from the first one, so give it all of them: `{"id": "second", "soc_entity": "...", "plug_entity": "...", "plug_value": "CONNECTED", "target_entity": "...", "rate_entity": "...", "battery_kwh": 79, "publish_entity": "sensor.second_charging_history", "friendly_name": "Second car charging history"}`.

##### Plugin `car_charge`: a second car (0.62.0)
Add `cars` to the settings. The flat settings stay the first car and behave as before. An extra car is alert only (a DM only when it needs plugging in, or is low and unplugged) and needs all of its own values: `{"id": "second", "user_id": "...", "recipient_name": "...", "signoff": "...", "car_name": "...", "calendar_entity": "calendar.example", "soc_entity": "...", "range_entity": "... (miles)", "charge_state_entity": "...", "plug_entity": "...", "plug_value": "Connected", "target_entity": "...", "ttf_entity": "...", "picture_url": "..."}`. Use the same `id` as in `car_log` so the card shows that car's last charge.

##### Plugin `car_log` publish_entity (0.14.0)
`publish_entity` now also writes unit GBP, icon and friendly name, so it can replace the old command_line sensor (set it to that sensor's entity id). Same attributes as before: rows, last, n, month_label, week.

##### Plugin `spare_ai` (0.16.0, backlog 0.17.0)
Every night (default 22:30) it reads the AI Layer `/status` and spends each free provider's unused daily allowance on low-priority, non-private tasks. Spare per provider = `daily_cap - used_today - reserve_per_provider` (not below 0); the night's budget is the sum, capped at `max_calls`. Only providers named in `providers_order` are used (paid or unknown ones are excluded by leaving them out), and only if the layer reports them configured, free, live and not stopped. A provider is forced by its model name from `/status`.

Each task is a fan-out: up to `fanout` different providers get the same question (plus "Keep the answer under 200 words."), then one more provider compares the answers (agreed / only one source / best answer). The result is `<folder>/done/<YYYYMMDD>-<id>.md`, headed "UNCHECKED: AI output, review before use". A night summary is written to `<folder>/reports/<YYYYMMDD>.json`. Answers beginning "[dry]" (the layer in shadow mode) count as failures.

| Setting | Default | Meaning |
|---|---|---|
| `at` | `22:30` | Daily start. |
| `folder` | `/share/ih/spare_ai` | Holds `queue/`, `done/`, `reports/`. |
| `providers_order` | gemini, mistral, groq, openrouter, pollinations | Provider names allowed, in order of use. |
| `reserve_per_provider` | 5 | Calls left unused per provider. |
| `max_calls` | 120 | Hard ceiling per night. |
| `fanout` | 3 | Providers asked per task (1 to 4). |
| `repo` | empty | `owner/name` of a public GitHub repository to review. Empty = no review. |
| `repo_hours` | 24 | How far back to look for commits. |
| `max_diff_chars` | 2800 | Diff text sent per commit. |
| `backlog` | true | Standing backlog on the same public repo (see below). Set false to switch it off. |
| `backlog_share` | 40 | Max percent of the night's budget the backlog may use (0 to 100). |
| `backlog_files` | 3 | Code files reviewed per night. |
| `backlog_repeat_days` | 14 | The same add-on + task kind is not repeated within this many days. |

Queue: put `<folder>/queue/<name>.json` = `{"id": "short-id", "kind": "research|review|draft|summary", "text": "...", "fanout": 2, "guard": "passed"}` (`fanout` optional; text at most 3500 characters). Oldest file first. Files without `"guard": "passed"`, with invalid JSON, a bad id or kind, or too much text are moved to `queue/refused/`. Finished tasks move to `queue/processed/`; tasks where no provider answered move to `queue/failed/`. The program that writes queue files must do its own privacy check first, as this plugin does not.

Repo review: public GitHub API, no token. Commits on the default branch in the last `repo_hours` are reviewed (merge commits skipped, each commit once; reviewed SHAs are kept in plugin state), two providers per commit. Rate limits (HTTP 403/429) stop the review cleanly.

Standing backlog (0.17.0): after the queue and the commit review, if budget is left and `repo` is set, the plugin works on ONE add-on directory of the public repo per night (rotation pointer kept in plugin state, alphabetical, wraps round). Tasks, each its own file in `done/` as an UNCHECKED suggestion (never an edit): `code_review` (up to `backlog_files` of its biggest source files, first 3000 characters each, reviewed for bugs), `docs_check` (DOCS/README/CHANGELOG versus config and main code, list mismatches) and `docs_draft` (suggest missing DOCS/README text). Two providers answer each task, chosen by most spare allowance, then a third compares. Text is public repo content only and is scrubbed (IP addresses, MACs, token-like strings, key=value secrets) before it leaves. A kind already done for an add-on in the last `backlog_repeat_days` days is skipped. The backlog stops at `backlog_share` percent of the night's budget. The report adds `backlog_addon` and `backlog_kinds_done`. Dry logs the chosen add-on and kinds only.

Privacy: only put non-private text in the queue; everything sent goes to outside AI services. Answers are unverified, and numbers, names and links that only one AI gave must be checked. Logs hold metadata only (ids, provider names, sizes, ok, ms), never the token, questions or answers. Dry (the default) reads `/status` and the commit list and logs what would run; it makes no AI calls and writes or moves nothing.

### Plugin `trust` (0.24.0): monthly AI trust test
Port of the add-on ih_jobs_trust. List it in `plugins` like any plugin: `{"name": "trust", "live": false, "settings": "{}"}`.
- Runs on day 1 of the month at or after `run_hour` (default 3, local time); checked every hour. Once per month.
- Asks 8 fixed, non-private questions of each eligible chat AI through the AI layer (`ai_layer_url`, `ai_layer_token` options), one AI at a time, scores the answers and keeps one row per month in `/data/trust/trust.db` (own file; ih.db is untouched). Nightly snapshot in `/data/trust/backup`.
- Dry (default): asks and records, adds no to-do. Live: `live` true, and neither `/data/STOP_LIVE` nor `/data/STOP_trust` exists; then it adds the review to-do (`todo_entity`).
- Settings (JSON): `run_hour` 3, `pause_s` 4, `providers` "" (comma list; empty = all eligible), `exclude` "openai" ("none" = nothing), `keep_answers` false, `todo_entity` todo.claude_to_do, `timezone` (default: the add-on timezone).
- Question and answer text is never logged and never shown on the page.
- **Copy the old history** (never moved): start the old ih_jobs_trust add-on, run `ih/trust_copy.py` on the host (dry first, then `--yes`). The next plugin run moves the copied files into trust.db (checked row by row); a month already in trust.db is kept.
- **Rollback**: set the plugin to dry or remove it from `plugins`; the old add-on still has all its data and keeps running.
- Backup and Met Office: this add-on has always had both built in (`live_jobs`). To retire the child add-ons: compare the sensors for a day, put the job in `live_jobs`, then stop the child (needs `old_loops_disabled`). Their catalogue entries are removed in a later release.

### Plugin `github_issues` (0.29.0): GitHub issues to IH Tasks
List it in `plugins`: `{"name": "github_issues", "live": false, "settings": "{}"}`.
- Every 15 minutes: lists the open issues of the repo (pull requests skipped), creates one IH Task per new issue (title `IH <addon>: <title> (GH #N)`, description = issue URL + body, priority high, due +7 days), then comments `Tracked as IH Task #N` and adds the label `ih-task` (created if missing). Closed issues are never touched.
- Only issues from listed authors are imported (`allowed_authors`). Others get no task, comment or label; the log shows how many were skipped.
- Skipped: an issue with the label `ih-task`, a comment containing `IH Task #N`, or a row in the table `/data/github_issues/ih.db` (dedupe by issue number; the row is written before the comment, so a restart never duplicates; a failed comment or label is retried alone).
- The comment holds only the task number: the repo is public.
- Options: `github_token` (REPLACE_ME until you set a token with issues write on the repo), `tasks_token` (worker token of the Tasks add-on), `tasks_url` (default is the Tasks add-on on the add-on network).
- Settings (JSON): `repo` Jarvichi/Intelligent-Home, `allowed_authors` (default: the owner part of `repo`; list or comma-separated names), `label` ih-task, `due_days` 7, `max_new` 5 (new tasks per run), `minutes` 15, `seed` {"439": 500}.
- Dry (default): reads GitHub, logs what it would do, writes nothing to GitHub or the Tasks add-on. Only the seed row and the last-run note are saved locally.
- Seed: issue 439 -> task 500 (tracked by hand). It gets its comment and label on the first live run.
- Page: card "GitHub issues to tasks" shows the last run and the issue-to-task map.
- Rollback: set the plugin dry or remove it from `plugins`. Comments and labels already on GitHub stay.

### Plugin `property_alert` (0.45.0): new homes for sale
List it in `plugins`: `{"name": "property_alert", "live": false, "settings": "{\"user_id\": \"<discord user id>\"}"}`.
- Every 12 hours (`minutes` 720) it asks the ih_data hub for `/data/property_search` (the saved Rightmove search: area, max price, min bedrooms, radius and the RapidAPI key and monthly quota are options of ih_data, see its DOCS) and DMs one message per listing it has not seen before: `New: GBP 375,000, 4 bed terraced`, the address and the Rightmove link (a re-listed price cut reads `Price cut`).
- Zoopla (0.63.0, ih_data 0.33.0+): the same search is also sent with `source=zoopla` (setting `zoopla`, default 1; 0 turns it off). Each site has its own silent first run. A home on both (same price, bedrooms and street) is alerted once. One site failing does not stop the other. A search saved as a Rightmove identifier is Rightmove only.
- First run, and the first run after the saved search changes (the plugin's own search id differs): the current listings are recorded as seen and nothing is sent. A listing is alerted at most once, ever, even if it leaves the results and comes back. A failed DM is retried on the next run.
- More than `max_per_run` (default 5) new listings in one run: the newest are sent, then one line "and N more".
- Needs the add-on options `data_url` and `data_token` (an ih_data client, not limited by `client_topics` to other topics) and the option named by `token_option` (Discord bot token).
- Settings (JSON): `user_id` (required; one Discord id or several separated by commas/spaces, e.g. `"111, 222"`: every alert goes to each; a listing stays sent if at least one recipient got it, goes back to pending only if all failed), `channel_id` (optional: post each alert in this channel, mentioning every `user_id`, instead of DMs), `token_option` (`discord_token`), `minutes` (720), `max_per_run` (5), `sample` (1; dry run only: sample messages shown before the baseline exists).
- Dry (default): reads the hub, logs `[DRY] ...` lines with the message it would send (or the baseline it would record), writes and sends nothing. Go live by setting `live: true` after a dry run looks right.
- Saved search and pause (0.46.9, sole owner from 0.46.11): both live only in this plugin, edited on the Jobs page for `property_alert` (search form, pause switch, "Refresh now", table of the last fetched homes). The plugin sends the search to the hub as query parameters (`area, min_price, max_price, min_beds, radius, added_days`). With no search saved the plugin logs `not set up` and does nothing (no call, no message); the page says "No search saved yet. Enter the area and save to start the alert." The hub's own saved search, `search_id` and `paused` flag are not used. The pause switch is the plugin's own (default not paused). While paused the plugin sends nothing and records new and pending listings as seen (so resuming does not flood). A changed search records the new results as seen and sends nothing.
- Page API (admin only): `GET api/property` (kept data only, never calls the hub), `POST api/property/search`, `POST api/property/pause {paused}`, `POST api/property/refresh` (one hub call, no DMs).
- Storage: `/data/property_alert/property_alert.db` (listing ids, state, price, the saved search and the last fetched list including addresses; no secrets). Rollback: set the plugin dry or remove it; to start over delete that file (the next live run records a new baseline).
- Example values here are fake; the real postcode and limits live only in the ih_data options.

## train_watch plugin (task #384)
Discord DM when a listed train is late (3+ min), cancelled or changes platform, from the Real Time Trains free tier. Plugin settings (JSON): `user_id`, `journeys` = list of `{"from": "AAA", "to": "BBB", "date": "YYYY-MM-DD", "time": "HH:MM", "name": "optional", "window_min": 120, "delay_min": 3}` (station codes, scheduled local departure). Inside the window it polls every 2 min, one call per route; outside it makes no call. Dry by default. Add the token in option `rtt_token`.

## claude_login_watch plugin
DMs you when the Claude login on the HA terminal is lost or about to expire. An add-on cannot run `claude` or read that login, so the host script `host_scripts/login_watch/login_watch.py` (tmux `loginwatch`) runs `claude auth status` every 5 minutes (it reads the stored login; no model call, no tokens) and writes `/share/claude_login/status.json` = `{"loggedIn": bool, "expiresAt": ISO or null, "checked": epoch seconds}`. The plugin reads that file every 5 minutes.
- Settings (JSON in `plugins[].settings`): `user_id` (Discord user to DM), `token_option` (option holding the bot token, default `discord_token`), `status_file`, `warn_days` (3), `repeat_h` (3), `stale_min` (20).
- DMs: logged out (repeated every `repeat_h` hours while it stays lost), back again, expiring within `warn_days` (once a day), and "the check has stopped" when the file is older than `stale_min` (once, with a "running again" message).
- It only sees the stored login, so it cannot tell if the server has already rejected it.
- Fix when logged out: in the HA terminal run `claude auth login`.

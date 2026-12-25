# Intelligent Home

## What it does

The hub of Intelligent Home. It shows a status page for the other add-ons and services, runs an optional signed MQTT scheduler, and has a settings hub that fills shared keys of the other add-ons from one list. It also lists every add-on of the repository in a sidebar manager. Parent of every other Intelligent Home add-on.

## Requires

- No other Intelligent Home add-on is required.
- Home Assistant OS or Supervised (add-ons need the Supervisor)

## Set-up

1. Add the Intelligent Home repository in the add-on store and install **Intelligent Home**.
2. Set `ingest_token` to a long random text. Other add-ons use it to push their status.
3. Start the add-on and open **Intelligent Home** in the sidebar.
4. The **Requests** tab shows correlated Discord AI requests when the bot has an `ingest_token`. It stores component names, safe operation/status codes and timings only; no request or response content. Entries expire after 7 days and are capped at 5,000 spans.
5. Optional: turn on `provision` to let the settings hub fill shared keys of the other add-ons (see More details).

## Options

Set these in the add-on Configuration tab. Required = must be filled before it can work (the settings hub may fill it).

| Option | Required? | What it is |
|---|---|---|
| `log_payloads` | No | Off: logs one line of metadata per request. On: the line also holds the first 200 characters of the request and reply. Keys are never logged. Default: `false`. |
| `ingest_token` | Yes | Bearer token modules use to push (secret) |
| `enable_broker_api` | No | Secrets, settings and add-on lookup for add-ons (see the IH pattern below). Default: `false`. |
| `broker_secrets` | No | List of `{name, from, allow}`: secrets the broker may hand out, where each comes from (`ih_x.option`) and which modules may have it. |
| `broker_settings` | No | List of `{name, value}`: shared non-secret settings. |
| `enable_scheduler` | No | Turn the scheduler on. Default: `false`. |
| `mqtt_host` | No | MQTT broker host (default: the Mosquitto add-on). |
| `mqtt_port` | No | MQTT broker port. Default: `1883`. |
| `mqtt_user` | No | MQTT user name for this add-on. |
| `mqtt_password` | Yes | MQTT password for this add-on. |
| `default_timezone` | No | Time zone for daily/weekly jobs whose manifest has no `tz` (IANA name). Default: `UTC`. |
| `module_keys` | No | One `{module, key}` per module for message signing |
| `provision` | No | Settings hub, see below. Default: `false`. |
| `provision_overwrite` | No | Settings hub, see below. Default: `false`. |
| `provision_interval_min` | No | Settings hub, see below. Default: `10`. |
| `shared` | No | Settings hub, see below |
| `fact_clients` | No | Setting `fact_clients`. |
| `watchdog_enabled` | No | Turn the add-on watchdog on or off (see Add-on watchdog). Default: `true`. |
| `watchdog_mode` | No | `dry` only reports and files a task; `live` also restarts. The Health page switch wins over this option. Default: `dry`. |
| `status_sensor` | No | IH status sensor (0.18.0): `off` (default), `dry` (log only) or `live` (publish `status_entity`). Needs the `homeassistant_api` permission. |
| `status_entity` | No | Sensor to write, for example `sensor.ih_status_ih` while it runs next to the old one. |
| `status_sensor_seconds` | No | Seconds between posts (10 to 3600). Default: `60`. |
| `watchdog_interval_seconds` | No | Seconds between checks. Default: `60`. |
| `watchdog_failed_probes` | No | Failed checks in a row before it acts. Default: `3`. |
| `watchdog_cooldown_minutes` | No | Minutes to wait after an action on the same add-on. Default: `10`. |
| `watchdog_max_restarts_per_hour` | No | Restarts per add-on per hour before it escalates instead. Default: `3`. |
| `watchdog_never_restart` | No | Comma-separated add-on names that get a task but are never restarted. |
| `tasks_url` | No | IH Tasks add-on address (token API); with `tasks_token` the watchdog files and comments tasks. |
| `tasks_token` | No | Token for the IH Tasks API (secret). |
| `discord_bot_token` | No | Optional Discord bot token for watchdog notices (secret). |
| `discord_channel_id` | No | Discord channel for watchdog notices. |

## Add-on watchdog

Replaces the separate watchdog add-on (task #236). It watches only the installed Intelligent Home add-ons of the catalogue, never other apps and never the orchestrator. Each add-on gets the Supervisor state check plus an HTTP request to its ingress port; the result shows in the Health cards and in the Add-on watchdog card. After `watchdog_failed_probes` failed checks in a row it restarts the add-on through the Manager's own restart action (live mode only), then waits `watchdog_cooldown_minutes`; it never restarts more than `watchdog_max_restarts_per_hour` times an hour, never restarts names in `watchdog_never_restart`, and always files or comments a task. Discord gets a message for each restart; the notices "restart limit reached", "never-restart list" and "restart FAILED" are sent once per outage (an outage ends after an hour of passing checks). Default mode is dry: nothing is restarted. A stopped add-on counts as failing only if it was seen running before and starts on boot. Incidents (with a log excerpt where tokens, addresses and keys are removed) are kept 30 days in `/data/watchdog.db`.

## Consumer progress

The Health tab shows content-free outcome progress for IH Assistant direct messages: idle, waiting, catching up, stalled, disabled, or unknown. It distinguishes a live service heartbeat from completed replies. Stale or inconsistent data is shown as unknown. The monitor does not send, replay, restart, or notify. Its durable checkpoint is stored under `/data` and is included in normal add-on backups.

## Stored state

Status snapshot, facts, consumer progress, schedule state, traces and usage counts are in `/data/ih.db`; snapshots are in `/data/backup`. The settings hub stays in `/data/hub.json` because it holds passwords, which never go into the database. `/status` `db` shows `degraded`, `restore_check` and `import_errors`. If `degraded` is true, stop the add-on and restore a snapshot to `/data/ih.db`. An older add-on version does not read the database: before a downgrade, move the old files from `/data/trash` back to `/data`.

## Troubleshooting

- **Other add-ons do not appear.** They must push with the same `ingest_token`; check their `ingest_url`.
- **Scheduler does nothing.** It is off until `enable_scheduler` is true and the `mqtt_*` options and `module_keys` are set.
- **Settings hub changes nothing.** Turn on `provision`, set `ingest_token`, restart, then read `/provision/status`. It only fills empty options unless `provision_overwrite` is on.

## Privacy

Nothing leaves your network. Status data and tokens stay on the add-on; the only outbound target is the MQTT broker you configure.

## More details

### Settings hub
Fills the empty options of your other `ih_*` add-ons from one list, so there are no hand-copied keys.
1. Set `ingest_token`, then turn on `provision` and restart this add-on.
2. On first start it imports the options your installed `ih_*` add-ons already hold into `/data/hub.json` (same value everywhere = global; otherwise per add-on).
3. Add anything missing to `shared`: name `opt` (all add-ons) or `<addon_suffix>.opt` (one add-on, e.g. `ih_ai_layer.groq_key`). `shared` wins over hub.json.
4. Every `provision_interval_min` minutes it fills EMPTY options and restarts changed add-ons that are running. `provision_overwrite` also corrects differing values.
5. See names only (never values) on the status page "Settings" section, or `GET /provision/status` (bearer `ingest_token`). `POST /provision` runs now, `POST /provision/import` re-imports.
It only touches add-ons from its own repository. A `register_key` is generated once.

### Add-on manager (0.6.0)

Sidebar panel "Intelligent Home" (Supervisor ingress, port 8789, answers only the ingress gateway). Lists every add-on of this repository (read from the Supervisor store; what each needs and what its page is for come from the add-on's `ih_meta/<slug>.json` in the repository, or from `POST /register`) (written by `export_repo.py`) with install state, version, CPU, memory, last seen, missing settings, and what each one needs or is needed by. Buttons: Install, Start, Stop, Restart, Update, Logs. Acts only on add-ons of this repository. Install and update run as background jobs; after an install the provisioner runs once.

### Add-on status contributions (0.10.10)

An IH add-on may add `ui_contribution` to its existing authenticated `POST /ingest` body. It must push a matching `source`, manifest and status row with that name. The v1 contribution is read-only JSON:

```json
{"version":1,"state":"ok","summary":"Dry-run mode; 2 built-in runs","last_activity_at":1000,"metrics":[{"label":"Built-in runs","value":2}],"next_step":"Check the Jobs view"}
```

`state` is `ok`, `attention` or `unknown`; it describes the add-on's work, while service health remains a separate Manager check. `last_activity_at` is a Unix timestamp or `null`. Supply at most four numeric metrics. Keep the summary, next step and labels short and free of secrets, names, URLs and HTML. Orchestrator validates and stores only these fields. Manager labels a contribution stale after 120 seconds without a push and stops showing its metrics after six hours. Add-ons without a contribution continue to show central health and Supervisor state. Jobs is the first producer; richer applications can retain their own sidebar UI.

### Prebuilt image (0.9.1)
Each add-on card shows "Prebuilt image: yes (tag X)" or "no (built on the Pi)". Every add-on of the repository is published with a prebuilt image, so this is "yes"; it says the published repo offers a ready image, not that this install has pulled it. The tag is the catalogue version.

### Request traces (0.10.0)
The manager accepts metadata-only trace batches at `POST /trace`, authenticated with the existing `ingest_token`. The Discord AI Bot submits one trace for each accepted request: bot intake, AI Layer call, AI Layer/provider spans, and Discord transport reply. The trace API rejects free-form message fields and stores only bounded identifiers, component/operation names, status/reason codes, timings and parent relationships. Traces remain on the Orchestrator's `/data`, expire after 7 days, and are capped at 5,000 spans. They are written to disk in batches, at most every 5 minutes and when the add-on stops (0.19.2). The ingress manager exposes recent traces at `/api/traces` and individual timelines at `/api/trace/<trace_id>`.

### Usage (0.8.0)

The **Usage** disclosure on the Health tab and the line "Used: N today (M failed), last HH:MM" on each Add-ons card show which add-ons are really being used. The background refresher reads the recent log of each installed add-on every 5 minutes and counts invocation lines (`request id=` for `ih_ai_layer`, `ask id=` for the AI providers, `invoke id=` for jobs, games, cooking, discord and the orchestrator itself, and any line with `ok=True` / `ok=False` for other add-ons). The formats are in the table `USAGE_FORMATS` in `app/manager.py`; add a row for a new one.

- Only counts and times are stored or shown, never log text. Counts are kept per day (14 days) in `/data/ih.db`, so they survive log rotation and restarts; a line is never counted twice.
- Logs hold only a limited tail, so counts start when this version first ran. Log lines have a time but no date; a quiet spell longer than a day can date very old lines a day late.
- "Not used in 7 days" is highlighted in the Usage disclosure: those add-ons are candidates to stop or remove.

Jobs may relay up to 20 child reports from its signed registration channel. Child source names stay within the Jobs family. Reports retain the child sample timestamp for freshness and expire after six hours; forwarding does not replace service health, add credentials, send error text or confirm external delivery.

## How an add-on gets secrets, settings and other add-ons (the IH pattern)

**This is the pattern for every IH add-on:** it registers with the orchestrator (manifest push to `/ingest`) and gets its secrets, shared settings and add-on lookups from this broker. See [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) and [docs/ADDON_AUTHOR_GUIDE.md](../docs/ADDON_AUTHOR_GUIDE.md) (includes a 5-step example).

An add-on cannot read another add-on's options from the Supervisor. Ask the orchestrator instead. It is off until `enable_broker_api` is true, and it answers only what you allowed.

**Set-up (once, in the orchestrator options):**
1. Give the asking add-on a key: add `{module, key}` to `module_keys` (the same entry the scheduler uses). The key itself is never sent: the add-on sends `HMAC-SHA256(key, "ih-broker|<module>")`.
2. For a secret, add `{name, from, allow}` to `broker_secrets`. `from` is `<add-on slug>.<option>` (for example `ih_usage_trace.api_token`; the orchestrator reads that one option from the Supervisor when asked and keeps it in memory for 30 seconds). `allow` is a comma-separated list of modules that may have it.
3. For a plain shared setting, add `{name, value}` to `broker_settings`. Never put a secret there: every add-on with a key can read it.
4. The asking add-on lists the secret name under `declares_secrets` in the manifest it pushes to `/ingest`. A secret needs the declaration AND your `allow` entry. Either one missing gives the same refusal.

**Asking (header `X-IH-Module: <module>` and `Authorization: Bearer <token>`):**
- `GET /broker/secret/<name>` gives `{name, value}`.
- `GET /broker/setting/<name>` gives `{name, value}`.
- `GET /broker/addon/<name>` gives `{name, slug, version, state, up, health, port, url}` for an installed add-on of this repository. It never returns options.

Refusals: 401 (bad key), 403 (not allowed; unknown, undeclared and not-granted look the same), 404 (off, or no such setting or add-on), 429 (rate limit: 30 requests a minute per module; 10 bad keys a minute per address), 503 (source unreadable or empty). Only local network addresses are served.

**In Python:** copy `ihlib/broker.py` (standard library only) and call it. It never raises, caches for 60 seconds, remembers the last good value if the orchestrator is briefly down, and waits 30 seconds after a failure before asking again.

```python
from ihlib import broker
b = broker.Broker("http://<orchestrator host>:8790", module="ih_work_runner", key=MODULE_KEY)
token = b.get_secret("usage_trace_api_token")   # str or None
row = b.find_addon("ih_usage_trace")             # dict or None: row["up"], row["url"]
```

Values are never written to a log, the audit log or the status page. The audit log (`/data/broker_audit.log`, read with the ingest token at `GET /broker/audit`) holds time, module, kind, name and result only. The status page and `/status` list names (who may ask for what), never values. The older register/approve broker (`enable_broker`) stays parked and is unrelated.

## Setup wizards

An add-on opts in with `app/wizards/<slug>.json` (version 1: `title`, `enable_option`, `groups[]` of `id`, `label`, `help`, `enable_values`, `fields[]` of `option`, `label`, `kind` = `secret` or `text`). The Manager shows a **Set up** button for it and opens the wizard once when nothing is set. The wizard writes only the options named in the file, then restarts the add-on if it is running (no confirm step). It never returns or logs values; a blank field keeps the stored value. Per-player settings inside list options are not covered yet.

## Health summary for assistants
`GET /health/summary` with `Authorization: Bearer <fact client key>` returns `{overall, areas:[{area,state,line}], line}`. Areas: bridge (ih_assistant), voice (ih_speaker), email (ih_email), mailbox (ai_mailbox or ih_mailbox, when a manifest exists). A snapshot older than the stale limit reads UNKNOWN.

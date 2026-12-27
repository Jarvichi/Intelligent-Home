# Changelog

## [0.20.3] - 2026-12-27
- SSD wear fix: far fewer Supervisor API calls. The Supervisor writes one line to the system journal for every API call, and journald was the largest single writer on the Pi (about 8.6 GB/day, measured with a kernel trace). The Orchestrator made about 11,900 calls an hour, 60% of all Supervisor log lines: the manager page's background refresher asked every add-on for `/info` and `/stats` every 20 seconds, and the watchdog asked for `/info` every minute.
- Now an add-on's `/info` answer is reused for up to 10 minutes while the `/addons` list (one call) shows the same state and version. A state or version change asks again at once. The refresher runs every 60 seconds instead of 20 (CPU and memory figures on the page are up to a minute old).
- The watchdog never counts a failure from a reused answer: a failed check is repeated with a fresh `/info` first (a restarted add-on can get a new address). New tests in `tests/test_info_cache.py`.

## [0.20.2] - 2026-12-27

- Failure lines in the log now show the error type and a short reason, with passwords, tokens and keys removed. A repeated failure is logged once a minute. Added the standard startup line.

## [0.20.1] - 2026-12-26
- SSD wear fix: the watchdog database (`watchdog.db`) now uses WAL with synchronous NORMAL, and a value that did not change is not written again. Before, every check saved every add-on's state in rollback-journal mode: several forced disk syncs plus a journal file created and deleted per save. A kernel trace on the Pi showed this was the largest source of forced syncs (about 2.7 a second of about 3.9). Measured: 300 saves write 0.4 MB in 0.01 s instead of 9.8 MB in 1.6 s. New tests in `tests/test_watchdog_db_wear.py`.

## [0.20.0] - 2026-12-25
- Stored state (pushed status snapshot, facts, consumer progress, schedule state, request traces and usage counts) moved to `/data/ih.db` (SQLite). Only changed rows are written, not whole files.
- The first start imports the old JSON files and moves them to `/data/trash` (deleted after 30 days). A snapshot is kept in `/data/backup` (at start and at 04:00, 3 kept).
- Unchanged: the settings hub (`/data/hub.json`, it holds passwords), the admin PIN and approved secrets, the watchdog database and the audit logs.
- `/status` has a new `db` block.

## [0.19.3] - 2026-12-24
- Watchdog notices about an add-on that stays broken are sent once per outage instead of every cool-down: "restart limit reached", "on the never-restart list" and "restart FAILED". An outage ends when the add-on has passed its checks for an hour (or its watch switch is used). Messages for restarts that happen are unchanged, as are tasks and the incident list. A notice Discord did not accept is tried again after the cool-down.

## [0.19.2] - 2026-12-23
- Less wear on the SSD (task #744): traces are now written to disk at most every 5 minutes instead of every 30 seconds. Measured on the Pi: the 1.3 MB traces file was being rewritten 2,880 times a day, about 4 GB/day, and the filesystem adds about 2.8 times that on the real disk. A normal stop or restart still saves first; a crash can lose up to 5 minutes of traces. No behaviour change otherwise. Tested by the existing batch tests.

## [0.19.1] - 2026-12-22
- Less wear on the SSD (task #744): request traces are kept in memory and written to disk at most every 30 seconds (and when the add-on stops), not rewritten in full with a sync on every trace. The trace list and timelines read the same data, so nothing looks different. A trace received in the last 30 seconds before a crash or power cut is lost; a normal stop or restart writes it first. A failed write is retried at the next flush instead of refusing the trace.

## [0.19.0] - 2026-12-15
- One Jobs page (Andrew 15 Dec 2026, task #678, hard cutover): removed the Manager Jobs tab. The Jobs add-on page owns the jobs UI. Today still lists a job that did not succeed and the job counts; its Open button now goes to the Jobs add-on page. Old `#jobs` and `#plugins` links open Today. The tab's live/test-mode buttons are gone from the Manager UI The unused `api/plugin/<name>/<mode>` endpoint (it flipped a job live/test and restarted the Jobs add-on) is removed too.

## [0.18.3] - 2026-12-12
- Removed the dead `enable_broker` option (old parked register/approve broker; it was always false). `enable_broker_api` is unchanged.

## [0.18.2] - 2026-12-10
- Provisioner: when `api_token`, `outbox_token` or `signing_key` is empty in another ih_* add-on, it now makes a random value per add-on (not shared, never logged) and saves it in the hub store so it stays the same later. Existing values are never changed. Only runs when `provision` is true; the default of `provision` is unchanged (false).

## [0.18.1] - 2026-12-09

### Changed
- Docs only: the broker section now says this is the pattern for every add-on and links the new architecture and add-on author guides. No code change.

## [0.18.0] - 2026-12-03
- New IH status sensor (`status_sensor`: off | dry | live, default off): publishes `status_entity` (twin `sensor.ih_status_ih`) every `status_sensor_seconds` (60) from the orchestrator's own status data, same state and attributes as the old host script (summary, rows, stale, age_s, total). Needs the new `homeassistant_api` permission (Home Assistant REST). Nothing is published until set to live.

## [0.17.3] - 2026-12-03

### Changed
- Add-on names in the manager no longer repeat "Intelligent Home - ". The main "Intelligent Home" card keeps its name.

## [0.17.2] - 2026-12-02

### Changed
- The tools burger has no shadow.

## [0.17.1] - 2026-12-02

### Changed
- The Appearance button is now inside a tools dropdown menu (burger glyph, no "Tools" text), matching IH Tasks.

## [0.17.0] - 2026-12-02

### Added
- Broker for add-ons (task #445), off by default (`enable_broker_api`). An add-on that has a `module_keys` entry can ask `GET /broker/secret/<name>`, `/broker/setting/<name>` and `/broker/addon/<name>` (name, slug, URL, port, up/down). A secret needs the add-on's own `declares_secrets` AND the owner's `broker_secrets` entry (`from` an option of an IH add-on, read from the Supervisor on demand; `allow` list). Uniform 403 for every refusal, rate limit per module, lockout for bad keys per address, names-only audit log (`GET /broker/audit`, ingest token). Values are never logged, audited or shown on the status page.
- New options: `enable_broker_api`, `broker_secrets`, `broker_settings`. The module key is never sent: callers send HMAC-SHA256(key, "ih-broker|module").
- Client `ihlib/broker.py` (master only, not yet copied into add-ons): `get_secret`, `get_setting`, `find_addon`; never raises.
- DOCS and README: "How an add-on gets secrets, settings and other add-ons (the IH pattern)". The older register/approve broker (`enable_broker`) stays parked.

## [0.16.4] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.16.3] - 2026-12-01
- Load dashboard sections independently and time out stalled reads, retaining last good data when available.

## [0.16.2] - 2026-11-28
- Add GET /health/summary: one plain-words line per area (assistant bridge, voice, email, AI mailbox) plus an overall state, for assistants to relay. Same bearer key as /facts (off with no fact_clients). OK / FAIL / UNKNOWN with the age of the last report; UNKNOWN (never an error) when a check is missing or the report is stale. No secrets, addresses or message text. The AI mailbox has no check yet, so it reads UNKNOWN.

## [0.16.1] - 2026-11-28
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.16.0] - 2026-11-27

### Added
- Add-on watchdog, folded into the orchestrator (task #236; replaces the separate ih_addon_watchdog add-on, which was never installed). It watches ONLY Intelligent Home add-ons that are installed and in the catalogue; other apps (Codex terminal, Mosquitto, ...) and the orchestrator itself are never watched.
- Each add-on gets a healthlib result (Supervisor state + an HTTP request to its ingress port; any HTTP answer is alive). The result feeds the existing Health cards and counts, and a new Add-on watchdog card on the Health tab (streak, last action, restarts today, per-add-on pause, DRY/LIVE switch with tap-again confirm, incident list with a redacted log excerpt).
- After watchdog_failed_probes (3) failed checks in a row: restart through the manager's own restart action, with a cool-down (10 min), a limit per hour (3), a never-restart list (comma-separated option) and DRY mode (default: only reports and files a [DRY] task, restarts nothing). Incidents and restart counts live in /data/watchdog.db (numbered migrations). A task is filed or commented in IH Tasks when tasks_url and tasks_token are set; a Discord notice is sent when discord_bot_token and discord_channel_id are set.
- New options (all optional): watchdog_enabled, watchdog_mode, watchdog_interval_seconds, watchdog_failed_probes, watchdog_cooldown_minutes, watchdog_max_restarts_per_hour, watchdog_never_restart, tasks_url, tasks_token, discord_bot_token, discord_channel_id.
- Silent-clip media probe (HomePod reload) ported as an optional module, OFF by default. It also needs the homeassistant_api permission, which is NOT added here (separate approval), so it cannot run yet.

## [0.15.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.15.3] - 2026-11-27
- Fix theme contrast in Orchestrator and use shared styling for setup fields.

## [0.15.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.15.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

## [0.15.0] - 2026-11-14

### Added
- Setup wizards (Andrew OK #101). An add-on opts in by a definition file `app/wizards/<slug>.json` (option names, labels, which providers each service turns on; no values, no HTML). The Add-ons page gets a **Set up** button for those add-ons and opens the wizard by itself once when the add-on has nothing set. The wizard writes only the options named in the definition, saves on the last step (no confirm step, by choice) and restarts the add-on if it runs. Values are never returned or logged: `GET /api/wizard/<slug>` says only which fields are set. No add-on ships a definition yet (ih_games is the next pull request).

## [0.14.0] - 2026-11-13

### Changed
- `app/catalogue.json` is gone. What each add-on needs and what its page is for now live in an `ih_meta/<slug>.json` file at the repository root (22 files added; outside the add-on folders so editing one needs no add-on version bump), read from the repository (GitHub raw, at most once an hour per add-on, last good copy cached in /data and used if GitHub is unreachable). Names, descriptions and versions still come from the Supervisor store. `POST /register` still overrides while an add-on runs.
- A new add-on needs its `ih_meta/<slug>.json`; a repository test fails without it.

## [0.13.0] - 2026-11-13

### Added
- The Add-ons page builds its list itself. It reads every add-on of this repository from the Supervisor store (installed or not), then applies `catalogue.json` (kept as fallback and hand-written overrides) and what add-ons register. A new add-on appears without anyone editing a file; if the store cannot be read the page falls back to `catalogue.json` alone.
- `POST /register` (ingest token): a running add-on says what it needs (`requires`) and what its page is for (`ui.title`, `ui.purpose`). Kept in memory, so add-ons register at start and every hour. A registration never creates an add-on, it only describes one the store already lists.
- Catalogue entries for Ollama, Parcel check and Lifestyle - Groceries (so they show even before they register).

## [0.12.0] - 2026-11-13

### Changed
- Add-ons page tells real problems from harmless ones. A lookup that finds nothing (cooking `no_such_recipe` / `not_found`) counts as a call, not a failed call.
- One failing AI provider (`ih_ai_layer_*`) shows a quiet grey tag "Provider failing, others cover it"; the warning only appears if the main AI Layer is failing too.
- An add-on that is stopped and set to manual start shows grey "Off (manual)", not "Stopped"; it no longer counts as needing a look.
- Setting wording: "needed settings" are required ones; optional ones say "fine to leave".

## [0.11.15] - 2026-11-08

### Fixed
- Compiled `.pyc` files are no longer tracked in git (they were already ignored by `.gitignore`). No code change.

## [0.11.14] - 2026-11-06

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.13.0: dated reminders inside the add-on.

## [0.11.13] - 2026-11-06

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.12.1: replies no longer use up the check-in allowance.

## [0.11.12] - 2026-11-06

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.12.0: the personas can see where their person is and who is home.

## [0.11.11] - 2026-11-06

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.11.1: calendar edit and delete fixed for real iCloud.

## [0.11.10] - 2026-11-06

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.11.0: calendar edit and delete (CalDAV).

## [0.11.9] - 2026-11-06

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.10.0: calendar read and add for the personas.

## [0.11.8] - 2026-11-05

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.9.11: a GIF the person asked for is never skipped by chance.

## [0.11.7] - 2026-11-05

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.9.10: GIFs sent as pictures, cached and reused.

## [0.11.6] - 2026-11-05

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.9.9: sends GIFs itself.

## [0.11.5] - 2026-11-05

### Changed
- Catalogue: Assistant (`ih_assistant`) 0.9.8: instant "typing" and 3-second Discord checks.

## [0.11.4] - 2026-11-05

### Changed
- Catalogue: new add-on Work (`ih_work` 0.1.0): the work queue for Claude with a pace gate and a task view. The "Jump to" card lists it automatically once it is installed (it is built from the installed add-ons, not from a fixed list).

## [0.11.3] - 2026-11-05

### Changed
- Catalogue: Brain is now 0.3.0 (Games-style page with a full-screen map).

## [0.11.2] - 2026-11-05

### Changed
- Sticky top bar (title only: this is the hub). Today tab has a "Jump to" card with a 44px chip for every installed add-on page (plain names, sorted; stopped ones are marked). On phones, the bar's back step in a request's detail goes up to the list (same as the page's Back button). Open-page and Settings buttons use the shared whole-window navigation.

## [0.11.1] - 2026-11-05

### Changed
- Catalogue: AI Trust Test is now 0.1.11 (tests every ready AI, not just one).

## [0.11.0] - 2026-11-05

### Changed
- Manager page redesigned in the Games style: 8 tabs become 5 (Today, Add-ons, Jobs, Requests, Health). Today shows "What matters now" numbers, "Worth a look" and the add-on reports. Add-ons has a labelled search, Show (including Needs setup and Not installed) and Sort by, a visible count, and one card per add-on with all its details and actions inside. All add-ons are listed (the old Overview showed only the first 12). Shared settings (Fill now, shared list) sit on the Add-ons tab; missing settings show per add-on. Jobs keep the two-tap Make live / Make test mode. Requests keep the ID and type filters and add "Hide routine checks" (off by default); on phones a tapped request opens with a Back button. Health is a readable list; usage is in a disclosure.
- Start, Stop, Restart, Update and Install now also ask for a second tap (no browser dialogs).
- A failed read shows "Could not read" with Try again, never an empty list or a calm 0.
- Old #links (#plugins, #traces, #settings, #usage, #install, #overview) still open the right tab.

### Added
- `manager-logic.js` (page logic, served next to the page) and unit tests for it. No API changes.

## [0.10.20] - 2026-11-05

### Changed
- Catalogue lists Jobs 0.16.1 (Games-style Jobs page).

## [0.10.19] - 2026-11-05

### Changed
- Catalogue updated for the shared status page change and the new Today cards (Backup, Met Office, AI Trust Test, Task Channels).

## [0.10.18] - 2026-11-05

### Changed
- Catalogue: add-on purposes reworded in plain language; add-on versions updated for the status page v2.

## [0.10.17] - 2026-11-05

### Changed
- Catalogue lists the 12 add-ons whose ingress status page now uses the shared Games-style layout.

## [0.10.16] - 2026-11-05

### Added
- Catalogue lists AI Layer 0.4.9.

## [0.10.15] - 2026-11-05

### Added
- Traces accept the attribute `results` (number of search results); the viewer shows it as "2 results".
- Catalogue lists AI Layer 0.4.8 and Discord AI Bot 0.2.4.

## [0.10.14] - 2026-11-05

### Added
- Traces accept routing attributes (capability, classified, agent, model, score, candidates, tries). Model ids may contain `/`, `.`, `:` and `-`. The trace viewer shows them as chips such as "general_qa (auto)", "-> groq", "model ...", "score 0.741", "3 candidates", "1 try".
- Catalogue lists AI Layer 0.4.7 and Discord AI Bot 0.2.3.

## [0.10.13] - 2026-11-04

### Changed
- Catalogue lists Jobs 0.16.0 (new spare_ai plugin).

## [0.10.12] - 2026-11-04

### Added
- Show Jobs child reports inside Manager using their existing signed status channel; retain original sample times so stale children cannot appear freshly reported.

## [0.10.11] - 2026-11-04

### Added
- Filter traces by their recorded root operation, alongside trace-ID search, with matching counts and a Clear filters action.

### Fixed
- Ignore late detail responses after a trace selection changes and retain the selected row highlight when filters change.

## [0.10.10] - 2026-11-04

### Added
- Validate and show fresh, read-only status contributions from add-ons inside Manager cards. The first producer is Jobs; stale reports are labelled and no arbitrary HTML, links, options or payload fields are accepted.

## [0.10.9] - 2026-11-04

### Added
- Traces accept, validate (fixed key allowlist, int or short token values, at most 8) and show an optional typed `attrs` field on each span (sender, sizes, attachments, status). Older spans without it still work.

## [0.10.8] - 2026-11-04

### Added
- The Manager's add-on cards display each add-on's own title and purpose alongside live health checks, resource use, and activity. Stale or missing health reports are labelled plainly.

## [0.10.7] - 2026-11-04

### Changed
- Add-ons are searchable and keyboard navigable, stopped or misconfigured services have next steps, and stale health data is called out on the overview.

## [0.10.6] - 2026-11-03

### Fixed
- Remove an accidental leading quote from the Orchestrator dashboard HTML.

## [0.10.5] - 2026-11-03

### Changed
- the settings hub fills an EMPTY `ingest_token` of every ih_* add-on that declares one with the Orchestrator's own ingest token (was Assistant only). A non-empty value is kept; values are never logged.

## [0.10.2] - 2026-11-02

### Fixed
- Make the Traces list and detail stack on phone-width screens, keep the list independently scrollable, and reduce timeline indentation on narrow screens.
- Update the Traces description to cover requests across IH components.

## [0.10.1] - 2026-11-02

### Added
- Provision the existing Orchestrator ingest token to `ih_assistant` only, allowing its metadata-only Clara DM traces to reach the trace store. Existing non-empty Assistant tokens are preserved.


All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.10.0] - 2026-11-02

### Added
- Tracing Explorer: stores bounded metadata-only request spans; exposes the trace timeline through the ingress manager.

## [0.9.5] - 2026-11-02

### Changed
- Rebuilt the Orchestrator ingress panel as a responsive control room with a live service overview, clearer navigation, and refreshed add-on cards.
- Preserved all existing manager actions, API routes, and two-tap confirmations for consequential operations.

## [0.9.4] - 2026-11-02

### Added
- Health tab shows per-persona direct-message outcome progress: idle, waiting, catching up, stalled, disabled, or unknown; counts and ages only, no message content.
- Progress uses durable completion receipts from IH Assistant. A service heartbeat alone does not count as consumer progress. Missing, stale or inconsistent snapshots show unknown.
- Checkpoint state is persisted across orchestrator restarts. No automatic replay, restart, notification or message send is performed.

## [0.9.3] - 2026-11-02

### Fixed
- Make the Intelligent Home manager follow the device's light/dark color scheme, with readable panel surfaces, borders, controls, and status colors in both modes.

## [0.9.2] - 2026-11-02

### Fixed
- Return a retryable error when a facts write or delete cannot persist; preserve the prior value instead of acknowledging a lost change.

### Added
- Show plugin error counts, last result, last successful completion and its mode. Counters describe the current process lifetime.

## [0.9.1] - 2026-10-31

### Added
- Add-on manager: a "Prebuilt image" line on every add-on card (Add-ons and Install tabs): "yes (tag X)" when the slug is listed in the export's `tools/prebuilt.txt`, otherwise "no (built on the Pi)". The catalogue generator writes `image: true/false` per entry, so no new permissions or Supervisor calls are used.

## [0.9.0] - 2026-10-29

### Added
- Shared facts store. Option `fact_clients` (`{module, key, write}` per module; empty = off, `/facts` answers 404). `PUT/GET/DELETE /facts/<module>/<name>` and `GET /facts?module=<m>`, bearer key per module, a module writes only its own facts, values up to 4 KiB, 500 facts, optional expiry (`ttl_s` or `expires_at`). Saved in `/data/facts.json`. The status page lists fact names and times, never values. Values are never logged.

## [0.8.1] - 2026-10-28

### Removed
- The 9 single-provider AI agent add-ons are gone from the catalogue (Install tab). Their work is now built into the AI Layer.

## [0.8.0] - 2026-10-28

### Added
- Usage: the page now shows which add-ons are really being used. Every 5 minutes the background refresher counts the invocation lines in each add-on's recent log (today, last 24 hours, failed, time of the last one). Add-on cards show "Used: N today (M failed), last HH:MM".
- New Usage tab: add-ons sorted by use over the last 7 days, a small bar per day, and "not used in 7 days" highlighted.
- Daily counts are saved in `/data/usage.json` so they survive log rotation and restarts; the same log line is never counted twice. Only counts and times are stored or shown, never log text. Counts start when this version first runs, and logs hold only a limited tail.

## [0.7.3] - 2026-10-28

### Fixed
- Health: a module that stopped pushing drops out of the list after 6 hours instead of showing FAIL forever.
- Health: new check type `http_host` for URLs only the host can reach (127.0.0.1); the host probe runs it.

## [0.7.2] - 2026-10-28

### Fixed
- "Open config" pointed at the old add-on page address (404 since the apps rename); it now opens the app configuration inside Home Assistant without a page load.
- Buttons crashed the Home Assistant phone app: no browser confirm dialogs (tap twice instead) and tabs switch without links.

## [0.7.1] - 2026-10-28

### Fixed
- Settings tab: options the add-on marks optional are listed as "Optional, not set" and no longer count as missing.
- Plugins tab: schedule and times are readable; Health tab: dropped the empty version column.

## [0.7.0] - 2026-10-28

### Added
- The sidebar page now has tabs: Add-ons, Install, Plugins, Settings, Health. It is the single Intelligent Home page.
- Add-ons are cards that work on a phone: Start/Stop, Restart, Update, inline Logs and a link to the add-on configuration.
- Plugins tab: lists the plugins of the jobs add-on with dry/live, schedule, next and last run and last error; "Make live" / "Make dry" changes the option and restarts the jobs add-on (asks first). Plugin settings are never shown, only their key names.
- Settings tab: names of missing options per add-on and a "Fill now" button for the settings hub.
- Health tab: the services table (filter All/FAIL/OK) from the pushed status.

### Changed
- Installable add-ons moved from the add-on list to the Install tab.

## [0.6.2] - 2026-10-28

### Changed
- Documentation, icon and changelog added.

## [0.6.0] - 2026-10-27

### Added
- Add-on manager panel in the sidebar: install state and version for every Intelligent Home add-on.

## [0.5.0] - 2026-10-26

### Added
- Settings hub: fills empty shared options of the other add-ons from one list.

## [0.4.2] - 2026-10-25

### Changed
- Home-specific details moved into options so the add-on is generic.

## [0.4.1] - 2026-10-25

### Changed
- Scheduler messages are signed with a key per module.

## [0.4.0] - 2026-10-25

### Added
- Optional MQTT scheduler (off by default).

## [0.3.3] - 2026-10-25

### Changed
- The add-on health check type is host-only.

## [0.3.2] - 2026-10-25

### Added
- Each service on the status page shows a description.

## [0.3.0] - 2026-10-25

### Changed
- Modules push their status with a token-protected POST; no folder mapping needed.

## [0.2.0] - 2026-10-25

### Added
- Minimal secrets broker (parked, off by default).

## [0.1.0] - 2026-10-25

### Added
- Status page for the other modules.

## 0.10.3
- Align the ingress interface with the shared Intelligent Home UI design tokens and components.

## 0.10.4
- Add an Open UI action to each installed add-on card, routed through Home Assistant app navigation.

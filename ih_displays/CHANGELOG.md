# Changelog

## [0.18.1] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.18.0] - 2026-12-26
- Dashboard generators `heat_panel` (boiler, observed schedule, room tiles) and `energy_panel` (price now, today's use, next 24 hours of prices). All entity ids and room names come from the admin-imported config.
- New read-only admin route `api/dashgen/assets?name=` returns the SVG and CSS text for the panel generators.
- The admin preview list now includes every generator.
- Build only: no deploy, no files written, no calls to Home Assistant. Tests added.

## [0.17.0] - 2026-12-25
- Dashboard generator `zigbee_panel`: the Zigbee network summary panel (device count, signal distribution bar, live "offline now" list, weakest links) drawn as a floorplan-card SVG with its stylesheet and rules. The device list (name, entity, signal class, relay flag, link quality) comes from the admin-imported config, so no entity id or room is in the code. `zigbee_panel_assets()` returns the SVG and CSS text for the caller to place under the asset url; the live rules match the old script's output exactly. Build only, no deploy, no files written, no calls to Home Assistant. Tests added.

## [0.16.1] - 2026-12-21
- An unplugged or offline robot (vacuum or mower unavailable in Home Assistant) no longer makes the alert and task feeds report `complete: false`, so the display no longer says "Alert sources unavailable" / "Some task sources unavailable". The robot's own task row still says "is offline". Unknown states and a missing robot still count as incomplete. Tests added.

## [0.16.0] - 2026-12-18
- Dashboard generator `sections_view`: a view of headed sections whose cards come from the config (tile, gauge, history graph, markdown, table, or any other card as raw config). This covers the admin tech pages (health, robots, network, backups, rates, bulbs). Entity ids, titles and layout all come from the config; checked against the old robots view, which it reproduces exactly. Build and preview only, no deploy. Tests added.

## [0.15.0] - 2026-12-17
- Dashboard generators `games` (one launch view per player plus an optional research view, each redirecting into the Games add-on; add-on slug, players and card type come from the config) and `heating_tabs` (a segmented tab row drawn as SVG on every heating view; tab list, urls and each tab's own cards come from the config). `heating_tabs_assets()` returns the stylesheet and one SVG per tab for the caller to place under the asset url; output matches the old script byte for byte. Build and preview only, no deploy, no files written. Tests added.

## [0.14.0] - 2026-12-16
- Dashboard generators `recipes` (cook view: recipe picker, timeline, prep and shopping lists, start/stop buttons, optional recipe manager iframe) and `meal_plan` (seven day pickers, shopping button, optional staples tab) added to the admin-imported config. All entity ids, scripts and urls come from the config; nothing house-specific is in the code. Build and preview only, no deploy. Tests added.

## [0.13.6] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.13.5] - 2026-12-14
- Fixed a memory/file-descriptor leak (about 5 MB per minute while polled). `last_good.LastGood` used the shared `ihlib.db` cache, which keeps one SQLite connection per thread, but feeds are read on a fresh pool/request thread every poll, so every poll left an open connection behind until the process hit its file limit and `sqlite3.OperationalError: unable to open database file` made the feeds return `complete: false`. Each cache call now releases its thread's connection. Regression test: `tests/test_no_leak.py`.

## [0.13.4] - 2026-12-14
- The battery "dropping out, battery?" task now needs 4 solo drop-outs in 2 days (was 2). A reboot or cloud blip made the Eufy cameras show it. Constant `DROPOUT_WARN` in `app/battery_tasks.py`.

## [0.13.3] - 2026-12-14
- An unavailable, unknown or malformed waste calendar entity no longer marks the bin tasks `complete: false` when every configured bin sensor returned usable data (live or cached/seeded); the calendar only adds the optional "Today's bins" fallback row. The outage is shown at `GET /v1/status` (`collections.calendar_unavailable`). A sensor with no usable data, or an invalid calendar entity id, still gives `complete: false`. No Kindle layout change.

## [0.13.2] - 2026-12-14
- New option `collection_seed` (list of `{entity, dates, seen_at}`, default empty) to prime the bin cache when the feed was already broken before 0.13.1. Applied at startup and on each fetch, only to configured collection sources with an empty cache; never overwrites a real entry; the 14-day max age still applies. One-off: clear it once the feed works.

## [0.13.1] - 2026-12-14
- Bin collection dates now have a last-good cache in the add-on's own database (`/data/ih.db`, copy of `ihlib.db` added). When a bin sensor is unavailable or missing, the last good dates are used while they are still today or later and under 14 days old; the feed stays `complete: true` and gains `stale: true` and `stale_since`. With no usable cache it stays `complete: false`. Staleness is shown at `GET /v1/status` (`collections`), not on the Kindle row; no layout change. The helper is `app/last_good.py` so other sources can reuse it.

## [0.13.0] - 2026-12-13
- Dashboard generators (task 428): the admin page has a new "Dashboard generators" box. It stores one JSON config in the add-on's private data folder (import a file or edit it there) and builds Lovelace views from it: `assets`, `family`, `spend`, `share` (QR codes) and `static_view` (any hand-made view). Entity ids, titles, view paths and images are all config; none are in the code. A preview shows the generated view. Nothing is deployed and Home Assistant is never called.

## [0.12.8] - 2026-12-10
- Bus line in the urgent alerts: new options `alert_bus_url`, `alert_bus_token`, `alert_bus_route`, `alert_bus_stops` (lines `<stop code>:<inbound|outbound>:<label>`). When IH Data says a bus of the route is live inside its poll window, the feed gets one top alert `Today’s bus is N minutes away from <label> bus stop` (kind `bus`, not dismissible). Replaces the old `sensor.rob_bus_ih` rule in the HA Kindle dashboard. When IH Data (0.13+) knows the deck it says `a double deck and is N minutes away`. Nothing configured = no change.

## [0.12.7] - 2026-12-10
- Add icon, logo and `options.example.json` (clean-install check). No code change.

## [0.12.6] - 2026-12-01
- Show display apps, profile previews and screen links in a simpler display hub.

## [0.12.5] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.12.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.12.3] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## 0.12.2
- Update the shared Intelligent Home visual theme and components.

## 0.12.1

- The authenticated alert feed lists the smoke/CO alarms that are unavailable (`offline`), so displays can name the problem.

## 0.12.0

- Include source identity with actionable household tasks on the authenticated shared display feed.

## 0.11.0

- Include display grouping on shared tasks so clients can retain pinned messages and collections.

## 0.10.0

- Add an optional read-only urgent alert feed for configured safety, robot and energy sources.

## 0.9.0

- Add optional read-only booking, wheel, oven-cleaning and tomorrow-event reminders.

## 0.8.0

- Add optional read-only battery forecast, offline battery and robot maintenance tasks.

## 0.7.0

- Add optional read-only home health, frost and display health tasks.

## 0.6.0

- Add configurable read-only robot and mower status tasks to the shared display feed.

## 0.5.0

- Add optional free-electricity events to the read-only display task feed.

## 0.4.0

- Add an optional read-only waste-collection task source.

## 0.3.0

- Add an optional read-only dishwasher task with a four-hour cooling interval to the shared task feed.

## 0.2.0

- Provide an optional read-only feed of configured display messages.

## 0.1.2

- Show each profile ID for connecting display adapters.

## 0.1.1

- Use the published prebuilt image for installation and updates.

## 0.1.0

- Add an admin page and private, revision-checked display profiles.
- Expose profiles through a read-only authenticated add-on API.

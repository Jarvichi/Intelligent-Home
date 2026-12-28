# Changelog

## [0.6.1] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. It replaces the "Refresh list" button. No other change.

## [0.6.0] - 2026-12-25
- Stored state (the open "Which list?" question and the checklists) moved to `/data/ih.db` (SQLite). Only changed rows are written, not the whole file.
- The first start imports `state.json` and moves it to `/data/trash` (deleted after 30 days). A snapshot is kept in `/data/backup` (at start and at 04:00, 3 kept).
- `/status` has a new `db` block.

## [0.5.8] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.5.7] - 2026-12-10
- The staple groups for the cooking meal plan are now an option (staple_groups, comma separated). The built-in list no longer holds household first names. Existing installs that used named groups must set the option to keep them.

## [0.5.6] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.5.5] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.5.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.5.3] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.5.2] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.5.1] - 2026-11-26

### Changed
- On `shop`, the old checklist and old "Which list?" messages (the bot's own tagged ones only) are deleted at once, before the new question, instead of after the answer. Delete errors are ignored; the new list is still posted.

## [0.5.0] - 2026-11-20

### Added
- Option `meal_plan_source` (`script` default, or `cooking`) with `cooking_url` and `cooking_token`. With `cooking`, the meal plan and staples are added to the list by asking the ih_cooking add-on (`POST /shop/merge`), so staple wording and the duplicate drop live in one place. Items already on the list (ticked too) are never added again. If the cooking add-on fails, `meal_plan_script` runs as before. Default `script`: no change until switched.

## [0.4.0] - 2026-11-12

### Added
- Option `merge_duplicates` (default off): the shop checklist shows one line for list items with the same name and adds their counts (`Name x3` + `Name x3 (note)` -> `Name x6 (note)`). The Home Assistant list is never renamed or changed; a tick on the merged line ticks every open item behind it, and an already-ticked item stays ticked.
- Use-by hint from the item library: a fresh-aisle line with no planned-meal date shows `(use within N days)` when the fact `items/fresh_days` has the item. No fact = no change.

## [0.3.9] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.3.8] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.

## [0.3.7] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs.

## [0.3.6] - 2026-11-04

### Fixed
- The ingress page crashed on every request (`NameError: urlparse`): add the missing `from urllib.parse import urlparse` import.

## [0.3.5] - 2026-11-04

### Changed
- Add read-only ingress browsing and search for the configured shopping list while retaining Shortcut setup and existing write flows.

## [0.3.4] - 2026-11-03

### Added
- metadata-only trace spans per command (shared ihlib.trace); off without an ingest token.

## [0.3.2] - 2026-10-31

### Changed
- Prebuilt image, no code change.

## [0.3.1] - 2026-10-30

### Fixed
- Ticks are saved again when the list holds the same name twice (a ticked one from last week and a new open one). Ticks now complete the open item by its id, never by name; before, Home Assistant could pick the already-ticked twin and the tick was lost.

## [0.3.0] - 2026-10-30

### Added
- Options `facts_url`, `facts_key`, `fresh_aisles`. When the first two are set, the shop checklist reads the orchestrator facts store (5 s limit, any failure = the old output): the aisle order and the item order come from `shopping/aisle_learned` (`{"order": [...], "rank": {...}}`, fallback: the options), and items in a fresh aisle get the date of the first planned meal that uses them from `cooking/fresh_dates`, for example `3️⃣ chicken thighs (Tue 3 Nov)`, so the use-by date to aim for is visible. Names are matched after removing numbers, units and brackets, plural or singular. The date is not part of the item name when you tick it. `fresh_aisles` defaults to Meat & fish, Fruit & veg, Dairy & chilled and Bakery.
- The module needs its own key: a `fact_clients` entry in the orchestrator (module `shopping`, write false).

## [0.2.1] - 2026-10-30

### Added
- Admin-only Ingress page "Shopping Shortcut" (HA sidebar, needs an admin login): shows the full Shortcut address with a copy button. Served on the internal ingress port 8796 to the Supervisor proxy only; never on the open port. New option `shortcut_base_url` (the address the phone uses, e.g. `http://<Home Assistant address>:8795`).

## [0.2.0] - 2026-10-29

### Added
- iPhone shopping Shortcut endpoint `POST /shortcut/<token>` on the add-on port: same request formats and JSON reply as the old Home Assistant webhook. Options `shortcut_token` (empty = endpoint off) and `shortcut_dry` (default true: the list is not changed, the reply has `"dry": true`). Logs counts only.

## [0.1.2] - 2026-10-28

### Changed
- Uses the shared ihlib library for Home Assistant REST calls (via core.py). No change in behaviour.

## [0.1.1] - 2026-10-28

### Added
- Shopping list commands as a module of the Discord transport. Shadow mode by default.

## 0.3.3
- Align the ingress interface with the shared Intelligent Home UI design tokens and components.

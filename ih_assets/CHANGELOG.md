# Changelog

## [0.2.9] - 2026-12-26
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.2.8] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.2.7] - 2026-12-11
- Barcode lookup asks the IH Data hub first (`GET /data/lookup/barcode/<digits>`) when the new options `data_url` and `data_token` are set (empty = off, nothing changes). If the hub is off, down or has no answer, the old direct path to Open Library / UPCitemdb is used as before, so nothing breaks while the hub is being proven. Only the barcode number is sent. Task #642.

## [0.2.6] - 2026-12-07
- Items list: search, Category and Priced now sit in the shared Filters button and hidden panel, with the "3 of 9" count (UI standard slice 3, task #504).

## [0.2.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.3] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.2] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## 0.2.1

- Release request database connections, run backups independently, validate asset entries, explain incomplete prices and distinguish barcode outages.

## [0.2.0] - 2026-11-26

### Added
- First release of the add-on. A list of things you own (game, DVD, toy, device, book, other), each with quantity, cost, low and high value, bought and sold dates.
- Daily low/high total history and a price log per item, in the add-on's own database (`/data/ih.db`, daily snapshots in `/data/backup`).
- Admin page in the shared IH style: totals, low/high bar chart over time with a text summary, searchable table with category and priced filters and sorting, add item, set price, mark sold (with confirmation), barcode lookup.
- Token-protected API on port 8852 (`api_token`; an empty token refuses everything except `/healthz`).
- `mode: live` publishes `sensor.assets_low` and `sensor.assets_high`; the default `dry` publishes nothing.
- One-time import from `/data/import/inventory.json` (and `history.csv`); refused when the database already has data.

### Not included
- Monthly price refresh from a price site. Set prices on the page for now.

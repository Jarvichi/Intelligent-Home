# Changelog

## [0.5.6] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.5.5] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.5.4] - 2026-12-10
- Add icon, logo and `options.example.json` (clean-install check). No code change.

## [0.5.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.5.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.5.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

## [0.5.0] - 2026-11-26
### Added
- Read-only "IH · Groceries" page in the Home Assistant sidebar (ingress, port 8802, admin only): mode (test mode or live), counts (library items, receipts, price changes), latest receipts, price changes, due-again list and an item library search. GET only: no buttons that write, nothing can add to or tick the shopping list. Served by a threaded server that answers only the Supervisor ingress gateway. The API on 8801 is unchanged.

## [0.4.0] - 2026-11-13
### Added
- Publishes `sensor.lifestyle_spend`, `sensor.lifestyle_due_soon` and `sensor.lifestyle_price_rises` to Home Assistant (needs `homeassistant_api`): at start, after every stored receipt or alias, and every hour. Dashboards read the sensors live, so no page is rebuilt after a receipt.

## [0.3.1] - 2026-11-13
### Fixed
- Price changes now compare the LIST (shelf) price, not the price after offers, so a 2-for-1 week is no longer reported as a price rise. The after-offer change is shown separately as `net_pct`.

## [0.3.0] - 2026-11-13
### Added
- Dockerfile, run.sh and image name so the add-on builds (0.2.0 had none).
- Receipts API on port 8801 (add-ons only, not published): `POST /receipts` and `POST /alias` (Bearer `api_token`; no token set = refused), read-only `GET /stats/due|prices|weeks|week_diff`, `GET /healthz`. Mode `dry` validates only and writes nothing; mode `live` stores. Payment details are refused. 13 tests.

## [0.2.0] - 2026-11-13
### Added
- Receipts ledger (slice 2): SQLite tables for whole receipts (every line, line discounts, cancelled lines kept), till-name aliases, pence-based money, duplicate and balance checks, payment details refused (`app/ledger.py`).
- Questions it answers (`app/stats.py`): price changes per product, weekly totals and why a week cost more or less, products due again from their buying gaps.
- Bundled `ihlib` (database helper). Still test mode: no API, no readers, not installed.

## [0.1.0] - 2026-11-10
### Added
- First slice (test mode): item library seeded from staples.json and aisles.json, with proposed shelf days. No live readers.

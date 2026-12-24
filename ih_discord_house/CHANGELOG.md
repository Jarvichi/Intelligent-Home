# Changelog

## [0.2.24] - 2026-12-24
- `got ...` typed in the house channel now ticks the open item by its id, as the shopping channel does. Ticking by name could pick an already-ticked item of the same name, leaving the open one on the list while the reply said "Ticked".

## [0.2.23] - 2026-12-16
- `where is <name>`: the names are no longer built into the code. New option `where_names` (comma-separated); if empty, the names in the `presence` option are used. Set one of them live to keep the command working. Test and changelog wording now use placeholder names. (task #629)

## [0.2.22] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.2.21] - 2026-12-07
- Status page: the Check button moved into a burger menu (top right, no shadow) as "Check again". Same shared page as the other add-ons; no other change. (task #505)

## [0.2.20] - 2026-12-04
- New command `system status` (also `health`): asks the IH Orchestrator /health/summary and posts its plain-words lines. Replaces the host helper system_status.py. Off by default: new options `health_url` and `health_token`; empty means the command is not offered. Any failure posts one UNKNOWN line.

## [0.2.19] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.18] - 2026-11-30
- New command `where is <name>` (the names in the options) and `who is where`: asks the ih_where add-on (GET /where) and posts its answer. Everyone may ask about everyone. If ih_where cannot be reached it says so. New options `where_url`, `where_token`.

## [0.2.17] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.2.16] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.15] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.14] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.2.13] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.2.12] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window (it used to open inside the page frame, and only from a footer link at the very bottom). The footer link also opens in the whole window.

## [0.2.11] - 2026-11-05

### Changed
- Ingress status page: the shared page can now show rows without a score and bars without used/cap (for other add-ons' Today cards). No change to this add-on's own page.

## [0.2.10] - 2026-11-05

### Changed
- Ingress status page v2: one status line with a Check button, a plain "What it does" list, and a plain-language description.

## [0.2.9] - 2026-11-05

### Changed
- Ingress status page now uses the shared Games-style layout (page heading with service health, status and capabilities cards, collapsible About).

## [0.2.8] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.

## [0.2.7] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs.

## [0.2.6] - 2026-11-03

### Added
- metadata-only trace spans per command (shared ihlib.trace); off without an ingest token.

## [0.2.4] - 2026-10-31

### Changed
- Prebuilt image, no code change.

## [0.2.3] - 2026-10-30

### Fixed
- Shared shopping feature copy: list ticks complete the open item by its id, never by name (a ticked twin with the same name swallowed ticks).

## [0.2.2] - 2026-10-28

### Changed
- Uses the shared ihlib library for Home Assistant REST calls (via core.py). No change in behaviour.

## [0.2.1] - 2026-10-28

### Added
- House status commands as a module of the Discord transport. Shadow mode by default.

## 0.2.5
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.

# Changelog

## [0.3.0] - 2026-12-25
- Stored state is now in `/data/ih.db` (task channels, last cleanup, log of deleted channels). `state.json` and `cleanup_log.jsonl` are imported once and moved to `/data/trash` for 30 days. Daily snapshots in `/data/backup`.
- If the database cannot be used, or `state.json` cannot be read, no channel is created, moved or deleted, so a task never gets a second channel. `/status` shows it under `db`.

## [0.2.7] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.2.6] - 2026-12-07
- Status page: the Check button moved into a burger menu (top right, no shadow) as "Check again". Same shared page as the other add-ons; no other change. (task #505)

## [0.2.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.4] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.2.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.2.0] - 2026-11-12

### Added
- Push events (option `push_events`, default off): the module claims the key of every open task channel it created. When an allowed user posts there it records a wake-up event (a number, the channel key and the message id; never the text). A local consumer waits on `GET /events?after=N&wait=S` (long poll, bearer `events_token`) instead of asking Discord itself every few seconds. With the option off nothing changes: no extra claims, and `/events` answers 404. With the token empty or shorter than 16 characters every request is refused (401).
- `/status` shows `push_events` (on, token set, claimed channels, events seen).

## [0.1.12] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.1.11] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window (it used to open inside the page frame, and only from a footer link at the very bottom). The footer link also opens in the whole window.

## [0.1.10] - 2026-11-05

### Changed
- Ingress status page: new "Today" card (open and done task counts) from a new read-only `/api/today` that reads this add-on's own state file. Task names and goals are never read out.

## [0.1.9] - 2026-11-05

### Changed
- Ingress status page v2: one status line with a Check button, a plain "What it does" list, and a plain-language description.

## [0.1.8] - 2026-11-05

### Changed
- Ingress status page now uses the shared Games-style layout (page heading with service health, status and capabilities cards, collapsible About).

## [0.1.7] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.

## [0.1.6] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs.

## [0.1.5] - 2026-11-03

### Added
- metadata-only trace spans per command (shared ihlib.trace); off without an ingest token.

## [0.1.3] - 2026-10-31

### Changed
- Prebuilt image, no code change.

## [0.1.2] - 2026-10-28

### Added
- One private channel per task as a module of the Discord transport. Shadow mode by default.

## 0.1.4
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.

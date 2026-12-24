# Changelog

## [0.4.2] - 2026-12-24
- Files written while the database could not be used are now imported after every outage, not only the first. The same file names are used each time, and a later set was moved to trash without being imported. No schema change. Files already moved to trash by this are not restored automatically (they stay in `/data/trash` for 30 days).

## [0.4.1] - 2026-12-24
- Standard failure logging (task 674): failures in the push, tick, start, bus handler and doorbell now log the error type, the reason and the place, with secret option values removed (`ihlib/log.py` report/startup). Same startup line as the other add-ons. No other change.

## [0.4.0] - 2026-12-18
- Add the doorbell: the add-on can type ONE fixed line (counts and checked kind names, never message text) into the Claude tmux session over a socket in /share/agents. Same timing rules as the old host script. Off by default (`doorbell_live` false = logs `[DRY] doorbell would ring`); a `STOP` file next to the socket forces dry at once. Maps `share`; installs tmux.

## [0.3.8] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.3.7] - 2026-12-07
- Today rows: new Filters button with search and a State field, with a count (UI standard slice 3, task #504).

## [0.3.6] - 2026-12-07
- Status page: the Check button moved into a burger menu (top right, no shadow) as "Check again". Same shared page as the other add-ons; no other change. (task #505)

## [0.3.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.3.4] - 2026-11-28
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.3.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.3.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.3.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.3.0] - 2026-11-25

### Changed
- Storage moved from JSON files to the add-on's own SQLite database `/data/ih.db` (database storage plan, phase 3d; shared `ihlib/db.py`, same layout as the AI trust test 0.2.0). The queue (`queue/q-*.jsonl`) is now the table `queue_messages` and the consumer cursors (`cursors.json`) are the table `queue_cursors` (schema version 1).
- Old files are copied into the database and checked (rows compared) before they are moved to `/data/trash`, which is emptied after 30 days. A file that fails the check stays where it is and is reported in status.
- A nightly snapshot (from 04:00 local time, UTC when the container has no time zone data) goes to `/data/backup` (newest 3 kept), followed by a restore check logged with counts only.
- `/status` has a new `db` block (schema version, row counts, last snapshot, last restore check, trash size, import errors) and `db_degraded`. The ingress status page also shows `db` in `/api/status`. In `queue`, `segments` is now always 0, `bytes` is the database file size, `segments_dropped` counts rows removed by retention, and `rows` is new. All other API fields are unchanged.
- Message numbers (`seq`) now never repeat, even after retention removed every message.
- Tests added (`python3 -m unittest discover -s tests`).

### Safety
- If the database is damaged, newer than this add-on, or cannot be opened, the inbox keeps working on plain files in `/data/degraded/` and status says so loudly (`/healthz` stays 200: a restart would not help). The database is never recreated by itself. See DOCS.md to restore.
- Events (`POST /events`), `/digest`, long poll and the `kind` filter from 0.2.0 work unchanged on the database (kind, source and ref are columns of `queue_messages`).

## [0.2.0] - 2026-11-12

### Added
- Events: `POST /events` (token) stores an event from a local service (for example a hand-over, a reaction or a direct message) in the same queue as the Discord messages. Fields: `kind`, `source`, optional `ref` and `text`. The same `kind` and `ref` twice is stored once.
- `GET /digest?consumer=<name>`: the number of new records per kind for a consumer, without any message text.
- Long poll: `wait=<seconds>` (up to 25) on `GET /queue` and `GET /digest` holds the request open until a record arrives. A small doorbell process can then tell a reader at once, with one notice for many records, and nothing has to poll or be re-armed.
- `kind=<kind>` filter on `GET /queue`. Discord messages have the kind `message`.
- `/status` counts `events` and `event_duplicates`.

### Why
- The reader used to be woken by several background watchers, one per source, that had to be started again after every restart. A missed start meant missed messages, and each wake-up cost a full read of the reader's context. One durable queue plus one notice fixes both.

### Unchanged
- No new options. Without `api_token` the API still refuses everything. Event text is never written to the log or to `/status`.

## [0.1.11] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.1.10] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window (it used to open inside the page frame, and only from a footer link at the very bottom). The footer link also opens in the whole window.

## [0.1.9] - 2026-11-05

### Changed
- Ingress status page: the shared page can now show rows without a score and bars without used/cap (for other add-ons' Today cards). No change to this add-on's own page.

## [0.1.8] - 2026-11-05

### Changed
- Ingress status page v2: one status line with a Check button, a plain "What it does" list, and a plain-language description.

## [0.1.7] - 2026-11-05

### Changed
- Ingress status page now uses the shared Games-style layout (page heading with service health, status and capabilities cards, collapsible About).

## [0.1.6] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.

## [0.1.5] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs.

## [0.1.4] - 2026-11-03

### Added
- metadata-only trace spans (shared ihlib.trace); off without an ingest token.

## [0.1.2] - 2026-10-31

### Changed
- Prebuilt image, no code change.

## [0.1.1] - 2026-10-28

### Added
- Durable message inbox for chosen channels as a module of the Discord transport. Shadow mode by default.

## 0.1.3
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.

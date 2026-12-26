# Changelog

## [0.5.0] - 2026-12-26
- New optional `broker_url` and `broker_key`: ask the Orchestrator broker for the Jobs register key and the AI Layer token and address first (secret names `jobs_register_key`, `ai_layer_api_token`). The broker value is used only when it matches your option, or your option is empty; otherwise your option stays. The log says `broker`, `option` or `differs`, never a value. Empty broker options = no change. (task #624)

## [0.4.8] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.4.7] - 2026-12-07
- Status page: the Check button moved into a burger menu (top right, no shadow) as "Check again". Same shared page as the other add-ons; no other change. (task #505)

## [0.4.6] - 2026-12-03
- New `GET /export` (bearer register_key, read-only): every stored month and the state as JSON files, for the copy into the ih_jobs `trust` plugin (task #359). Nothing is changed or removed here.

## [0.4.4] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.4.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.4.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.4.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.4.0] - 2026-11-20

### Added
- A signed `POST /run` with `{"job":"trust","force":true}` (same signature as the parent link) runs the test now, ignoring "day 1 only" and "already done this month".

## [0.3.3] - 2026-11-20

### Fixed
- `GET /scores` failed with an error (missing import of `scores`). A test now calls the route over a real socket.

## [0.3.2] - 2026-11-20

### Fixed
- `GET /scores` returned 404: the route was written in 0.3.0 but never switched on at start-up.

## [0.3.1] - 2026-11-20

### Fixed
- The add-on reported itself as 0.2.0 (VERSION and manifest not bumped in 0.3.0).

## [0.3.0] - 2026-11-19

### Added
- `GET /scores` (bearer `register_key`, empty key = refused): the newest monthly result as one row per AI (label, test mark, scored/unscored counts, made-things-up flag) plus month, date and dry flag. Fixed fields only: no questions, answers or notes. Read by the AI layer's new "AI scores" card. Data stays in this add-on's own database.

## [0.2.0] - 2026-11-12

### Changed
- Storage moved from JSON files to the add-on's own SQLite database `/data/ih.db` (pilot of the database storage plan, shared `ihlib/db.py`). `trust_state.json` is now a key-value row and each `trust_runs/<month>.json` is a row of the table `trust_runs` (schema version 1).
- Old JSON files are copied into the database and checked (row counts compared) before they are moved to `/data/trash`, which is emptied after 30 days. A file that fails the check stays where it is and is reported in status.
- A nightly snapshot (from 04:00 local time) goes to `/data/backup` (newest 3 kept), followed by a restore check logged with counts only.
- `/status` has a new `db` block (schema version, row counts, last snapshot, last restore check, trash size, import errors) and `db_degraded`. The ingress status page also shows `db` in `/api/status`.

### Safety
- If the database is damaged, newer than this add-on, or cannot be opened, the job keeps running in degraded mode on plain files in `/data/degraded/` and status says so loudly. The database is never recreated by itself. See DOCS.md to restore.

## [0.1.13] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.1.12] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window (it used to open inside the page frame, and only from a footer link at the very bottom). The footer link also opens in the whole window.

## [0.1.11] - 2026-11-05

### Fixed
- The test asked all 8 questions to whichever AI the layer picked (Groq), so only one AI was scored. It now asks every ready chat AI the same 8 questions, one AI at a time, forcing each by its model name.

### Added
- Options `providers` (list to test) and `exclude` (default `openai`). The ready AIs are read from the layer at run time.
- A question answered by a different AI than the one asked is marked `misrouted` and not scored.
- Run files use `results[ai][question]` (`format` 2). Old files are still read by the score summary and the Today card.
- The review to-do lists each AI's score.

## [0.1.10] - 2026-11-05

### Changed
- Ingress status page: new "Last test" card (score per AI, date of the last test, next test date, test-mode note) from a new read-only `/api/today` that reads this add-on's own monthly results. Question and answer text is never read out.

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
- Ingress panel (sidebar page) showing this add-on's status.

## [0.1.4] - 2026-10-31

### Changed
- Prebuilt image, no code change.

## [0.1.3] - 2026-10-28

### Changed
- Updated copy of the shared ihlib library (websocket ping fix). No change in behaviour for this add-on.

## [0.1.2] - 2026-10-28

### Changed

- Uses the shared ihlib library for Home Assistant calls and log masking. No change in behaviour.

## [0.1.1] - 2026-10-28

### Added
- Monthly scored test of the outside AIs through the AI layer. Dry-run by default.

## 0.1.5
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.

## [0.4.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

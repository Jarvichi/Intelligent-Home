# Changelog

## [0.20.0] - 2026-12-27
- New optional `broker_url` and `broker_key` options: the IH Tasks token and address are asked from the Orchestrator broker first (secret name `ih_tasks_api_token`). The broker token is used only when it matches `tasks_api_token`, or that option is empty. Otherwise, and when the broker is off or gives no answer, the options are used as before. The log says only `broker`, `option` or `differs`. The add-on's own `api_token` does not change.

## [0.19.4] - 2026-12-24
- The page's "stop after the current items" button now works. `POST /runs/stop` refused the `graceful` field with 400, so the run kept feeding new tasks.
- A claim that ends a finishing (or finished) run and cancels the last queued jobs now answers "queue empty" instead of failing with 500.

## [0.19.3] - 2026-12-22
- Standard failure logging (`ihlib/log.py` report/startup): failures in the request handler, the ticker, the workers sensor, the run log and the feeder now log the error type, the reason and the place (secrets removed, repeats counted) instead of only the error type. The first log line uses the standard startup format. The version shown in the log was stale (0.18.0) and is now correct.

## [0.19.2] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.19.1] - 2026-12-11
- Refreshed the shared component copy: the filter panel reset button is now a fixed-width button, so the bar no longer jumps when a filter is set.

## [0.19.0] - 2026-12-11
- Work page rebuilt on the shared IH components (task #647, Andrew's review of 11 Dec). One status card, "Right now", says what is running or, if nothing is, when the next job is picked up in plain words. A segmented control (Now / Today / History) replaces the separate Working now, Running, Today and Runs cards. Now holds Run now and the night and day run settings; Today holds the allowance table and the day plan; History holds the run and gate log. The day plan and log pages and their links are gone (they are views of this page). Filters and tables use the shared filter panel and sortable table (cards on a phone). The mode chip shows only in test mode. Stop run now asks for confirmation. No API change.

## [0.18.0] - 2026-12-09
- Run and gate log (task #598): a permanent record in ih.db (migration 2, new tables `work_runs` and `work_gate_log`; old data untouched). Each run keeps its kind, start and end, band, pace target, dry or live, session %, week % and pace at start and end, items picked and finished, why it ended, and whether the end-of-week sprint stop applied. The gate writes one line each time its decision changes (not every 30 s), with band, pace, session %, week % and the reason. When the end-of-week sprint is active and no run is on because the day or night run switch is off, it writes "sprint active but no run: day-run switch off" (21:00-23:00 on 7 Dec was lost this way). Each item the worker picks and finishes is logged with its task number and result. Only numbers and short reasons are stored: no titles, no instructions. Lines older than 90 days are removed by the nightly maintenance. New read-only page `log.html` (link on the main page) with runs and decisions tables, filter selects and a click-a-run view; new `GET /log` API.

## [0.17.3] - 2026-12-07
- Today rows: new Filters button with search and a State field, with a count (UI standard slice 3, task #504).

## [0.17.2] - 2026-12-07
- Removed the daily caps on "Work this now" items (10 per 24 h) and handoffs (30 per 24 h) (task #570, Andrew 7 Dec 2026: "if I need to work something now there should be no cap"). A capped item at the front had held the whole queue, so the night run of 6-7 Dec did nothing. Session and week stops still apply. There is no hidden setting left.

## [0.17.1] - 2026-12-04
- New Claude workers sensor (`workers_sensor`: off | dry | live, default off): publishes `workers_entity` (twin `sensor.claude_workers_ih`; the real id is `sensor.claude_workers`) every 30 s with the number of active workers as state and the 'Working now' lines (`md`) and `rows` as attributes. Port of the host script workers_sensor.py (task #476).
- New job notes for the Agents dashboard: `POST /jobnotes {id, note?, flagged?, closed?}` and `GET /jobnotes/<job id>` keep Andrew's note, flag and closed state per outside-AI job in /data/jobnotes.json. Port of the host script job_note.py. Not ported: the job detail text (prompt, response), which needs the mailbox log that an add-on cannot read.

## [0.17.0] - 2026-12-03
- Today day plan page (task #406): `dayplan.html` with `GET api/dayplan` (admin ingress only, read only). Rows: automations with a time trigger (config and last run read through the Home Assistant API, no config-folder access), IH tasks due today or overdue, last night's worker result, and the daily backup (HA backup sensors). Same filters as the HA Agents view (status, for, type), sort, tick marks, and rows that expand on a phone. The HA view is unchanged. A link on the main page opens it.

## [0.16.0] - 2026-12-03
- Shared tab bar (Tasks, Work, Runner, Jobs, Usage) under the top bar: each tab links to that add-on's own page, so one IH Tasks experience across five add-ons (task #456). Data, logins and old endpoints are unchanged. The sidebar title is now "IH · Work" (it was "IH · Tasks", the same as the Tasks add-on).

## [0.15.2] - 2026-12-01
- Each run switch is the on/off for its own band (Andrew, 1 Dec 2026): day run off = no pace-gated pickup, backlog feed or end-of-week sprint in the day band; night run off = none at night. Before, both had to be off. The next-pickup line says which run is off and, if the other one is on, when its band opens. Handoffs, Work this now and Now runs are unchanged.

## [0.15.1] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.15.0] - 2026-12-01
- The day and night run switches are the worker's on/off (Andrew, 1 Dec 2026). With both off and no run active, nothing new starts on its own: no pace-gated pickup, no backlog feed, no end-of-week sprint. The gate line, worker state and next pickup say "worker off". Assistant handoffs and "Work this now" still go through (someone is waiting), with their usual limits. A manual Now run works as before. STOP still stops everything.

## [0.14.0] - 2026-11-30
- Next pickup (task #209): `gate.next_pickup` steps the clock forward (pace falls 0.6 points an hour, day/night start level per moment, end-of-week sprint) and gives the earliest time an item should start, assuming no more usage. Shown on `GET /status` as `next_pickup`, as a line on the page, and for the Agents dash. The 5-hour session is not predicted.

## [0.13.0] - 2026-11-29
- Run-now items (task #379): a `todo`/`other` item whose ref starts with `runnow-` is claimed first and skips the pace pause like an urgent handoff. STOP, the 5-hour session limit, the week limit and a cap of 10 per 24 hours (counted apart from handoffs) still apply; the status shows why it waits.

## [0.12.4] - 2026-11-28
- Restyle to the shared shadcn look: sync shared UI, trim local CSS overrides to the shared radius and border tokens.

## [0.12.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.12.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.12.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.12.0] - 2026-11-27

### Added
- Working now card: optional `progress` text in `POST /workers/status` (for example `planned 3 of 12`), shown on the card. Kept while the stage stays the same, cleared on a stage change.
- Per-stage stall limits: `planning` is stalled after 15 minutes (a request to a slow AI can take up to 10), other stages after 5 minutes. `GET /workers` returns `stall_s` for each worker.

## [0.11.0] - 2026-11-25

### Changed
- Storage moved from JSON files to the add-on's own SQLite database `/data/ih.db` (database storage plan, phase 3c, shared `ihlib/db.py`; same method as the pilot AI Trust Test 0.2.0). Jobs are rows of the table `work_items` (indexes on status and kind + ref), claim times and fed to-do ids are tables (`work_claims`, `work_fed`), and the gate state and the page snapshot are key-value rows. The API, its answers, the leases and the pace gate are unchanged.
- Old files (`items/*.json`, `seq.counter`, `state.json`) are copied into the database and checked (rows compared) before they are moved to `/data/trash`, which is emptied after 30 days. A file that fails the check stays where it is and is listed in `corrupt_files` (`/list` and `/status`).
- A nightly snapshot (from 04:00 local time) goes to `/data/backup` (newest 3 kept), followed by a restore check logged with counts only.
- `/status` has a new `db` block (schema version, row counts, last snapshot, last restore check, trash size, import errors) and `db_degraded`. The page reads the database read-only.

### Safety
- If the database is damaged, newer than this add-on, or cannot be opened, the queue keeps working on plain files in `/data/degraded/` (the old file store) and status says so loudly. The database is never recreated by itself. See DOCS.md to restore; files in `/data/degraded/` are imported again after the restore.
- A database error while the file is open (disk full, locked) returns an error for that call and is shown in status. It is never written to files, so the queue cannot split in two.
- Rebuilt on top of 0.10.2: the database also stores `priority` and the `waiting` status (with `waiting_kind`), claims go high, normal, low, then oldest first, and `wait`/`requeue` work in both the database and the degraded file store.

## [0.10.2] - 2026-11-24

### Added
- **End-of-week sprint.** In the last 8 hours before the weekly reset (worked out from pace and week used), the pace bands are ignored and the queue keeps working until the week is at 99.5%. Whatever is left at the reset is lost, so near 100% it aims to use 100%. The 5-hour session limit and the STOP switch still apply. The weekly stop is 99.5% in the sprint and 98% otherwise (also for scheduled runs and handoff items).

## [0.10.1] - 2026-11-24

### Changed
- The weekly stop is 98% (was 90%). Under pace, a week at 90% or more only happens in the last ~17 hours before the weekly reset, so the old 90% stop kept the queue paused while pace was -3 and wasted the last ~6% of the week (24 Nov 2026: reset at 94% used). The pace gate and the 5-hour session limit still apply.

## [0.10.0] - 2026-11-21

### Changed
- Tasks now come only from the IH Tasks API (stage Approved), not from a Home Assistant to-do list. Options `todo_entity` removed; `tasks_api_url` and `tasks_api_token` added.
- Stage moves: claimed -> Implementing, completed -> Verifying (with the result), failed or stopped -> Planning (with the reason). Moves are best effort and never block the queue.
- IH Tasks unreachable or not configured: nothing is handed out, a warning shows in the status (`tasks_warning`), no fallback.

## [0.9.1] - 2026-11-18

### Changed
- The side bar entry is now called "IH · Tasks" (was "IH · Work"); same page, same icon, still admin only.

## [0.9.0] - 2026-11-17

### Added
- "Stop after current items" on the Runs card: `POST /runs/stop {graceful: true}` feeds nothing new, cancels jobs that have not started, and ends the run (reason "stopped by the user (after the current items)") once the started ones are done. Run state shows `finishing`. Plain Stop is unchanged.
- The Runs card says why the Stop buttons are greyed (no run active, and how the last run ended).

## [0.8.0] - 2026-11-17

### Added
- Priority on a job: `priority` (`high`, `normal` default, `low`) on `POST /enqueue`. A claim hands out high first, then normal, then low; first in, first out inside one priority. Handoffs still jump the line. Jobs without a priority count as normal. The status `next` and the Today view follow the same order.

## [0.7.0] - 2026-11-14

### Added
- New item status `waiting` with a `waiting_kind` (`needs_ok`, `needs_you`, `progress`, `cannot`). `POST /wait {id, consumer, kind, summary?}` ends a held item without calling it done; `POST /requeue {id}` puts a waiting item back at the end of the line. Only `/complete` makes an item Done, so Done means the work was finished. Status counts include `waiting`.

## [0.6.1] - 2026-11-13

### Changed
- A to-do whose description has an open `[replan]` marker (a reviewer graded the outside-AI plan wrong) no longer counts as having a plan. The run instruction then says REPLAN: run the already-done check, otherwise write a corrected plan note and replace the `[replan]` line with `PLAN (Claude, replanned): <path>`. Items with no plan at all keep the NO PLAN YET text. The `[replan]` marker does not match the feeder's `[plan...]` skip tag.

## [0.6.0] - 2026-11-13

### Added
- New run phase REVIEW between PLAN and BLOCK: the run queues one `review_batch` job (ref `review-<run id>-<n>`) and waits for it, at most 60 minutes (cancelled if it never started; a failed job never stops the run). The host runner has Claude check the oldest unreviewed outside-AI answers and records good or wrong; unsure ones stay on the owner's list with a note. The job does not count as a to-do item.
- New run setting `review_batch_size` (0 to 30, default 10, 0 = skip), per run (night, day, Run now): Runs card field "Answers to check per run (0 = skip)", options `night_run_review_batch_size` and `day_run_review_batch_size`, `POST /runs/settings`, optional field in `POST /runs/start`.
- New job kind `review_batch`. Test mode only logs `[DRY] would queue the review job`.

## [0.5.3] - 2026-11-13

### Added
- The feeder skips a to-do with an open `[needs-you #N]` marker (a job only the owner can do or decide). A matching `[done-you #N]` marker clears it.

## [0.5.2] - 2026-11-13

### Added
- A to-do fed to Claude with no plan marker (PLAN, AI job or BUILT) now tells Claude to write the plan first: the outside AIs may have skipped it, refused it or run out of quota. Private items are planned there too, never sent out.

## [0.5.1] - 2026-11-13

### Fixed
- Runs only fed items whose title started with an allowed prefix (IH:, Check:, Review:) or carried a tag, so on a real list almost nothing was eligible and a run ended at once with "backlog empty". A run now feeds any open to-do item except the skip tags (waiting, needs OK, plan, no-overnight) and items fed in the last 7 days, as the 1am worker did. The prefixes still limit the always-on feeder.

## [0.5.0] - 2026-11-13

### Added
- Runs work in phases. DRAIN: while the queue holds queued or running jobs the run feeds nothing; the runner consumes them first. PLAN: once the queue is empty the run queues one `plan_todos` job (free outside AIs write plans for to-dos that lack one; no Claude call) and waits for it, at most 60 minutes. BLOCK: the run queues a block of open to-dos at once, waits until the runner has consumed the block, then starts again with DRAIN. A block that is smaller than asked means the backlog is empty and the run ends after it.
- New run setting `block_size` (1 to 20, default 5): in the Runs card for the night run, the day run and Run now; options `night_run_block_size` and `day_run_block_size`; `POST /runs/settings` and optional `block_size` in `POST /runs/start`.
- The run status and the Runs card show the phase and the block progress, for example "block 2: 3 of 5 done".
- New job kind `plan_todos` (handled by the host runner with the free planner, never by Claude).

### Changed
- "Max to-dos" still counts to-dos fed in total; the last block is cut to the remaining count. Only the to-dos a run fed count as its items (not the planning job and not other jobs).
- When a run ends for any reason, the queued jobs it fed itself (block items not yet started, a waiting plan job) are cancelled by id. Started jobs finish. Other jobs are never touched.
- The pace gate is unchanged: new claims only while pace is under the run's target; a block part done when the target is reached ends the run.
- Test mode (`mode: dry`) logs per phase (`would queue the planning job`, `would feed: ...`, `block N: n to-do(s) would be fed`), queues nothing and does not wait for existing jobs.

## [0.4.0] - 2026-11-13

### Added
- Working now. A card at the top of the page shows each Claude worker that is running: task title, worker, stage (Starting, Assessing, Planning, Implementing, Reporting), a short detail, how long it has run, and a Stalled flag when it has sent no update for 5 minutes. It refreshes every 5 seconds.
- API: `POST /workers/status {worker, stage, title?, ref?, started_at?, detail?, updated_at?}` and `GET /workers` (token). The runner sends a message when its stage or detail changes (at most one every 5 seconds) and a final `idle`, which removes the entry. Entries with no update for 30 minutes are dropped. The add-on keeps the list in memory and a short copy in `/data/workers.json`.

### Unchanged
- The queue, leases, the pace gate and runs.

## [0.3.1] - 2026-11-13

### Changed
- Runs card: pace target is a spinner from -10 to 10 (step 0.5, also enforced by the add-on and its options); the item count is labelled "Max to-dos per run" with a checkbox "No limit" that says what it means.

## [0.3.0] - 2026-11-13

### Added
- Runs. A night run and a day run, each with on/off, start time, stop-by time, pace target and a number of items (or unlimited), set on the page and kept in `/data/run_settings.json` (add-on options `night_run_*` and `day_run_*` give the defaults; night on at 01:00, day off). A Run now button with its own pace target and number of items, a status line and a Stop button. One run at a time.
- While a run is active the backlog feeder queues the next open to-do item (same rules as before) and the gate follows the run's pace target instead of the day and night levels. A run ends at the item count, the pace target (once it has started something; a manual run ends at once if pace is already at or above target), the stop-by time, the 5-hour session or week limit, the STOP switch, an empty backlog, or the Stop button.
- API: `GET /runs`, `POST /runs/settings`, `POST /runs/start`, `POST /runs/stop` (token). The page reaches them through the ingress server, which keeps the token on the server.
- In test mode a run only logs `[DRY] would feed: ...` and counts those as started.

### Unchanged
- Urgent handoffs, leases, the always-on `feed_backlog` option and the day/night gate when no run is active.

## [0.2.2] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.2.1] - 2026-11-09

### Changed
- Rephrase a changelog sentence to remove a private name caught by the publication privacy scan.

## [0.2.0] - 2026-11-08

### Added
- Urgent handoffs. An item of kind `other` whose ref starts with `handoff-` (a request an assistant passed on while a person waits) is claimed first, even ahead of older items, and it skips the pace pause. The STOP switch, the 5-hour session limit (85%), the week limit (90%) and a cap of 30 such claims in 24 hours still apply. Ordinary items are unchanged. The gate override is still not available over the API.

## [0.1.1] - 2026-11-08

### Changed
- Removed the "at most 3 jobs an hour" cap (the queue needs a pace cap, not an item cap). The pace levels, the 5-hour session limit, the week limit and the STOP switch are now the only limits.

## [0.1.0] - 2026-11-05

### Added
- First version. Queue store (one file per item, first in first out) with leases: a helper claims the next job, renews with a heartbeat, and must report it done or failed. A lease that runs out puts the job back; after 3 expired leases it is failed.
- Pace gate as a pure module with a day level (start below -5, stop at -4) and a night level (start below -1, stop at 0), hysteresis, 5-hour session under 85%, week under 90%, one at a time, at most 3 an hour, STOP switch. All levels and the night hours are options.
- Token-protected API: enqueue, list, item, claim, heartbeat, complete, fail, cancel, retry, status, healthz. No way for a caller to bypass the gate.
- Page (ingress) with the shared status layout, a back bar and a Today card (running, next 5 waiting, done and failed today, and why it waits).
- Optional backlog feeder from the Claude to-do list (`feed_backlog`, off by default).
- Starts in test mode (`mode: dry`): the line is kept, nothing is handed out, and the log says what it would do.

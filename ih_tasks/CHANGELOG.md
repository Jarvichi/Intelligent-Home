# Changelog

## [0.22.0] - 2026-12-28
- New option `owner_name`: how the history and the task drill-down name the owner. Empty (default) = "the owner" / "Owner". No name is built into the add-on any more. Set it to keep your name in new history lines.
- Comments and test fixtures use placeholder names and ids.

## [0.21.1] - 2026-12-25
- Clara's daily limit for raising tasks is 7 (was 3). Plan approval is unchanged.

## [0.21.0] - 2026-12-25
- Limited access for one assistant (task #762): new option `clara_token` (empty = off). With it Clara can only raise a task (3 a day, always recorded as raised by `clara`), list and read the tasks she raised, comment on them, and put a reminder on one that is still in To do. It cannot approve, answer, reject, move, edit, close, merge, relate or import, and other tasks look as if they do not exist.

## [0.20.0] - 2026-12-24
- Bulk verify (task #752). New "Bulk verify" button in the board tools menu: tick boxes appear on Verifying cards only, "Select all in Verifying" ticks them all, and one confirm tap marks the ticked tasks done, one at a time, through the same `POST /tasks/<n>/move {to: done}` as the single "I have checked it: done" button. A task that cannot move is listed and the rest still finish. Page only: no server or rule change. Merge and Bulk verify cannot be on at once.

## [0.19.0] - 2026-12-24
- New read endpoint `GET /dayplan` (API token or owner token; also on the ingress page as `/api/dayplan`): returns `{count, jobs_today, rows, built}`, the same rows the day plan sensor publishes (task #750, part 2 of #733). Readers such as the tech dashboard and the day plan card can use it instead of `sensor.claude_day_plan`. Read only; the sensor option `dayplan` is unchanged and still works. Each request builds the plan fresh (automation configs stay cached for an hour). New `jobs_today` field (= row count) also added to the built plan.

## [0.18.1] - 2026-12-20
- Standard failure logging (`ihlib.log`, task #674): failed requests, server stops, the day plan, agents dash, mirror, reminder pass, daily snapshot and backup-status save now log one line with the error type, the reason and the place (secret option values scrubbed), instead of the type alone. The boot line uses the standard startup format. No behaviour change.

## [0.18.0] - 2026-12-16
- Broker pilot (task #621, 1 of 5). The reminder pass now asks the Orchestrator broker first for the Claude-inbox token (secret `ih_tasks_inbox_token`) and address (add-on `ih_orchestration_inbox`). If the broker is not set up, off, down, or gives no answer, the old options `inbox_url` and `inbox_token` are used exactly as before. New optional options `broker_url` and `broker_key` (empty = broker not used). One log line per source, never the value: `inbox token: broker` or `inbox token: option (broker: <reason>)`. The old options stay for now; they are removed in a later version after a clean day.
- New `app/brokerlookup.py` and a copy of `ihlib/broker.py` in `app/ihlib/`. `api_token` and `owner_token` stay in options.

## [0.17.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.17.0] - 2026-12-11
- Interactive plan review (task #567). Every plan a worker writes is now kept as a numbered version (migration 25, table `plan_versions`); owner comments on plan sections are kept too (migration 26, table `plan_comments`). Old data is unchanged; a plan written before this version shows as version 1.
- New `POST /tasks/<n>/revise {comments: [{section, text}], note?}` (owner only, Planning only). It keeps the comments against the current version and records ONE `rejected` event whose text lists them as "Section: comment", so the worker's replan reads them through the existing rejection path. `reject` is unchanged.
- New `GET /tasks/<n>/plan_versions` (all versions with their comments) and `GET /tasks/<n>/plan_versions?a=1&b=2` (line diff between two versions).
- Page: on a Planning task, "Review the plan section by section" shows the plan split at its `##` headings with a comment box per section (a draft until you press "Revise with these comments"), and a version picker with a highlighted diff against the newest version.

## [0.16.1] - 2026-12-10
- New task action `POST /tasks/<n>/approve {instruction}`: a worker can move a task from Planning to Approved ONLY with the owner's instruction (`{via: discord|terminal, message_id}`); without it, or for any other stage, it is refused. The history reads "Approved by Claude on the owner's instruction (discord message N)". Grants no other access (task #618).

## [0.16.0] - 2026-12-09
- New flag "Needs an interactive session" (task #538). A worker or the owner sets it, with a reason, on an open task a night worker cannot finish (a restart, hardware, a live change). The task keeps its stage; `waiting_on` becomes `interactive` (a question or a blocker still wins), so workers asking for `waiting=worker` no longer see it. `POST /tasks/<n>/interactive {on, reason}`; the owner or a worker may clear it; a move or close clears it. `GET /tasks?waiting=interactive` lists them. The Tasks page has a "A daytime session" filter, a flag on the card and a button on the detail page. Database migration 24 adds the column `interactive` (default 0).

## [0.15.4] - 2026-12-07
- `GET /tasks?limit=N` now works and returns the NEWEST N tasks (still in number order); before, the parameter was ignored and a limit in code kept the oldest. A bad limit (not a whole number, or below 1) gives a 400 error (task #565).

## [0.15.3] - 2026-12-06
- A task parked behind another open task (blocked_by / depends_on) now has `waiting_on: "tasks"` and shows "Waiting for other tasks" on the board, the dashboard and the to-do mirror. It is no longer counted as needing your input, even if it still carries an old question (the question is kept). When the blocker is Done or Closed the task goes back to its normal state. `GET /tasks?waiting=tasks` works (task #564).

## [0.15.2] - 2026-12-06
- The board page no longer draws every Done and Closed task: they show the newest 100 each (with the real count and a "Show all" button). The open columns still show everything. `GET /board` returns `count` and `hidden` per column; `GET /board?all=1` returns them all. Searching, or picking Done or Closed in the stage filter, loads the rest by itself (task #565). The task list itself (`GET /tasks`) now has no cap at all; a caller can still pass a limit.

## [0.15.1] - 2026-12-06
- Fix: the task list was cut off at 500 (oldest first), so tasks #501 and up never showed on the page or in the API list. The cap is now 5000 (task #565).

## [0.15.0] - 2026-12-05
- `POST /tasks/<n>/answer` now accepts `instruction: {via: "discord"|"terminal", message_id}` from a worker token (task #543). Without it a worker is still refused. With it the open questions are answered, and the history shows "Answered by Claude on the owner's instruction (discord message N)" with the answer. A Discord instruction must carry the message id. The owner token and the page work as before; no other action opens up for workers.

## [0.14.0] - 2026-12-04
- New Agents dashboard sensor (`dash`: off | dry | live, default off): publishes `dash_entity` (twin `sensor.claude_todo_ih`; the real id is `sensor.claude_todo`) every `dash_minutes` (5) with the open tasks as table rows (`todo_rows`, same keys the dashboard reads, trimmed to stay under the 16 KB attribute limit). Port of the `todo` part of the host script claude_dash_data.py (task #476).
- New `GET /tasks/<n>/detail`: the drill-down text (summary, stage, plan, description, last 15 history lines) that the host script todo_detail.py gave the dashboard.

## [0.13.1] - 2026-12-03
- A task can now move back to any earlier stage (for example Implementing to Planning or To do, Verifying to Approved), always with a reason. The worker and the owner may do it; moving back out of Done is the owner's call only. Forward moves are unchanged.

## [0.13.0] - 2026-12-03
- New day plan sensor (`dayplan`: off | dry | live, default off): publishes `dayplan_entity` (twin `sensor.claude_day_plan_ih`) every `dayplan_minutes` (15) with today's timed automations (read through the HA REST API, no file access), the daily backup (HA websocket `backup/info`) and the tasks due today. Port of the host script day_plan.py. The 01:00 overnight-worker row is not carried over (no source an add-on can see).

## [0.12.0] - 2026-12-03
- Shared tab bar (Tasks, Work, Runner, Jobs, Usage) under the top bar: each tab links to that add-on's own page, so one IH Tasks experience across five add-ons (task #456). Data, logins and old endpoints are unchanged.

## [0.11.0] - 2026-12-02
- **Pull request field and a Verifying gate** (schema 23, new `pr`). A task has an optional `pr`: a GitHub pull request link (`https://github.com/<owner>/<repo>/pull/<n>`; anything else is refused; empty clears it). Existing tasks get an empty one.
- **No task can go to Verifying without a PR.** The move is refused (409) naming the rule, unless the task has a `pr` (stored, or sent with the move: `POST /tasks/<n>/move {to: "verifying", pr}`), or it is a parent whose child tasks that are not Closed all have a `pr` and are in Verifying or Done. A parent whose children are all Closed needs a PR of its own. Moves to Done and Closed are unchanged.
- A parent may now go to Verifying while its children are in Verifying (before, every child had to be Done or Closed); a parent still waits while a child is earlier than Verifying. Moving a parent to Done still needs every child Done or Closed.
- `POST /tasks/<n>/edit` accepts `pr` (owner or worker; also on finished tasks, which is how to add one to an existing task). Every task reply carries `pr`.
- Page: the PR shows as a link in the task summary, there is a Pull request box in Edit details, and a refused move shows the rule's message.
## [0.10.21] - 2026-12-02
- The "N need your input" pill now sits beside New task; tapping it opens the filters and shows the tasks waiting for me.

## [0.10.20] - 2026-12-02
- The tools burger moves to the top right of the page heading (hidden on a task page).

## [0.10.19] - 2026-12-02
- The Tools dropdown trigger is now the burger glyph (no "Tools" text).

## [0.10.18] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.10.17] - 2026-11-28
- Restyle to the shared shadcn look: sync shared UI, trim local CSS overrides to the shared radius and border tokens.

## 0.10.16
- Add five themes with shared colours and visual details.

## 0.10.15
- Apply the active Intelligent Home appearance across add-ons.

## 0.10.14
- Add a theme preview in Tools with four palettes and light/dark examples. It does not change the active theme.

## 0.10.13
- Update the shared Intelligent Home visual theme and components.

## 0.10.12
- Remove the redundant task board headings.

## 0.10.11
- Group Columns, Merge and Find duplicates in a Tools menu beside New task.

## 0.10.10
- Show the result, comments and history text as formatted Markdown using the same safe renderer as plans. Sync the shared UI components and tokens.

## 0.10.9
- Make the streamlined task board the standard view and remove the old layout and comparison switch.

## 0.10.8
- Compare a simplified task board with the current layout. The new board uses one task creation entry point, expandable filters and browser-saved column visibility.

## 0.10.7
- Make the redesigned task detail page the standard view and remove the comparison switch.

## 0.10.6
- Place Actions after Details and present available actions as tabs, showing one at a time.

## 0.10.5
- Render task plans as Markdown, including lists, headings, tables and code, in both task detail views.

## 0.10.4
- Place Details above the plan, with advanced details and task actions grouped inside it.

## 0.10.3
- Compare the current task detail page with a redesigned view: readable summary and plan, comments with an inline composer, grouped related work and actions, and collapsible activity.

## 0.10.2

- Show pending reminder delivery and persistent backup status. Use the actual reminder date in delayed notifications.

## 0.10.1
- Keep overdue reminder notifications in a durable queue until the inbox accepts them, even after the task reopens. Retry failed daily backups and run them independently of mirror and reminder failures.

## 0.10.0
- **Raised by** (schema 18-19). Every task has `raised_by`. The page fills it in from the signed-in Home Assistant user; the API uses the `raised_by` the caller sends, or the caller itself ("claude" for the worker and check token, "owner" for the owner token, "system" for the add-on). Existing tasks get their `created_by`. It is shown on the task page and on the board cards, and is read-only after creation. Nothing writes "Name/Date" lines into the description any more (old text stays as history).
- **Links at creation.** `POST /tasks` accepts `blocked_by`, `depends_on` and `relates_to` (lists of task numbers). Every task must exist, otherwise the whole create is refused; each link gets the same history lines as `/relate`.
- **New task panel = the task page's fields.** One field list (`model.TASK_FIELDS`, served on `/api/meta` as `fields`) now builds the New task panel and the edit form on the task page, and decides which fields `POST /tasks` and `POST /tasks/<n>/edit` accept. The panel has every creatable field: title, detail, due date, priority, labels, raised by (automatic), and linked tasks (search by number or title). The label box takes free text and lists the labels already in use as you type. A test fails when the panel, the page and the API disagree.
- **One Save button** on the task page replaces Save priority, Save labels and Save comment. It sends only what changed (title, detail, due date, priority, labels, and the comment text) and shows one saved/failed message. It stays disabled until something changes. The page can now also edit the title, detail and due date.
- **Work this now** (schema 20, new `run_now`). `POST /tasks/<n>/run_now {on?}`: the owner asks a worker to take this task next (To do, Approved, or a plan sent back for revision, with no open question); the page asks "tap again" first. It is recorded in the history. A worker may only clear the flag (`on: false`), which is what it does when the run starts; a move or a close also clears it. Every task summary has `run_now`. The worker side (taking such a task first, ignoring pace and caps) is separate and not in this version.
- Task actions may now contain an underscore (`run_now`).

## 0.9.0
- Page: a "Links to other tasks" card on every task (kind, other task number, title and stage; open it with a tap; two-tap Remove for blocked by / depends on / relates to; Add form with kind and task number; API errors such as a loop or a missing task show in the card). Links seen from the other end (Blocks, Needed by) are listed too and are removed from the task that owns them.
- Board cards show "Blocked by #n" (the lowest open blocker), and the Waiting-for filter has a new "Blocked by another task" option.
- Every task summary (`GET /tasks`, the board, and `GET /tasks/<n>`) now has `blocked` (true while a blocked-by / depends-on task is open) and `blocked_by` (that first open task's number, or null).

## 0.8.0
- Task links: a task can be **blocked by** another task, **depend on** another task, or **relate to** another task (new table, schema 16-17). `POST /tasks/<n>/relate {kind, task}` and `POST /tasks/<n>/unrelate {kind, task}`; owner, worker or check. `GET /tasks/<n>` now has `relations` (each with the other task's number, title, stage, and `waiting`) and `blocked` (true while a blocked-by / depends-on task is still open). The other task sees the inverse (`blocks`, `needed_by`); `relates_to` is the same both ways.
- Refused: linking a task to itself, a missing task, the same link twice, and a loop (A waits on B waits on A, also through other tasks). Both tasks get a history line.
- Merge moves the links of a merged task to the kept task (links between the two merged tasks are dropped).
- Links are information only: they do not stop a task from being moved or approved. The page does not show them yet (API only).

## 0.7.0
- Reminders (schema 15, new `remind_at`). `POST /tasks/<n>/remind {date, note?}` (owner or worker; the date must be after today) sets a reminder and closes the task with the reason "Reminder set". On that date (from `reminder_hour`, default 08:00) the task returns to To do with high priority, its history says so, and one `task_reminder` event goes to the Claude inbox (`inbox_url`, `inbox_token`) so Claude messages the owner. If the inbox cannot be reached the task waits and is retried every pass, and is reopened anyway one day late. `GET /reminders` lists the waiting ones. A plain close can never use "Reminder set". Reopening the task cancels the reminder.
- Page: a "Remind me later" card (date and note) on open tasks, and "Reminder on <date>" on a closed task and its card.

## 0.6.1
- Find duplicates, and the duplicate check when a task is created, ignore child tasks: the children of one parent share a title stem on purpose, so they were offered as duplicates of each other.

## 0.6.0
- Child tasks (schema 14, new `parent_id`). `POST /tasks/<n>/children {title, description?}` adds a child under an Approved or Implementing task (owner or worker). The child is created straight in Approved because it inherits the parent's approval, and takes the parent's priority, due date, labels and verify-by. A parent still in Approved moves to Implementing. One level only, at most 12 children.
- The parent cannot go to Verifying (or Done) while any child is open; Done and Closed both count as finished. While children are open the parent waits for them (`waiting_on: children`, a new value for the Waiting-for filter). When the last child finishes the parent gets a "children_finished" note.
- `GET /tasks/<n>` has `children` and `parent`; every task summary has `parent_id`, `children_open` and `children_total`. Tasks in a parent/child group cannot be merged.
- Page: a "Replan (back to Planning)" button (two taps) on Approved, Implementing and Verifying tasks. It moves the task back to Planning, flagged for the worker, with a standing reason (look at the current state of the house and code first, then write a new plan for what is still needed) plus whatever is in the comment box.
- Page: a "Part of" card on a child, a "Child tasks" card on the parent, "x of y child tasks done" on cards, and a Waiting-for option.

## 0.5.0
- Page: a "New task" button opens a panel (not a browser dialog) with Title, Detail, Due date and Priority. Save, Cancel and Esc; errors show in the panel. The quick title box stays. Labels will follow with the labels field.

## 0.4.0
- Labels: optional free-text labels on a task (new column, schema 12; existing tasks have none). Send `labels` (a list of words) on `POST /tasks` and `POST /tasks/<n>/edit`; every task and list reply carries `labels` as a list. A label is lowercase letters, digits and dashes, up to 24 characters, at most 8 per task; spaces are trimmed, repeats dropped. `GET /labels` lists the labels in use with counts. Merging keeps the labels of all the merged tasks (up to 8).
- Page: label chips on cards and on the task, an edit box with suggestions (comma-separated) and a Label filter on the board.

## 0.3.0
- Priority: every task has a priority, `high`, `normal` (the default) or `low` (new column, schema 11; existing tasks become normal). Set it with `priority` on `POST /tasks` and `POST /tasks/<n>/edit`; it is in every task and list reply. The page shows it on the task and has a "Save priority" control. Merging keeps the most urgent priority of the merged tasks.

## 0.2.0
- Merge: `POST /tasks/merge {keep, merge}` folds open tasks into one. The merged tasks' comments (marked "From #N:"), links and old ids move to the task that is kept, an open question set moves over when the kept task has none (otherwise it becomes a comment), the earliest due date wins, and each merged task is closed as a duplicate of the kept one. One database transaction; a line in both histories. Owner or worker, as for close.
- An approval is never lost in a merge: a task that is Approved or further on cannot be merged into a task in an earlier stage. The default task to keep is the one in the most advanced stage.
- Find duplicates: `GET /tasks/duplicates` groups open tasks whose titles nearly match. `POST /tasks/duplicates/dismiss {ids}` remembers "not duplicates" (new table, schema 10).
- Titles are compared without labels such as "Handoff:", "Handoff from <name>:", "OK:" and "Reopened:" (also for the duplicate check on create).
- Page: a Merge mode with a checkbox on every open card and a bar at the bottom of the screen (pick the task to keep, two taps to merge); a Find duplicates list with "Merge group" and "Not duplicates".

## 0.1.0
- First version. Tasks with one number and one stage: To do, Planning, Approved, Implementing, Verifying, Done, and Closed (needs a reason: won't do, duplicate of a task, already done, dropped).
- Who moves what is enforced: a worker writes the plan (To do to Planning) and does the work; only the owner approves a plan (one Approve step); a check result or the owner finishes Verifying; closing always needs a reason.
- "Needs input" is a flag, not a stage: at most one open question set per task (choice, multi, yes/no, text) with a plain line saying what happens after the answer. The answer carries on the same task. Comments are notes on the task.
- Duplicate check on create: a new task whose title nearly matches an open task is stored, linked and closed as a duplicate at once.
- Old identifiers (to-do uid, queue id, ask number) are kept per task and can be looked up.
- Own database (`/data/ih.db` through ihlib.db, daily snapshot), token API with two tokens (worker and owner), full history per task.
- Board page (ingress): one column per stage, Closed folded away, search + Stage + Waiting for + Clear, task page with plan, question form, Approve / Reject, close with a reason, history.
- Optional one-way mirror to a Home Assistant to-do list (`mirror: off | dry | live`, off by default).
- `tools/migrate.py`: maps the old tag-based to-do list and work queue to stages and writes a report. Dry by default.

# Changelog

## [0.9.1] - 2026-12-27
- No household names in the code, tests or changelog. Option `reply_shadow` is now free text: `off` (default) or a persona key. A value already set keeps working. A value that is not a plain key (lowercase letters, digits, `_`, `-`) counts as off.

## [0.9.0] - 2026-12-26
- The worker scripts now ship inside the add-on (`app/worker`), with their tests. New option `worker_code`: `host` (default, runs the scripts in the mapped folder as before) or `image` (runs the copy in the add-on). Nothing changes until you set `image`.
- With `image`, state, log and lock files stay in the mapped `work_queue` folder. The worker's standing rules are in `app/worker/rules.py`, and it calls other add-ons with `app/addon_call.py`.
- With `image`, tasks whose pull request merged still get a comment. A "merge this pull request?" question is only answered for you when the new option `merge_ack_message_id` holds the message id of your standing OK.
- The copy leaves out the old, unused to-do tag reporting.

## [0.8.3] - 2026-12-24
- A live pass now runs one job, like a dry pass. Before, the worker kept claiming queued jobs until the queue was empty, so the `stop` option, the `STOP` file, `mode: dry` and removing `LIVE` only took effect after that. With more jobs queued, the next one starts after `idle_check_s` (15 s by default).

## [0.8.2] - 2026-12-19
- Image now includes `openssh-client` (ssh, scp). The owner approved it for task 388 (read-only look at the Kindle's old scripts). It adds only the programs; no key or host is added by this change.

## [0.8.1] - 2026-12-16
- PR guard: every message now ends with a next step ("Next: ..."). "No PR" counts only the commits main does not already have (git cherry), and an already-merged branch says which command deletes it. Nothing is deleted automatically.

## [0.8.0] - 2026-12-16
- New option `reply_shadow` (off by default, or a persona key). Slice 1 of the reply job (task 659): silently writes the reply that persona's assistant would give, using Claude with NO tools, into a private work file in the add-on data folder. It never posts, never consumes the inbox and never logs message text; the host persona runner keeps answering. The health page shows counts only. Slices 2 onward (tools, cutover) are separate pull requests.

## [0.7.4] - 2026-12-13
- PR guard: a branch whose PR was closed by a person (same tip) is no longer reopened every hour (PRs 600, 602, 604, 605). It says so in the attention list instead. A branch whose only difference from main is changelog or version text counts as already merged.

## [0.7.3] - 2026-12-12
- PR guard: a branch whose content is already in main (different commit hashes, same changes) no longer gets a duplicate PR (#584, #587). Before opening a PR it skips the branch and reports "already merged: delete branch" when `git cherry` shows every commit applied, when there is no difference from main on the files it touches, or when a PR with the same title is already merged.

## [0.7.2] - 2026-12-12
- PR guard: a branch whose tip commit was merged in a PR under a different branch name is no longer reported as "commits but no PR" (the stale ih-jobs-battery-alert notice).

## [0.7.1] - 2026-12-11
- Refreshed the shared component copy: the filter panel reset button is now a fixed-width button, so the bar no longer jumps when a filter is set.

## [0.7.0] - 2026-12-11
- Work Runner page rebuilt on the shared IH components (task #647). The "Open Work page" text link is now a button; the mode chip shows only in dry mode; State and Last runs are a segmented control; Last runs is a sortable, filterable table; a branch waiting for a PR explains why nothing happened and what to change. No API change.

## [0.6.0] - 2026-12-09
- PR guard (owner decision 9 Dec 2026, after three finished games branches sat unpushed): once an hour the add-on checks the IH clone and its worktrees under `/share/ih-work`. A branch with commits and no PR is pushed and gets a PR; an open PR that conflicts with main gets main merged in when that is clean (else it is reported); uncommitted add-on edits are reported and never touched. It never pushes to main.
- New options `pr_guard` (off, dry, live; default dry: looks and reports only) and `github_token` (password; only passed in the environment of git/gh, never logged or stored). The result shows on the status page and in `/healthz` under `pr_guard`.

## [0.5.0] - 2026-12-05
- Supervisor access for the workers (owner decision 5 Dec 2026): `hassio_api: true`, `hassio_role: manager`. Add-on info, options and logs calls from a worker no longer return 403, so a task can check for itself whether a fix worked instead of asking again.

## [0.4.0] - 2026-12-04
- Workers can call other IH add-on APIs (and send email when the task says so) from inside the add-on: new `app/addon_call.py` asks the orchestrator broker for the target add-on's token and address, then makes the call. Same usage as the old local script. It prints the reply only, never a token (task #495).
- New options `module_key` (the broker key for `ih_work_runner`), `ingest_token` and `orchestrator_url`. `module_key` is read only by the wrapper, not passed to the worker's environment.
- Pushes `app/manifest.json` (declares `ih_email_token`, `ih_assistant_token`) to the orchestrator each cycle when `ingest_token` is set.
- No `hassio_api` needed: the broker hands out only the tokens the owner lists.

## [0.3.0] - 2026-12-03
- Shared tab bar (Tasks, Work, Runner, Jobs, Usage) under the top bar: each tab links to that add-on's own page, so one IH Tasks experience across five add-ons (task #456). Data, logins and old endpoints are unchanged.

## [0.2.4] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

## [0.2.0] - 2026-11-25

### Added
- Read-only status page in the sidebar (ingress, port 8099, threaded server, gateway only): mode, pause reasons, the job running now (title only, from the Work add-on), the last 20 runs from the worker log (task, mode, result, duration), the pace gate line, the worker lock age, problems and failures. Shows "Work add-on not reachable" instead of failing. No buttons that start or stop anything; a link to the Work page (STOP switch). Task #136.
- `app/ui/ui.json` for the IH UI standard. Port 8847 (/healthz, /status) unchanged. Options and install flags unchanged.

## [0.1.0] - 2026-11-19

### Added
- First version (task #87, stage 1: built, not installed). Supervises the existing worker loop inside an add-on: options to environment, STOP and LIVE switches, one worker at a time (the worker's own lock file), early wake when a job waits, health page on 8847.
- Image: Node, Claude Code CLI, git, GitHub CLI, Python. NOT build-tested.
- Worker scripts are read from the mapped work_queue folder, not copied into the image.

# Changelog

## [0.5.2] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.5.1] - 2026-12-28
- A failed media check now says why, in the log, the incident, the message and the task: the error (HTTP error or timeout), or the player state before and after when it did not react. Both the first try and the try after the reload are shown. Why: a task that only said "did not play" could not be diagnosed. No change to when a check passes or fails. Tested with fakes; not tested on the live add-on.

## [0.5.0] - 2026-12-27
- New optional `broker_url` and `broker_key` options: the IH Tasks token and address (secret name `ih_tasks_api_token`) and the Discord bot token (`discord_bot_token`) are asked from the Orchestrator broker first. A broker token is used only when it matches your option, or the option is empty; if it differs, your option is kept. With the broker off, unset or not answering, the options are used as before. The log says only `broker`, `option` or `differs`. The `dm_bots` tokens do not change. Tested with fakes; not tested against a live broker.

## [0.4.1] - 2026-12-24
- Fix: a media check that raised (the player service returned an error or timed out) stopped the whole cycle before the Discord session check, on every cycle. It now counts as a failed check. A player that keeps failing (error or not) gets one incident, message and task: the message is sent only on the first failure (at most one a day per player), an open task is reused, and reloads back off (1 h, doubling, at most 24 h apart) until a check works first time. A failed reload or task filing is logged and does not stop the cycle. The three checks (add-ons, media, Discord session) now run independently. Tested with fakes; not tested on the live add-on.

## [0.4.0] - 2026-12-21
- No household names built in (task #629). The fixed per-person bot options (`token_*`) are replaced by one list option `dm_bots` (entries `name`, `token`, optional `label`, `key`). The old `token_<name>` options are still read as a token fallback if a `dm_bots` entry has no token. Messages say "owner" instead of a first name. **Live install: add your DM bots to `dm_bots` (name = the part after the colon in `claude_dm_chats`, label = what the alert should call it, key = the persona runner's key).** Without it, DM chats of non-house bots are skipped. Tests added for the new option.

## [0.3.2] - 2026-12-19
- Standard failure logging (`ihlib.log`, task #674): failed checks, restarts, log reads, task filing and the main loop now log one line with the error type, the reason and the place (secrets from the options scrubbed), instead of the type alone. First log line at boot says name, version and data paths. No behaviour change.

## [0.3.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.3.0] - 2026-12-12
- Replaces the alert-only check of 0.2.0 with the full watchdog. Discord Claude session watchdog moves in (task #658; full parity with the Pi script the host discord_watchdog folder): frozen session (20 min), login expired (one notice, no retry), API failure on screen, and unanswered messages in #claude and the DM chats (`claude_dm_chats`, entries `userid:bot`). Stuck -> typed retry (max 3 in 30 min) -> fresh start (max one per 2 h, persona cursors rewound first); persona DMs owned by a persona runner are alert-only; recovery and give-up notes; the page row "Discord Claude session" has a Watch switch. DRY only reports.
- The add-on cannot see tmux, so a tiny host helper (`discord_watchdog/hands.py on the host`, tmux `discordwd`) publishes the pane to `/share/ih_discord_watchdog/status.json` and runs only two commands from `cmd.json`: retry and fresh start. New `share:rw` map for this. Off until `claude_channel_id` is set.
- Why: on 12 Dec a reply went to the terminal only, and the Pi watchdog had been dead since 21 Nov.

## [0.2.0] - 2026-12-12
- Discord Claude session watchdog moves in (task #658; full parity with the Pi script the host discord_watchdog folder): frozen session (20 min), login expired (one notice, no retry), API failure on screen, and unanswered messages in #claude and the DM chats (`claude_dm_chats`, entries `userid:bot`). Stuck -> typed retry (max 3 in 30 min) -> fresh start (max one per 2 h, persona cursors rewound first); persona DMs owned by a persona runner are alert-only; recovery and give-up notes; the page row "Discord Claude session" has a Watch switch. DRY only reports.
- The add-on cannot see tmux, so a tiny host helper (`discord_watchdog/hands.py on the host`, tmux `discordwd`) publishes the pane to `/share/ih_discord_watchdog/status.json` and runs only two commands from `cmd.json`: retry and fresh start. New `share:rw` map for this. Off until `claude_channel_id` is set.
- Why: on 12 Dec a reply went to the terminal only, and the Pi watchdog had been dead since 21 Nov.

## [0.1.6] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.1.5] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.1.4] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.1.3] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

## 0.1.2

- Retry incident task creation after outages and report filing failures accurately. Prefer health endpoints and detect HTTP server errors.

## [0.1.1] - 2026-11-26

### Fixed
- Media probe gave false failures on a working HomePod (and needlessly reloaded its config entry): the 1 s silent clip had finished before the first state check. The clip is now 5 s (an existing short file is replaced), the state is polled every 0.25 s, and a state change counts as success as well as 'playing'. A player that is playing or buffering is skipped (never interrupted) and checked again next cycle.

## [0.1.0] - 2026-11-26

### Added
- First version: probe loop (Supervisor state plus HTTP on the ingress port), restart with cool-down and hourly limit, never-restart list, log excerpts in its own database, one high task per add-on, silent-clip check of HomePod players, UI page. DRY by default.

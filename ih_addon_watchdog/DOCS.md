# Add-on Watchdog

**Why:** on 22 Nov 2026 the HA Codex terminal hung and nothing restarted it. This add-on does that job for every add-on.

## What it does
- Every `interval_seconds` it reads every add-on from the Supervisor. A probe is OK when the state is `started` and, if the add-on has an ingress port, it answers an HTTP request within `http_timeout_seconds` (any HTTP status counts as alive).
- A stopped add-on counts as failed only if it starts on boot (`boot: auto`) and the watchdog saw it running before. Stopping one on purpose: switch off its toggle on the page first.
- After `failed_probes` failed probes in a row it restarts the add-on (LIVE mode). Cool-down `cooldown_minutes`; at most `max_restarts_per_hour` per add-on, then it only escalates.
- `never_restart` (default: core, supervisor, this add-on, ih_orchestrator, Mosquitto) gets a task only. Entries match the slug without its repository prefix. Add-ons with a running job must be put on this list by hand: the watchdog cannot see jobs.
- At failure it saves the last 80 log lines (secrets, addresses, MACs and e-mail removed) with the probe result and the action.
- It files ONE high task per add-on (source `ih_addon_watchdog`); repeats become comments. Needs the Tasks add-on token (`tasks_token`).
- Media check (LIVE only, once per 30 min per player): plays a silent clip on each `media_players` entity and expects `playing` within 10 s. If not, it reloads that player's config entry and retries once. An error or timeout from the player counts as a failed check. While it keeps failing, reloads back off (1 h, doubling, at most 24 h apart); the message goes out only on the first failure (at most one a day per player) and an open task is reused. The log, incident, message and task give the reason (error, or player state before and after). Uses `/media/ih_watchdog/silence.wav`, made on first use.
- `/healthz` on port 8851 feeds the Supervisor watchdog.

## Discord Claude session (task #658)
Replaces the Pi script's brain. Needs `claude_channel_id` (#claude; the `discord_bot_token` bot must read it) and, for DM chats, `claude_dm_chats` entries `userid:bot` with bot `house` (uses `discord_bot_token`) or a `name` listed in the `dm_bots` option (each entry: `name`, `token`, optional `label` for messages and `key` = the persona runner's key, default the name). Rules: grace 5 min after a (re)start; frozen = busy and unchanged 20 min -> fresh start; "Please run /login" -> one notice, never a retry; API error on screen, or a message unanswered for `claude_unanswered_minutes` (default 5) -> typed retry (3 in 30 min, one per 4 min), then a fresh start (one per 2 h) or a give-up note and a task; persona DMs owned by a persona runner only alert (20 min). A reply written only in the terminal counts as no answer. DRY reports only.

**Host helper (required).** An add-on cannot see tmux. `discord_watchdog/hands.py on the host` (tmux `discordwd`) writes `/share/ih_discord_watchdog/status.json` every 5 s (pane text, session start, persona runner list) and runs two commands from `cmd.json`: `retry` and `fresh`. It has no decision logic. If its status is older than 2 min the add-on says so and cannot act. The old `watchdog.py` must not run at the same time (it is no longer started).

## Broker (optional)
Set `broker_url` (the Orchestrator address) and `broker_key` (this add-on's module key) to ask the broker first. The Orchestrator must hold this add-on's registration (`app/manifest.json`; the add-on does not send it itself) and allow it the secret names `ih_tasks_api_token` (the IH Tasks worker `api_token`) and `discord_bot_token`.

- A broker token is used only when it matches your `tasks_token` / `discord_bot_token` option, or the option is empty. If it differs, your option is used and the log says `differs`.
- The Tasks address comes from the broker only together with the Tasks token; otherwise `tasks_url` is used.
- With the broker off, unset or not answering, the options are used. The `dm_bots` tokens are never asked from the broker.

Leave `broker_url` and `broker_key` empty to keep things as they are.

## DRY and LIVE
Starts in DRY: logs and files tasks marked `[DRY]`, restarts nothing, no media check. The page has a DRY/LIVE switch (it overrides the `mode` option).

## Data
Own database `/data/ih.db` (incidents 30 days, restarts 3 days). No secrets in it. Uninstall removes it.

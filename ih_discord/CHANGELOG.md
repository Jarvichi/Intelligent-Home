# Changelog

## [0.12.1] - 2026-12-28
- Failure lines in the log now say the error type and a short reason, with the add-on's secrets removed, and repeat at most once a minute (ihlib.log). The start line has the standard form.

## [0.12.0] - 2026-12-25
- Stored state moved from separate files in `/data` to one database, `/data/ih.db`: journal, channel cursors, message ownership, reaction watches, bus answers and replay memory, created channels and admin quotas, open approvals, inbox positions and the admin audit (now kept 365 days). The old files are imported once and moved to `/data/trash` (deleted after 30 days). Tokens and options stay out of the database.
- A snapshot with a restore check is taken at the first start and every night at 04:00 (3 kept in `/data/backup`). `/status` has a `db` block.
- If the database is unusable, messages keep flowing through `/data/degraded/ih.db`; channel admin and approvals are off until it is restored.

## [0.11.9] - 2026-12-24
- Fix: a reaction already passed to a module is no longer passed on again after the add-on restarts while the reaction watch is still running (up to an hour). The `VERSION` constant (it said 0.11.3) now matches the add-on version.

## [0.11.8] - 2026-12-22
- Hard cutover (task 738): the add-on no longer passes Andrew's DMs and reactions in the Hearth chat to the Claude inbox. The ih_assistant `hearth_*` chats answer Hearth's DMs now. The DM code (`step_dm`, `dm_line`) is deleted, not switched off. #claude channel reactions are unchanged.

## [0.11.7] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.11.6] - 2026-12-07
- Status page: the Check button moved into a burger menu (top right, no shadow) as "Check again". Same shared page as the other add-ons; no other change. (task #505)

## [0.11.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.11.4] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.11.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.11.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.11.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.11.0] - 2026-11-24

### Added
- Posts the configured person's direct messages to the bot and their reactions (in the bot's DM and one watched channel) to the orchestration inbox `POST /events` (`inbox_events` shadow/live, default shadow = log only; `inbox_url`, `inbox_token`, `inbox_user_id`, `inbox_claude_channel`). Replaces the host scripts dm_watch/react_watch once switched live.

## [0.10.11] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.10.10] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window (it used to open inside the page frame, and only from a footer link at the very bottom). The footer link also opens in the whole window.

## [0.10.9] - 2026-11-05

### Changed
- Ingress status page: the shared page can now show rows without a score and bars without used/cap (for other add-ons' Today cards). No change to this add-on's own page.

## [0.10.8] - 2026-11-05

### Changed
- Ingress status page v2: one status line with a Check button, a plain "What it does" list, and a plain-language description.

## [0.10.7] - 2026-11-05

### Changed
- Ingress status page now uses the shared Games-style layout (page heading with service health, status and capabilities cards, collapsible About).

## [0.10.6] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.

## [0.10.5] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs. Bus operation spans carry request and response sizes.

## [0.10.3] - 2026-11-03

### Added
- metadata-only trace spans for bus intake and delivery (shared ihlib.trace); off without an ingest token.

## [0.10.4] - 2026-11-03

### Added
- Add opt-in per-module Discord image attachment forwarding, only when that grant also enables encrypted content. Image URLs are omitted from the local transport journal.

## [0.10.1] - 2026-11-02

### Security
- Add opt-in per-module AES-GCM encryption for private inbound message data and outbound Discord text over MQTT.
- Reject plaintext text operations for grants that require encrypted content.

## [0.10.0] - 2026-10-31

### Added
- Approvals API (port of the host approvals.py, CULL row 17): `POST /approvals/ask|step|check|list|delete|hooked` on the health port, bearer `admin_token`. Posts the approval / manual-step embed with tick, cross and question reactions in the channel configured as `extra_channels` key `approvals`, reads answers back (retries Discord 429), keeps `/data/approvals_open.json`. An answered overnight approval is flagged `run_overnight` once so the host shim can run overnight/approve.py. Waiting is done by the caller polling `check`.
- Option `approvals_live` (default false): dry posts and deletes nothing. `/status` shows `approvals`.

## [0.9.0] - 2026-10-31

### Added
- Bot identity admin (port of the host set_avatar.py, set_nick.py, say.py, gif.py): `POST /identity/avatar|nick|say|gif` on the health port, bearer `admin_token` (off when empty). One set of personas: `house` = the main bot (`discord_token`), more bots from the `personas` option (secret text `name=token,name2=token2`). Avatar: base64 PNG/JPEG/GIF up to 6 MB, 2 changes per 10 minutes per bot. Nick: all servers, empty resets. Say: channel number or a configured channel key. GIF: GIPHY search (PG only, `giphy_api_key`), optional post of the link.
- DRY by default: nothing is sent to Discord unless `identity_live` is on and the kill switch file is absent. Tokens and keys are never returned or logged. `/status` shows `identity` (enabled, live, persona names).

## [0.8.3] - 2026-10-28

### Changed
- Uses the shared ihlib library for Home Assistant REST calls (via core.py). No change in behaviour.

## [0.8.2] - 2026-10-28

### Changed
- `brain_webhook_id` is optional (legacy; the brain inbox feature moved to its own add-on).

## [0.8.1] - 2026-10-28

### Changed
- Documentation, icon and changelog added.

## [0.8.0] - 2026-10-27

### Added
- Channel administration for modules (create, move, re-topic, delete), all off by default with per-module limits and an audit log.

## [0.7.0] - 2026-10-26

### Changed
- The transport has no commands of its own; feature add-ons answer through signed MQTT messages. Router and bus are always on.

### Removed
- Built-in shopping, house and inbox features (now separate add-ons).

## [0.6.2] - 2026-10-25

### Added
- Option retired_features to free a channel for a live module.

## [0.6.1] - 2026-10-25

### Added
- Shadow mode for modules.

## [0.6.0] - 2026-10-25

### Added
- Signed bus client, router, journal and persisted cursor. All off by default.

## [0.5.0] - 2026-10-25

### Changed
- Home-specific details moved into options.

## [0.4.1] - 2026-10-25

### Changed
- Channel options may be numbers.

## [0.4.0] - 2026-10-25

### Added
- Per-feature live mode and a kill switch.

## [0.3.1] - 2026-10-25

### Changed
- Scheduler messages are signed.

## [0.3.0] - 2026-10-25

### Added
- Self-check scheduled job over MQTT (off by default).

## [0.2.0] - 2026-10-25

### Added
- Optional note-inbox plugin (dry-run).

## [0.1.0] - 2026-10-25

### Added
- Initial release: Discord commands, dry-run only.

## 0.10.2
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.

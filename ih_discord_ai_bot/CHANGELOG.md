# Changelog

## [0.3.0] - 2026-12-25
- Stored state moved to `/data/ih.db` (SQLite): the answered message ids and the answers watched for thumbs up / down. Only the changed row is written, not the whole file. (task #765)
- The first start imports `seen.json` and `reacted.json` and moves them to `/data/trash` (deleted after 30 days). A snapshot is kept in `/data/backup` (at start and at 04:00, 3 kept).
- If the database or `seen.json` cannot be read, messages sent before the start are not answered, so nothing is answered twice.
- `/status` has a new `db` block.

## [0.2.16] - 2026-12-07
- Status page: the Check button moved into a burger menu (top right, no shadow) as "Check again". Same shared page as the other add-ons; no other change. (task #505)

## [0.2.15] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.14] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.2.13] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.12] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.11] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.2.10] - 2026-11-12

### Added
- `channels_list` now accepts a comma, semicolon or newline separated list of channel names (a leading `#` is dropped, case is ignored, duplicates are removed). It merges with the existing `channel_keys` option, which still works unchanged. Names must equal transport channel keys: raw Discord ids are not resolved (the add-on holds no Discord token).
- Unit tests for the channel list parsing.

## [0.2.9] - 2026-11-08

### Fixed
- Compiled `.pyc` files are no longer tracked in git (they were already ignored by `.gitignore`). No code change.

## [0.2.8] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window (it used to open inside the page frame, and only from a footer link at the very bottom). The footer link also opens in the whole window.

## [0.2.7] - 2026-11-05

### Changed
- Ingress status page: the shared page can now show rows without a score and bars without used/cap (for other add-ons' Today cards). No change to this add-on's own page.

## [0.2.6] - 2026-11-05

### Changed
- Ingress status page v2: one status line with a Check button, a plain "What it does" list, and a plain-language description.

## [0.2.5] - 2026-11-05

### Changed
- Ingress status page now uses the shared Games-style layout (page heading with service health, status and capabilities cards, collapsible About).

## [0.2.4] - 2026-11-05

### Added
- Thumbs up / down on answers: a thumbs-up or thumbs-down by an allowed user on one of the bot's answers is sent to the AI layer as feedback (+1 / -1) for the AI that wrote it, once per user and message. The bot asks the transport to watch each posted answer (`watch` operation, at most one hour); the last 500 answers (message id and request id only) are remembered in /data. Needs `watch` in the `ops` of the transport row; without it the bot works as before.
- "answered by Serper" label for the new search provider.

## [0.2.3] - 2026-11-05

### Added
- Successful answers end with a small "answered by <AI> · <model>" line. The answer is shortened, never that line, to stay under Discord's length limit. Error replies carry no such line.
- Requests to the AI layer now name this add-on as the caller, so its logs and usage show who asked.

## [0.2.2] - 2026-11-03

### Fixed
- Every accepted request failed with a NameError (trace id, root span id and start time were used before they were defined), so no reply was posted and no trace was sent. They are now created before the request is handled.

## [0.2.0] - 2026-11-02

### Added
- Emits metadata-only trace spans for accepted AI requests and Discord reply delivery.

## [0.1.3] - 2026-10-31

### Changed
- Prebuilt image, no code change.

## [0.1.2] - 2026-10-28

### Added
- Answers allow-listed users on chosen channels through the AI layer. Shadow mode by default.

## 0.2.1
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.

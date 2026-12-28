# Changelog

## [0.37.0] - 2026-12-28
- New optional `broker_url` and `broker_key` (broker migration 5/5): ask the Orchestrator broker first for the Assistant, AI Layer art and IH Tasks tokens. A broker value is used only when it equals the option or the option is empty; if it differs the option stays. An address is taken from the broker only when the address option is empty. The log says `broker`, `option` or `differs`, never a value. With both new options empty nothing changes.

## [0.36.0] - 2026-12-26
- New option `read_token` (task #548): a second token that opens only `GET /games/<id>/summary` and `GET /games/<id>/trophies`. It cannot change the library or run commands. For assistants that only need to look things up (needs the same value in ih_assistant `games_token`). Empty = off.

## [0.35.0] - 2026-12-25
- Steam update notes for Lost Ark and Nosgoth (task #746): at the daily library sync, a newer official Steam post gives one "New Steam update post" note. The first check is silent. Nosgoth is closed, so it is unlikely to post.

## [0.34.0] - 2026-12-25
- Stored state moves to one database, `/data/ih.db`: game library, sent messages, outbox and acks, presence, provider state and feeds, PSN play time, trophy and achievement history, and the game checklists. The old files are imported on the first start and moved to `/data/trash` (kept 30 days). Images, caches (trophy lists, Destiny cache) and notes stay files.
- The PlayStation token is no longer kept in the database: it is read from Home Assistant when needed, and only its fingerprint and expiry date are stored. An older stored copy is removed.
- A snapshot is taken in `/data/backup` once a day (3 kept) and checked. `/status` has a new `db` block.
- If the database cannot be opened, or the message log or library cannot be imported, the jobs that need it stop with an error. They do not start again from empty, so messages are not repeated.
- Going back to 0.33.0: that version does not read the database. Move the files from `/data/trash` back to their old places first.

## [0.33.0] - 2026-12-24
- Achievements-left note for every Steam game (task #746), no per-game code. When a game leaves "now playing" after a session of at least 30 minutes, the Steam provider adds one `achievements_left` event: "N of M achievements left" with up to 3 easiest names (highest global unlock rate, read from Steam without a key; hidden ones only counted) plus hours played (Steam library play time plus this session). Games with no achievements get an hours-only note. At most one note per game per day. Replaces the Sam & Max 103 only rule. Delivery is unchanged (orchestrator: quiet hours, daily limits, dry-run default). Not in this version: Steam update notes for Lost Ark and Nosgoth, and the Drawful 2 game-night line.

## [0.32.0] - 2026-12-24
- New game tool `phasmophobia` (task #747): evidence-to-ghost helper. `add <evidence>` / `not <evidence>` narrow the 24 ghosts, `ghosts` lists what still fits, `info <ghost>` shows a ghost's evidence, `clear` starts again. Static table, no API or account; the table is from public guides and not verified in game. Picked evidence is kept per player in /data/phasmophobia.

## [0.31.0] - 2026-12-24
- New game tool `two_point_hospital` (task #181): Steam achievements for Two Point Hospital (read from the existing Steam cache, unearned names stay hidden) plus a star checklist (0-3 per hospital) that the player keeps by hand in chat (`stars <hospital> <0-3>`, `remove`, `hospitals`). Stars are not read from the game: it has no player API and no known save parser. No new options.

## [0.30.0] - 2026-12-24
- New game tool `xenoraid` (Xenoraid: The First Space War, Steam app 460220, task #187): Steam achievements read from the existing provider cache (automatic, unearned names hidden, no "0 of N" until Steam data exists), plus a hand-kept record: missions done (a counter, missions are random), 4 boss fights ticked by number only, best score for each of 3 Survival stages. Kept in its own file, separate from Steam data. No campaign progress is read from the game.

## [0.29.0] - 2026-12-24
- New game tool `minecraft` (Minecraft Launcher, task #701): hand-ticked checklist of eight broad stages plus your own goals and builds (`goal`), ticked in chat. Names are vague on purpose (no recipes). No API exposes Minecraft progress, so nothing is automatic except play time from the Xbox feed; no achievement tracking.

## [0.27.0] - 2026-12-24
- New game tool `xcom2` (XCOM 2, task #186): hand-ticked campaign-phase checklist (early, middle, late, final stretch) plus optional counts for soldiers lost and campaign month, ticked in chat. Names are spoiler-free; the list is not verified in game. No automatic campaign tracking (no API, saves stay on the PC). Play time stays automatic from the Steam feed when it covers the player. Achievement names are not shown.

## [0.26.0] - 2026-12-21
- Sam & Max 103 (The Mole, the Mob and the Meatball) achievements-left note (task #698). When the game leaves "now playing" and at least one achievement unlocked during that session, the Steam provider adds one `achievements_left` event ("N achievements left: ..."). Locked list = Steam schema minus unlocked; hidden ones are only counted. No new API calls, no AI. The orchestrator sends it like other messages (quiet hours, dry-run default and daily limits still apply). Other games are unaffected.

## [0.25.2] - 2026-12-18
- New game tool `tribes_of_midgard` (task #161): the game card shows Steam achievements earned out of the game's total (Steam app 858820). Read-only; uses the existing `steam_api_key` and the player's `steam_id` or `steam_profile_url`; needs public Steam game details. Only earned achievement names are kept, so unearned ones (which can name bosses) are never shown. No quest list and no save-file reading: no verifiable source exists.

## [0.25.1] - 2026-12-17
- Privacy clean-up (task #629): personal names removed from comments, docs and test fixtures. No behaviour change.

## [0.25.0] - 2026-12-16
- Held game reports no longer sound fresh (task #541). Facts sent to the persona now carry `age_minutes` and a plain `when` phrase ("last night", "earlier this evening", ...); if the report is older than 90 minutes the fallback `suggested_text` gets a "(last night)" style prefix.
- New option `session_cutoff` (default `23:00`): a batch of only finished play sessions is sent in quiet hours until this time. Trophies and mixed batches still wait for `quiet_end`. Set it to `quiet_start` for the old behaviour.

## [0.24.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.24.0] - 2026-12-13
- New game tool `re7` (Resident Evil 7 biohazard, task #549): hand-ticked checklist by area plus statue and coin counters, ticked in chat. Names are spoiler-free; the list is not verified in game. Play time stays automatic from the Xbox feed. No per-achievement tracking.

## [0.23.1] - 2026-12-11
- Steam library, Destiny (Bungie) and PSN trophy titles now ask the ih_data hub first (`GET /data/games/<steam|bungie|psn>`, task #640, part of #579) and fall back to the old direct fetch when the hub is off, down or has nothing. New options `data_url` (hub address) and `data_token` (this add-on's own hub token; empty = hub not used, behaviour as before). The player `key` must match a key in the hub's `games_players`. The old keys (`steam_api_key`, `bungie_api_key`, `psn_npsso`) stay until task #583 removes them. The hub serves its last good answer flagged stale when an upstream is down.

## [0.23.0] - 2026-12-10
- New game tool `marathon` (task #581): PSN trophies earned out of the total for Marathon, read-only. Chat commands `trophies` and `refresh` (reads the PSN trophy list with the same token and online id the other PSN tools use). Trophy names are never shown (spoilers). Quest and contract progress is not tracked and there is no automatic tracking: no API or public data source was verified. It never touches Bungie account linking.

## [0.22.1] - 2026-12-09
- The games summary text now names the latest earned trophies ("Latest: Name (bronze), ..."), not only the counts (task #540). Counts line unchanged when no names are known.

## [0.22.0] - 2026-12-09
- New game tool: Total War: WARHAMMER III (task #160). A hand-written faction checklist (campaign won, long victory, lord quests for 24 factions) ticked by chat: `done <faction> <won|long|quests|all>`, `undone`, `need`, `have`, `status`. Campaign progress is never automatic. Ticks live in `/data/total_war_wh3/state_<player>.json`, which the Steam achievement refresh never writes. Steam achievement counts (unlocked of total) show only once the Steam provider has seen the game running. The list is unverified; no lord, quest or achievement names are shown (spoilers).

## [0.21.0] - 2026-12-09
- New game tool: Warhammer 40,000: Dawn of War - Anniversary Edition (task #165). A short hand-written checklist (four campaigns finished, won a game as each of nine factions) ticked by chat: `done <name>`, `undone`, `need`, `have`, `status`. Progress is never automatic. Ticks live in `/data/dow/state_<player>.json`, which the Steam achievement refresh never writes. Steam achievement counts (app 4570) show only once the Steam provider has seen the game running; achievement names are never shown. The list is unverified and has no story text.

## [0.20.0] - 2026-12-09
- New game tool `monkey_island` (task #159): Steam achievements for The Secret of Monkey Island: Special Edition (read from the existing Steam cache, unearned names stay hidden) plus a four-part "where am I" checklist ticked in chat. No new options. Puzzle progress is not tracked automatically (the game has no API).

## [0.19.0] - 2026-12-07
- The PSN token now follows Home Assistant's PlayStation Network integration (task #547). New read-only map `homeassistant_config:ro`: every hour the add-on reads only the `playstation_network` entry of HA's config entries file and, when the token changed, stores it in its own database with an expiry of 60 days after the change was seen (the 12-hour expiry alert uses it). The `psn_npsso` option stays as a fallback. The token is never logged: the log says only "npsso synced from HA" or "npsso unchanged". Before the first sync `ih.db` is copied to `ih.db.before-npsso-sync`.

## [0.18.1] - 2026-12-07
- Page standard (task #503): burger tools menu top right (Research, Operations console), player tabs use the shared `ihTabs` helper, no shadow on the selected tab. Shared UI copies refreshed.

## [0.18.0] - 2026-12-04
- Destiny weekly-reset check now uses the `destiny_reset_utc_hour` option like the tool does (Tuesday 17:00 UTC, so 18:00 in UK summer time); tests cover the summer-time case.
- New option `destiny_block_files` (list of player + path): after each poll the Destiny block between the `destiny:start` and `destiny:end` markers in that markdown file is refreshed (what Clara reads). Off by default; the file must already have the markers and be writable by the add-on.

## [0.17.8] - 2026-12-04

### Changed
- A successful live trophy lookup (opening a game's trophy list) now also writes the corrected earned counts and progress into the stored trophy-titles feed, so the trophy box heals at once instead of after the next refresh. Counts are only ever raised, never lowered, and nothing is written when they already match or when the lookup merged several trophy lists.

## [0.17.7] - 2026-12-03
- Add-on name is now "Intelligent Home - Games" (the hyphen was missing).

## [0.17.6] - 2026-12-01
- A finished play session (20+ min) now always gets its after-game message: it may go one over `max_per_day`, like a big trophy. Before, an earlier message the same day (a trophy in the morning) used up the limit and the evening session got no message.

## [0.17.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.17.4] - 2026-11-29

### Added
- Option `psn_npsso_expires`: one alert 12 h before the PSN token expires (and one when it has), as an assistant message and an IH Tasks item. `/status` shows `npsso_expires_in_h`. Dry mode only logs.

## [0.17.3] - 2026-11-28

### Added
- The trophy box on a game card now shows an amber "out of date" badge (tooltip: "Out of date, last updated <date>") when the last `psn_trophy_titles` refresh failed, for example after the PSN token (NPSSO) expired. Before, the old totals looked current. `state_psn_trophy_titles_<player>.json` now also keeps `last_ok` and `error` (the error class name only); old state files still work. Only the trophy box is marked, never quests or play time.

## [0.17.2] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.17.0] - 2026-11-27
- New provider `discord_presence`: what a person is playing on their PC, from Discord's "Playing X". A Gateway listener (needs the bot's Presence Intent) records only the players that have `discord_user_id`; sessions of 20+ minutes become feed events and the live game is the now-playing state (announcements are held back while someone plays). Options: `discord_presence_token` (the bot token) and `discord_user_id` per player; add `discord_presence` to `providers_enabled`. Nothing is stored about anyone else; only the game name is kept.

## [0.16.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.16.3] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.16.2] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

## [0.16.1] - 2026-11-27

### Fixed
- A PlayStation session of 20 minutes or more that ends now reaches the assistant again. `psn_sessions` adds one "session" event (`<game> for <n> min`) to `/data/feeds/psn_sessions_<player>.json` (last 20 kept); the orchestrator sends it through the usual `game_session` path, so quiet hours, the daily limit, the 3 h gap and the handled-event tracking apply as for trophies. Shorter sessions only count towards play time. The feed has no "current" key, so it never counts as "is playing". Sent only when the add-on is live; DRY logs "would send".

## [0.16.0] - 2026-11-26

### Added
- Grand Theft Auto VI checklist tool (`app/tools/gta_vi.py`). The game has no player API, so the player ticks by hand. The list has 35 completion requirements in our own words, each with a counter. Story missions are not named. The list comes from one guide site and is marked "not verified in game" until the player checks it against Progress > Stats > 100% Completion. Commands: `done <requirement> [number]`, `add <requirement> <number>`, `undone`, `target <requirement> <number>` (fix a count), `status`, `left`. Counts are kept in `/data/gta_vi/state_<player>.json`. Trophies and play time stay automatic (PlayStation feeds).

## [0.15.5] - 2026-11-26

### Added
- Cyberpunk 2077 quest tracker: when you tick a locked quest, a dialog offers to tick its unticked earlier quests too ("Tick all", "Just this one", "Cancel"). Nothing is ticked without your answer. A quest with several ways in (`requires_any`) offers only the first way in that is not missed. Quests marked `requires_unknown` and missed quests are never offered.
- Chat command: `done <quest>` ticks the quest as before and adds "Also tick: A, B? Reply: done all <quest>"; `done all <quest>` ticks the quest and those earlier quests.

## [0.15.4] - 2026-11-24

- The PSN trophy-titles list is refreshed every 20 minutes instead of every 6 hours. The tile counts (and the new-trophy events built from them) no longer lag behind the trophy list, so a game page no longer shows "2 / 46" above a list of 3 earned.

## [0.15.3] - 2026-11-24

- Trophy messages now carry the trophy name. A plain "Earned 1 bronze trophy" event is held for up to 10 minutes (only when the player has `psn_online_id` and `psn_trophy_names` is enabled) so the named event can replace it; after 10 minutes it is sent as before. The assistant event also gets a `trophies` fact listing the names (separated by "; ").

## [0.15.2] - 2026-11-23

- A closed task that carries a game's key no longer counts as its research task: the add-on makes a new one (key suffix #2, #3 ...). 15 games had been marked against tasks IH Tasks had closed as near-duplicates and were never researched.

## [0.15.1] - 2026-11-23

- Research tasks are created with `allow_duplicate`: IH Tasks was closing games with similar titles (Dawn of War, YOU DON'T KNOW JACK, Trove) as near-duplicates of each other, so 15 of 22 were never queued. The add-on's own per-game key still prevents real duplicates.

## [0.15.0] - 2026-11-23

- Research is now **one IH Tasks task per game** (was one batch task). Games played in the last 30 days are HIGH priority (due in 7 days); the backlog is LOW (due in 60 days). A game is marked handled only after IH Tasks confirms its task; an existing task for the same game is reused, never duplicated.
- **Re-checks for new releases.** A game first seen in the last 90 days and still being played gets a follow-up task every 3 weeks, up to 4 times ("re-check: guides and data now?"), because launch-day information is sparse. It stops when the game gets a tool, you stop playing it, or the 4 re-checks are used.
- New `POST /library/recheck` (admin token) `{"player", "title"}` queues a re-check task straight away for a game that already has a research task.
- Existing research marks keep working. `POST /library/requeue` also forgets the stored task id.

## [0.14.3] - 2026-11-23

- New `POST /library/requeue` (admin token): `{"player": "...", "titles": ["..."]}` clears the "handled" mark on those games so the next research sync lists them in IH Tasks again. Games with a tool are never touched. Older versions marked games as handled even when the old to-do text skipped them (a title inside another title, or past the 60-game cap), so 22 games were never researched.

## [0.14.2] - 2026-11-23

- Queue newly discovered games for research in IH Tasks at normal priority, batching games in a single To do task. Set the IH Tasks worker API URL and token; unconfigured or failed requests leave games pending for retry. IH Work still requires owner approval before implementation.

## [0.14.1] - 2026-11-20

### Changed
- The play time label is just "Play time"; for tracked time a small ⓘ glyph shows "Tracked since <date>" as a tooltip.

## [0.14.0] - 2026-11-20

### Added
- The game card shows **Play time** as an optional third column (after Last played and quests / trophies) (before, play time only appeared when a game had neither). Each library entry carries `card_playtime`; nothing shows when no time above zero is known.

## [0.13.2] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.13.1] - 2026-11-11

### Fixed
- Named PSN trophies were de-duplicated by the bare trophy id. Trophy ids repeat in every game (0, 1, 2...), so a trophy in one game could be dropped after the same id was recorded in another game. The state file, the history file and the feed events now use the game's PSN communication id together with the trophy id.

### Changed
- Migration: old bare ids in `state_psn_trophy_names_<player>.json` move to `legacy_ids`, and old lines in `trophy_history_<player>.jsonl` stay in the file. Old entries cannot be matched to a game, so they are kept but not used for de-duplication. Trophies earned before the last check are still not announced again.

## [0.13.0] - 2026-11-11

### Added
- Cyberpunk 2077 quest tracker: prerequisites and choice branches. The default list now shows only the quests that are available now. A quest with a prerequisite stays out of that list until the prerequisite is ticked. Two more lists: "Locked" (each quest names the quest it needs) and "Missed this run" (quests that can no longer be done in this playthrough, each with the quest and the choice that ruled it out). Use "Missed this run" to plan a later playthrough.
- Quest data fields in `app/tools/cyberpunk_quests.json`: `requires` (all of these), `requires_any` (one of these), `excludes` (quests ruled out when this quest is done), `choice` and `note` (text from the wiki), and `requires_unknown`. Of the 281 quests, 219 have a prerequisite from the wiki, 21 are first jobs with no prerequisite, and 41 are marked `requires_unknown` because the wiki gives no usable prerequisite. A quest marked `requires_unknown` is always shown as available.
- A missed quest also rules out the quests that need it (for example, the lifepath-only jobs of the two lifepaths not chosen, and the Phantom Liberty jobs behind the path not taken).
- An available quest that would rule out other quests says so before it is ticked. The message after a tick names the quests that are now missed; the message after an untick names the quests that are possible again.
- Chat commands `missed` and `available [group]`. `status` and the sensor attributes also give the available, locked and missed counts.

### Changed
- The progress line shows "done / total" and the missed count. The total stays 281.
- The tool's `details()` rows carry `state` (`done`, `available`, `locked`, `missed`), `reason`, `hint` and `blocks`.

## [0.12.0] - 2026-11-11

### Added
- Cyberpunk 2077 quest tracker (`app/tools/cyberpunk.py`, UI component `cyberpunk`). The console gives no quest data, so it is a manual tick list: open the game on the Games page, tick a quest when it is done, untick it under "Done quests" to undo. Nothing is ticked at the start. Three groups: Base game (226 quests), Phantom Liberty (51) and Patch quests (4), 281 in total, with a name filter.
- The quest list is the static file `app/tools/cyberpunk_quests.json` (id, name, group, type main/side/gig), built on 2026-11-11 from public wiki pages. Sources, the fetch date and what the second source did not confirm are in the file and in DOCS.md.
- The tool reports `progress()`, so the Cyberpunk 2077 card shows "ticked / total" quests in its stat box.
- Chat commands `done <quest>`, `undone <quest>`, `status` and `left [group]`. Ticks are kept per player in `/data/cyberpunk/state_<player>.json`.

## [0.11.0] - 2026-11-11

### Changed
- Game card: "Last seen" is now "Last played".
- Game card: the "Play time" box is replaced by one stat box. It shows, in this order: quest progress ("done / total") when the game's tool reports it; else trophies ("<earned> out of <total> 🏆"); else a play time above zero; else no box. A "0 min" play time is never shown. Play time tracked from sessions is labelled "Play time since <date>".
- The library count "with playtime" counts only games with a play time above zero.
- Startup log and `/status` report the real add-on version (the constant was left at 0.9.3).

### Added
- Trophy tiles (Platinum, Gold, Silver, Bronze) are buttons: tap one to list that tier's trophies with "Earned" (and the date) or "Not earned". New endpoint `GET /games/<id>/trophies?player=<key>` reads the full list from PSN with the existing token and Online ID, and saves it in `/data/trophy_lists/` (reused for 15 minutes; the last saved list is shown, marked as such, when a lookup fails). Without PSN lookups the list holds only the earned trophies whose names were recorded locally, and says that it is incomplete and why.
- PSN play time from play sessions (`psn_sessions`): runs with `psn_trophies`, reads the now-playing sensor, sums session start to end, and writes `/data/psn_playtime_<player>.json`. A platform-reported play time is never overwritten. `app/tools/psn_backfill.py` is a one-off, read-only backfill from the recorder database.
- Game tools can offer `progress(tc, player) -> {"done", "total"[, "label"]}` to fill the stat box. No bundled tool reports quest progress yet.
- `GET /library` adds `card_stat` to each game.

## [0.10.4] - 2026-11-11

### Fixed
- 0.10.3 added the cleaned title as a new game before renaming the old one, leaving duplicates. The feed now compares cleaned titles, and a leftover duplicate made by the trophy-title feed is removed when the clean-titled game already exists.

## [0.10.3] - 2026-11-11

### Changed
- Game titles lose the trophy-list wording PSN adds ("X Trophies", "X Trophy Set", "X Veteran's Awards"). New games are cleaned as they arrive; existing entries are renamed once on the next refresh (ids kept; skipped when a same-platform game already has the clean title). Trophy totals still match.

## [0.10.2] - 2026-11-11

### Changed
- Games without a tool no longer get one to-do each. One standing to-do, "Games: check for new games" (due in 7 days), lists them; new games are added to its description, and a new item is created only when none is open.

## [0.10.1] - 2026-11-11

### Changed
- Tests only: replaced real-looking names in the PSN test fixtures with neutral placeholders. No behaviour change.

## [0.10.0] - 2026-11-10

### Added
- New provider `psn_trophy_titles` (add it to `providers_enabled`): one PSN call every 6 hours lists every game with at least one earned trophy.
- Those games are added to the player's library (platform PSN) if no entry with the same title exists. Hidden games stay hidden, nothing is removed, and these bulk-added games do not create "research a tracker" to-dos.
- Games page: a Trophies block in the game details (percent complete, tier counts, latest named trophies). The game summary text gets a trophy line.

## [0.9.9] - 2026-11-10

### Fixed
- PSN trophy names: read the trophy groups from the `TrophyGroupsSummary` object psnawp returns. It was treated as a list and failed with a TypeError. Checked against a live account.

## [0.9.8] - 2026-11-10

### Fixed
- PSN trophy names: pass the platform to psnawp as its `PlatformType` value instead of text. With text, PS5 games were looked up on the PS4 service and PSN answered "not found". Confirmed against a live account.

## [0.9.7] - 2026-11-10

### Fixed
- PSN trophy names: read trophies through the account the NPSSO token belongs to when it matches `psn_online_id`, instead of a public Online ID lookup that returned "not found" for the owner.

## [0.9.6] - 2026-11-10

### Fixed
- The library API now decodes percent-encoded game names in the URL path, so a title with spaces (for example "Cyberpunk 2077") is found instead of returning "game not in library".

## [0.9.5] - 2026-11-10

### Fixed
- Cover art now fills the full height of the card. Landscape art (such as Steam headers) is centred over a blurred copy of itself instead of leaving empty bands above and below.

## [0.9.4] - 2026-11-10

### Fixed
- Removed the gap between the cover art and the divider line when a game card is expanded.

## [0.9.3] - 2026-11-10

### Changed
- Artwork search asks the AI Layer for portrait images only first (so IGDB and other portrait sources get a turn), then asks again for any shape if nothing was found. Needs IH AI Layer 0.5.1 for the portrait filter; older layers ignore it.

## [0.9.2] - 2026-11-10

### Changed
- Cover art linked to igdb.com (the IGDB game database, via IH AI Layer) is accepted as a source.

## [0.9.1] - 2026-11-10

### Fixed
- Upload dialog: pressing Upload re-ran the Yes step, which emptied the file picker, so nothing was uploaded.

## [0.9.0] - 2026-11-10

### Added
- When a cover-art search finds nothing, a dialog offers to upload your own artwork. Choose Yes, pick a JPEG, PNG or WebP image (up to 6 MB) and it is saved as that game's cover. The file type is checked from the image itself, not its name.
- Pressing Refresh on a cover that already exists now searches again and requires a portrait image (the shape is read from the image itself). If none is found, the same dialog offers an upload.
- A first search still prefers portrait but accepts a landscape image if that is all there is.

## [0.8.2] - 2026-11-10

### Changed
- Artwork search tells IH AI Layer which sites it accepts art from, so helpers return only usable results and the layer falls back to the next helper when one has none (needs IH AI Layer 0.4.20).
- Art limits and timeouts are named constants.

## [0.8.1] - 2026-11-10

### Changed
- Artwork search sends only the game title and platform to IH AI Layer, which routes it to the best available helper.
- Tries each returned image until one downloads.
- Shows the real reason when a search fails (daily limit, no key, timeout).

## [0.7.9] - 2026-11-10

### Added
- Import owned Steam games into each player's library, including Steam playtime and last-played data where available. Sync runs at most once per day.
- Uses the existing private Steam API key and profile URL/SteamID64 options; no separate Steam-library setup or credential is needed.

## [0.7.8] - 2026-11-09

### Added
- Optional Steam achievement-name provider using the official Steam Web API, with a private API-key option and per-player SteamID64.
- Quietly baselines existing unlocks, caches game schemas, and records future named unlocks in the normal Games feed and permanent history.
- Setup instructions in STEAM_ACHIEVEMENT_SETUP.md.

## [0.7.7] - 2026-11-09

### Added
- Permanent PSN trophy history: every named trophy is also appended to `/data/trophy_history_<player>.jsonl` (id, game, tier, name, earned time), so it is kept after the 50-event feed limit and across restarts. No credential is written.

## [0.7.6] - 2026-11-09

### Added
- Optional PlayStation trophy-name lookups using a privately configured NPSSO token and each player's PSN Online ID.
- Named trophy events replace aggregate sensor announcements for the same game and tier.
- Setup instructions in PSN_TROPHY_SETUP.md. The provider establishes a quiet baseline and does not announce older trophies on first configuration.

## [0.7.5] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window. The footer link also opens in the whole window now (it used to open nested inside the page frame).

## [0.7.4] - 2026-11-04

### Changed
- Remove tracker names and tracker freshness lines from collapsed game cards, including Destiny; keep the complete details and small refresh time by the disclosure control.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.8.0] - 2026-11-10

### Changed
- Merge exact matching game titles from different platforms into one library card with a pill for each platform.
- Keep platform filters useful for merged cards, and combine known playtime across platform entries.
- Explain when game artwork search has no available provider or the AI Layer is still in shadow mode.

## [0.7.3] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs.

## [0.7.2] - 2026-11-04

### Changed
- Show tracker freshness on each game card as current at last check, stale, unavailable, or unknown, with provider update time where supplied.
- Use the shared IH freshness pattern while preserving game-specific detail actions and refresh behavior.

## [0.7.1] - 2026-11-04

### Added
- Arc Raiders card: collapsed "Done quests (N)" list under Open quests; untick a quest to mark it not done. Details include `done_quests`.

### Changed
- No Undo toast (untick a quest in Done quests instead). The tracker freshness line on game cards is replaced by a small "refreshed HH:MM" next to the expand arrow.

## [0.7.0] - 2026-11-04

### Added
- Arc Raiders card: tick boxes for open quests with a short Undo, hideout bench and project steppers, and "I have" number boxes for materials. Each save re-loads the details so needs and next quests update.
- Details now carry quest ids, hideout benches (level and max), projects (active, phases) and item ids with counts.
- New checked commands `undone`, `hideout_set` and `project_set`; existing chat commands are unchanged.
- The UI proxy forwards `POST /api/games/<id>/cmd` with the same admin-only ingress access as the rest of the UI.

## [0.6.15] - 2026-11-04

### Changed
- Map `/share` read-only so `arc_data_dir` can point at game data kept in the share (for example `/share/arc_raiders`).

## [0.6.14] - 2026-11-04

### Changed
- Add library search, platform filters and sorting by last played, title or playtime.
- Remember expanded game cards and library preferences per player during the page session.
- Clarify tracker freshness and Research categories, review status and next steps.
- Adopt shared UI layout and freshness patterns, with a documented consistency rollout plan.

## [0.6.13] - 2026-11-04

### Changed
- Split each game card into a top-aligned summary and a separate full-width details section; keep neighbouring cards at their own height.
- Remove the artwork colour extension and use a top-right chevron with accessible show/hide labels.
- Reduce refreshed timestamp text and add spacing between game detail panels.
- Replace empty Coming up panels with a compact message; retain the event panel when entries exist.

## [0.6.12] - 2026-11-04

### Changed
- Use a compact details toggle and extend the artwork bottom-edge colour down the cover column behind detail panels.
- Place a faint cover-art action above the top-left of the artwork while preserving its touch target and accessible label.
- Keep a neutral column colour when artwork cannot be sampled or loaded.

## [0.6.11] - 2026-11-04

### Changed
- Compact the library header and statistics, preserve full cover artwork, and separate Research from player tabs.
- Show service status labels on mobile and simplify dates, playtime, and tracker names.
- Place a small translucent artwork action above the top-left of each cover, with a clear keyboard focus state and a 44px touch target.

## [0.6.10] - 2026-11-03

### Changed
- UI layout and style refresh from the Codex pull request (no behaviour change); version bumped so the image builds.

## [0.6.9] - 2026-11-03

### Added
- Let each game module provide a lazy-loaded UI component for its own detail view; move Destiny details and Hunter/Titan/Warlock objective tabs into the Destiny component, and Arc Raiders details into its own component.
- Reuse saved cover art for the same title across player/platform game IDs, without showing image source attribution in the UI.

### Changed
- Keep the shared page focused on the library shell and load game-specific detail UI only when opened.

## [0.6.8] - 2026-11-03

### Changed
- Redesign the Games UI as a player-focused library using the shared IH component library and tokens, with responsive cover-led game cards, clearer metrics, and mobile detail tables.

### Fixed
- Count known play time from the library's `playtime_min` field.

## [0.6.7] - 2026-11-03

### Fixed
- Load already-saved official cover art from the persistent artwork store when rendering each player's library.
- Add a metadata lookup for saved artwork, bypass stale image caches, and show a useful status if a stored image cannot load.

## [0.6.6] - 2026-11-03

### Added
- Move the existing player and research dashboard behavior into the Games ingress UI, including per-player library summaries and the open Games research queue.
- Let the previous `/house-games/<player>` dashboard open the matching player page in the Games add-on.

## [0.6.5] - 2026-11-03

### Added
- Request official box art through a Games-only, capability-limited IH AI Layer token.
- Validate official store/publisher source pages, download images securely, and persist them under `/data/artwork` for local UI display.
- Add a per-game “Find official box art” action; it uses the configured SerpApi search quota only when requested.

## [0.6.4] - 2026-11-03

### Added
- Player-by-player ingress game hub backed by the existing private API; API credentials remain server-side.
- Complete Destiny milestone and character details, plus full Arc Raiders quests, needs, maps and inventory advice.
- Read-only game details endpoint for the ingress UI.

## [0.6.3] - 2026-11-03

### Added
- metadata-only trace spans (shared ihlib.trace); off without an ingest token. Includes the pending to-do sync and docs edits.

## [0.6.2] - 2026-10-31

### Fixed
- To-do sync: an open to-do only blocks a new "Games: research ... for <title>" item when its summary is that exact item. Before, any item whose description mentioned the title blocked it and the game was marked done, so Cyberpunk 2077 never got its to-do. Games affected earlier can be re-queued by clearing their `todo` flag.

## [0.6.1] - 2026-10-31

### Added
- Home Assistant sensors (REST state publish, after each providers run): `sensor.games_library_<player>` (state = number of games, attribute `games`) and `sensor.games_<tool>_<player>` (summary string plus reset times, milestones, characters for Destiny; needs list for Arc Raiders). Dry mode only logs. Tools may define an optional `sensor(tc, player)`.

## [0.6.0] - 2026-10-31

### Fixed
- Destiny weekly reset is Tuesday 17:00 UTC (not UK local) in the provider's `reset` event too; shown in UK time (18:00 in BST). Constant is documented as unconfirmed.

### Added
- Per-player game library (`/data/library.json`) built from the provider feeds, with manual add and hide.
- HTTP API (bearer `admin_token`): `/library`, `/library/add|hide|sync-todos|new-games-without-todo`, `/games/<id>/summary|upcoming|cmd`.
- Played summary per game from the feeds.
- Pluggable game tools in `app/tools/` (auto-discovered, `_template.py` scaffold). Tools: `destiny` (local reset times, characters, power, milestones) and `arc_raiders` (need, maps, inv, state edited by command).
- A new game without a tool or to-do creates a "research a tracker" to-do on `todo_entity` (live mode only, never duplicates).
- Options `admin_token`, `arc_data_dir`, `destiny_reset_utc_hour`, `todo_entity`, `todo_sync`.

## [0.5.0] - 2026-10-31

### Added
- Destiny provider: per-player option `destiny_reset` (opt in). Tuesday 17:00 UK, once per week, adds a `reset` event.
- Destiny provider: writes a characters and recent-sessions note to `/data/notes/destiny_<player>.md` (also in the feed as `current.note_md`). It does not write into the brain: the add-on has no brain access.

## [0.4.0] - 2026-10-29

### Added
- Options `assistant_url` and `assistant_token`. When `assistant_url` is set, each message is posted to the Assistant add-on as a `game_session` event for the persona named by the player's `speaker`, and not written to the outbox. If the post fails the outbox line is written as before. Empty `assistant_url` keeps the old behaviour. Dry-run logs `[DRY] would send event to persona X`.

## [0.3.4] - 2026-10-28

### Changed
- `mqtt_password` and `signing_key` are optional: only the orchestrator scheduler (off by default) uses them.

## [0.3.3] - 2026-10-28

### Added
- Optional log_payloads option for one-line request logging.

## [0.3.2] - 2026-10-26

### Added
- Feeds summary in /status.

## [0.3.1] - 2026-10-26

### Added
- Generic per-player voice option.

## [0.3.0] - 2026-10-26

### Added
- Destiny and Steam presence providers; per-player overrides.

## [0.2.0] - 2026-10-26

### Added
- Xbox gamerscore provider.

## [0.1.4] - 2026-10-26

### Added
- Fallback timer when the signed scheduler is off.

### Fixed
- Start script shebang.

## [0.1.2] - 2026-10-26

### Changed
- Health port moved to 8794.

## [0.1.1] - 2026-10-26

### Added
- Outbox and ack endpoints for message delivery (dry by default).

## [0.1.0] - 2026-10-26

### Added
- Initial release: PlayStation trophies provider and message orchestrator, dry-run by default.

## 0.6.2
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.

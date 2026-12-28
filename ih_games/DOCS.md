# Intelligent Home - Games

## What it does

Turns game activity (PlayStation trophies, Xbox gamerscore, Steam, Destiny 2) into friendly chat: decides what is worth saying and queues messages for the chat bots. Dry-run by default; limits per player per day, quiet at night. Stand-alone family member.

## Requires

- `ih_discord` add-on
- an MQTT broker (the Mosquitto add-on works)
- Home Assistant OS or Supervised (add-ons need the Supervisor)

## Set-up

1. Add the Intelligent Home repository in the add-on store and install **Intelligent Home - Games**.
2. Install the Intelligent Home orchestrator first if you can. When its settings hub is on, it fills shared keys (such as `register_key`, `signing_key` and `ingest_token`) of this add-on automatically.
3. Open the Configuration tab and set `ingest_token`, `outbox_token`, `bungie_api_key` (skip any the settings hub fills).
4. Start the add-on and read the log. It starts in dry-run mode, so it changes nothing yet.
5. When the log looks right, set `mode` to `live`.
6. Open the add-on's **Open Web UI** page for the single Games dashboard. It includes each player's library, complete game details, and the Games research queue. The old `/house-games/<player>` tabs now open the matching player view in this add-on. The UI uses the existing `admin_token` on the server; it is not sent to the browser.
7. To add cover art, use **Find official box art** on a game's card. This asks the IH AI Layer's scoped image-search capability, then keeps the image under this add-on's `/data/artwork` store and serves it locally. Search uses the configured AI Layer provider quota. Only results linked to recognized official store or publisher pages are accepted. If the search finds nothing, a dialog offers to upload your own image instead (JPEG, PNG or WebP, up to 6 MB). Refresh on an existing cover looks for a portrait image and offers the upload if there is none.

### PlayStation trophy names

Follow [PSN_TROPHY_SETUP.md](PSN_TROPHY_SETUP.md) to configure the PSN Online ID and NPSSO password option. Never send the token in chat or put it in source control. Live API lookups require your own token.

The same token and Online ID let the Games page list every trophy of a game: open a game card and tap a trophy tile (Platinum, Gold, Silver or Bronze) to see that tier's trophies marked "Earned" or "Not earned". The list is read from PSN when you tap, kept in `/data/trophy_lists/` and reused for 15 minutes. A successful lookup also corrects that game's earned counts in the stored trophy totals (only ever upwards), so the trophy box heals without waiting for the next refresh. Without the token, or when PSN cannot be reached and no list was saved before, the page shows only the earned trophies whose names this add-on recorded, and says that the list is incomplete.

### PlayStation play time

When the trophy-titles refresh fails (for example the NPSSO token expired), the trophy box keeps the last saved totals and shows an amber "out of date" badge with the date of the last good refresh. The badge goes away after the next successful refresh. Only the trophy box is marked.

PSN reports no play time for most games. When `psn_trophies` is enabled, the add-on also reads `sensor.<trophy_prefix>_now_playing` on every provider run and sums the play sessions it sees (a session ends after 10 minutes without a title; sessions under 5 minutes are dropped). Totals are kept in the database and count only from the day tracking began; the card says "Play time since <date>". A session of 20 minutes or more that ends is also written as a "session" event to the `psn_sessions` feed, so the assistant gets the usual game message (quiet hours, daily limit and the 3 h gap apply; DRY mode only logs "would send"). To fill in earlier sessions from the Home Assistant recorder, run `app/tools/psn_backfill.py` once (read-only unless `--write` is given).

### The stat box on a game card

Next to "Last played" a card shows one box: quest progress when the game's tool reports it, else trophies earned out of the total, else a play time above zero. With none of these the box is hidden.

### PC games from Discord (`discord_presence`, 0.17.0)
What a person plays on their PC, read from Discord's "Playing X" (the Discord desktop app detects PC games by itself).
1. Discord developer portal, the bot, **Bot**, Privileged Gateway Intents: switch **Presence Intent** ON and save. Without it Discord refuses the connection (close code 4014) and the log says so.
2. The person must share a server with the bot and have *Settings, Activity Privacy, Share your detected activity* ON.
3. Options: `discord_presence_token` = the bot token; on the player add `discord_user_id` (their Discord user id); add `discord_presence` to `providers_enabled`; restart the add-on.
Only the ids in `discord_user_id` are looked at, everybody else's presence is dropped on arrival. Only the game name is kept (data/presence_<player>.json, feed `discord_presence_<player>.json`). A session of 20 minutes or more becomes a "Played X for about N min" event; the live game is `current.now_playing`, and announcements to that person are held back while it is set.

### Steam achievement names

Follow [STEAM_ACHIEVEMENT_SETUP.md](STEAM_ACHIEVEMENT_SETUP.md) to configure the Steam profile URL you supplied and the private Steam API key option. The provider reads the current game and App ID from Home Assistant's Steam Online integration. Steam's Web API returns earned achievements and the game's published schema; profile game details must be public for the lookup to work.

The same configuration also syncs the account's owned games into the selected player's Games library, including playtime and last-played time where Steam provides them. It refreshes at most once per day.

At that refresh, if the player owns Lost Ark or Nosgoth, the add-on reads the newest official Steam post (no key needed). A newer post than last time gives one `steam_update` note; the first check is silent.

## Options

Set these in the add-on Configuration tab. Required = must be filled before it can work (the settings hub may fill it).

| Option | Required? | What it is |
|---|---|---|
| `log_payloads` | No | Off: logs one line of metadata per request. On: the line also holds the first 200 characters of the request and reply. Keys are never logged. Default: `false`. |
| `mode` | No | `dry` logs what it would do and changes nothing; `live` acts. Default: `dry`. |
| `players` | No | list |
| `providers_enabled` | No | list |
| `quiet_start` | No | str. Default: `22:00`. |
| `quiet_end` | No | str. Default: `08:00`. |
| `session_cutoff` | No | str. Default: `23:00`. A batch of only finished play sessions (no trophies) may still be sent in quiet hours until this time. Set it equal to `quiet_start` for the old behaviour. |
| `timezone` | No | str. Default: `Europe/London`. |
| `ingest_url` | No | Status page address (orchestrator). Default: `http://172.30.32.1:8790`. |
| `ingest_token` | Yes | Token for the status page (orchestrator). Same value there. |
| `mqtt_host` | No | MQTT broker host (default: the Mosquitto add-on). |
| `mqtt_port` | No | MQTT broker port. Default: `1883`. |
| `mqtt_user` | No | MQTT user name for this add-on. Default: `ih_games`. |
| `mqtt_password` | No | MQTT password for this add-on. |
| `enable_scheduler` | No | Turn on the signed MQTT scheduler. Default: `false`. |
| `signing_key` | No | Key used to sign messages. Must match this module's entry in the orchestrator's `module_keys`. |
| `outbox_token` | Yes | Token the chat side uses to fetch and acknowledge queued messages. |
| `assistant_url` | No | str, password |
| `assistant_token` | No | str, password |
| `bungie_api_key` | Yes | Your own Bungie API key (only for the Destiny provider). |
| `psn_npsso_expires` | No | When the PSN token ends (ISO UTC, for example `2027-01-22T10:30:00Z`). 12 h before, one message goes to the first player's assistant and one IH Tasks item is made. Set the new date after renewing. |
| `psn_npsso` | No | Optional PSN session token for trophy-name lookups. Configure privately in add-on options. |
| `destiny_poll_s` | No | How often the Destiny provider polls, in seconds. Default: `900`. |
| `admin_token` | No | Setting `admin_token`. |
| `ai_layer_url` | No | IH AI Layer request endpoint. Default: `http://172.30.32.1:8801`. |
| `ai_layer_art_token` | No | Scoped token accepted only for Games box-art search. It is configured by the owner and never shown in the UI. |
| `arc_data_dir` | No | Setting `arc_data_dir`. |
| `destiny_reset_utc_hour` | No | Setting `destiny_reset_utc_hour`. Default: `17`. |
| `todo_entity` | No | Unused since 0.15.0 (research tasks go to IH Tasks). |
| `todo_sync` | No | Create the research tasks. Default: `true`. |
| `tasks_api_url` | For game research | IH Tasks worker API address, including port. |
| `tasks_api_token` | For game research | IH Tasks worker token. Without both options, new games remain queued and are retried. One task per game; HIGH if played in the last 30 days, else LOW. |
| `broker_url`, `broker_key` | No | Orchestrator broker address and this add-on's module key. Empty (default) = broker not used. See "Broker". |

## Broker

With `broker_url` (Orchestrator address) and `broker_key` (this add-on's module key) set, the add-on asks the Orchestrator broker first for these shared values, at start and every minute. The Orchestrator must hold this add-on's registration (`app/manifest.json`), list each name in `broker_secrets` (source below) and allow `ih_games`. Both options empty (default) = broker not used.

| Option | Broker secret name | Source | Address option |
|---|---|---|---|
| `assistant_token` | `ih_assistant_token` | `ih_assistant.api_token` | `assistant_url` |
| `ai_layer_art_token` | `games_art_token` | `ih_ai_layer.games_art_token` | `ai_layer_url` |
| `tasks_api_token` | `ih_tasks_api_token` | `ih_tasks.api_token` | `tasks_api_url` |

- A broker token is used only when it equals the option, or the option is empty. If it differs the option stays and the log says `differs`.
- An address is taken from the broker only when the address option is empty and the token is the broker's. A filled address option is never replaced. `ai_layer_url` has a filled default, so it stays unless you empty it.
- With the broker on, an empty `assistant_url` is filled from the broker, so game messages then go to the Assistant and not to the outbox.
- Broker off, not answering or not allowed: the options are used, as before. No value is ever logged.

## Troubleshooting

- **Nothing happens, or replies start with `[dry]`.** The add-on starts safe because `mode` is `dry`. Switch it as in the last Set-up step once the log looks right.
- **Still dry after going live.** A file `/data/STOP` or `/data/STOP_LIVE` is a kill switch that forces dry mode. Delete it to re-enable.
- **Silent on the bus.** Check the `mqtt_*` options and that `signing_key` matches this module's entry in the orchestrator's `module_keys` (or let the settings hub fill it).
- **No game messages.** Check `providers_enabled`, that each player has the matching sensor prefix, and that it is not within `quiet_start` to `quiet_end`.
- **Cover art search says no provider is available.** In IH AI Layer, enable and configure a provider that supports `game_art_search` (the built-in SerpApi provider does), and set `shadow` to `false`. Configure the scoped `games_art_token` in IH AI Layer and the matching `ai_layer_art_token` in IH Games. The Games UI reports when the layer has no eligible provider or is still in shadow mode.

## Privacy

Game data is read from Home Assistant sensors. If the Destiny provider is on, public membership ids are sent to the Bungie API with your key. Chat messages go out through the chat bots you connect.

## More details

### Going Live
Set `mode: "live"` in options. By default, `ih_games` runs in `dry` mode (logs actions without emitting external events). Creating `/data/STOP_LIVE` acts as an instant kill-switch forcing dry mode.

### Library API (bearer `admin_token`)

`read_token` (optional) is a second, read-only token: it opens only `GET /games/<id>/summary` and `GET /games/<id>/trophies`. Give it to anything that only looks things up. Empty = off.
- `GET /library?player=<key>`: the player's games. Each game has `card_stat`: `{"kind": "quests", "done", "total", "label"}`, `{"kind": "trophies", "earned", "total"}`, `{"kind": "playtime", "minutes", "tracked", "since"}` or `null`.
- `POST /library/requeue` (admin token): body `{"player": "<key>", "titles": ["Game one", ...]}`. Clears the "handled" mark on those games (exact title, games with a tool are skipped) so the next research sync, or `POST /library/sync-todos`, lists them in IH Tasks again. Reply: `cleared`, `not_found`.
- `POST /library/recheck` (admin token): body `{"player": "<key>", "title": "..."}`. Queues a re-check task now for a game that already has a research task. Reply: `task`. Games first seen in the last 90 days and still played are re-checked automatically every 3 weeks, up to 4 times.
- `GET /games/<id>/details?player=<key>`: tool details plus `trophies` (totals and latest named trophies).
- `GET /games/<id>/trophies?player=<key>`: every trophy of the game: `trophies` = `[{id, group, name, detail, tier, earned, earned_at, hidden}]` (earned first), `complete` (false = only locally recorded earned names), `source` (`psn` or `history`), `fetched`, `stale`, `missing` (`not_configured`, `lookup_failed`, `not_found` or null) and `note` (text shown to the user). The Web UI proxies it as `api/games/<id>/trophies`.

### Game tool progress
A tool in `app/tools/` may define `progress(tc, player)` returning `{"done": int, "total": int, "label": "Quests"}`. The game card then shows "done / total" in its stat box.

### Grand Theft Auto VI checklist
The game gives no data, so requirements are ticked by hand. "Ticked by you" = the checklist. "Automatic" = trophies and play time from the PlayStation feeds. Nothing about missions is tracked automatically. The list `app/tools/gta_vi_checklist.json` has 35 requirements from the PowerPyx 100% completion guide (read 2026-11-26), written in our own words; the guide shows 36 and one may be missing. The file says `verified: false`: the in-game list appears only after the story, so check each count then and fix it with `target <requirement> <number>` (per player) or in the file. Commands: `done <requirement> [number]` (no number = target reached; money items take dollars), `add <requirement> <number>`, `undone <requirement>`, `target <requirement> <number>`, `status`, `left`. A requirement is its id, its short word (for example `vehicles`) or part of its name. Counts are kept in the database.

### Cyberpunk 2077 quest tracker
PlayStation gives no quest data, so quests are ticked by hand. Open Cyberpunk 2077 on the Games page: each group (Base game, Phantom Liberty, Patch quests) lists its quests with a tick box, and "Done quests" lists the ticked ones (untick to undo). Nothing is ticked at the start. The card's stat box shows ticked quests out of all quests. Commands for the assistant: `done <quest name or id>`, `undone <quest name or id>`, `status`, `left [base|phantom_liberty|patch]`, `available [base|phantom_liberty|patch]`, `missed`. Ticks are kept per player in the database. Ticking a locked quest opens a dialog: "Also tick these N earlier quests?" with "Tick all", "Just this one" or "Cancel"; nothing is ticked without your answer. Quests with several ways in (`requires_any`) offer only the first way in that is not missed; quests marked `requires_unknown` and missed quests are never offered. In chat, `done <quest>` adds "Also tick: A, B? Reply: done all <quest>"; `done all <quest>` ticks the quest and those earlier quests.

Three buttons choose which quests are listed:

- **Available** (shown first): quests that can be done now. A quest with a prerequisite appears here when the prerequisite is ticked.
- **Locked**: quests that need an earlier quest. Each one says "Needs: ..." (all of them) or "Needs one of: ...".
- **Missed this run**: quests that can no longer be done in this playthrough. Each one names the ticked quest that ruled it out, and the choice. Untick that quest to bring them back.

A quest can be ticked from any of the three lists. The progress line shows "done / total" and the number missed; the total stays 281.

The quest list is `app/tools/cyberpunk_quests.json`: 281 quests, fetched on 2026-11-11.

| Group | Main jobs | Side jobs | Gigs | Total |
|---|---|---|---|---|
| Base game | 42 | 112 | 72 | 226 |
| Phantom Liberty | 22 | 20 | 9 | 51 |
| Patch quests | 0 | 4 | 0 | 4 |

- Source of names, ids and groups: the Cyberpunk Wiki on Fandom (list pages "Cyberpunk 2077 Main Jobs", "Side Jobs", "Minor Jobs", the category "Cyberpunk 2077 Gigs", and the pages "Update 2.5" and "Patch 1.6"). The ids are the wiki's BaseID column. "Side jobs" here holds the wiki's Side Jobs and Minor Jobs.
- Second source: the Fextralife Cyberpunk 2077 wiki. Its gig list has the same 72 base-game gigs and the same 9 Phantom Liberty gigs by name. Its main-job and side-job pages are shorter than the Fandom lists: they name 40 of the 42 base main jobs (one more, "Tapeworm", is on its side-job page), 12 of the 22 Phantom Liberty main jobs, 70 of the 112 base side jobs and 10 of the 20 Phantom Liberty side jobs. The other names rest on the Fandom wiki alone (its list tables and its categories agree with each other).
- Patch quests: "Over the Edge" (Patch 1.6, the Edgerunners Update) and the three quests of Update 2.5 (the Edgerunners 2 Update): "Clampdown", "Welcome to Paradise" and "You Tell Me". The publisher's Update 2.5 news post confirms the first two by name and the third as an unnamed extension of "Fool on the Hill"; the name "You Tell Me" is from the Fandom wiki only. The three gigs that Patch 1.6 added are listed with the base-game gigs.
- Not every quest can be done in one playthrough: the three lifepath openings exclude each other, and so do some Phantom Liberty paths. A total of 281 ticked is therefore not reachable in one save.
- Not in the list: NCPD scanner hustles, cyberpsycho sightings as separate entries (the job "Psycho Killer" covers them), and five apartment quests ("Welcome Home" x4, "Houses In Motion: Makeovers") that the Fandom category has but its list pages do not.

#### Prerequisites and choices (added in 0.13.0)
Each quest in `cyberpunk_quests.json` can have these fields: `requires` (quest ids that must all be done), `requires_any` (at least one must be done), `excludes` (quest ids that can no longer be done once this quest is done), `choice` (the choice that decides it), `note` (another start condition from the wiki), and `requires_unknown: true`.

Source: the Cyberpunk Wiki on Fandom, read on 2026-11-11 through its public MediaWiki API. Used: the infobox fields `previous_quest`, `next_quest`, `quest_giver` and `tier` of each quest page, the walkthrough text of the page, the page "Cyberpunk 2077 Gigs", and the tier lists on the fixer reward pages. No second wiki was used for prerequisites; the cross-check is between pages of the same wiki.

| Result | Quests |
|---|---|
| Prerequisite taken from the wiki | 219 |
| First job, no prerequisite (3 lifepath openings, 18 tier 1 gigs) | 21 |
| Not confirmed: `requires_unknown`, always shown as available | 41 |

Of the 219, 162 are confirmed by a second place in the wiki (the earlier quest's page names the quest as next, or the page text or a tier list says the same). The other 57 rest on the quest's own infobox alone.

Rules used to read the wiki:
- A quest is never hidden on a guess. An empty infobox field, or wiki pages that disagree, gives `requires_unknown`. The 41 are: 18 of Regina Jones's gigs above tier 1 (her reward page has no tier list to confirm the tiers), and 23 side jobs with an empty field (most start at a place on the map, by a purchase, or by Street Cred).
- Gigs: the wiki gives each gig a fixer and a tier, and says a fixer gives the next set after the current tier is completed. A gig above tier 1 therefore requires every gig of the tier below it from the same fixer. This is used only where the fixer's reward page lists the same tiers (Wakako Okada, Dakota Smith, Sebastian Ibarra, Muamar Reyes, Dino Dinovic). A fixer's reward job requires all gigs of that fixer. The Dogtown gigs and Rogue's follow-up gigs use their own infobox.
- Where the infobox lists several quests and the page text names fewer, the shorter list is used ("Both Sides, Now", "Moving Heat", "This Corrosion", "KOLD MIRAGE", "Killing In The Name", "Holdin' On").
- Tracker jobs end after their parts, so the parts take the tracker's prerequisite and not the tracker itself: the fights of "Beat on the Brat", the three qualifying races of "The Beast In Me" (the wiki lists them as a chain; they are shown together). "A Cool Metal Fire" starts during "Chippin' In" and takes its prerequisite. "Tapeworm" is available after any one of its four main jobs.
- `excludes` is set for three choices only: the lifepath (each opening excludes the other two), the Firestarter choice ("The Killing Moon" or "Black Steel In The Hour of Chaos") and the end of "The Killing Moon" ("Through Pain to Heaven" or "Unfinished Sympathy"). A missed quest also rules out the quests that need it: the three lifepath-only side jobs (one per lifepath, for example "War Pigs") and, when both ways in are missed, "Who Wants to Live Forever".
- The endings do not exclude each other: after an ending the game returns to the point before "Nocturne Op55N1", so every ending path can be played on one save. Their `choice` text says what each one depends on.
- Many jobs depend on a choice inside an earlier quest (for example "Pyramid Song", "Dirty Second Hands", "Paid in Full"). The tracker cannot know that choice, so these jobs stay available and show the wiki's condition as a hint. 38 quests carry a `choice` text and 18 a `note`.

The tests check that every id in these fields exists, that no quest needs itself through a chain (no cycles), that exclusions are mutual, and the three counts above.

### How to add a Provider in 5 steps
1. Create `app/providers/<name>.py`.
2. Define `NAME = "<name>"` at module level.
3. Implement `run(ctx, player)` accepting context and a player dict.
4. Read and write state with `store.load` / `store.save` (key: `<data>/state_<name>_<player>.json`) and append new events.
5. Save the feed with `store.save` as `<data>/feeds/<name>_<player>.json`, keeping the last 50 events. Register the provider in `app/main.py`.

### Warhammer 40,000: Dawn of War - Anniversary Edition
No player data exists, so progress is ticked by hand. "Ticked by you" = `app/tools/dawn_of_war_checklist.json` (4 campaigns + 9 factions, hand-written, `verified: false`, names only). "Automatic" = Steam achievement counts (app id 4570, from web search, not yet checked live) from the Steam provider state, shown only after the game was seen running and the profile game details are public. Commands: `done <campaign or faction>`, `undone <name>`, `need [name]`, `have [name]`, `status`. Ticks are kept in the database; take a backup before changing the checklist ids.

### Total War: WARHAMMER III
The game gives no player data, so campaign progress is ticked by hand. "Ticked by you" = the checklist `app/tools/total_war_wh3_checklist.json` (24 factions x campaign won, long victory, lord quests; hand-written, `verified: false`). "Automatic" = Steam achievement counts from the Steam provider state, shown only after the game was seen running. Commands: `done <faction> <won|long|quests|all>`, `undone <faction> <kind>`, `need [faction] [kind]`, `have [faction] [kind]`, `status`. Ticks are kept in the database.

## Where data is kept
Stored state is in `/data/ih.db` (SQLite). A daily snapshot goes to `/data/backup` (3 kept); Home Assistant backups include `/data`. Files imported from an older version are in `/data/trash` for 30 days. `/status` shows the `db` block: `degraded`, `schema_version`, `import_errors`, `restore_check`. No passwords, keys or tokens are stored in the database.

# Intelligent Home add-ons

Intelligent Home (IH) is a set of small Home Assistant add-ons. Each one does one job, starts in a safe mode where it changes nothing, and keeps working if the others are off. One parent add-on, **Intelligent Home**, gives you a sidebar panel to install and watch the rest, and a settings hub that fills shared keys in every add-on from one page.

[![Add this repository to your Home Assistant.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fexample.invalid%2FOWNER%2FREPO)

## Requirements

- Home Assistant OS or Home Assistant Supervised (add-ons need the Supervisor).
- A 64-bit board or PC (`aarch64` or `amd64`).
- An MQTT broker add-on (for example Mosquitto) if you use the Discord modules or the scheduler. The table below shows which add-ons need it.
- Your own keys for any outside service you switch on (Discord bot, AI providers). The add-ons never ship with keys.

## Quick start

1. Select the "Add repository" badge above. Or open Settings, Add-ons, Add-on store, the three-dot menu, Repositories, and paste `https://example.invalid/OWNER/REPO`.
2. Install the add-on **Intelligent Home**.
3. Open its Configuration tab.
4. Set `ingest_token` to a long random text.
5. Set `mqtt_password` if you use an MQTT broker.
6. Turn on `provision` to switch on the settings hub.
7. Fill the shared settings in the `shared` list. Add one name and value per line. A name without a dot (for example `register_key`) applies to every add-on. A name with a dot (`ih_ai_layer.groq_key`) applies to one add-on.
8. Select Save, then start the add-on.
9. Open **Intelligent Home** in the sidebar.
10. Open the Install tab and install the modules you want.
11. Wait for the settings hub to fill the empty options of the new add-ons. This runs every 10 minutes and once after each install.
12. Start each new add-on. They start in dry-run or shadow mode and post nothing.
13. Read the add-on's DOCS page, then turn dry-run or shadow off when you are ready to go live.
14. For add-ons that need another add-on's token, set up the broker (the IH pattern): in the Intelligent Home options turn on `enable_broker_api`, add one `module_keys` entry (`{module, key}`) for each asking add-on, and add one `broker_secrets` line (`{name, from, allow}`) for each secret it may have. Put the same key in the asking add-on's `module_key` option. An add-on gets only the secrets it declares in its manifest (`declares_secrets`) AND that you allow.

Nothing is copied by hand between add-ons. Add-ons register with the Intelligent Home add-on (the Orchestrator) and get secrets, settings and add-on lookups from its broker. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/ADDON_AUTHOR_GUIDE.md](docs/ADDON_AUTHOR_GUIDE.md).

## Set-up guide

For a full walk-through of a clean install, read [docs/clean-install-walkthrough.md](docs/clean-install-walkthrough.md). It follows the steps above in order and says what you should see after each one.

## Add-ons

### Orchestrator

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home** (`ih_orchestrator`) | Status page, signed scheduler, settings hub and the sidebar manager that installs the other add-ons. | nothing else | [DOCS](ih_orchestrator/DOCS.md) |

### Discord

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Discord** (`ih_discord`) | Discord transport: holds the one bot token, reads each channel once (cursor + journal) and lets separate feature add-ons (ih_discord_house, ih_discord_shopping, ...) answer through a signed MQTT bus. | nothing else | [DOCS](ih_discord/DOCS.md) |
| **Intelligent Home - Discord - AI Bot** (`ih_discord_ai_bot`) | Answers messages on chosen Discord channel keys with the Intelligent Home AI layer, as a module of the ih_discord transport. | nothing else | [DOCS](ih_discord_ai_bot/DOCS.md) |
| **Intelligent Home - Discord - Codex** (`ih_discord_codex`) | A private Codex worker with filtered Home Assistant tools and a private IH code review branch, connected through the signed Discord transport. | nothing else | [DOCS](ih_discord_codex/DOCS.md) |
| **Intelligent Home - Discord - House** (`ih_discord_house`) | House status commands (who is home, alarm, bins, heating, status of one device) as a module of the ih_discord transport. | nothing else | [DOCS](ih_discord_house/DOCS.md) |
| **Intelligent Home - Discord - Shopping** (`ih_discord_shopping`) | Shopping list commands (add items, shop checklist by aisle with tick reactions, got ...) as a module of the ih_discord transport. | nothing else | [DOCS](ih_discord_shopping/DOCS.md) |
| **Intelligent Home - Discord - Task channels** (`ih_discord_taskchannels`) | One private Discord channel per task, as a module of the ih_discord transport: commands new / done / reopen / list in a commands channel, goal as channel topic, Work in Progress and Done categories, daily cleanup of old done channels. | nothing else | [DOCS](ih_discord_taskchannels/DOCS.md) |
| **Intelligent Home - Orchestration - Inbox** (`ih_orchestration_inbox`) | Durable inbox for messages on chosen Discord channel keys, as a module of the ih_discord transport. | nothing else | [DOCS](ih_orchestration_inbox/DOCS.md) |

### Jobs

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Jobs** (`ih_jobs`) | PARENT of the Jobs family. | nothing else | [DOCS](ih_jobs/DOCS.md) |
| **Intelligent Home - Jobs - Backup** (`ih_jobs_backup`) | Child of Intelligent Home - Jobs. | nothing else | [DOCS](ih_jobs_backup/DOCS.md) |
| **Intelligent Home - Jobs - Met Office** (`ih_jobs_metoffice`) | Child of Intelligent Home - Jobs. | nothing else | [DOCS](ih_jobs_metoffice/DOCS.md) |
| **Intelligent Home - Jobs - AI Trust Test** (`ih_jobs_trust`) | Child of Intelligent Home - Jobs. | nothing else | [DOCS](ih_jobs_trust/DOCS.md) |

### AI layer

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Ollama** (`ih_ollama`) | A small local AI engine (Ollama) for the other Intelligent Home add-ons: pictures, private text and search without sending anything off the home network. | nothing else | [DOCS](ih_ollama/DOCS.md) |
| **Intelligent Home - AI Layer** (`ih_ai_layer`) | Routes an AI request (text + optional capability) to an AI provider and returns the answer. | nothing else | [DOCS](ih_ai_layer/DOCS.md) |
| **Intelligent Home - AI Layer - Claude CLI Agent** (`ih_ai_layer_claude_cli`) | Agent of Intelligent Home - AI Layer. | nothing else | [DOCS](ih_ai_layer_claude_cli/DOCS.md) |
| **Intelligent Home - AI Layer - Ollama Agent** (`ih_ai_layer_ollama`) | Agent of Intelligent Home - AI Layer. | nothing else | [DOCS](ih_ai_layer_ollama/DOCS.md) |
| **Intelligent Home - Kokoro** (`ih_kokoro`) | A natural-sounding local voice (Kokoro) for Home Assistant speech, served over the Wyoming protocol. | nothing else | [DOCS](ih_kokoro/DOCS.md) |

### Games

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Games** (`ih_games`) | Game activity facts feeds and chat message orchestrator. | nothing else | [DOCS](ih_games/DOCS.md) |

### Cooking

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Cooking** (`ih_cooking`) | Data owner for recipes and the meal plan, the recipes page (ingress), the weekly meal-vs-calendar check and the cook engine (oven steps, Discord, wall display row, HomePod). | nothing else | [DOCS](ih_cooking/DOCS.md) |

### Brain

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Brain** (`ih_brain`) | Serves House Brain notes to Claude over MCP and provides an admin-only ingress UI to browse, search and read notes. | nothing else | [DOCS](ih_brain/DOCS.md) |

### Assistant

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Assistant - Personas** (`ih_assistant`) | Personal assistant transport for several personas in one add-on: reads each person's private Discord messages through that persona's own bot, queues check-ins, and sends replies written elsewhere. | nothing else | [DOCS](ih_assistant/DOCS.md) |

### Data

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Data** (`ih_data`) | Read-only data hub: one interface for weather, rail, bus, car, fires, news, showtimes, places and route (more topics later) that assistants, jobs and displays all use, so they get the same answer from the same source. | nothing else | [DOCS](ih_data/DOCS.md) |
| **Intelligent Home - News** (`ih_news`) | Fetches UK headlines (BBC News UK feed, Guardian UK as fallback) every 15 minutes, keeps them in its own database with a black-and-white dithered picture sized for the Kindle, and also fetches the full article text, and serves them on a token API and a page. | nothing else | [DOCS](ih_news/DOCS.md) |
| **Intelligent Home - Room Insights** (`ih_room_insights`) | Read-only room insights from Home Assistant history: learned warm-up minutes per room, frozen-valve check, mould risk from humidity, heating race, Nest schedule, heating days, gas per degree-day. | nothing else | [DOCS](ih_room_insights/DOCS.md) |
| **Intelligent Home - Transport** (`ih_transport`) | Buses, trains, cars and selected flight information in one place. | nothing else | [DOCS](ih_transport/DOCS.md) |
| **Intelligent Home - Where** (`ih_where`) | Read-only room finder: says whether each person is home and, when the evidence allows, which room. | nothing else | [DOCS](ih_where/DOCS.md) |

### Work and tasks

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Work** (`ih_work`) | The work queue for Claude: one line of jobs (first in, first out) with leases, the pace gate (day and night levels) and a task view. | nothing else | [DOCS](ih_work/DOCS.md) |
| **Intelligent Home - Tasks** (`ih_tasks`) | One list of tasks with clear stages (To do, Planning, Approved, Implementing, Verifying, Done, Closed with a reason). | nothing else | [DOCS](ih_tasks/DOCS.md) |
| **Intelligent Home - Usage Trace** (`ih_usage_trace`) | Shows what used your Claude allowance. | nothing else | [DOCS](ih_usage_trace/DOCS.md) |
| **Intelligent Home - Work Runner** (`ih_work_runner`) | Runs the Claude work for the Work add-on: claims a job, runs it with the Claude CLI, reports the result on the task. | nothing else | [DOCS](ih_work_runner/DOCS.md) |

### Displays

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Displays** (`ih_displays`) | Shared display profiles for Intelligent Home display adapters. | nothing else | [DOCS](ih_displays/DOCS.md) |
| **Intelligent Home - Kindle Display** (`ih_display_kindle`) | Preview an existing Kindle display picture. | nothing else | [DOCS](ih_display_kindle/DOCS.md) |
| **Intelligent Home - Wall Display** (`ih_display_wall`) | Preview and manage a wall display. | nothing else | [DOCS](ih_display_wall/DOCS.md) |

### Lifestyle

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Assets** (`ih_assets`) | Things you own (games, DVDs, toys, devices, books) with a low and high resale value each, total tiles and a low/high value-over-time chart. | nothing else | [DOCS](ih_assets/DOCS.md) |
| **Intelligent Home - Lifestyle - Groceries** (`ih_lifestyle_groceries`) | Everything the house buys: item library plus the receipts ledger (whole receipts, price changes, due-again). | nothing else | [DOCS](ih_lifestyle_groceries/DOCS.md) |
| **Intelligent Home - Lifestyle - Money** (`ih_lifestyle_money`) | Private contracts, leases and loan records with calculated balances. | nothing else | [DOCS](ih_lifestyle_money/DOCS.md) |
| **Intelligent Home - Lifestyle - Shopping** (`ih_lifestyle_shopping`) | Shopping list, store layouts, staples and spending. | nothing else | [DOCS](ih_lifestyle_shopping/DOCS.md) |

### House tools

| Add-on | What it does | Needs | Docs |
|---|---|---|---|
| **Intelligent Home - Email** (`ih_email`) | Lets the AI Layer assistant look through the house mailbox, pull facts out of an email, and reply or send. | nothing else | [DOCS](ih_email/DOCS.md) |
| **Intelligent Home - Add-on Watchdog** (`ih_addon_watchdog`) | Watches every add-on: finds stopped or hung ones, restarts them safely (cool-down, hourly limit, never-restart list), saves the log lines and files one high-priority task. | nothing else | [DOCS](ih_addon_watchdog/DOCS.md) |
| **Intelligent Home - Files** (`ih_files`) | Per-person Samba logins, family and guest folders, owner-only brain share | nothing else | [DOCS](ih_files/DOCS.md) |
| **Intelligent Home - Parcel check** (`ih_parcel_check`) | Looks at saved doorstep pictures through the Intelligent Home AI layer (capability vision) and says whether a parcel was left. | nothing else | [DOCS](ih_parcel_check/DOCS.md) |
| **Intelligent Home - Speaker** (`ih_speaker`) | Text-to-speech tool for the house speakers with a clip cache and an admin page (can also send the clip as a Discord voice message). | nothing else | [DOCS](ih_speaker/DOCS.md) |
| **Intelligent Home - Themed Events** (`ih_themed_events`) | Themed events (Halloween, New Year's Eve, birthdays, ...) kept as data: date, lights, speakers, sounds folder, automations to pause, effects, auto-off time, a checklist and a review after each run. | nothing else | [DOCS](ih_themed_events/DOCS.md) |
| **Intelligent Home - Twinkly** (`ih_twinkly`) | Own effects for the Twinkly Christmas tree: build (twinkle, chase, rainbow, fade, 1-3 colours, speed), save, preview for a minute and apply. Never changes the tree's timer. | nothing else | [DOCS](ih_twinkly/DOCS.md) |

"Needs" lists the add-ons and services a module depends on. `mqtt` is an MQTT broker you run yourself (for example the Mosquitto add-on).

## Build on first install

No `image:` is set in any `config.yaml`. Home Assistant builds each add-on on your own device from its `Dockerfile`. The first install and each update can take several minutes on a small board.

## Troubleshooting

- **The repository will not add.** Check that the URL is exactly `https://example.invalid/OWNER/REPO` and that Home Assistant can reach GitHub.
- **An add-on does not appear in the store.** Reload the store (three-dot menu, Check for updates) and try again.
- **An install fails or stalls.** Open the add-on's Log tab. A build on a small board is slow; wait for it to finish before you retry.
- **The Intelligent Home panel is empty or an add-on shows as missing a setting.** Open the Settings tab of the panel. It lists the option names that are still empty (never the values).
- **The settings hub changes nothing.** Check that `provision` is on and `ingest_token` is set. Restart the Intelligent Home add-on. The hub fills only empty options unless `provision_overwrite` is on.
- **A module shows as down.** Check that the broker add-on is running and that the module's `mqtt_*` options and `signing_key` are filled.
- **A module posts nothing.** This is the safe default. Turn off its `shadow` or `dry_run` option when you are ready.

## Privacy design

- No secret and no house detail is stored in this repository.
- Tokens, entity names, channel names, people and other house values are **options** of each add-on. You set them in the add-on's Configuration tab. Home Assistant stores them on your device only.
- Each add-on ships an `options.example.json` with empty or generic values.
- Every export is scanned for private addresses, identifiers, e-mail addresses, phone numbers and secret-shaped strings before it is committed.

## Updates

Keep **auto-update OFF**. Read the change list, then update by hand. Back up first. New versions start in dry-run mode where an add-on can act on the outside world.

## Licence

MIT. See `LICENSE`.

# Changelog

## [0.17.0] - 2026-12-31
- New optional `read_token` option (default empty = off): a read-only key that opens only `GET /recipes` and `GET /recipes/<slug>`. Anything else with it is refused (403): adding or editing recipes, the meal plan, shopping, cooking, the oven and status. `api_token` works as before.
- Tested with the add-on's own test server only, not on an installed add-on.

## [0.16.0] - 2026-12-28
- New optional `broker_url` and `broker_key` options: the shared Discord bot token is asked from the Orchestrator broker first (secret name `discord_bot_token`). The broker token is used only when it matches `discord_token`, or that option is empty; if it differs, your option is kept. With the broker off, unset or not answering, the option is used as before. The log says only `broker`, `option` or `differs`.
- The add-on now sends its registration (`app/manifest.json`) and status to the Orchestrator every minute when `ingest_url` and `ingest_token` are set.
- Tested with fakes only; not tested against a live broker.

## [0.15.0] - 2026-12-26
- **The Cooking page is open to the family.** Family (non-administrator) users can see the recipes and the week, change the week and the staple switches, and preview and add to the shopping list.
- Administrators only: starting or stopping cooking, cooking status, adding or editing recipes, saving the usual week, recipe note status and anything else. The add-on refuses these requests itself; the page also hides the buttons. If it cannot tell who is signed in, it treats the user as family.
- If family do not see the page after the update, switch "Show in sidebar" off and on.

## [0.14.2] - 2026-12-25
- Oven "set temperature" recipe steps: success now needs the oven cavity to head for the new temperature, not just the command being accepted.
- If it does not within 2 minutes, the oven is stopped and restarted at the new temperature, after a warning not to touch the dial. Not yet tried on a real oven.

## [0.14.1] - 2026-12-25
- **Failures are logged the standard way** (`ihlib.log.report`): error type, short reason and what failed, with secret option values and the publish webhook removed. Repeats of the same failure are counted instead of filling the log. Request errors and calendar read failures now get a log line too.
- Standard startup line. The version in the code matches the add-on version again.

## [0.14.0] - 2026-12-25
- **Page brought to the IH UI standard**: top bar back to Intelligent Home, page heading with a tools menu (check cooking status, reload week, save as usual week), shared tabs, cards, buttons, fields, dialogs and filter bar. Recipes gained filters (cooking time, oven) and a sort by name or time.
- The cooking card only shows while something is cooking; a mode chip shows only when cook control is off or test only. New and edit recipe open in a dialog. Start and stop use "tap again" instead of native dialogs. "Child message" is now "Food reminder".
- Fixed: the step list shown after starting a cook printed `function at()` instead of the step times.
- Page and static files only: no change to the API, options or cooking behaviour.

## [0.13.1] - 2026-12-24
- Sunday clash post: if a calendar could not be read and no clash was found, nothing is posted (it is retried) instead of "No meal clashes this week".
- +5 / -5 on an oven step that was already announced no longer sends the oven action a second time.
- Resuming a cook does not repeat the "food in 15 minutes" message or nudges whose time has passed.
- The plan sensor is posted again every 10 minutes, so it comes back after a Home Assistant restart.

## [0.13.0] - 2026-12-21
- **Cooking page redesign** (task #632): three tabs, Plan / Recipes / Shopping. Plan: seven day cards with the full meal name; tap a day for a picker (Leftovers, Takeaway, Eating out, Freestyle, Clear day, recipe search and tiles) instead of dropdowns; Save week, Reload, Fill usual week, Save as usual week and a "Next: shopping" link. Shopping: weekly staples switches, Preview list and Add to shopping list. Recipes tab unchanged. Phone shows a list, wide screens a week grid. Page only; no API, option or safety change (editing still needs plan editing on, shopping adds stay dry-run until live, 2-hour hold unchanged).

## [0.12.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.12.0] - 2026-12-07
- **Sunday clash post** (task #527, move 1 of the cooking move): on Sunday 09:00-11:59 the add-on builds the week's meal-vs-calendar clashes (same data as `GET /clashes`) and sends one short message to the house channel through the Discord add-on (`POST /identity/say`). Once per Sunday, state in `/data/clash_post.state`. OFF unless `clash_post_enabled`; DRY (logs only) unless `clash_post_live`. New options: `clash_post_enabled`, `clash_post_live`, `clash_post_url`, `clash_post_token`, `clash_post_channel`, `clash_post_persona`, `clash_post_owner`.
- **Plan sensor**: option `plan_publish_entity` makes the add-on set that HA sensor itself every 60 s (state ok/down, attributes mon..sun and source), the same shape as the old `ih_plan.py` command_line sensor. Empty = off. Retire the old sensor before using its entity id.
- Tests: `tests/test_weeklypost.py` (fake HA, fake Discord, no oven command).

## [0.11.9] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.11.8] - 2026-11-29
- Docs: **plan ownership cut-over and rollback** (task #355). No code change. Describes how to switch `manage_plan` on so the add-on file is the only meal plan, how readers (Kindle sensor, weekly meal-vs-calendar check) read `GET /plan` with the old helpers as fallback, and how to roll back.

## [0.11.7] - 2026-11-29
- Meal planner page: **Shopping list** section. Preview shows what would be added (via the Shopping add-on `/meal/preview`); Apply adds it via `/meal/apply` (ledger check there), then sends the same Discord notice the old script.meal_shopping_list sent. Held for 2 h after the HA shopping list last changed; one attempt only, an unclear result is never retried; DRY unless `shopping_apply_live` is true. New options: `shopping_url`, `shopping_token`, `shopping_apply_live`, `shopping_list_entity`. `POST /api/shopping/preview`, `POST /api/shopping/apply` (task #354).

## [0.11.6] - 2026-11-29
- Meal planner page: a switch row for each of the ten staples groups (default on, like the HA helpers). Stored in `/data/staples_state.json`; the first save copies `staples.json` to `/data/staples_backups/`. `GET /api/staples`, `PUT /api/staples/state`. The shopping list does not read them yet (task #353).

## [0.11.5] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.11.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.11.3] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.11.2] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.11.1] - 2026-11-26
### Fixed
- Reading the ingredient list aloud (`say_list`) pauses the music once, speaks the whole list, then resumes.
- A late DONE (15+ min after the step was announced) on an anchor step asks on Discord first; a second DONE within 120 s confirms. DID IT never asks.
### Added
- `POST /cook {"resume": true}`: restarting mid-cook counts past steps as done, releases the gate and keeps the plan's times (no sliding).

## [0.11.0] - 2026-11-20
### Added
- `POST /cook/display-actions`: several row taps made on one displayed picture (up to 12) are checked against that picture once and applied in order, so ticking several items off the Kindle's cooking screen in a row works. STOP is not allowed in a batch.

## [0.10.1] - 2026-11-20
### Fixed
- Kindle cooking-screen buttons said "Tap not sent" (`stale display`): the display revision hashed the whole plan/state files, which the cook loop rewrites every few seconds. It now covers only the plan title, eat time and the rows the buttons act on, so a tap works while the cook runs and is still refused if the rows or the plan changed.

## [0.10.0] - 2026-11-19

### Added
- Provide a revision-bound display projection and meal selection interface from the Cooking owner.

### Fixed
- Serialize cook controller decisions with display actions, and reject stale selections and repeated display start requests.

## [0.9.1] - 2026-11-17

### Added
- Store a private usual-week preset and fill the planner without changing the active week until it is saved.

## [0.9.0] - 2026-11-17

### Added
- Add a seven-day meal planner to the Cooking page; editing remains disabled until ownership is deliberately switched.
- Recognise recipe IDs in meal-plan consumers as well as recipe titles.

## [0.8.1] - 2026-11-16

### Fixed
- Report whether the meal-item ledger was actually saved, write it atomically, and preserve unreadable ledgers for review.

## [0.8.0] - 2026-11-16

### Added
- Add a read-only ingress meal-plan endpoint and an opt-in, revision-checked write path for a future coordinated migration.

### Fixed
- When meal-plan ownership is enabled, keep an intentionally empty plan empty rather than falling back to legacy helpers.

## [0.7.0] - 2026-11-12

### Added
- Staples can be read and edited over the bearer API: `GET /staples` and `POST /staples/rename` (`{old, new, group?}`). An edit keeps a backup of the old file in `/data/staples_backups/` and carries the meal-items ledger entry to the new text.

## [0.6.13] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.6.12] - 2026-11-09

### Changed
- Rephrase a source comment to remove a private name caught by the publication privacy scan.

## [0.6.11] - 2026-11-08

### Fixed
- Tapping DONE on several rows of the wall display in a row now registers every tap. The old rule ignored any DONE within 30 seconds of the last one (tonight 14 of about 25 taps were ignored). For 90 seconds after a DONE, a tap on row N now means the row that was on screen at the first tap. A repeat tap on a finished step does nothing, and a step that has not been announced yet is still blocked, so a double tap can never clear the next step.

## [0.6.10] - 2026-11-04

### Changed
- Give the rich application a clear Cooking sidebar title and purpose-specific icon.
- Declare administrator-only sidebar access explicitly; visibility stays a per-installation Home Assistant preference.

## [0.6.9] - 2026-11-04

### Fixed
- Preserve manual recipe-note sections, custom front matter and external recipe-index links when publishing through the Brain API.
- Stop and report unreviewed changes to generated sections instead of overwriting them.
- Stop after an unavailable Brain service rather than retrying every note in the same request.
- Escape quoted recipe titles correctly in generated note metadata.

### Added
- Secret-free recipe-note publication status in the Cooking UI, including paused, setup, ready, synced, review, failure and unavailable states.

## [0.6.8] - 2026-11-04

### Fixed
- Reject stale recipe edits, require a loaded revision for API edits, and serialize conflicting writes.
- Preflight recipe imports and back up intentional replacements instead of silently overwriting newer recipes.
- Publish Brain notes through the Brain API only, keeping filesystem webhook output limited to static pages.

### Added
- Authenticated consistent recipe snapshots and a compatibility adapter for legacy editors using derived caches.
- Shared-token legacy editor controls that preserve step identities and confirm asynchronous saves.

## [0.6.7] - 2026-11-04

### Added
- Labelled equipment, child reminder note and per-step short display labels in the shared-style recipe editor.
- Add/remove step controls, pending-save feedback and accessible validation messages.

### Fixed
- Preserve existing oven settings and other step metadata when wording changes or steps move.
- Keep all accepted recipe text and equipment values when creating recipes; reject invalid fields before writing.
- Keep distinct backups for rapid successive edits.

## [0.6.6] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.

## [0.6.5] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs. API spans carry the HTTP status.

## [0.6.4] - 2026-11-04

### Changed
- Improve recipe search and keyboard access, make cooking feedback clearer, and preserve recipe identity when saving edits.

## [0.6.3] - 2026-11-03

### Added
- optional `ingest_url` / `ingest_token` options; metadata-only request traces to the Orchestrator (off when empty; the Orchestrator fills an empty token).

## [0.6.1] - 2026-11-01

### Fixed
- Recipe steps that turn the oven on, up or down now carry an `oven` action (`start`/`set`), so the oven really starts (before, such steps were only spoken). Existing recipes in `/data/recipes` get the field added at start-up by step text; nothing else in them is changed.
- DONE on a step that has not been announced yet is refused (`not announced yet`), for both DONE and "did it". The first (get-everything-out) step is exempt.
- The double-tap guard is 30 s (was 10 s).
- A step ticked DONE early still runs its oven action once when its time comes; oven actions never fire twice (`oven_fired` in state).

## [0.6.0] - 2026-10-31

### Added
- `POST /shop/merge` (bearer): the meal-plan shopping merge. Body `{"recipes": [slug], "groups": [staple group], "have": ["items already on the list"], "commit": false}`. Returns `add` (lines not yet on the list, matched on lower case without a `Meals:`/`Staples:` prefix, also within the new lines), `skipped`, `message` (the weekly Discord text) and `ledger_written`. It never touches any shopping list: the caller adds the lines. The meal-plan ledger is only updated when `commit` is true. Existing `POST /shop` is unchanged.

## [0.5.0] - 2026-10-30

### Added
- Fact `cooking/fresh_dates` (same `facts_url` / `facts_key` options, off when either is empty): `{"<ingredient>": "YYYY-MM-DD"}` = for each ingredient of the planned meals in the next 7 days (the weekly plan mon..sun, recipes' `shopping` lines), the date of the first planned meal that uses it. Names are lower case without quantity, unit or brackets (`2 chicken breasts (about 450 g)` becomes `chicken breasts`). The shop checklist (ih_discord_shopping 0.3.0) shows it as a use-by date. Checked every 10 minutes, sent when it changes and at least every 12 hours, expires after 36 hours, cleared when the plan is empty. Over 4 KiB the latest dates are dropped. Sending is in the background; a failure is logged (type only) and retried.

## [0.4.0] - 2026-10-29

### Added
- Options `facts_url` and `facts_key`. While a cook plan exists, the cook engine writes its eat time to the orchestrator facts store as `cooking/eat_time` = `{"date": "YYYY-MM-DD", "eat": "HH:MM"}`, expiring at the next local midnight. It is sent again when the eat time moves (a delay, or waiting for the ingredients) and deleted when the plan is stopped or gone. Other add-ons (the Assistant's check-in planner) read it to avoid the meal. Off when either option is empty. Sending is in the background, retried once a minute on failure, and never blocks cooking. Values and the key are never logged.
- The eat time is known only while a cook is started. The weekly meal plan holds recipe names, not eat times, so a day without a started cook has no fact.

## [0.3.0] - 2026-10-29

### Added
- Options `brain_url` and `brain_token`: publishing writes the recipe notes straight to the Brain add-on (MCP `brain_write`). Only notes whose content changed are sent. Dry unless `publish_live` is true; note text is never logged.
- Recipes page: create a new recipe, show the full cook result (steps), cook status and stop button.

### Changed
- The www part of publish is skipped quietly when `publish_webhook_url` is empty.

## [0.2.2] - 2026-10-28

### Added
- Home Assistant API access (`homeassistant_api`). With `ha_token` empty and the default `ha_url`, the add-on uses its own access. No long-lived token needed.

## [0.2.1] - 2026-10-28

### Changed
- Home Assistant REST calls (calendar and sensor reads, oven and speaker service calls) now go through the shared ihlib library. No change in behaviour.

## [0.2.0] - 2026-10-28

### Added
- Recipes page served through ingress (no sidebar panel), same look and behaviour as the old host page.
- Write API (bearer token): save and create recipes (validated, backups), meal plan, shopping list, import for seeding, publish.
- Cook engine: port of the host cook loop (step timing, gate sliding, urgent repeat, music pause and resume, child message), the wall display button actions (done, acknowledge, prep tick, delay) and oven start, set and stop with retry until the oven confirms and a speaker plus Discord alert after one minute.
- Discord posting through a bot token option; wall display cooking sensor and rerender script through options.
- Hard guard: live control is refused while another controller's heartbeat is fresh, or when it cannot be checked.
- `seed_from_host.py` to copy a host cooking folder into the add-on.

### Changed
- Cook control and publishing are dry by default (logged only).
- Messages and plan texts use a configurable child name instead of a fixed one.

## [0.1.1] - 2026-10-28

### Added
- Recipes and meal plan data, plus the weekly meal-vs-calendar check (read-only).

## 0.6.2
- Align the ingress interface with the shared Intelligent Home UI design tokens and components.

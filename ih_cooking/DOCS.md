# Intelligent Home - Cooking

## What it does

Data owner for recipes and the meal plan, plus the meal-vs-calendar check (dry cook control, recipes page). Stand-alone family member.

## Requires

- No other Intelligent Home add-on is required.
- Home Assistant OS or Supervised (add-ons need the Supervisor)

## Set-up

1. Add the Intelligent Home repository in the add-on store and install **Intelligent Home - Cooking**.
2. Install the Intelligent Home orchestrator first if you can. When its settings hub is on, it fills shared keys (such as `register_key`, `signing_key` and `ingest_token`) of this add-on automatically.
3. Open the Configuration tab and set `api_token`.
4. Start the add-on and check `/healthz` and the log.

## Options

Set these in the add-on Configuration tab. Required = must be filled before it can work (the settings hub may fill it).

| Option | Required? | What it is |
|---|---|---|
| `log_payloads` | No | Off: logs one line of metadata per request. On: the line also holds the first 200 characters of the request and reply. Keys are never logged. Default: `false`. |
| `api_token` | Yes | Bearer token callers must send; full access, including writing and the oven. Empty = everything refused (except what `read_token` allows). |
| `read_token` | No | Read-only key for programs that only need recipes: `GET /recipes` and `GET /recipes/<slug>`, everything else is refused. Use a long random value that differs from `api_token` (the same value would give full access). Empty = off. |
| `ha_url` | No | Home Assistant (default `http://supervisor/core`) and a token (calendars, states, services). |
| `ha_token` | No | Home Assistant (default `http://supervisor/core`) and a token (calendars, states, services). |
| `plan_entity_prefix` | No | Optional, see above. |
| `manage_plan` | No | Enables the ingress meal-plan write path. Default false; leave it off until legacy plan writers have been stopped and the handover verified. |
| `rate_per_min` | No | Requests per minute (default 60). |
| `clash_config` | No | JSON text with the house-specific calendar settings (below). |
| `cook_mode` | No | `off` (cooks refused), `dry` (default; logs only), `live` (acts, if the guard allows). |
| `cook_confirm` | No | Must be `I-AM-THE-ONLY-COOK-CONTROLLER` for live control. |
| `other_controller_entity` | No | Entity the old cook daemon updates while alive (its `last_updated` is the heartbeat). |
| `other_controller_max_age_s` | No | Heartbeat older than this counts as silent (default 120). |
| `other_controller_none` | No | True = there is no other controller (needed for live if no heartbeat entity). Default: `false`. |
| `broker_url`, `broker_key` | No | Ask the Orchestrator broker for the Discord bot token first (see Broker below). |
| `discord_token` | No | Bot token used to post cooking messages. Empty = Discord messages are dropped (logged). |
| `discord_channel_id` | No | Channel for step messages. |
| `discord_child_id` | No | User id that gets the "dinner in 15 minutes" message and nudges. |
| `discord_owner_id` | No | User id that gets the oven alerts. |
| `child_name` | No | Name used in the child's messages. |
| `player_entity` | No | Speaker used for voice (volume is set to 50% and put back). Empty = no voice. |
| `player_group` | No | Comma list of speakers whose music is paused while speaking and resumed after. |
| `tts_entity` | No | Text-to-speech entity (default `tts.google_translate_en_com`). |
| `oven_prefix` | No | Common start of the oven's entity ids, for example `my_oven_` (the add-on adds `cooking_oven_status_currentcavitytemperature`, `bsh_common_status_operationstate`, ...). |
| `oven_device_id` | No | Home Assistant device id of the oven, for the program services. |
| `plan_sensor_entity` | No | Sensor the wall display cooking screen reads (default `sensor.cooking_plan`). |
| `rerender_script_entity` | No | Script run when a cook ends so the wall display redraws. Optional. |
| `publish_webhook_url` | No | Where `/publish` (and every recipe save) sends `{files: {path: text}}`: `brain/...` notes and `www/recipes/...` copies. Empty = the www copy is skipped quietly. |
| `publish_live` | No | False (default) = publishing only logs counts. |
| `brain_url` | No | Brain add-on MCP address, e.g. `http://HOST:8820/mcp`. Recipe notes are written with `brain_write`; only changed notes are sent (hashes kept in /data). |
| `brain_token` | No | Bearer token of the Brain add-on (needs its read_only off). |
| `facts_url` | No | Setting `facts_url`. |
| `facts_key` | No | Setting `facts_key`. |
| `ingest_url` | No | Orchestrator trace address (default `http://172.30.32.1:8790`). |
| `ingest_token` | No | Orchestrator trace token; filled by the Orchestrator when empty. Empty = tracing off. Metadata only. |

## Broker (optional)

Set `broker_url` (the Orchestrator address) and `broker_key` (this add-on's module key) to ask the broker for the shared Discord bot token. The Orchestrator must also allow this add-on the secret name `discord_bot_token`. The add-on sends its registration (`app/manifest.json`, which declares that name) to the Orchestrator, so `ingest_url` and `ingest_token` must be set. If the Orchestrator also gets an older registration for this add-on from another source, that one wins and must declare the name too.

- The broker token is used only when it matches your `discord_token` option, or the option is empty. If it differs, your option is used and the log says `differs`.
- With the broker off, unset or not answering, the option is used. It is asked again every minute, so with an empty option, messages are dropped while the broker does not answer.

Leave `broker_url` and `broker_key` empty to keep things as they are.

## Troubleshooting

- **Calendar check is empty.** Set `ha_token` (a long-lived access token) so the add-on can read your calendars.
- **Cooking does nothing real.** `cook_mode` is `dry` by default: it only logs what it would do. See `GET /cook` for the reason live control is refused (`guard`).

## Privacy

Calendars, the oven, the speaker and the cooking sensor are your own Home Assistant. Only if you set `discord_token` do cooking messages go out, through Discord. Recipes publish only to the webhook you set.

## More details

### API (all but `/healthz` need `Authorization: Bearer <api_token>`)

`Authorization: Bearer <read_token>` is also accepted, on `GET /recipes` and `GET /recipes/<slug>` only; on any other request it gets 403.

| Path | What it does |
|---|---|
| `GET /healthz` | `ok` (no token) |
| `GET /status` | version, counts, whether tokens are set (never the tokens), plus `cook` (mode, live, guard reason, running) |
| `GET /capabilities` | reports `meal_ledger_write_verified` when the ledger response is trustworthy |
| `GET /recipes`, `GET /recipes/<slug>` | list, one recipe |
| `PUT /recipes/<slug>` | validated edit of an existing recipe; the old file is kept in `/data/recipe_backups/` |
| `POST /recipes` | new recipe from `{name, steps:[{before,text,short}], prep, shopping, equipment}` |
| `GET /plan`, `PUT /plan` | meal plan `{mon..sun}`; PUT writes `/data/mealplan.json` |
| `GET /staples` | the staple groups `{groups: {id: {name, items}}}` |
Ingress page API: `GET /api/staples` -> `{groups: {id: {name, items, on}}, revision}`; `PUT /api/staples/state` `{group, on, revision}` switches one group (default on; saved in `/data/staples_state.json`, first save backs up `staples.json`). Not read by `/shop` yet.
| `POST /staples/rename` | `{old, new, group?}` changes the text of one staple line (in every group that has it, or only in `group`); the old file is kept in `/data/staples_backups/` (newest 20). 422 with `errors` when nothing matches or the text is not valid |
| `POST /shop` | `{recipes:[slugs], groups:[...]}` -> merged shopping list, updates the meal-items ledger |
| `POST /shop/merge` | `{recipes, groups, have, commit}` -> proposed additions; `commit: false` never writes the ledger. `ledger_written` is true only after a successful atomic ledger save. This endpoint does not add items to Home Assistant. |
| `GET /clashes?days=7&today=YYYY-MM-DD` | who is away for each planned meal (see below) |
| `POST /cook` | `{recipe, eat:"HH:MM"}` starts (replaces) a cook; `POST /cook/stop`; `GET /cook` status |
| `POST /cook/done`, `/cook/ack`, `/cook/tick`, `/cook/delay` | the wall display buttons: `{row, did}`, `{row}`, `{row}`, `{minutes, row}` |
| `GET /cook/display` | Bounded cooking screen projection with a revision and opaque row identities. |
| `GET /cook/menu?page=0` | Paged meal selections and recipe revisions from the Cooking data owner. |
| `POST /cook/display-action` | Apply a cooking control to the displayed revision and item; stale selections are rejected. |
| `POST /cook/menu-start` | Start a revision-checked recipe with a unique request ID. It cannot replace a running cook; the requested serving time is moved later if necessary to allow preparation. |
| `POST /oven/start`, `/oven/set`, `/oven/stop` | `{temp, program, minutes}` ; retried until the oven confirms. Dry = logs `would set oven ...` |
| `POST /publish` | writes changed recipe notes to the Brain add-on (`brain_url`) and sends www copies to `publish_webhook_url` if set (dry: logs counts only) |
| `POST /import` | seed `/data` from the host (see Seeding). Never overwrites unless `overwrite: true` |

Rate limit: `rate_per_min` (429). Kill switch: file `/data/STOP` (503). Tokens, URLs and calendar text are never logged.

### The recipes page
Open the add-on's **Open Web UI** (ingress; no sidebar panel). It lists, searches, edits and starts a cook. The page cannot force live control: starting a cook follows `cook_mode`. Ingress is only reachable from the Supervisor.

### Data and seeding
- Everything lives in `/data`: `recipes/*.json`, `recipe_backups/`, `mealplan.json`, `staples.json`, `meal_items.json`, and `cook/` (plan, state, log).
- The image holds 22 example recipes (personal names removed) that are copied to `/data/recipes/` on first start only.
- **To seed from your own files** run on the machine that has them: `IHC_TOKEN=<api_token> python3 seed_from_host.py http://<addon-host>:8809 <cooking folder>` (add `--dry` first). It reads `recipes/*.json`, `staples.json`, `meal_items.json` and posts them to `/import`. Existing files are kept unless `--overwrite`.
- The meal plan comes from `/data/mealplan.json`, else (if `plan_entity_prefix` is set, for example `input_select.meal_`) from seven Home Assistant entities, else empty.
- After a restart a running cook does **not** resume by itself. Start it again from the page. Starting the same plan again with `POST /cook` resumes it and keeps the plan's own times.
- Reading a list aloud (`say_list`) pauses the music once for the whole list and resumes it after.
- Tapping DONE on the "get everything out" anchor long after it was announced asks first ("did you really finish?") instead of sliding the plan later.

### Cook engine
Same behaviour as the old host scripts: the plan is built from the recipe (steps are minutes before serving, plus a "get everything out" gate that slides the plan later until done is tapped), checked every 5 s. Each due step is posted to Discord and spoken (music on the speaker group is paused and always resumed). Urgent steps are repeated once after 2.5 minutes unless acknowledged. A message goes to the child 15 minutes before serving. The wall display cooking sensor is updated every pass. A recipe step may carry `"oven": {"action": "start"|"set"|"stop", "temp": 200}` to control the oven when it is announced.

**Oven control** re-sends the command until the oven reports it is running (start), the cavity temperature moves (set) or it is no longer running (stop). The oven refuses commands for about a minute after anyone touches it, so a refusal is simply retried. After more than a minute without success the speaker says so and the owner gets a Discord message; if it never works it asks for the oven to be set by hand.

#### The guard: never two live controllers
Live control is allowed only when **all** of these hold, checked when a cook starts and again every 15 seconds while it runs:
1. `cook_mode` is `live` and `cook_confirm` is exactly `I-AM-THE-ONLY-COOK-CONTROLLER`.
2. No file `/data/cook/STOP_LIVE`.
3. Home Assistant is reachable (`ha_token`, or the add-on's own access when it is empty).
4. The **other controller** is declared. Either `other_controller_entity` names an entity that the old daemon updates while it is alive, and its `last_updated` is **older** than `other_controller_max_age_s`; or `other_controller_none` is true (you confirm the old daemon is gone).
5. `other_controller_entity` is not this add-on's own `plan_sensor_entity`.

If anything cannot be read or is in doubt, live control is refused (fail closed). If the guard fails while a cook is running, the cook carries on in dry mode and the log says `GUARD: ...`. `GET /cook` shows the reason.

The recipe editor supports equipment, a child reminder note and short display labels for each step. Editing step wording preserves its existing oven and other metadata. Invalid fields are rejected before writing and every existing-recipe save keeps a distinct backup. The editor does not replace Home Assistant meal-plan controls or their access model.

The **Meal planner** tab displays the current seven-day plan. Editing is disabled unless `manage_plan` is enabled; leave it disabled while the legacy dashboard owns the plan. Saves check the plan revision and ask for a reload if another change has intervened. When editing is enabled, save the displayed choices as a private usual-week preset and fill them into the form later; filling the form does not change the active week until Save week is used. The preset is stored in the add-on data and is separate from the legacy usual-week script.

The admin ingress API has `GET /api/plan` for a read-only seven-day view with a revision and source. When `manage_plan` is enabled, `PUT /api/plan` accepts `{plan, revision}` and rejects an outdated revision. This is migration groundwork: it does not replace legacy meal-plan controls, usual-week presets, staples, shopping-list generation or family access. Leave the existing owner active until a coordinated cutover is ready. When ownership is enabled, an explicitly empty plan stays empty instead of falling back to old helpers.


Recipe-note publishing remains off unless configured and enabled by the owner. The Cooking page reports
its status separately from recipe saves. A saved recipe can still need note setup, sync or review.
Publication reads existing notes through Brain MCP, preserves extra sections and index links, and keeps
last-published section fingerprints. Detected edits to generated sections require review; they are not
silently overwritten. An initial legacy note is adopted only when its generated content matches the
canonical recipe. The Brain API has no compare-and-swap: simultaneous external edits between a read
and write are not atomic; Brain history remains available. No note content or credentials appear in status.


The rich Cooking interface can open directly from the Home Assistant sidebar. Enable **Show in sidebar** on the app page. Its title is **Cooking** and every household user can open it. The add-on checks who is signed in (the `X-Remote-User-Id` header the Supervisor adds, against the Home Assistant user list); if it cannot tell, the user counts as family.

| Family | Administrators only |
| --- | --- |
| See recipes and the week; change the week and staple switches; preview and add to the shopping list | Start or stop cooking, cooking status, add or edit recipes, save the usual week, recipe note status, everything else |

If family cannot see the page after an update, switch **Show in sidebar** off and on. This does not change other dashboard access or the app options. Background-worker reports stay inside Intelligent Home Manager.

## Shopping list action (0.11.7)
On the Meal planner tab, **Preview shopping list** shows what the planned meals and the switched-on staples would add. **Add to shopping list** applies it through the Shopping add-on (`/meal/apply`: it checks the plan and list have not changed and records the ledger). The same Discord message the old `script.meal_shopping_list` sent goes to `discord_owner_id` after a successful apply.
Rules: DRY (nothing added, nothing sent) until `shopping_apply_live` is true; held while the HA list entity (`shopping_list_entity`) changed less than 2 hours ago; one attempt only; an unclear answer (timeout, uncertain add) is shown as unclear and blocks another apply until you preview again. Set `shopping_url` (the Shopping add-on API, port 8804) and `shopping_token` (its `api_token`); the Shopping add-on needs `list_writes_enabled` and `cooking_url`/`cooking_api_token` pointing back here.

## Plan ownership cut-over (0.11.8)
Make the add-on the only owner of the seven-day plan, in one step. Do the steps in this order and do not skip the checks.
1. **Back up**: take an add-on backup and copy `staples.json` (the planner keeps a copy in `staples_backups/` too).
2. **Readers first** (nothing changes yet, because with `manage_plan` off `GET /plan` still returns the helper values): point each reader at `GET /plan` (bearer `api_token`) and keep the old `input_select.meal_*` values as the fallback when the add-on does not answer. Readers in the reference house: a polled sensor for the Kindle dinner menu and the weekly meal-vs-calendar check.
3. **Seed**: `POST /import {"mealplan": {mon..sun}}` copies the current helper week into `/data/mealplan.json`. It never overwrites an existing file. Without this step, turning ownership on shows an empty week.
4. **Switch on**: set `manage_plan: true` and restart the add-on. `GET /plan` now reports `source: file` and the planner page becomes editable.
5. **Check**: the planner page shows the same week, the readers show the same week, a test save on the page changes the readers within their poll time (about a minute).
6. **Stop the second writer**: after the switch, edits on the old dashboard pickers no longer reach the readers. Hide those views only after the owner has looked.

**Rollback**: set `manage_plan: false` and restart. A plan file with content is still used even when `manage_plan` is off, so also empty it: `PUT /plan` with seven empty days (or remove `/data/mealplan.json`). `GET /plan` then reports `source: ha` again. Restore `staples.json` from `staples_backups/` if the staples were changed. Revert the readers (they already fall back to the helpers while the add-on is down).
Keep `input_select.meal_*`, `script.meal_shopping_list` and `script.recipe_refresh` until the last consumer has moved.

## Sunday clash post and plan sensor (0.12.0)
- `clash_post_enabled` (default off) turns on the Sunday 09:00-11:59 post of the week's clashes. It is dry (log line only) until `clash_post_live` is true. It sends through the Discord add-on: set `clash_post_url` (that add-on's API base), `clash_post_token` (its admin token), optional `clash_post_channel` (default `house`), `clash_post_persona` (default `house`) and `clash_post_owner` (the name to write as "You are"). One post per Sunday; a failed send is retried every 5 minutes inside the window.
- `plan_publish_entity` (default empty = off): the add-on sets this HA sensor every 60 s (state `ok`/`down`, attributes `mon`..`sun`, `source`). Use a new id for a parallel run; only use the old `sensor.meal_plan` id after the old command_line sensor is removed.

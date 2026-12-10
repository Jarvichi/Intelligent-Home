# Clean-install walk-through (dry run)

This page follows the orchestrator provisioning code (`ih_orchestrator/app/provisioner.py`, `main.py`) step by step for a brand-new install. It is a **code walk-through, not a run on a fresh Supervisor**. A real fresh-Supervisor test needs a spare machine or VM and has not been done.

## The goal

Add the repository, install the orchestrator, fill one settings list, install the other add-ons. No option copied by hand into each add-on.

## Steps and what the code does

1. **Add the repository** (badge in the root README). The Supervisor reads `repository.yaml` and each `config.yaml`.
2. **Install and start `ih_orchestrator`.** It needs `hassio_api: true` and `hassio_role: manager` (set in its `config.yaml`) to read and write other add-ons' options.
3. **Turn on `provision`** in the orchestrator Configuration tab. **This is a hand step.** `provision` defaults to `false` (`config.yaml`), and `init_provisioner` in `main.py` does nothing until it is `true`.
4. **Fill the `shared` list** (name/value pairs). A plain name (`discord_token`) applies to every add-on that has that option. `<addon>.<option>` applies to one add-on. This is the one settings page.
5. **Install more add-ons.** Within `provision_interval_min` (default 10 minutes), or on `POST /provision`, `Provisioner.run` does this:
   - If `hub.json` is missing, it imports current option values from installed add-ons first (`do_import`).
   - It creates `register_key` once (`ensure_register_key`, `secrets.token_urlsafe(32)`).
   - `targets()` finds installed add-ons of the same repository whose slug has the `_ih_` marker. It never touches another repository's add-ons.
   - For each text option in the add-on schema, `_one` picks the per-add-on value, else the global value. It fills the option only when the current value is empty (unless `provision_overwrite` is on).
   - `ingest_token` is filled from the orchestrator's own `ingest_token` option.
   - If anything changed, it saves the options and restarts the add-on when it was running.
6. **Check** `GET /provision/status`. It lists names only: which options were filled, which are still missing. Values are never logged or returned.

## What is filled with no hand step, and what is not

| Option kind | Filled automatically? | Why |
|---|---|---|
| `register_key` | Yes, generated once | `ensure_register_key` |
| `ingest_token` | Yes, copied from the orchestrator | `_run` in `provisioner.py` |
| Shared secrets you put in `shared` (bot tokens, `mqtt_password`, third-party API keys) | Yes, once you enter them in the one list | `effective()` and `_one` |
| `api_token`, `outbox_token`, `signing_key` | **No** | They are in `PER_ADDON_ONLY`: never spread between add-ons, and nothing generates them |
| Option not in `shared` and not generated | **No** | Listed as `missing` in the status |

`tools/check_install.py` reports 67 required options that are empty by default in the exported add-ons. Most of those are `api_token` entries.

## Gaps found

1. `provision` is off by default, so "no hand steps" is not true for step 3.
2. Nothing generates `api_token`, `outbox_token` or `signing_key`. A stranger must enter or invent each one, or the add-on's protected endpoint has no token.
3. The root README lists fewer add-ons than the repository holds.
4. About 20 add-ons lack `icon.png`/`logo.png`, `options.example.json` or `DOCS.md`, or have a CHANGELOG top entry that does not match `config.yaml`.

Each gap is a separate follow-up. A real fresh-Supervisor test is still to be done by a person on a spare machine.
